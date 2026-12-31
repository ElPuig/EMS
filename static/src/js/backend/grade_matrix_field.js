/** @odoo-module **/

import { Component, useState, useRef, onPatched, onMounted, onWillUnmount, onWillUpdateProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { useSetupAction } from "@web/search/action_hook";
import { useService } from "@web/core/utils/hooks";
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

// Not evaluated, so counted apart and out of the percentages (issue #924), but a pass: green cell.
const CONVALIDATED = { state: "convalidated", isPass: true };
// Neither evaluated nor a pass: also out of the percentages (issue #1091).
const REQUESTED = { state: "requested" };
// Second sitting: nothing left to evaluate, unlike a pending grade (issue #936).
const NOT_SAT = { state: "not_sat" };

// Spreadsheet-like matrix widget for grade_outcome_line_ids: one row per student, one column per
// learning outcome, plus the external grade and the subject-level columns (internal / computed / final /
// notes). All editing happens in a LOCAL BUFFER: typing, block paste, delete, arrows, the override
// checkbox, the manual internal grade and the notes only touch the buffer, never the records. The
// subject grades stay as computed by the model, greyed while there are pending edits. The buffer is saved
// on its own (grade_autosave.js; the lines are written through apply_grade_changes, not the form's
// record, so Odoo's form autosave does not reach them) and the model recomputes everything server-side
// (the single source of truth for the calculations).
export class GradeMatrixField extends Component {
    static template = "ems.GradeMatrixField";
    static props = { ...standardFieldProps };

    setup() {
        this.sort = useState({ field: "lastname", dir: "asc" });
        this.widths = useState({ first: 150, last: 150 });
        // Selection as index ranges into the current rows/columns; (r1,c1) is the anchor.
        this.sel = useState({ r1: null, c1: null, r2: null, c2: null });
        this.edit = useState({ active: false, value: "", selectAll: false });
        // Local edit buffer (see class comment) and whether it differs from the applied values.
        this.buffer = useState({ outcomes: {}, subjects: {} });
        this.dirty = useState({ value: false });
        // Whether an apply (write + save) is in progress, to show a processing overlay.
        this.applying = useState({ value: false });
        this.dialog = useService("dialog");
        this.orm = useService("orm");
        // Warn before leaving (in-app navigation and browser unload) with unapplied buffer changes.
        this.notification = useService("notification");
        this.autosave = useGradeAutosave({
            dirty: this.dirty, save: () => this.applyChanges(), isTyping: () => this.edit.active,
        });
        useSetupAction({
            beforeLeave: () => this._beforeLeave(),
            beforeUnload: (ev) => this._beforeUnload(ev),
        });
        // The session form's pager asks the same question before moving to another session
        // (static/src/js/backend/grade_subject_form.js).
        if (this.env.gradeMatrixLeaveGuard) {
            this.env.gradeMatrixLeaveGuard.check = () => this._beforeLeave();
            onWillUnmount(() => {
                this.env.gradeMatrixLeaveGuard.check = null;
            });
        }
        this.rootRef = useRef("root");
        this.editRef = useRef("editInput");
        this._dragging = false;
        // Whether the grid is the active interaction target. Paste is captured at the document level
        // (a non-editable <div> does not reliably receive paste events until an <input> has been used),
        // so we only act on paste when the grid is active.
        this._active = false;
        this._onDocMouseDown = (ev) => {
            this._active = !!(this.rootRef.el && this.rootRef.el.contains(ev.target));
        };
        this._onDocPaste = (ev) => this.onPaste(ev);
        this._syncBuffer();
        // The form reuses this component when it shows another session (the pager's arrows) or
        // reloads the record: without this the grid kept the previous session's buffer, so its
        // cells came out empty until the page was reloaded (issue #878).
        onWillUpdateProps((nextProps) => {
            const list = (props) => props.record.data[props.name];
            if (nextProps.record !== this.props.record || list(nextProps) !== list(this.props)) {
                // Saving the rest of the form reloads the same session: unapplied grades stay.
                if (this.dirty.value && nextProps.record.resId === this.props.record.resId) {
                    return;
                }
                this._syncBuffer(nextProps);
            }
        });
        onMounted(() => {
            document.addEventListener("mousedown", this._onDocMouseDown, true);
            document.addEventListener("paste", this._onDocPaste);
        });
        onWillUnmount(() => {
            document.removeEventListener("mousedown", this._onDocMouseDown, true);
            document.removeEventListener("paste", this._onDocPaste);
        });
        onPatched(() => {
            if (this.edit.active && this.editRef.el && document.activeElement !== this.editRef.el) {
                this.editRef.el.focus();
                if (this.edit.selectAll) {
                    this.editRef.el.select();
                }
            }
        });
    }

    // ── Records / buffer ─────────────────────────────────────────────────────

    get lines() {
        return this.props.record.data[this.props.name].records;
    }

    get subjectLines() {
        const field = this.props.record.data.grade_subject_line_ids;
        return field ? field.records : [];
    }

    // Copy the current record values into the buffer and mark it clean. Called on setup and after each
    // apply (the records are reloaded with the freshly computed grades).
    _syncBuffer(props = this.props) {
        const outcomes = {};
        for (const line of props.record.data[props.name].records) {
            outcomes[line.resId] = {
                score: line.data.score,
                is_scored: line.data.is_scored,
                is_provisional: line.data.is_provisional,
                is_pdac: line.data.is_pdac,
                is_pdac_carried: line.data.is_pdac_carried,
                is_locked: line.data.is_locked,
            };
        }
        const subjects = {};
        for (const line of props.record.data.grade_subject_line_ids?.records || []) {
            subjects[line.resId] = {
                external_score: line.data.external_score,
                external_is_scored: line.data.external_is_scored,
                is_overridden: line.data.is_overridden,
                internal_score: line.data.internal_score,
                notes: line.data.notes || "",
            };
        }
        this.buffer.outcomes = outcomes;
        this.buffer.subjects = subjects;
        // What the screen was loaded with: what changed is told against it, not against records
        // that may have been reloaded since.
        this._loaded = {
            outcomes: Object.fromEntries(Object.entries(outcomes).map(([id, values]) => [id, { ...values }])),
            subjects: Object.fromEntries(Object.entries(subjects).map(([id, values]) => [id, { ...values }])),
            provisional: Object.keys(this._savedProvisionalCols(props)).map(Number).sort(),
        };
        this.buffer.provisionalCols = this._savedProvisionalCols(props);
        this.dirty.value = false;
    }

    _outcomeBuf(row, col) {
        const rec = row.cells[col.id];
        return rec ? this.buffer.outcomes[rec.resId] : null;
    }

    _subjectBuf(row) {
        return row.subject ? this.buffer.subjects[row.subject.resId] : null;
    }

    isRequested(row) {
        return !!row.subject?.data.convalidation_requested;
    }

    // {score, is_scored} for a grid cell, read from the buffer (the external column maps to the subject
    // line's external fields, every other column to its outcome line).
    _cellGet(row, col) {
        if (this.isRequested(row)) {
            return REQUESTED_CELL;
        }
        if (col.isExternal) {
            const b = this._subjectBuf(row);
            return { score: b ? b.external_score : 0, is_scored: b ? b.external_is_scored : false };
        }
        const convalidated = convalidatedCell(row.subject?.data, col.id);
        if (convalidated) {
            return convalidated;
        }
        const b = this._outcomeBuf(row, col);
        return {
            score: b ? b.score : 0, is_scored: b ? b.is_scored : false,
            is_provisional: b ? !!b.is_provisional : false, is_pdac: b ? !!b.is_pdac : false,
        };
    }

    // Whether the session lets teachers mark an outcome's column as provisional (issue #314).
    get allowProvisional() {
        return !!this.props.record.data.allow_provisional;
    }

    // The provisional hint and the per-outcome "Provisional" checkboxes (issue #878).
    get showProvisional() {
        return this.allowProvisional && !this.props.readonly;
    }

    // Editable graded cells of an outcome's column: those a "Provisional" tick acts on.
    _columnGradedBuffers(col) {
        return this.rows
            .filter((row) => !this.isRequested(row) && !convalidatedCell(row.subject?.data, col.id))
            .map((row) => this._outcomeBuf(row, col))
            .filter((b) => b && b.is_scored && !b.is_locked && !b.is_pdac);
    }

    // The outcomes ticked as "Provisional", saved on the session: {outcomeId: true}.
    _savedProvisionalCols(props = this.props) {
        const cols = {};
        for (const outcomeId of props.record.data.provisional_outcome_ids?.currentIds || []) {
            cols[outcomeId] = true;
        }
        return cols;
    }

    // A ticked outcome stays ticked until the teacher unticks it, and every grade of it is
    // provisional (the server enforces it too).
    isColumnProvisional(col) {
        return !!this.buffer.provisionalCols[col.id];
    }

    onColumnProvisional(col, ev) {
        const checked = ev.target.checked;
        if (checked) {
            this.buffer.provisionalCols[col.id] = true;
        } else {
            delete this.buffer.provisionalCols[col.id];
        }
        for (const b of this._columnGradedBuffers(col)) {
            b.is_provisional = checked;
        }
        this.autosave.touch();
    }

    // Whether a cell is locked (an outcome already passed in an earlier round). Locked cells show the
    // carried-over value but cannot be edited, cleared or pasted over. The external column is only locked
    // while the subject's convalidation is requested.
    _cellLocked(row, col) {
        if (this.isRequested(row)) {
            return true;
        }
        if (col.isExternal) {
            return false;
        }
        const b = this._outcomeBuf(row, col);
        return !!convalidatedCell(row.subject?.data, col.id) || (b ? !!b.is_locked : false);
    }

    // A loss of continuous assessment carried over is only taken back by who may override the centre grade.
    _pdacKept(row, col) {
        const rec = !col.isExternal && row.cells[col.id];
        return !!rec && !!this._loaded.outcomes[rec.resId]?.is_pdac_carried && !this.canOverride;
    }

    _cellSet(row, col, score, is_scored, is_pdac = false) {
        if (this._cellLocked(row, col) || this._pdacKept(row, col) || (is_pdac && (col.isExternal || this.isSecondSitting))) {
            return;  // a passed outcome from an earlier round is final; no PDAC for the placement or the second sitting
        }
        if (col.isExternal) {
            const b = this._subjectBuf(row);
            if (b) {
                b.external_score = score;
                b.external_is_scored = is_scored;
            }
        } else {
            const b = this._outcomeBuf(row, col);
            if (b) {
                b.score = score;
                b.is_scored = is_scored;
                b.is_pdac = is_pdac;
                b.is_provisional = is_scored && !is_pdac && this.isColumnProvisional(col);
            }
        }
        this.autosave.touch();
    }

    // ── Columns / rows ───────────────────────────────────────────────────────

    get columns() {
        const columns = new Map();
        for (const line of this.lines) {
            const outcomeId = line.data.outcome_id[0];
            if (!columns.has(outcomeId)) {
                columns.set(outcomeId, {
                    id: outcomeId,
                    label: line.data.outcome_acronym || line.data.outcome_id[1] || "",
                    ponderation: line.data.ponderation,
                });
            }
        }
        const cols = [...columns.values()].sort((a, b) => compareAcronyms(a.label, b.label));
        // The external grade behaves like an RA column (selectable, pasteable): it is the last column of
        // the grid but maps to the subject line's external_score / external_is_scored.
        const externalPond = this.subjectLines.length ? this.subjectLines[0].data.external_ponderation : 0;
        cols.push({ id: "external", label: _t("External"), ponderation: externalPond, isExternal: true });
        return cols;
    }

    // Students of another group (issue #958): graded here, discussed at their own group's board.
    get hasOtherBoards() {
        return this.lines.some((line) => line.data.board_group_name);
    }

    boardGroupTitle(row) {
        return _t("Evaluated at the board of %s", row.boardGroup);
    }

    get rows() {
        const subjectByStudent = new Map();
        for (const line of this.subjectLines) {
            subjectByStudent.set(line.data.student_id[0], line);
        }
        const rows = new Map();
        for (const line of this.lines) {
            const studentId = line.data.student_id[0];
            if (!rows.has(studentId)) {
                rows.set(studentId, {
                    id: studentId,
                    firstname: line.data.student_firstname || "",
                    lastname: line.data.student_lastname || "",
                    boardGroup: line.data.board_group_name || "",
                    cells: {},
                    subject: subjectByStudent.get(studentId) || null,
                });
            }
            rows.get(studentId).cells[line.data.outcome_id[0]] = line;
        }
        const result = [...rows.values()];
        const { field, dir } = this.sort;
        const other = field === "lastname" ? "firstname" : "lastname";
        const sign = dir === "asc" ? 1 : -1;
        const opts = { sensitivity: "base" };
        return result.sort((a, b) => {
            const primary = a[field].localeCompare(b[field], undefined, opts);
            if (primary !== 0) {
                return sign * primary;
            }
            return sign * a[other].localeCompare(b[other], undefined, opts);
        });
    }

    // ── Sorting ──────────────────────────────────────────────────────────────

    onSort(field) {
        if (this.sort.field === field) {
            this.sort.dir = this.sort.dir === "asc" ? "desc" : "asc";
        } else {
            this.sort.field = field;
            this.sort.dir = "asc";
        }
        this.sel.r1 = this.sel.c1 = this.sel.r2 = this.sel.c2 = null;  // order changed
    }

    sortIndicator(field) {
        if (this.sort.field !== field) {
            return "";
        }
        return this.sort.dir === "asc" ? " ▲" : " ▼";
    }

    // ── Column resizing ──────────────────────────────────────────────────────

    colStyle(key) {
        const width = this.widths[key];
        if (width) {
            return `width:${width}px`;
        }
        if (key.startsWith("ra_")) {
            return "width:78px";
        }
        const fixed = { internal: 78, check: 108, final: 78 };
        return fixed[key] ? `width:${fixed[key]}px` : "";
    }

    // The comments take the rest of the width; with many outcomes the table grows (and the form
    // scrolls) rather than squeezing them to nothing.
    get tableStyle() {
        const width = (key, fallback) => this.widths[key] || fallback;
        const columns = this.columns.reduce((total, col) => total + width("ra_" + col.id, 78), 0);
        const total = width("first", 170) + width("last", 170) + columns + (this.canOverride ? width("check", 108) : 0)
            + width("internal", 78) + width("final", 78) + width("notes", 280);
        return `min-width:${total}px`;
    }

    onResizeStart(key, ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const th = ev.target.closest("th");
        const startX = ev.clientX;
        const startWidth = this.widths[key] || (th ? th.offsetWidth : 100);
        const onMove = (moveEv) => {
            this.widths[key] = Math.max(40, startWidth + (moveEv.clientX - startX));
        };
        const onUp = () => {
            document.removeEventListener("mousemove", onMove);
            document.removeEventListener("mouseup", onUp);
        };
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
    }

    // ── Rendering helpers ────────────────────────────────────────────────────

    avatarUrl(studentId) {
        return studentAvatarUrl(studentId);
    }

    studentUrl(studentId) {
        return studentFormUrl(studentId);
    }

    openStudent(ev, studentId) {
        openStudentForm(ev, studentId);
    }

    formatPonderation(ponderation) {
        return (Math.round(ponderation * 100) / 100).toString();
    }

    formatScore(value) {
        return (Math.round((value || 0) * 100) / 100).toString();
    }

    get internalHeader() {
        const pond = this.subjectLines.length ? this.subjectLines[0].data.internal_ponderation : 0;
        return pond ? `${_t("Internal")}-${this.formatPonderation(pond)}%` : _t("Internal");
    }

    get isSecondSitting() {
        return this.props.record.data.round === SECOND_SITTING;
    }

    // A cell with no grade (issue #934), still to be entered or not sat: an outcome's, or the work
    // placement's when it has a weight; not a convalidated subject's.
    _isPendingCell(row, col) {
        const buffer = col.isExternal ? col.ponderation && this._subjectBuf(row) : this._outcomeBuf(row, col);
        return !!buffer && ["pending", NOT_SAT.state].includes(this._columnStatus(row, col).state);
    }

    // RA / external cells (from the buffer).
    cellValue(row, col) {
        if (this._isPendingCell(row, col)) {
            return missingGradeLabel(!col.isExternal && this.isSecondSitting);
        }
        const { score, is_scored, is_provisional, is_pdac, requested } = this._cellGet(row, col);
        if (requested) {
            return col.isExternal && !col.ponderation ? "" : requestedLabel();
        }
        return formatGradeInput(score, is_scored, is_provisional, is_pdac);
    }

    cellTitle(row, col) {
        const { is_provisional, is_pdac, requested } = this._cellGet(row, col);
        if (requested) {
            return requestedTitle();
        }
        if (is_pdac) {
            return pdacTitle();
        }
        return is_provisional ? _t("Orientative grade") : "";
    }

    cellClass(row, col, rowIndex, colIndex) {
        const { score, is_scored, is_provisional } = this._cellGet(row, col);
        let cls = this._statusClass(this._gradeStatus(score, is_scored));
        if (is_provisional) {
            cls += " o_grade_cell_provisional";
        }
        if (this._isPendingCell(row, col)) {
            cls += " o_grade_cell_pending";
        }
        if (this._cellLocked(row, col)) {
            cls += " o_grade_cell_locked";
        }
        if (this.isRequested(row)) {
            cls += " o_grade_cell_requested";
        }
        if (col.isExternal) {
            cls += " o_grade_matrix_sep";
        }
        if (this._inSelection(rowIndex, colIndex)) {
            cls += " o_grade_cell_selected";
        }
        if (rowIndex === this.sel.r1 && colIndex === this.sel.c1) {
            cls += " o_grade_cell_anchor";
        }
        return cls;
    }

    // Subject columns. The internal grade is editable (from the buffer) when overridden, otherwise it is
    // the model's computed value; computed and final are always the model's values. The computed values
    // are shown greyed while there are pending edits (they refresh on apply).
    staleClass() {
        return this.dirty.value ? "o_grade_cell_stale" : "";
    }

    // Issue #928: only who may override the centre grade sees the column and types over it.
    get canOverride() {
        return !this.props.readonly && this.props.record.data.can_override;
    }

    isOverridden(row) {
        const b = this._subjectBuf(row);
        return b ? b.is_overridden : false;
    }

    // A provisional centre grade: some outcome behind it is not evaluated yet or is provisional
    // (issue #929, decided by the server). Shown in italics with a trailing "*".
    isProvisional(row) {
        return !this.isRequested(row) && !!row.subject?.data.internal_is_provisional;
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

    internalEditable(row) {
        return this.canOverride && !this.isRequested(row) && this.isOverridden(row);
    }

    internalScore(row) {
        if (this.isRequested(row)) {
            return requestedLabel();
        }
        if (row.subject?.data.convalidated_without_em) {
            return this.formatScore(row.subject.data.convalidation_grade);
        }
        const b = this._subjectBuf(row);
        if (b && b.is_overridden) {
            return this.formatScore(b.internal_score);
        }
        return row.subject && row.subject.data.internal_is_scored
            ? this.formatScore(row.subject.data.internal_score) + this.provisionalMark(row)
            : this._isPendingCentre(row) ? missingGradeLabel(this.isSecondSitting) : "";
    }

    _isPendingCentre(row) {
        return !!row.subject && isCentreMissing(row.subject.data, this.isOverridden(row));
    }

    _isPendingFinal(row) {
        return !!row.subject && isFinalMissing(row.subject.data);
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

    computedScore(row) {
        return row.subject && row.subject.data.computed_is_scored
            ? this.formatScore(row.subject.data.computed_score)
            : "";
    }

    hasFinal(row) {
        return row.subject ? row.subject.data.has_final : false;
    }

    finalScore(row) {
        if (this.isRequested(row)) {
            return requestedLabel();
        }
        if (row.subject?.data.is_convalidated) {
            return convalidatedFinal(row.subject.data, (score) => this.formatScore(score));
        }
        if (row.subject?.data.is_not_sat) {
            return NOT_SAT_FINAL;
        }
        if (this._isPendingFinal(row)) {
            return missingGradeLabel();
        }
        return this.hasFinal(row) ? this.formatScore(row.subject.data.final_score) + this.provisionalMark(row) : "";
    }

    finalCellClass(row) {
        if (this.isRequested(row)) {
            return "o_grade_matrix_final o_grade_cell_requested";
        }
        let cls = `o_grade_matrix_final ${this._statusClass(this._finalStatus(row))}`;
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
        const b = this._subjectBuf(row);
        return b ? b.notes || "" : "";
    }

    // ── Passed / failed: the cells' colour and the foot counts (issue #919) ──────

    _statusClass({ state, isPass }) {
        return isPass ? "o_grade_cell_pass" : { passed: "o_grade_cell_pass", failed: "o_grade_cell_fail" }[state] || "";
    }

    // How a student stands in a column: passed, failed, pending, not sat, convalidated or with the convalidation
    // requested, plus whether that grade is provisional. It reads what the cell shows: outcomes and external from the buffer, the
    // computed grades from the records.
    _gradeStatus(score, isScored, provisional = false) {
        if (!isScored) {
            return { state: "pending" };
        }
        return { state: score >= 5 ? "passed" : "failed", provisional };
    }

    _columnStatus(row, col) {
        if (this.isRequested(row)) {
            return REQUESTED;
        }
        const { score, is_scored, is_provisional } = this._cellGet(row, col);
        if (!is_scored && row.subject && isCellConvalidated(row.subject.data, col.isExternal)) {
            return { state: "convalidated" };
        }
        if (!is_scored && !col.isExternal && this.isSecondSitting) {
            return NOT_SAT;
        }
        return this._gradeStatus(score, is_scored, is_provisional);
    }

    _internalStatus(row) {
        if (this.isRequested(row)) {
            return REQUESTED;
        }
        if (row.subject?.data.is_convalidated) {
            return CONVALIDATED;
        }
        if (this.isOverridden(row)) {
            return this._gradeStatus(this._subjectBuf(row).internal_score, true);
        }
        if (this.isSecondSitting && this._isPendingCentre(row)) {
            return NOT_SAT;
        }
        return this._gradeStatus(
            row.subject?.data.internal_score, row.subject?.data.internal_is_scored, this.isProvisional(row));
    }

    _finalStatus(row) {
        if (this.isRequested(row)) {
            return REQUESTED;
        }
        if (row.subject && isFullyConvalidated(row.subject.data)) {
            return CONVALIDATED;
        }
        if (row.subject?.data.is_not_sat) {
            return NOT_SAT;
        }
        return this._gradeStatus(row.subject?.data.final_score, this.hasFinal(row), this.isProvisional(row));
    }

    _countColumn(rows, statusOf) {
        const count = { passed: 0, failed: 0, pending: 0, not_sat: 0, convalidated: 0, requested: 0, provisional: 0, total: rows.length };
        for (const row of rows) {
            const { state, provisional } = statusOf(row);
            count[state]++;
            if (provisional) {
                count.provisional++;
            }
        }
        count.evaluated = count.passed + count.failed;
        return count;
    }

    // Percentages are over the evaluated students; the failed one is what is left, so both add up to 100.
    _formatStat(key, count) {
        if (!["passed", "failed", "evaluated"].includes(key)) {
            return String(count[key]);
        }
        if (!count.evaluated) {
            return key === "evaluated" ? "0" : "-";
        }
        const passedPercent = Math.round((count.passed * 100) / count.evaluated);
        const percent = { passed: passedPercent, failed: 100 - passedPercent, evaluated: 100 }[key];
        return `${count[key]} (${percent}%)`;
    }

    // The table's foot: one line per figure, one cell per column of the grid.
    get statRows() {
        const rows = this.rows;
        if (!rows.length) {
            return [];
        }
        const blank = (key) => ({ key, count: null });
        const columns = this.columns.map((col) => {
            if (col.isExternal && !col.ponderation) {
                return { ...blank("external"), className: "o_grade_matrix_sep" };
            }
            return {
                key: col.isExternal ? "external" : col.label,
                className: col.isExternal ? "o_grade_matrix_sep" : "",
                count: this._countColumn(rows, (row) => this._columnStatus(row, col)),
            };
        });
        if (this.canOverride) {
            columns.push({ ...blank("override"), className: "o_grade_matrix_sep" });
        }
        columns.push(
            { key: "internal", className: this.staleClass(), count: this._countColumn(rows, (row) => this._internalStatus(row)) },
            { key: "final", className: this.staleClass(), count: this._countColumn(rows, (row) => this._finalStatus(row)) },
            blank("notes"),
        );
        const figures = [
            { key: "passed", label: _t("Students passed") },
            { key: "failed", label: _t("Students failed") },
            { key: "evaluated", label: _t("Students evaluated") },
            { key: "pending", label: _t("Students not evaluated") },
            { key: "not_sat", label: _t("Students who did not sit"), onlyIfAny: true },
            { key: "provisional", label: _t("Of which orientative"), onlyIfAny: true },
            { key: "convalidated", label: _t("Students convalidated"), onlyIfAny: true },
            { key: "requested", label: _t("Convalidation requested"), title: requestedTitle(), onlyIfAny: true },
            { key: "total", label: _t("Total students") },
        ];
        return figures
            .filter((figure) => !figure.onlyIfAny || columns.some((column) => column.count?.[figure.key]))
            .map((figure) => ({
                ...figure,
                cells: columns.map((column) => ({
                    key: column.key,
                    className: column.className,
                    value: column.count ? this._formatStat(figure.key, column.count) : "",
                })),
            }));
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
        const b = this._subjectBuf(row);
        if (b) {
            b.is_overridden = ev.target.checked;
            this.autosave.touch();
        }
    }

    onInternalChange(row, ev) {
        const b = this._subjectBuf(row);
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
        const b = this._subjectBuf(row);
        if (b) {
            b.notes = ev.target.value;
            this.autosave.touch();
        }
    }

    // Enter and the up/down arrows commit and move to the adjacent row's input; Tab and left/right keep
    // their native behaviour.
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
            this.onNotesChange(row, { target: input });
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

    // ── Selection / grid state ───────────────────────────────────────────────

    isEditingAt(rowIndex, colIndex) {
        return this.edit.active && rowIndex === this.sel.r1 && colIndex === this.sel.c1;
    }

    _inSelection(rowIndex, colIndex) {
        if (this.sel.r1 === null) {
            return false;
        }
        const rMin = Math.min(this.sel.r1, this.sel.r2);
        const rMax = Math.max(this.sel.r1, this.sel.r2);
        const cMin = Math.min(this.sel.c1, this.sel.c2);
        const cMax = Math.max(this.sel.c1, this.sel.c2);
        return rowIndex >= rMin && rowIndex <= rMax && colIndex >= cMin && colIndex <= cMax;
    }

    _applyOne(row, col, raw) {
        this._applyMany([{ row, col, raw }]);
    }

    _applyMany(entries) {
        for (const { row, col, raw } of entries) {
            const changes = parseGradeInput(raw);
            if (changes) {
                this._cellSet(row, col, changes.score, changes.is_scored, changes.is_pdac);
            }
        }
    }

    // ── Mouse selection ──────────────────────────────────────────────────────

    onCellMouseDown(rowIndex, colIndex, ev) {
        if (ev.target === this.editRef.el) {
            return;  // a click inside the edit box places the cursor, editing goes on
        }
        ev.preventDefault();  // avoid native text selection while dragging
        // Keep what was being typed in the cell left behind, before the selection moves (issue #960).
        this.commitEdit();
        if (ev.shiftKey && this.sel.r1 !== null) {
            this.sel.r2 = rowIndex;
            this.sel.c2 = colIndex;
        } else {
            this.sel.r1 = this.sel.r2 = rowIndex;
            this.sel.c1 = this.sel.c2 = colIndex;
        }
        this._dragging = true;
        const onUp = () => {
            this._dragging = false;
            // Focus on mouseup too: a focus() during a mousedown that ran preventDefault() is not
            // reliably applied in some browsers, which would break paste until a cell had been edited.
            if (this.rootRef.el) {
                this.rootRef.el.focus();
            }
            document.removeEventListener("mouseup", onUp);
        };
        document.addEventListener("mouseup", onUp);
        if (this.rootRef.el) {
            this.rootRef.el.focus();
        }
    }

    onCellMouseEnter(rowIndex, colIndex) {
        if (this._dragging) {
            this.sel.r2 = rowIndex;
            this.sel.c2 = colIndex;
        }
    }

    onCellDblClick(rowIndex, colIndex) {
        this.sel.r1 = this.sel.r2 = rowIndex;
        this.sel.c1 = this.sel.c2 = colIndex;
        this._startEdit();
    }

    // ── Editing (floating input over the anchor cell) ────────────────────────

    _startEdit(initial) {
        if (this.props.readonly) {
            return;
        }
        const row = this.rows[this.sel.r1];
        const col = this.columns[this.sel.c1];
        if (row && col && (this._cellLocked(row, col) || this._pdacKept(row, col))) {
            return;  // a passed outcome from an earlier round, or a carried PDAC, cannot be edited
        }
        this.edit.selectAll = initial === undefined;
        if (initial === undefined) {
            const { score, is_scored, is_pdac } = row && col ? this._cellGet(row, col) : {};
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
        const row = this.rows[this.sel.r1];
        const col = this.columns[this.sel.c1];
        this.edit.active = false;
        if (row && col) {
            if (parseGradeInput(this.edit.value)?.is_pdac) {
                // A PDAC fills the whole selection: a student's module in one go.
                this._applySelection(this.edit.value);
            } else {
                this._applyOne(row, col, this.edit.value);
            }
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
            this._moveTo(this.sel.r1 + move.dr, this.sel.c1 + move.dc, false);
            if (this.rootRef.el) {
                this.rootRef.el.focus();
            }
        }
    }

    // ── Keyboard on the grid ─────────────────────────────────────────────────

    _moveTo(rowIndex, colIndex, extend) {
        const rows = this.rows;
        const cols = this.columns;
        const r = Math.max(0, Math.min(rows.length - 1, rowIndex));
        const c = Math.max(0, Math.min(cols.length - 1, colIndex));
        this.sel.r2 = r;
        this.sel.c2 = c;
        if (!extend) {
            this.sel.r1 = r;
            this.sel.c1 = c;
        }
    }

    onRootKeydown(ev) {
        if (this.edit.active || this.props.readonly || this.sel.r1 === null) {
            return;
        }
        const extend = ev.shiftKey;
        const baseR = extend ? this.sel.r2 : this.sel.r1;
        const baseC = extend ? this.sel.c2 : this.sel.c1;
        switch (ev.key) {
            case "ArrowDown": ev.preventDefault(); this._moveTo(baseR + 1, baseC, extend); return;
            case "ArrowUp": ev.preventDefault(); this._moveTo(baseR - 1, baseC, extend); return;
            case "ArrowLeft": ev.preventDefault(); this._moveTo(baseR, baseC - 1, extend); return;
            case "ArrowRight": ev.preventDefault(); this._moveTo(baseR, baseC + 1, extend); return;
            case "Enter": ev.preventDefault(); this._startEdit(); return;
            case "Backspace":
            case "Delete": ev.preventDefault(); this._clearSelection(); return;
            default:
                if (GRADE_KEYS.test(ev.key)) {
                    ev.preventDefault();
                    if (!/^p$/i.test(ev.key)) {
                        this._moveTo(this.sel.r1, this.sel.c1, false);  // collapse to anchor
                    }
                    this._startEdit(ev.key);
                }
        }
    }

    _clearSelection() {
        this._applySelection("");
    }

    _applySelection(raw) {
        const rows = this.rows;
        const cols = this.columns;
        const rMin = Math.min(this.sel.r1, this.sel.r2);
        const rMax = Math.max(this.sel.r1, this.sel.r2);
        const cMin = Math.min(this.sel.c1, this.sel.c2);
        const cMax = Math.max(this.sel.c1, this.sel.c2);
        const entries = [];
        for (let r = rMin; r <= rMax; r++) {
            for (let c = cMin; c <= cMax; c++) {
                if (rows[r] && cols[c]) {
                    entries.push({ row: rows[r], col: cols[c], raw });
                }
            }
        }
        this._applyMany(entries);
    }

    // ── Block paste ──────────────────────────────────────────────────────────

    onPaste(ev) {
        if (this.props.readonly || this.sel.r1 === null || !this._active || this.edit.active) {
            return;
        }
        const active = document.activeElement;
        if (
            active &&
            (active.tagName === "INPUT" || active.tagName === "TEXTAREA") &&
            this.rootRef.el &&
            this.rootRef.el.contains(active)
        ) {
            return;  // a subject input is focused; let it paste normally
        }
        const text = ev.clipboardData && ev.clipboardData.getData("text");
        if (!text) {
            return;
        }
        ev.preventDefault();
        this.edit.active = false;

        const rows = this.rows;
        const cols = this.columns;
        const startRow = Math.min(this.sel.r1, this.sel.r2);
        const startCol = Math.min(this.sel.c1, this.sel.c2);

        const pasted = text.replace(/\r/g, "").split("\n");
        while (pasted.length && pasted[pasted.length - 1] === "") {
            pasted.pop();
        }

        let lastRow = startRow;
        let lastCol = startCol;
        const entries = [];
        for (let i = 0; i < pasted.length; i++) {
            const targetRow = rows[startRow + i];
            if (!targetRow) {
                break;
            }
            const values = pasted[i].split("\t");
            for (let j = 0; j < values.length; j++) {
                const targetCol = cols[startCol + j];
                if (!targetCol) {
                    break;
                }
                entries.push({ row: targetRow, col: targetCol, raw: values[j] });
                lastRow = startRow + i;
                lastCol = startCol + j;
            }
        }
        this._applyMany(entries);
        this.sel.r1 = startRow;
        this.sel.c1 = startCol;
        this.sel.r2 = lastRow;
        this.sel.c2 = lastCol;
    }

    // ── Leaving with unapplied changes ───────────────────────────────────────

    // Returning false blocks the in-app navigation (see clearUncommittedChanges).
    async _beforeLeave() {
        if (this.dirty.value && !(await saveBeforeLeaving(this.autosave, this.dirty, this.dialog))) {
            return false;
        }
        await this._askForAnalysis();
        return true;
    }

    _beforeUnload(ev) {
        if (this.dirty.value) {
            ev.preventDefault();
            ev.returnValue = "Unapplied changes";
        }
    }

    // ── Apply (buffer -> records -> save -> recompute) ───────────────────────

    async applyChanges() {
        if (!this.dirty.value || this.props.readonly || this.applying.value) {
            return;
        }
        this.applying.value = true;
        try {
            await this._applyChanges();
        } catch (e) {
            this.notification.add(e.data?.message || e.message || String(e), { type: "danger", sticky: true });
        } finally {
            this.applying.value = false;
        }
    }

    async _applyChanges() {
        // Push the whole buffer to the server in a SINGLE request, then reload the record once. Writing
        // the lines one by one through the record (line._update) re-rendered the matrix after every cell
        // (each awaited update flushed a render), which looked like the grades appearing cell by cell and
        // was slow for big pastes. The header fields are read-only on a saved session, so the form record
        // is never dirty here and going straight to the ORM is safe.
        // The analysis typed so far is saved first: reloading after the grades would drop it.
        if (await this.props.record.isDirty() && !(await this.props.record.save())) {
            return;
        }
        const outcomeVals = {};
        // What each changed line held when it was loaded, so the server can tell whether somebody
        // else changed it meanwhile.
        const loaded = { outcomes: {}, subjects: {}, provisional: {} };
        for (const [id, before] of Object.entries(this._loaded.outcomes)) {
            const b = this.buffer.outcomes[id];
            if (b && (b.score !== before.score || b.is_scored !== before.is_scored || b.is_pdac !== before.is_pdac)) {
                outcomeVals[id] = { score: b.score, is_scored: b.is_scored, is_pdac: !!b.is_pdac };
                loaded.outcomes[id] = before;
            }
        }
        const subjectVals = {};
        for (const [id, before] of Object.entries(this._loaded.subjects)) {
            const b = this.buffer.subjects[id];
            if (!b) {
                continue;
            }
            const changes = {};
            for (const name of ["external_score", "external_is_scored", "is_overridden"]) {
                if (b[name] !== before[name]) {
                    changes[name] = b[name];
                }
            }
            if ((b.notes || "") !== (before.notes || "")) {
                changes.notes = b.notes;
            }
            // The manual internal grade is only meaningful (and written) while overridden.
            if (b.is_overridden && b.internal_score !== before.internal_score) {
                changes.internal_score = b.internal_score;
            }
            if (Object.keys(changes).length) {
                subjectVals[id] = changes;
                loaded.subjects[id] = before;
            }
        }
        const provisionalOutcomes = {};
        const ticked = Object.keys(this.buffer.provisionalCols).map(Number).sort();
        const sessionId = this.props.record.resId;
        if (ticked.join() !== this._loaded.provisional.join()) {
            provisionalOutcomes[sessionId] = ticked;
            loaded.provisional[sessionId] = this._loaded.provisional;
        }
        if (Object.keys(outcomeVals).length || Object.keys(subjectVals).length
                || Object.keys(provisionalOutcomes).length) {
            const sent = JSON.parse(JSON.stringify({ outcomes: this.buffer.outcomes, subjects: this.buffer.subjects }));
            const sentTicks = Object.keys(this.buffer.provisionalCols).join();
            const written = await applyGradeChanges(this.orm, this.dialog,
                [outcomeVals, subjectVals, provisionalOutcomes], loaded);
            if (!written) {
                return;  // the buffer stays as typed
            }
            this._gradesSaved = true;
            await this.props.record.load();
            // The grid stays usable while it saves: what was typed meanwhile is kept and saved next.
            const current = { outcomes: this.buffer.outcomes, subjects: this.buffer.subjects };
            const ticks = this.buffer.provisionalCols;
            this._syncBuffer();
            let typed = keepTypedSince(sent, current, this.buffer);
            if (Object.keys(ticks).join() !== sentTicks) {
                this.buffer.provisionalCols = ticks;
                typed = true;
            }
            if (typed) {
                this.autosave.touch();
            }
            return;
        }
        this._syncBuffer();
    }

    // Offered on leaving a session whose grades have been saved while its analysis is missing (issue
    // #917; with the automatic save it can no longer follow each save, issue #958). Resolves once
    // the dialog is closed.
    async _askForAnalysis() {
        const { data, resId } = this.props.record;
        if (!this._gradesSaved || !data.analysis_pending || !data.can_edit_analysis) {
            return;
        }
        this._gradesSaved = false;
        const action = await this.orm.call("ems.grade_subject", "action_open_analysis", [[resId]]);
        await new Promise((resolve) => {
            this.env.services.action.doAction(action, {
                onClose: async () => {
                    await this.props.record.load();
                    resolve();
                },
            });
        });
    }
}

export const gradeMatrixField = {
    component: GradeMatrixField,
    supportedTypes: ["one2many"],
};

registry.category("fields").add("grade_matrix", gradeMatrixField);
