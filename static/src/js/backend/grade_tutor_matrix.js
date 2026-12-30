/** @odoo-module **/

import { Component, useState, useRef, onWillStart, onMounted, onPatched, onWillUnmount } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import {
    compareAcronyms, formatGradeInput, GRADE_KEYS, isCentreMissing, isFinalMissing, missingGradeLabel,
    NOT_SAT_FINAL, parseGradeInput, pdacTitle, SECOND_SITTING, convalidatedCell, convalidatedFinal,
    isCellConvalidated, isFullyConvalidated, REQUESTED_CELL, requestedLabel, requestedTitle,
} from "./grade_input";
import { applyGradeChanges } from "./grade_apply";
import { keepTypedSince, saveBeforeLeaving, useGradeAutosave } from "./grade_autosave";
import { editKeyMove } from "./grade_matrix_edit";
import { openStudentForm, studentAvatarUrl, studentFormUrl } from "./student_link";

// Whether the teachers are hidden under each subject (issue #1014), remembered in the browser.
const HIDE_TEACHERS = "ems.grade_tutor_matrix.hide_teachers";

// What the tutor types on the student's line of the board minute (issue #898).
const BOARD_FIELDS = ["comments", "family_comment", "works", "decision", "dropout"];


// The students' view of an evaluation (grade_evaluation): one STUDENT at a time, a grid with one row
// per subject they take (issue #878: in whichever group each one is) and the learning-outcome scores
// laid out positionally (RA 1..N, N = the largest RA count among the student's subjects; cells a subject
// does not have are disabled), plus the same subject columns as the per-subject grid. Editing goes to a
// LOCAL BUFFER, saved on its own (grade_autosave.js) through apply_grade_changes; the model recomputes
// everything (the single source of truth). Single-cell editing only (no block paste): navigate with the
// arrows / Enter / Tab, edit in place, clear with Delete. Once the evaluation is in the board, the
// student's line of the board minute (issue #898: the outcomes summary, whether they have a job, the
// decision, whether they drop out and the two comments) is edited below the grid and saved with the
// grades.
export class GradeTutorMatrix extends Component {
    static template = "ems.GradeTutorMatrix";
    static components = { Dropdown };
    static props = { groupId: Number, round: String, linesDomain: Array, editableStates: Array, readonly: Boolean, board: Object, saveStatus: Object, setApi: Function, studentId: { type: Number, optional: true } };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.action = useService("action");

        // Opened from the evaluation screen (issue #958), which also brings the student back from the
        // board's group step (issue #949).
        this._openStudentId = this.props.studentId;
        this.state = useState({
            loading: true, empty: false, studentIdx: 0, showTeachers: !browser.localStorage.getItem(HIDE_TEACHERS),
        });
        this.data = useState({ students: [], hasBoard: false });
        // Buffers keyed by record id (persist across students until applied).
        this.buffer = useState({ outcomes: {}, subjects: {}, board: {}, provisional: {} });
        this.dirty = useState({ value: false });
        this.applying = useState({ value: false });
        // Single selected cell (anchor) as indices into the current student's rows/columns.
        this.sel = useState({ r: null, c: null });
        this.edit = useState({ active: false, value: "", selectAll: false });
        this.widths = useState({ subject: 200 });
        // The row whose teacher's comment is being typed (the others show the text, fitted).
        this.notesEdit = useState({ id: null });

        this.rootRef = useRef("root");
        this.editRef = useRef("editInput");
        // Snapshots of the applied values, to diff on apply.
        this._outRaw = {};
        this._subRaw = {};
        this._boardRaw = {};

        this.autosave = useGradeAutosave({
            dirty: this.dirty, save: () => this.applyChanges(), isTyping: () => this.edit.active,
            status: this.props.saveStatus,
        });
        // The board's data, shown by the evaluation screen's bar, and what its steps ask of this view.
        this.board = useState(this.props.board);
        this.props.setApi({ save: () => this.saveForStep(), reload: () => this._load(), studentId: () => this.currentStudent?.id });
        useSetupAction({
            beforeLeave: () => this._beforeLeave(),
            beforeUnload: (ev) => this._beforeUnload(ev),
        });
        onWillStart(async () => this._load());
        onPatched(() => {
            if (this.edit.active && this.editRef.el && document.activeElement !== this.editRef.el) {
                this.editRef.el.focus();
                if (this.edit.selectAll) {
                    this.editRef.el.select();
                }
            }
            this._focusNotesEdit();
            this.fitNotes();
        });
        // The comments column's width follows the window's.
        this._onResize = () => this.fitNotes();
        onMounted(() => {
            this._mounted = true;
            this.board.minute = this._minute || false;
            this._markSeen();
            window.addEventListener("resize", this._onResize);
            this.fitNotes();
        });
        onWillUnmount(() => window.removeEventListener("resize", this._onResize));
    }

    // ── Column widths ────────────────────────────────────────────────────────

    // The subject column starts as wide as the group's longest subject name, the same for every
    // student (it does not jump when paging), up to half the window so the comments keep room.
    // Measured with a canvas in the cell's own font; a width set by hand is kept.
    _fitSubjectColumn(students) {
        if (this._subjectResized) {
            return;
        }
        const names = new Set(students.flatMap((st) => st.subjectRows.map((row) => row.subjectName)));
        const context = (this._measureCanvas ||= document.createElement("canvas")).getContext("2d");
        const style = getComputedStyle(this.rootRef.el || document.body);
        context.font = `600 ${style.fontSize} ${style.fontFamily}`;
        const longest = Math.max(0, ...[...names].map((name) => context.measureText(name).width));
        // Cell padding and borders, the orientative button and a little air.
        this.widths.subject = Math.round(Math.min(Math.max(200, longest + 50), window.innerWidth / 2));
    }

    // ── Teachers' comments column ────────────────────────────────────────────

    // The comments column takes what the fixed columns leave, never less than a readable width.
    tableStyle() {
        const fixed = this.widths.subject + this.columns.length * 54 + (this.canOverride ? 56 : 0) + 50 + 50;
        return `min-width:${fixed + 220}px`;
    }

    // Each comment wraps inside the row's height: a long one gets a smaller font, down to a floor
    // (the tooltip shows it whole anyway). A few rows per student, so measuring them is cheap.
    fitNotes() {
        const root = this.rootRef.el;
        if (!root) {
            return;
        }
        for (const el of root.querySelectorAll(".o_grade_tutor_notes_text")) {
            let size = 13;
            el.style.fontSize = "";
            el.classList.remove("o_grade_tutor_notes_clipped");
            while (el.scrollHeight > el.clientHeight && size > 9) {
                size -= 0.5;
                el.style.fontSize = `${size}px`;
            }
            // Still too long at the smallest size: show its beginning, not its middle.
            el.classList.toggle("o_grade_tutor_notes_clipped", el.scrollHeight > el.clientHeight);
        }
    }

    isTicked(row, outcomeId) {
        return (this.buffer.provisional[row.sessionId] || []).includes(outcomeId);
    }

    hasTicks(row) {
        return (this.buffer.provisional[row.sessionId] || []).length > 0;
    }

    // "Orientative" is a whole outcome's, for every student of the session (issue #931).
    toggleProvisional(row, outcomeId, ev) {
        const checked = ev.target.checked;
        const ticks = (this.buffer.provisional[row.sessionId] || []).filter((id) => id !== outcomeId);
        this.buffer.provisional[row.sessionId] = (checked ? [...ticks, outcomeId] : ticks).sort((a, b) => a - b);
        for (const student of this.data.students) {
            for (const other of student.subjectRows.filter((r) => r.sessionId === row.sessionId)) {
                const line = other.outcomes.find((ol) => ol && ol.outcome_id[0] === outcomeId);
                const b = line && this.buffer.outcomes[line.id];
                if (b) {
                    b.is_provisional = checked && b.is_scored && !b.is_pdac;
                }
            }
        }
        this.autosave.touch();
    }

    subjectTitle(row) {
        const title = row.readOnly && !this.readOnly
            ? _t("%s - already closed in its group: read only", row.subjectName)
            : row.subjectName;
        return row.teachers ? `${title}\n${row.teachers}` : title;
    }

    // Hidden, the rows go back to their minimum height (issue #1014).
    toggleTeachers(ev) {
        this.state.showTeachers = ev.target.checked;
        if (this.state.showTeachers) {
            browser.localStorage.removeItem(HIDE_TEACHERS);
        } else {
            browser.localStorage.setItem(HIDE_TEACHERS, "1");
        }
    }

    startNotesEdit(row) {
        if (row.readOnly) {
            return;
        }
        this.notesEdit.id = row.subjectLineId;
    }

    endNotesEdit(row) {
        if (this.notesEdit.id === row.subjectLineId) {
            this.notesEdit.id = null;
        }
    }

    _focusNotesEdit() {
        const input = this.notesEdit.id && this.rootRef.el && this.rootRef.el.querySelector(".o_grade_tutor_notes_edit");
        if (input && document.activeElement !== input) {
            input.focus();
            input.select();
        }
    }

    // ── Data loading ─────────────────────────────────────────────────────────

    get readOnly() {
        return !!this.props.readonly;
    }

    // `silent`: the reload after saving, which must not move the user (no spinner, same cell).
    async _load({ silent = false } = {}) {
        if (!silent) {
            this.state.loading = true;
        }
        const subjectFields = [
            "grade_subject_id", "round", "tutorship_group_id", "evaluation_state",
            "subject_id", "subject_name", "student_id", "student_firstname", "student_lastname",
            "internal_ponderation", "external_ponderation", "internal_score", "internal_is_scored",
            "internal_is_complete", "internal_is_provisional", "external_score", "external_is_scored", "computed_score",
            "computed_is_scored", "is_overridden", "final_score", "has_final", "notes", "is_convalidated",
            "convalidation_grade", "convalidated_without_em", "convalidated_outcomes",
            "convalidation_requested", "can_override", "is_not_sat", "teacher_names",
        ];
        const [subjectLines, boardInfo] = await Promise.all([
            this.orm.searchRead(
                "ems.grade_subject_line",
                this.props.linesDomain,
                subjectFields
            ),
            this.orm.call("ems.minute.board.student", "fields_get", [["decision"]], { attributes: ["selection"] }),
        ]);
        this._decisionLabels = Object.fromEntries(boardInfo.decision.selection);
        if (!subjectLines.length) {
            this.data.students = [];
            this._publishMinute(false);
            this.state.empty = true;
            this.state.loading = false;
            return;
        }

        const studentIds = [...new Set(subjectLines.map((sl) => sl.student_id[0]))];
        const [outcomeLines, allBoardLines, minute, sessions] = await Promise.all([
            this.orm.searchRead(
                "ems.grade_outcome_line",
                [
                    ["grade_subject_id", "in", [...new Set(subjectLines.map((sl) => sl.grade_subject_id[0]))]],
                    ["student_id", "in", studentIds],
                ],
                [
                    "grade_subject_id", "subject_id", "student_id", "outcome_id",
                    "outcome_acronym", "ponderation", "score", "is_scored", "is_provisional", "is_locked",
                    "is_pdac", "is_pdac_carried",
                ]
            ),
            // The group's board minute of this round exists once its evaluation reached the board:
            // whoever cannot read it gets no line, and no comments.
            this.orm.searchRead(
                "ems.minute.board.student",
                [
                    ["minute_id.group_id", "=", this.props.groupId],
                    ["minute_id.grade_round", "=", this.props.round],
                    // Not the group's minutes of earlier courses (issue #947).
                    ["minute_id.board_is_current", "=", true],
                    ["student_id", "in", studentIds],
                ],
                [
                    "minute_id", "student_id", ...BOARD_FIELDS, "allowed_decisions", "passed_count", "evaluated_count",
                    "can_edit_line", "can_edit_family_comment", "reviewed",
                    "enrollment_order_id", "can_propose_enrollment", "can_open_enrollment",
                ]
            ),
            this.orm.call("ems.minute", "ems_board_session_data", [this.props.groupId, this.props.round]),
            // Only the sessions the user reaches: the orientative ticks are the whole group's.
            this.orm.searchRead(
                "ems.grade_subject", [["id", "in", [...new Set(subjectLines.map((sl) => sl.grade_subject_id[0]))]]],
                ["allow_provisional", "provisional_outcome_ids", "can_edit"]
            ),
        ]);
        const ticks = {}, sessionsById = new Map(sessions.map((session) => [session.id, session]));
        for (const session of sessions) {
            ticks[session.id] = [...session.provisional_outcome_ids].sort((a, b) => a - b);
        }
        this._provisionalRaw = Object.fromEntries(Object.entries(ticks).map(([id, ids]) => [id, [...ids]]));
        // The outcomes of each session, for its menu.
        const sessionOutcomes = new Map();
        for (const ol of outcomeLines) {
            const outcomes = sessionOutcomes.get(ol.grade_subject_id[0]) || new Map();
            outcomes.set(ol.outcome_id[0], ol.outcome_acronym || "");
            sessionOutcomes.set(ol.grade_subject_id[0], outcomes);
        }
        const provisionalMenu = (sessionId) => {
            const session = sessionsById.get(sessionId);
            if (!session || !session.allow_provisional || !session.can_edit) {
                return null;
            }
            const outcomes = [...(sessionOutcomes.get(sessionId) || [])].map(([id, label]) => ({ id, label }));
            return outcomes.length ? { sessionId, outcomes: outcomes.sort((a, b) => compareAcronyms(a.label, b.label)) } : null;
        };
        this._publishMinute(minute);
        // The lines of the very minute the board's steps act on (issue #949).
        const boardLines = allBoardLines.filter((bl) => minute && bl.minute_id[0] === minute.id);
        const boardBuf = {}, boardRaw = {}, boardByStudent = {};
        for (const bl of boardLines) {
            const v = {
                comments: bl.comments || "", family_comment: bl.family_comment || "",
                works: bl.works, decision: bl.decision || false, dropout: bl.dropout,
            };
            boardBuf[bl.id] = { ...v };
            boardRaw[bl.id] = { ...v };
            boardByStudent[bl.student_id[0]] = {
                id: bl.id,
                canEdit: bl.can_edit_line,
                canEditFamily: bl.can_edit_family_comment,
                // The round's decisions for this student (none in the 1st evaluation: no decision nor dropout then).
                decisions: (bl.allowed_decisions || "").split(",").filter(Boolean)
                    .map((key) => ({ key, label: this._decisionLabels[key] || key })),
                passed: bl.passed_count,
                evaluated: bl.evaluated_count,
                seen: bl.reviewed,
                hasEnrollment: !!bl.enrollment_order_id,
                canPropose: bl.can_propose_enrollment,
                canOpenEnrollment: bl.can_open_enrollment,
            };
        }

        // Outcome lines grouped by (student, subject).
        const outcomesByKey = {};
        for (const ol of outcomeLines) {
            const key = ol.student_id[0] + "|" + ol.subject_id[0];
            (outcomesByKey[key] || (outcomesByKey[key] = [])).push(ol);
        }

        const studentsMap = new Map();
        const outBuf = {}, subBuf = {}, outRaw = {}, subRaw = {};
        for (const ol of outcomeLines) {
            const { score, is_scored, is_provisional, is_locked, is_pdac, is_pdac_carried } = ol;
            outBuf[ol.id] = { score, is_scored, is_provisional, is_locked, is_pdac };
            outRaw[ol.id] = { score, is_scored, is_provisional, is_pdac, is_pdac_carried };
        }
        for (const sl of subjectLines) {
            const v = {
                external_score: sl.external_score,
                external_is_scored: sl.external_is_scored,
                is_overridden: sl.is_overridden,
                internal_score: sl.internal_score,
                notes: sl.notes || "",
            };
            subBuf[sl.id] = { ...v };
            subRaw[sl.id] = { ...v };

            const sid = sl.student_id[0];
            if (!studentsMap.has(sid)) {
                studentsMap.set(sid, {
                    id: sid,
                    firstname: sl.student_firstname || "",
                    lastname: sl.student_lastname || "",
                    subjectRows: [],
                    board: boardByStudent[sid] || null,
                });
            }
            const key = sid + "|" + sl.subject_id[0];
            const outcomes = (outcomesByKey[key] || []).slice().sort(
                (a, b) => compareAcronyms(a.outcome_acronym, b.outcome_acronym)
            );
            studentsMap.get(sid).subjectRows.push({
                subjectLineId: sl.id,
                subjectId: sl.subject_id[0],
                subjectName: sl.subject_name || (sl.subject_id[1] || ""),
                // Who graded it (issue #1014): a 2nd-year student's 1st-year modules have other teachers.
                teachers: sl.teacher_names || "",
                internal_ponderation: sl.internal_ponderation,
                external_ponderation: sl.external_ponderation,
                outcomes,
                canOverride: sl.can_override,
                // A module further on than this evaluation (taken with another group) is only read.
                readOnly: this.readOnly || !this.props.editableStates.includes(sl.evaluation_state),
                sessionId: sl.grade_subject_id[0],
                provisional: this.readOnly || !this.props.editableStates.includes(sl.evaluation_state)
                    ? null : provisionalMenu(sl.grade_subject_id[0]),
                // Model-computed values (shown greyed while there are pending edits).
                model: {
                    internal_score: sl.internal_score,
                    internal_is_scored: sl.internal_is_scored,
                    internal_is_complete: sl.internal_is_complete,
                    internal_is_provisional: sl.internal_is_provisional,
                    computed_score: sl.computed_score,
                    computed_is_scored: sl.computed_is_scored,
                    final_score: sl.final_score,
                    has_final: sl.has_final,
                    is_convalidated: sl.is_convalidated,
                    convalidation_grade: sl.convalidation_grade,
                    convalidated_without_em: sl.convalidated_without_em,
                    convalidated_outcomes: sl.convalidated_outcomes,
                    convalidation_requested: sl.convalidation_requested,
                    is_not_sat: sl.is_not_sat,
                    second_sitting: sl.round === SECOND_SITTING,
                },
            });
        }

        const students = [...studentsMap.values()];
        const opts = { sensitivity: "base" };
        for (const st of students) {
            st.subjectRows.sort((a, b) => a.subjectName.localeCompare(b.subjectName, undefined, opts));
            st.maxRA = st.subjectRows.reduce((m, r) => Math.max(m, r.outcomes.length), 0);
        }
        students.sort(
            (a, b) =>
                a.lastname.localeCompare(b.lastname, undefined, opts) ||
                a.firstname.localeCompare(b.firstname, undefined, opts)
        );

        this.data.students = students;
        this._fitSubjectColumn(students);
        const fresh = { outcomes: outBuf, subjects: subBuf, board: boardBuf, provisional: ticks };
        const typed = !!this._sent && keepTypedSince(this._sent, this.buffer, fresh);
        this._sent = null;
        Object.assign(this.buffer, fresh);
        this._outRaw = outRaw;
        this._subRaw = subRaw;
        this._boardRaw = boardRaw;
        // Without any line the board has not been held yet: the view says where the comments will be.
        this.data.hasBoard = boardLines.length > 0;
        this.dirty.value = false;
        if (typed) {
            this.autosave.touch();
        }
        if (this._openStudentId) {
            this.state.studentIdx = Math.max(0, students.findIndex((st) => st.id === this._openStudentId));
            this._openStudentId = null;
        }
        if (this.state.studentIdx >= students.length) {
            this.state.studentIdx = 0;
        }
        if (!silent) {
            this._resetSel();
        }
        this.state.empty = false;
        this.state.loading = false;
        if (this._mounted) {
            this._markSeen();
        }
    }

    // ── Board steps (issue #949) ─────────────────────────────────────────────

    // The bar that shows it belongs to the parent: writing there before this view is mounted would make
    // the parent render again and build the view anew, endlessly.
    _publishMinute(minute) {
        this._minute = minute;
        if (this._mounted) {
            this.board.minute = minute;
        }
    }

    // The student on screen counts as seen while the session is held: it cannot be finished before
    // every one has been.
    async _markSeen() {
        const board = this.currentStudent?.board;
        const minute = this.board.minute;
        if (!board || board.seen || !minute || minute.state !== "meeting" || !minute.can_edit) {
            return;
        }
        board.seen = true;
        minute.seen += 1;
        await this.orm.silent.call("ems.minute.board.student", "ems_mark_seen", [[board.id]]);
    }

    // The 3rd evaluation and the second sitting decide: what the minute's students table offers there.
    get isDecisionRound() {
        return ["3", SECOND_SITTING].includes(this.props.round);
    }

    canGenerateEnrollment(board) {
        return this.isDecisionRound && !board.hasEnrollment && board.canPropose
            && ["promote", "repeat"].includes(this.boardValue("decision"));
    }

    async openEnrollment(board) {
        if (!(await this.saveForStep())) {
            return;
        }
        const action = await this.orm.call("ems.minute.board.student", "action_board_enrollment_proposal", [[board.id]]);
        await this.action.doAction(action);
        await this._load();
    }

    refreshOutcomes() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Update the outcomes from the grades"),
            body: _t("The grades of the whole group are read again and the decisions proposed again, replacing the ones chosen. Continue?"),
            confirm: async () => {
                if (await this.saveForStep()) {
                    await this.orm.call("ems.minute", "action_board_refresh_grades", [[this.board.minute.id]]);
                    await this._load();
                }
            },
            cancel: () => {},
        });
    }

    // Before leaving the step: apply what is pending; a conflict left unresolved keeps the user here.
    async saveForStep() {
        await this.autosave.flush();
        return !this.dirty.value;
    }

    // ── Student pagination ───────────────────────────────────────────────────

    get currentStudent() {
        return this.data.students[this.state.studentIdx] || null;
    }

    get studentCount() {
        return this.data.students.length;
    }

    prevStudent() {
        return this._goToStudent(this.state.studentIdx - 1);
    }

    nextStudent() {
        return this._goToStudent(this.state.studentIdx + 1);
    }

    async onStudentSelect(ev) {
        if (!(await this._goToStudent(Number(ev.target.value)))) {
            ev.target.value = String(this.state.studentIdx);
        }
    }

    // Leaving a student applies what is pending first (issue #954): in the board the next student is
    // discussed with the grades of the previous one already written and recalculated. A conflict left
    // unresolved keeps the user on the same student. The target is found again by id after the reload.
    async _goToStudent(idx) {
        const target = this.data.students[idx];
        if (!target || idx === this.state.studentIdx || !(await this.saveForStep())) {
            return false;
        }
        this.state.studentIdx = Math.max(0, this.data.students.findIndex((st) => st.id === target.id));
        this.board.studentId = target.id;
        this._resetSel();
        this._markSeen();
        return true;
    }

    studentLabel(student) {
        const mark = student.board?.seen && this.board.minute?.state === "meeting" ? "\u2713 " : "";
        return `${mark}${student.lastname}, ${student.firstname}`;
    }


    avatarUrl(studentId) {
        return studentAvatarUrl(studentId);
    }

    studentUrl(studentId) {
        return studentFormUrl(studentId);
    }

    openStudent(ev, studentId) {
        openStudentForm(ev, studentId);
    }

    _resetSel() {
        this.sel.r = this.sel.c = null;
        this.edit.active = false;
        this.notesEdit.id = null;
    }

    // ── Rows / columns of the current student ────────────────────────────────

    get rows() {
        return this.currentStudent ? this.currentStudent.subjectRows : [];
    }

    get columns() {
        const st = this.currentStudent;
        if (!st) {
            return [];
        }
        const cols = [];
        for (let j = 0; j < st.maxRA; j++) {
            cols.push({ kind: "ra", pos: j, id: "ra" + j, label: "RA " + (j + 1) });
        }
        cols.push({ kind: "external", id: "external", label: _t("External") });
        return cols;
    }

    // ── Buffer access ────────────────────────────────────────────────────────

    isRequested(row) {
        return row.model.convalidation_requested;
    }

    _cellGet(row, col) {
        if (this.isRequested(row) && (col.kind === "external" || row.outcomes[col.pos])) {
            return { ...REQUESTED_CELL, outcome: row.outcomes[col.pos] };
        }
        if (col.kind === "external") {
            const b = this.buffer.subjects[row.subjectLineId];
            return { score: b ? b.external_score : 0, is_scored: b ? b.external_is_scored : false, disabled: false };
        }
        const ol = row.outcomes[col.pos];
        if (!ol) {
            return { disabled: true };
        }
        const convalidated = convalidatedCell(row.model, ol.outcome_id[0]);
        if (convalidated) {
            return { ...convalidated, outcome: ol };
        }
        const b = this.buffer.outcomes[ol.id];
        return {
            score: b ? b.score : 0,
            is_scored: b ? b.is_scored : false,
            is_provisional: b ? !!b.is_provisional : false,
            is_pdac: b ? !!b.is_pdac : false,
            disabled: false,
            locked: b ? !!b.is_locked : false,
            outcome: ol,
        };
    }

    // A loss of continuous assessment carried over is only taken back by who may override the centre grade.
    _pdacKept(row, col) {
        const ol = col.kind !== "external" && row.outcomes[col.pos];
        return !!ol && !!this._outRaw[ol.id]?.is_pdac_carried && !row.canOverride;
    }

    _cellSet(row, col, score, is_scored, is_pdac = false) {
        if (row.readOnly || this.isRequested(row)) {
            return;
        }
        if (is_pdac && row.model.second_sitting) {
            return;  // there is no PDAC in the second sitting
        }
        if (col.kind === "external") {
            const b = this.buffer.subjects[row.subjectLineId];
            if (b && !is_pdac) {
                b.external_score = score;
                b.external_is_scored = is_scored;
                this.autosave.touch();
            }
            return;
        }
        const ol = row.outcomes[col.pos];
        if (!ol) {
            return;  // disabled cell
        }
        const b = this.buffer.outcomes[ol.id];
        if (b && !this._cellGet(row, col).locked && !this._pdacKept(row, col)) {
            // A passed outcome from an earlier round is final and cannot be re-evaluated.
            b.score = score;
            b.is_scored = is_scored;
            b.is_pdac = is_pdac;
            const ticks = this.buffer.provisional[row.sessionId];
            b.is_provisional = is_scored && !is_pdac && (ticks ? ticks.includes(ol.outcome_id[0]) : b.is_provisional);
            this.autosave.touch();
        }
    }

    // ── Rendering helpers ────────────────────────────────────────────────────

    formatPonderation(ponderation) {
        return (Math.round((ponderation || 0) * 100) / 100).toString();
    }

    formatScore(value) {
        return (Math.round((value || 0) * 100) / 100).toString();
    }

    subjectColStyle() {
        return `width:${this.widths.subject}px`;
    }

    onResizeStart(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const startX = ev.clientX;
        const startWidth = this.widths.subject;
        this._subjectResized = true;
        const onMove = (moveEv) => {
            this.widths.subject = Math.max(90, startWidth + (moveEv.clientX - startX));
        };
        const onUp = () => {
            document.removeEventListener("mousemove", onMove);
            document.removeEventListener("mouseup", onUp);
        };
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
    }

    // A grade still to be entered (issue #934): an outcome's, or the work placement's when it has a
    // weight; not a convalidated subject's, nor a cell the subject does not have.
    _isPendingCell(row, col) {
        const { is_scored, disabled } = this._cellGet(row, col);
        if (col.kind === "external" && !row.external_ponderation) {
            return false;
        }
        return !disabled && !is_scored && !this.isRequested(row) && !isCellConvalidated(row.model, col.kind === "external");
    }

    cellValue(row, col) {
        const { score, is_scored, is_provisional, disabled, is_pdac, requested } = this._cellGet(row, col);
        if (disabled || (requested && col.kind === "external" && !row.external_ponderation)) {
            return "";
        }
        if (requested) {
            return requestedLabel();
        }
        if (this._isPendingCell(row, col)) {
            return missingGradeLabel(col.kind !== "external" && row.model.second_sitting);
        }
        return formatGradeInput(score, is_scored, is_provisional, is_pdac);
    }

    cellTitle(row, col) {
        if (col.kind === "external") {
            const title = `External · ${this.formatPonderation(row.external_ponderation)}%`;
            return this.isRequested(row) ? `${title} · ${requestedTitle()}` : title;
        }
        const ol = row.outcomes[col.pos];
        if (!ol) {
            return "";
        }
        const title = `${ol.outcome_acronym || ""} · ${this.formatPonderation(ol.ponderation)}%`;
        const { is_provisional, is_pdac, requested } = this._cellGet(row, col);
        if (requested) {
            return `${title} · ${requestedTitle()}`;
        }
        if (is_pdac) {
            return `${title} · ${pdacTitle()}`;
        }
        return is_provisional ? `${title} · ${_t("Orientative grade")}` : title;
    }

    cellClass(row, col, rowIndex, colIndex) {
        const { score, is_scored, disabled, locked } = this._cellGet(row, col);
        if (disabled) {
            return "o_grade_cell_disabled";
        }
        let cls = "";
        if (is_scored) {
            cls = score >= 5 ? "o_grade_cell_pass" : "o_grade_cell_fail";
        }
        if (this._cellGet(row, col).is_provisional) {
            cls += " o_grade_cell_provisional";
        }
        if (locked) {
            cls += " o_grade_cell_locked";
        }
        if (this.isRequested(row)) {
            cls += " o_grade_cell_requested";
        }
        if (col.kind === "external") {
            cls += " o_grade_matrix_sep";
        }
        if (this._isPendingCell(row, col)) {
            cls += " o_grade_cell_pending";
        }
        if (rowIndex === this.sel.r && colIndex === this.sel.c) {
            cls += " o_grade_cell_anchor";
        }
        return cls;
    }

    staleClass() {
        return this.dirty.value ? "o_grade_cell_stale" : "";
    }

    // Subject columns (read the editable state from the buffer, computed values from the model snapshot).
    // Issue #928: the override column only shows to who may use it.
    get canOverride() {
        return this.rows.some((row) => row.canOverride);
    }

    isOverridden(row) {
        const b = this.buffer.subjects[row.subjectLineId];
        return b ? b.is_overridden : false;
    }

    // A provisional grade: the internal grade is informed but not every outcome has been evaluated yet
    // (an overridden grade is never provisional). Shown in italics with a trailing "*".
    isProvisional(row) {
        return !this.isRequested(row) && !!row.model.internal_is_provisional;
    }

    provisionalMark(row) {
        return this.isProvisional(row) ? "*" : "";
    }

    provisionalTitle(row) {
        if (this.isRequested(row)) {
            return requestedTitle();
        }
        return this.isProvisional(row) ? _t("Orientative grade: some outcomes are still pending or orientative.") : "";
    }

    internalScore(row) {
        if (this.isRequested(row)) {
            return requestedLabel();
        }
        if (row.model.convalidated_without_em) {
            return this.formatScore(row.model.convalidation_grade);
        }
        const b = this.buffer.subjects[row.subjectLineId];
        if (b && b.is_overridden) {
            return this.formatScore(b.internal_score);
        }
        if (this._isPendingCentre(row)) {
            return missingGradeLabel(row.model.second_sitting);
        }
        return row.model.internal_is_scored
            ? this.formatScore(row.model.internal_score) + this.provisionalMark(row)
            : "";
    }

    _isPendingCentre(row) {
        return isCentreMissing(row.model, this.isOverridden(row));
    }

    _isPendingFinal(row) {
        return isFinalMissing(row.model);
    }

    internalCellClass(row) {
        if (this.isRequested(row)) {
            return "o_grade_cell_requested";
        }
        if (this.isOverridden(row)) {
            return "o_grade_matrix_overridden";
        }
        let cls = this.staleClass();
        if (this.isProvisional(row)) {
            cls += " o_grade_matrix_provisional";
        }
        if (this._isPendingCentre(row)) {
            cls += " o_grade_cell_pending";
        }
        return cls;
    }

    finalScore(row) {
        if (this.isRequested(row)) {
            return requestedLabel();
        }
        if (row.model.is_convalidated) {
            return convalidatedFinal(row.model, (score) => this.formatScore(score));
        }
        if (row.model.is_not_sat) {
            return NOT_SAT_FINAL;
        }
        if (this._isPendingFinal(row)) {
            return missingGradeLabel();
        }
        return row.model.has_final ? this.formatScore(row.model.final_score) + this.provisionalMark(row) : "";
    }

    finalCellClass(row) {
        if (this.isRequested(row)) {
            return "o_grade_matrix_final o_grade_cell_requested";
        }
        let cls = "o_grade_matrix_final";
        if (row.model.has_final) {
            const passed = isFullyConvalidated(row.model) || row.model.final_score >= 5;
            cls += passed ? " o_grade_cell_pass" : " o_grade_cell_fail";
        }
        if (this.isProvisional(row)) {
            cls += " o_grade_matrix_provisional";
        }
        if (this.dirty.value) {
            cls += " o_grade_cell_stale";
        }
        if (this._isPendingFinal(row)) {
            cls += " o_grade_cell_pending";
        }
        return cls;
    }

    notesValue(row) {
        const b = this.buffer.subjects[row.subjectLineId];
        return b ? b.notes || "" : "";
    }

    // ── Subject-cell handlers (buffer only) ──────────────────────────────────

    _parseScore(raw) {
        const value = (raw || "").trim().replace(",", ".");
        if (value === "") {
            return 0;
        }
        const parsed = parseFloat(value);
        if (Number.isNaN(parsed)) {
            return null;
        }
        return Math.max(0, Math.min(10, Math.round(parsed)));
    }

    onToggleOverride(row, ev) {
        if (row.readOnly) {
            return;
        }
        const b = this.buffer.subjects[row.subjectLineId];
        if (b) {
            b.is_overridden = ev.target.checked;
            this.autosave.touch();
        }
    }

    onInternalChange(row, ev) {
        if (row.readOnly) {
            return;
        }
        const b = this.buffer.subjects[row.subjectLineId];
        if (!b) {
            return;
        }
        const value = this._parseScore(ev.target.value);
        if (value !== null) {
            b.internal_score = value;
            this.autosave.touch();
        }
    }

    onNotesChange(row, ev) {
        const b = this.buffer.subjects[row.subjectLineId];
        if (b) {
            b.notes = ev.target.value;
            this.autosave.touch();
        }
    }

    onBoardInput(field, ev) {
        const board = this.currentStudent && this.currentStudent.board;
        const b = board && this.buffer.board[board.id];
        if (b) {
            b[field] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value || (field === "decision" ? false : "");
            this.autosave.touch();
        }
    }

    boardValue(field) {
        const board = this.currentStudent && this.currentStudent.board;
        const b = board && this.buffer.board[board.id];
        return b ? b[field] : false;
    }

    // "passed / evaluated (rate)" of the student's outcomes in the round, as the minute has them.
    boardRate(board) {
        return board.evaluated ? `${Math.round((board.passed * 100) / board.evaluated)}%` : "-";
    }

    onSubjectInputKeydown(ev, row, field) {
        ev.stopPropagation();
        let direction = 0;
        if (ev.key === "Enter" || ev.key === "ArrowDown") {
            direction = 1;
        } else if (ev.key === "ArrowUp") {
            direction = -1;
        } else {
            return;
        }
        ev.preventDefault();
        const input = ev.target;
        if (field === "internal") {
            this.onInternalChange(row, { target: input });
        } else if (field === "notes") {
            // The comments are typed one row at a time: move the editing to the next/previous row.
            this.onNotesChange(row, { target: input });
            const next = this.rows[this.rows.findIndex((r) => r.subjectLineId === row.subjectLineId) + direction];
            if (next) {
                this.notesEdit.id = next.subjectLineId;
            }
            return;
        }
        const td = input.closest("td");
        const tr = td && td.closest("tr");
        if (!tr) {
            return;
        }
        const colIndex = [...tr.children].indexOf(td);
        let sibling = direction === 1 ? tr.nextElementSibling : tr.previousElementSibling;
        while (sibling) {
            const nextInput = sibling.children[colIndex] && sibling.children[colIndex].querySelector("input");
            if (nextInput) {
                nextInput.focus();
                if (nextInput.select) {
                    nextInput.select();
                }
                return;
            }
            sibling = direction === 1 ? sibling.nextElementSibling : sibling.previousElementSibling;
        }
    }

    // ── Selection / editing (single cell) ────────────────────────────────────

    isEditingAt(rowIndex, colIndex) {
        return this.edit.active && rowIndex === this.sel.r && colIndex === this.sel.c;
    }

    _applyOne(row, col, raw) {
        const changes = parseGradeInput(raw);
        if (changes) {
            this._cellSet(row, col, changes.score, changes.is_scored, changes.is_pdac);
        }
    }

    onCellMouseDown(rowIndex, colIndex, ev) {
        const row = this.rows[rowIndex];
        const col = this.columns[colIndex];
        if (!row || !col || this._cellGet(row, col).disabled) {
            return;  // disabled cell is inert
        }
        if (ev.target === this.editRef.el) {
            return;  // a click inside the edit box places the cursor, editing goes on
        }
        ev.preventDefault();
        // Keep what was being typed in the cell left behind, before the selection moves (issue #960).
        this.commitEdit();
        this.sel.r = rowIndex;
        this.sel.c = colIndex;
        if (this.rootRef.el) {
            this.rootRef.el.focus();
        }
    }

    onCellDblClick(rowIndex, colIndex) {
        const row = this.rows[rowIndex];
        const col = this.columns[colIndex];
        const cell = row && col ? this._cellGet(row, col) : null;
        if (!cell || cell.disabled || cell.locked) {
            return;
        }
        this.sel.r = rowIndex;
        this.sel.c = colIndex;
        this._startEdit();
    }

    // ── Editing (floating input over the selected cell) ──────────────────────

    _startEdit(initial) {
        if (this.rows[this.sel.r]?.readOnly) {
            return;
        }
        const row = this.rows[this.sel.r];
        const col = this.columns[this.sel.c];
        const cell = row && col ? this._cellGet(row, col) : null;
        if (!cell || cell.disabled || cell.locked || this._pdacKept(row, col)) {
            return;  // disabled (n/a), locked (passed in an earlier round) or a carried PDAC
        }
        this.edit.selectAll = initial === undefined;
        if (initial === undefined) {
            const { score, is_scored, is_pdac } = this._cellGet(row, col);
            initial = formatGradeInput(score, is_scored, false, is_pdac);
        }
        this.edit.value = initial;
        this.edit.active = true;
    }

    onEditInput(ev) {
        this.edit.value = ev.target.value;
    }

    commitEdit() {
        if (!this.edit.active) {
            return;
        }
        const row = this.rows[this.sel.r];
        const col = this.columns[this.sel.c];
        this.edit.active = false;
        if (row && col) {
            this._applyOne(row, col, this.edit.value);
        }
    }

    onEditKeydown(ev) {
        ev.stopPropagation();
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.edit.active = false;
            if (this.rootRef.el) {
                this.rootRef.el.focus();
            }
            return;
        }
        const move = editKeyMove(ev);
        if (move) {
            ev.preventDefault();
            this.commitEdit();
            this._moveTo(this.sel.r + move.dr, this.sel.c + move.dc);
            if (this.rootRef.el) {
                this.rootRef.el.focus();
            }
        }
    }

    // ── Keyboard on the grid ─────────────────────────────────────────────────

    // Move the selection, skipping disabled cells: from the target, keep moving in the same horizontal
    // direction until a non-disabled cell is found (or an edge).
    _moveTo(rowIndex, colIndex) {
        const rows = this.rows;
        const cols = this.columns;
        let r = Math.max(0, Math.min(rows.length - 1, rowIndex));
        let c = Math.max(0, Math.min(cols.length - 1, colIndex));
        const dc = this.sel.c === null ? 0 : Math.sign(c - this.sel.c);
        while (rows[r] && cols[c] && this._cellGet(rows[r], cols[c]).disabled) {
            if (dc !== 0 && c + dc >= 0 && c + dc < cols.length) {
                c += dc;
            } else {
                break;
            }
        }
        if (rows[r] && cols[c] && this._cellGet(rows[r], cols[c]).disabled) {
            return;  // no editable target in that direction
        }
        this.sel.r = r;
        this.sel.c = c;
    }

    onRootKeydown(ev) {
        if (ev.key === "PageUp") {
            ev.preventDefault();
            this.prevStudent();
            return;
        }
        if (ev.key === "PageDown") {
            ev.preventDefault();
            this.nextStudent();
            return;
        }
        // With no cell selected, the left/right arrows page through students (like the ◀ ▶ buttons).
        if (!this.edit.active && this.sel.r === null) {
            if (ev.key === "ArrowLeft") {
                ev.preventDefault();
                this.prevStudent();
                return;
            }
            if (ev.key === "ArrowRight") {
                ev.preventDefault();
                this.nextStudent();
                return;
            }
        }
        if (this.edit.active || this.sel.r === null) {
            return;
        }
        switch (ev.key) {
            case "ArrowDown": ev.preventDefault(); this._moveTo(this.sel.r + 1, this.sel.c); return;
            case "ArrowUp": ev.preventDefault(); this._moveTo(this.sel.r - 1, this.sel.c); return;
            case "ArrowLeft": ev.preventDefault(); this._moveTo(this.sel.r, this.sel.c - 1); return;
            case "ArrowRight": ev.preventDefault(); this._moveTo(this.sel.r, this.sel.c + 1); return;
            case "Enter": ev.preventDefault(); this._startEdit(); return;
            case "Backspace":
            case "Delete": ev.preventDefault(); this._clearCell(); return;
            default:
                if (GRADE_KEYS.test(ev.key)) {
                    ev.preventDefault();
                    this._startEdit(ev.key);
                }
        }
    }

    _clearCell() {
        const row = this.rows[this.sel.r];
        const col = this.columns[this.sel.c];
        if (row && col && !this._cellGet(row, col).disabled) {
            this._cellSet(row, col, 0, false);
        }
    }

    // ── Leaving / switching with unapplied changes ───────────────────────────

    // Leaving the evaluation (the list, the subjects' tab, any menu) is how a group is switched
    // (issue #958): it applies what is pending, as switching student does (issue #954).
    _beforeLeave() {
        return this.dirty.value ? saveBeforeLeaving(this.autosave, this.dirty, this.dialog) : undefined;
    }

    _beforeUnload(ev) {
        if (this.dirty.value) {
            ev.preventDefault();
            ev.returnValue = "Unapplied changes";
        }
    }

    // ── Apply (buffer -> records -> reload) ──────────────────────────────────

    async applyChanges() {
        if (!this.dirty.value || this.applying.value) {
            return;
        }
        this.applying.value = true;
        try {
            await this._applyChanges();
        } catch (e) {
            this.notification.add(e.data && e.data.message ? e.data.message : (e.message || String(e)), {
                type: "danger",
                sticky: true,
            });
        } finally {
            this.applying.value = false;
        }
    }

    async _applyChanges() {
        // Collect only what changed, then write everything in a single server call (one round trip)
        // instead of one RPC per line.
        const outcomeVals = {};
        const loaded = { outcomes: {}, subjects: {} };
        for (const [id, b] of Object.entries(this.buffer.outcomes)) {
            const raw = this._outRaw[id];
            if (raw && (b.score !== raw.score || b.is_scored !== raw.is_scored || b.is_pdac !== raw.is_pdac)) {
                outcomeVals[id] = { score: b.score, is_scored: b.is_scored, is_pdac: !!b.is_pdac };
                loaded.outcomes[id] = raw;
            }
        }
        const subjectVals = {};
        for (const [id, b] of Object.entries(this.buffer.subjects)) {
            const raw = this._subRaw[id];
            if (!raw) {
                continue;
            }
            const vals = {};
            if (b.external_score !== raw.external_score) {
                vals.external_score = b.external_score;
            }
            if (b.external_is_scored !== raw.external_is_scored) {
                vals.external_is_scored = b.external_is_scored;
            }
            if (b.is_overridden !== raw.is_overridden) {
                vals.is_overridden = b.is_overridden;
            }
            if ((b.notes || "") !== (raw.notes || "")) {
                vals.notes = b.notes;
            }
            // The manual internal grade is only meaningful (and written) while overridden.
            if (b.is_overridden && b.internal_score !== raw.internal_score) {
                vals.internal_score = b.internal_score;
            }
            if (Object.keys(vals).length) {
                subjectVals[id] = vals;
                loaded.subjects[id] = raw;
            }
        }
        const boardVals = {};
        loaded.board = {};
        for (const [id, b] of Object.entries(this.buffer.board)) {
            const raw = this._boardRaw[id];
            const vals = {};
            for (const field of BOARD_FIELDS) {
                if (raw && b[field] !== raw[field]) {
                    vals[field] = b[field];
                }
            }
            if (Object.keys(vals).length) {
                boardVals[id] = vals;
                loaded.board[id] = raw;
            }
        }
        const provisional = {};
        loaded.provisional = {};
        for (const [sessionId, ids] of Object.entries(this.buffer.provisional)) {
            const raw = this._provisionalRaw[sessionId] || [];
            if (ids.join() !== raw.join()) {
                provisional[sessionId] = [...ids];
                loaded.provisional[sessionId] = raw;
            }
        }
        this._sent = JSON.parse(JSON.stringify(this.buffer));
        if ([outcomeVals, subjectVals, boardVals, provisional].some((vals) => Object.keys(vals).length)) {
            const args = [outcomeVals, subjectVals, provisional];
            if (!(await applyGradeChanges(this.orm, this.dialog, args, loaded, { board_vals: boardVals }))) {
                this._sent = null;
                return;
            }
        }
        await this._load({ silent: true });
    }
}

