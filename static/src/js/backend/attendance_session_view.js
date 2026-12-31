/** @odoo-module **/

import { Component, useState, onWillStart, useEffect, useRef, useExternalListener } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";

const { DateTime } = luxon;
import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { useDateTimePicker } from "@web/core/datetime/datetime_hook";
import { usePopover } from "@web/core/popover/popover_hook";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { serverNow, syncServerClock } from "./server_clock";
import { useAvatarZoom } from "./avatar_zoom";
import { openStudentForm, studentAvatarUrl, studentFormUrl } from "./student_link";

class EmsDatePickerPopover extends Component {
    static components = { DateTimePicker };
    static props = { close: Function, pickerProps: Object };
    static template = "ems.EmsDatePickerPopover";

    setup() {
        useHotkey("escape", () => this.props.close());
    }

    get todayLabel() { return _t("Today"); }

    goToday() {
        this.props.pickerProps.onSelect?.(serverNow(), "date");
        this.props.close();
    }
}

class EmsDateInput extends Component {
    static props = {
        value:    Object,
        onApply:  Function,
        disabled: { type: Boolean, optional: true },
    };
    static template = "ems.EmsDateInput";

    setup() {
        const self = this;
        useDateTimePicker({
            createPopover: (_, options) => usePopover(EmsDatePickerPopover, options),
            get pickerProps() {
                return { type: "date", value: self.props.value, maxDate: serverNow() };
            },
            onApply: (value) => self.props.onApply(value),
        });
    }
}


class AttendanceSessionView extends Component {
    static template = "ems.AttendanceSessionView";
    static props = ["*"];
    static components = { EmsDateInput };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.avatarZoom = useAvatarZoom();
        this.statuses = [];   // populated in onWillStart from model fields_get

        this.notesDialog   = useRef("notesDialog");
        this.notesTextarea = useRef("notesTextarea");
        this._lastnameMap  = {};

        this.strikeDialog        = useRef("strikeDialog");
        this.strikeReasonSelect  = useRef("strikeReasonSelect");
        this.strikeNotesTextarea = useRef("strikeNotesTextarea");
        this.strikeKickoutRadioWarning = useRef("strikeKickoutRadioWarning");
        this.strikeKickoutRadioExpelled = useRef("strikeKickoutRadioExpelled");
        this.strikeReasons = [];   // populated in onWillStart from ems.strike.reason

        this.state = useState({
            date: "",           // set in onWillStart, once the server clock is known
            sessions: [],
            planned: [],
            groups: [],          // string[] — group names present in today's sessions/schedules
            selectedGroup: null, // null = All
            selected: null,      // "session_<id>" or "schedule_<id>"
            lines: [],
            loading: true,
            saving: {},
            editingLineId: null,
            editingStudentName: "",
            editingStrikeLineId: null,
            editingStrikeStudentId: null,
            editingStrikeStudentName: "",
            strikeSending: false,
            phoneOpenLineId: null,  // the line whose floating "stored / not stored" buttons are open (issue #463)
            phoneSending: {},
            sortField: 'lastname',  // 'lastname' | 'name'
            sortDir:   'asc',       // 'asc' | 'desc'
            viewMode: 'current',    // 'current' | 'manual' | 'guard'
            showContinuationBanner: false,
            multipleCurrentSessions: false,
            classwork: false,    // what the absent teacher left for the class on screen (issue #598)
        });

        // Any click outside the phone buttons closes the floating ones (the buttons stop their own).
        useExternalListener(window, "click", () => { this.state.phoneOpenLineId = null; });

        // The class on screen changes in several ways (the selector, the mode, the date, a session just
        // started): its classwork follows the selection, whichever it was, without delaying the list.
        useEffect(() => { this._loadClasswork(); }, () => [this.state.selected, this.state.date, this.isGuardSelection, Boolean(this.selectedSchedule?.is_cover)]);

        onWillStart(async () => {
            await Promise.all([this._loadStatuses(), this._loadStrikeReasons(), syncServerClock(this.orm)]);
            this.state.date = this._todayStr();
            await this._loadAll();
        });
    }

    // ── Date helpers ─────────────────────────────────────────────────────────

    // "Today" and "now" come from the server's clock, in the company's timezone - never the
    // computer's (see server_clock.js).
    _todayStr() {
        return serverNow().toISODate();
    }

    _shiftDate(dateStr, days) {
        const [y, m, d] = dateStr.split("-").map(Number);
        const dt = new Date(y, m - 1, d + days);
        return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
    }

    // ── Data loading ──────────────────────────────────────────────────────────

    async _loadStatuses() {
        // Issue #811: a justified line can be switched between these; the ordinary absence stays locked.
        this.justifiedOverride = await this.orm.call("ems.attendance_session_line", "get_justified_override_statuses", []);
        // Issue #463: a student with one of these cannot have the phone handled (they are not in class).
        this.phoneAbsentStatuses = await this.orm.call("ems.student_phone_check", "absent_status_ids", []);
        const records = await this.orm.searchRead(
            "ems.attendance_status", [], ["id", "name", "roll_call_selectable", "category", "color"], { order: "sequence" }
        );
        this.statuses = records.map(({ id, name, roll_call_selectable, category, color }) => ({
            key: id,
            color,
            category,
            title: name,
            // Not selectable: still shown (and highlighted when a line has it), never clickable.
            selectable: roll_call_selectable,
            lockedTitle: `${name}: ${_t("Only the student's tutor can justify an absence, by registering a justification.")}`,
            label: name.split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase(),
        }));
    }

    async _loadStrikeReasons() {
        this.strikeReasons = await this.orm.searchRead(
            "ems.strike.reason", [["active", "=", true]], ["id", "name"]
        );
    }

    // startedSessionId: a session just started, to show whatever the lists offer (in Guard mode they no
    // longer include it). Its lines are loaded here and only once: loading them again with the list
    // already on screen undid whatever the teacher had marked meanwhile (issue #1042).
    async _loadAll(startedSessionId = null) {
        this.state.loading = true;
        try {
            const now = this._nowAsFloat();
            if (this.state.viewMode === 'guard') {
                await this._loadAllGuard(now);
            } else {
                await this._loadAllNormal(now);
            }
            if (startedSessionId) {
                await this._selectSession(startedSessionId);
            } else {
                await this._autoSelect(now);
            }
        } finally {
            this.state.loading = false;
        }
    }

    async _loadAllNormal(now) {
        const { sessions, planned } = await this.orm.call(
            "ems.attendance_session_header", "get_normal_sessions_and_planned", [this.state.date]
        );

        let filteredSessions = sessions;
        let filteredPlanned  = planned;

        if (this.state.viewMode === 'current') {
            filteredSessions = filteredSessions.filter(s => this._isCurrentSlot(s, now));
            filteredPlanned  = filteredPlanned.filter(s => this._isCurrentSlot(s, now));
        }

        this.state.sessions = filteredSessions;
        this.state.planned  = filteredPlanned;
        this.state.multipleCurrentSessions =
            this.state.viewMode === 'current' &&
            (filteredSessions.length + filteredPlanned.length) > 1;

        const allGroups = new Set([
            ...filteredSessions.map(s => this._groupFromScheduleName(
                s.attendance_schedule_id ? s.attendance_schedule_id[1] : '')),
            ...filteredPlanned.map(s => this._groupFromScheduleName(s.display_name || '')),
        ]);
        allGroups.delete('');
        this.state.groups = [...allGroups].sort();
        this.state.selectedGroup = null;
    }

    async _loadAllGuard(now) {
        this.state.date = this._todayStr();
        const [allSessions, allPlanned] = await Promise.all([
            this.orm.call("ems.attendance_session_header", "get_guard_sessions", [this.state.date]),
            this.orm.call("ems.attendance_session_header", "get_guard_planned",  [this.state.date]),
        ]);
        const sessions = allSessions.filter(s => this._isCurrentSlot(s, now));
        const planned  = allPlanned.filter(s => this._isCurrentSlot(s, now));
        this.state.sessions = sessions;
        this.state.planned  = planned;

        const allGroups = new Set([
            ...sessions.map(s => this._groupFromScheduleName(
                s.attendance_schedule_id ? s.attendance_schedule_id[1] : '')),
            ...planned.map(s => this._groupFromScheduleName(s.display_name || '')),
        ]);
        allGroups.delete('');
        this.state.groups = [...allGroups].sort();
        this.state.selectedGroup = null;
    }

    async _loadLines(sessionId) {
        if (!sessionId) { this.state.lines = []; return; }
        const lines = await this.orm.searchRead(
            "ems.attendance_session_line",
            [["attendance_session_id", "=", sessionId]],
            ["id", "student_id", "status_id", "notes", "attendance_justification_id", "attendance_prevision_id", "strike_ids", "active", "not_expected_reason", "roll_call_label", "came_despite_justification", "phone_state", "phone_note"],
            // Removed (archived) lines are still listed, greyed out, so they can be restored.
            { context: { active_test: false } },
        );
        lines.forEach(l => { l.status_id = l.status_id ? l.status_id[0] : false; });

        // Fetch lastnames to allow client-side sorting
        const partnerIds = lines.filter(l => l.student_id).map(l => l.student_id[0]);
        if (partnerIds.length) {
            const partners = await this.orm.searchRead(
                "res.partner", [["id", "in", partnerIds]], ["id", "lastname"]
            );
            this._lastnameMap = Object.fromEntries(partners.map(p => [p.id, p.lastname || ""]));
        } else {
            this._lastnameMap = {};
        }

        this.state.lines = this._sortedLines(lines);
        this.state.saving = {};
    }

    _sortedLines(lines) {
        const { sortField, sortDir } = this.state;
        const dir = sortDir === "asc" ? 1 : -1;
        const locale = { sensitivity: "base" };
        return [...lines].sort((a, b) => {
            // Students removed from the roll-call always go last.
            if (a.active !== b.active) return a.active ? -1 : 1;
            const va = sortField === "lastname"
                ? (a.student_id ? (this._lastnameMap[a.student_id[0]] || "") : "")
                : (a.student_id ? a.student_id[1] : "");
            const vb = sortField === "lastname"
                ? (b.student_id ? (this._lastnameMap[b.student_id[0]] || "") : "")
                : (b.student_id ? b.student_id[1] : "");
            return dir * va.localeCompare(vb, undefined, locale);
        });
    }

    onSortChange(ev) {
        const [field, dir] = ev.target.value.split(":");
        this.state.sortField = field;
        this.state.sortDir   = dir;
        this.state.lines     = this._sortedLines(this.state.lines);
    }

    _nowAsFloat() {
        const now = serverNow();
        return now.hour + now.minute / 60;
    }

    _isCurrentSlot(s, now) {
        return s.start_time <= now && now < s.end_time;
    }

    _parseSelectedId() {
        return parseInt(this.state.selected.split("_")[1]);
    }

    // A class the user does not teach: the guard mode's own, or one they were sent to (issue #856).
    get isGuardSelection() {
        return this.state.viewMode === 'guard' || Boolean(this.selectedSession?.is_cover);
    }

    async _loadClasswork() {
        const { selected, date } = this.state;
        this.state.classwork = false;
        // Only for a class the user does not teach. A class still to start is a colleague's in the
        // guard mode, or when they were sent to it.
        if (!selected || !(this.isGuardSelection || this.selectedSchedule?.is_cover)) {
            return;
        }
        const id = this._parseSelectedId();
        const classwork = await this.orm.call("ems.attendance_session_header", "get_class_classwork", [date], {
            [selected.startsWith("session_") ? "session_id" : "schedule_id"]: id,
        });
        // Another class was chosen meanwhile: its own answer is the one that counts.
        if (selected === this.state.selected && date === this.state.date) {
            this.state.classwork = classwork;
        }
    }

    async _writeSessionLine(lineId, values) {
        if (this.isGuardSelection) {
            await this.orm.call(
                "ems.attendance_session_header", "write_guard_session_line", [lineId, values]
            );
        } else {
            await this.orm.write("ems.attendance_session_line", [lineId], values);
        }
    }

    async _selectSession(sessionId) {
        this.state.selected = `session_${sessionId}`;
        await this._loadLines(sessionId);
    }

    async _autoSelect(now) {
        const sessions = this.filteredSessions;
        const planned = this.filteredPlanned;

        // Keep current selection if it's still visible after filtering
        const currentValid = this.state.selected && (
            sessions.some(s => `session_${s.id}` === this.state.selected) ||
            planned.some(s => `schedule_${s.id}` === this.state.selected)
        );
        if (currentValid) return;

        // When viewing today, prefer the session/schedule currently running
        let bestSession = null;
        let bestSchedule = null;
        if (this.state.date === this._todayStr()) {
            bestSession = sessions.find(s => this._isCurrentSlot(s, now)) || null;
            if (!bestSession) {
                bestSchedule = planned.find(s => this._isCurrentSlot(s, now)) || null;
            }
        }

        const targetSession = bestSession || (sessions.length ? sessions[0] : null);
        const targetSchedule = !targetSession && (bestSchedule || (planned.length ? planned[0] : null));

        if (targetSession) {
            await this._selectSession(targetSession.id);
        } else if (targetSchedule) {
            this.state.selected = `schedule_${targetSchedule.id}`;
            this.state.lines = [];
        } else {
            this.state.selected = null;
            this.state.lines = [];
        }
    }

    // ── Translatable strings ──────────────────────────────────────────────────

    get todayStr() { return this._todayStr(); }

    get dateValue() { return DateTime.fromISO(this.state.date); }

    async onDateApply(value) {
        const today = this._todayStr();
        const str = (value ? value.toFormat("yyyy-MM-dd") : null) || today;
        this.state.date = str > today ? today : str;
        await this._loadAll();
    }

    get strings() {
        return {
            allGroups:         _t("All groups"),
            sessions:          _t("Sessions"),
            planned:           _t("Planned (no session)"),
            noSessionsDay:     _t("No sessions or scheduled timetables for this day."),
            sessionNotStarted: _t("This session has not been started for the selected day."),
            startSession:      _t("Start session"),
            classwork:         _t("Classwork left by the teacher"),
            noStudents:        _t("This session has no students."),
            notesPlaceholder:  _t("Notes for this student..."),
            addNotes:          _t("Add notes"),
            cancel:            _t("Cancel"),
            save:              _t("Save"),
            addStrike:            _t("Issue a strike"),
            phonePending:         _t("Phone: not handled yet today. Click to say whether it is stored in the closet."),
            phoneStored:          _t("Phone stored in the closet"),
            phoneNotStored:       _t("Phone not stored in the closet"),
            phoneAuthorized:      _t("A signed declaration states that this student does not bring a phone: there is nothing to store."),
            phoneAbsent:          _t("Only a student who is present can have the phone handled."),
            phoneOptionStored:    _t("Stored in the closet"),
            phoneOptionNotStored: _t("Not stored (the student says they bring no phone)"),
            strikeCount:          (count) => sprintf(_t("%s strike(s) issued this session — click to add another"), count),
            strikeNotesPlaceholder: _t("Details (optional)..."),
            strikeAttentionNotice: _t("Attention notice"),
            kickedOut:             _t("Kicked out of class"),
            reasonLabel:           _t("Reason:"),
            send:                 _t("Send"),
            lastnameAZ:        _t("Lastname A→Z"),
            lastnameZA:        _t("Lastname Z→A"),
            nameAZ:            _t("Name A→Z"),
            nameZA:            _t("Name Z→A"),
            viewModeCurrent:        _t("Current session"),
            viewModeManual:         _t("Manual"),
            viewModeGuard:          _t("Guard"),
            continuationBanner:     _t("A previous session for the same subject has been detected for today, so assistance data has been copied from the previous one. You can modify any of those as you please."),
            multipleSessionsWarning: _t("More than one session is scheduled for the current time slot. Please select one manually or switch to 'Manual' mode."),
            justifiedTitle:          _t("Justified: status and notes are locked."),
            cameTitle:               _t("Justified absence, but the student came to class"),
            cameConfirm:             (name) => sprintf(_t("%s has a justified absence. Change it anyway? Their tutor will be notified, and you can go back by marking the absence as justified again."), name),
            deleteSession:          _t("Delete session"),
            deleteSessionConfirm:   _t("Delete this session? This action cannot be undone."),
            removeLine:             _t("Remove from the roll-call (not required to attend)"),
            restoreLine:            _t("Restore to the roll-call"),
            removeLineHasStrikes:   _t("A student with strikes in this session can't be removed from the roll-call."),
            removeLineConfirm:      (name) => sprintf(_t("Remove %s from this roll-call? They will count neither as attended nor as absent."), name),
        };
    }

    // ── Filtered getters (reactive — depend on state.selectedGroup) ──────────

    get filteredSessions() {
        if (!this.state.selectedGroup) return this.state.sessions;
        return this.state.sessions.filter(s => {
            const g = this._groupFromScheduleName(
                s.attendance_schedule_id ? s.attendance_schedule_id[1] : ''
            );
            return g === this.state.selectedGroup;
        });
    }

    get filteredPlanned() {
        if (!this.state.selectedGroup) return this.state.planned;
        return this.state.planned.filter(s =>
            this._groupFromScheduleName(s.display_name || '') === this.state.selectedGroup
        );
    }

    get selectedSession() {
        if (!this.state.selected?.startsWith("session_")) return null;
        return this.filteredSessions.find(s => s.id === this._parseSelectedId()) || null;
    }

    get selectedSchedule() {
        if (!this.state.selected?.startsWith("schedule_")) return null;
        return this.filteredPlanned.find(s => s.id === this._parseSelectedId()) || null;
    }

    _groupFromScheduleName(name) {
        const m = name && name.match(/\(([^)]+)\)/);
        return m ? m[1] : '';
    }

    sessionLabel(s) {
        return s.attendance_schedule_id ? s.attendance_schedule_id[1] : s.time_range;
    }

    scheduleLabel(s) {
        return s.display_name || s.time_range;
    }

    avatarUrl(line) {
        return line.student_id
            ? studentAvatarUrl(line.student_id[0])
            : "/web/static/img/placeholder.png";
    }

    studentUrl(studentId) {
        return studentFormUrl(studentId);
    }

    openStudent(ev, studentId) {
        openStudentForm(ev, studentId);
    }

    // ── Event handlers ────────────────────────────────────────────────────────

    async prevDay() {
        this.state.date = this._shiftDate(this.state.date, -1);
        await this._loadAll();
    }

    async nextDay() {
        const next = this._shiftDate(this.state.date, 1);
        if (next > this._todayStr()) return;
        this.state.date = next;
        await this._loadAll();
    }



    onGroupChange(ev) {
        this.state.selectedGroup = ev.target.value || null;
        this._autoSelect();
    }

    async onSelectorChange(ev) {
        this.state.selected = ev.target.value;
        this.state.showContinuationBanner = false;
        if (this.selectedSession) {
            await this._loadLines(this.selectedSession.id);
        } else {
            this.state.lines = [];
        }
    }

    async onViewModeChange(ev) {
        this.state.viewMode = ev.target.value;
        if (this.state.viewMode !== 'manual') {
            this.state.date = this._todayStr();
        }
        await this._loadAll();
    }

    async onStatusClick(lineId, statusId) {
        if (this.state.saving[lineId]) return;
        const current = this.state.lines.find(l => l.id === lineId);
        if (current && this.isOverridable(current)) {
            if (statusId === current.status_id) return;
            // Switching away from justified asks first (issue #811); going back to it is the undo.
            if (statusId === this.justifiedOverride.justified) {
                return this._callChangeJustifiedStatus(lineId, statusId);
            }
            this.dialog.add(ConfirmationDialog, {
                body: this.strings.cameConfirm(current.student_id ? current.student_id[1] : ""),
                confirm: () => this._callChangeJustifiedStatus(lineId, statusId),
            });
            return;
        }
        this.state.saving[lineId] = true;
        try {
            await this._writeSessionLine(lineId, { status_id: statusId });
            const line = this.state.lines.find(l => l.id === lineId);
            if (line) line.status_id = statusId;
        } finally {
            this.state.saving[lineId] = false;
        }
    }

    // A justified line whose status can still be switched (issue #811), as opposed to a locked one.
    isOverridable(line) {
        return !!(line.attendance_justification_id || line.attendance_prevision_id)
            && (line.came_despite_justification || line.status_id === this.justifiedOverride.justified);
    }

    isOverridableStatus(statusId) {
        return this.justifiedOverride.allowed.includes(statusId);
    }

    async _callChangeJustifiedStatus(lineId, statusId) {
        if (this.state.saving[lineId]) return;
        this.state.saving[lineId] = true;
        try {
            await this.orm.call("ems.attendance_session_line", "change_justified_status",
                [lineId, statusId, this.isGuardSelection]);
            // The server decides the final state: reload the session's lines.
            await this._loadLines(this._parseSelectedId());
        } finally {
            this.state.saving[lineId] = false;
        }
    }

    onRemoveLineClick(lineId, studentName) {
        this.dialog.add(ConfirmationDialog, {
            body: this.strings.removeLineConfirm(studentName),
            confirm: () => this._setLineActive(lineId, false),
        });
    }

    async _setLineActive(lineId, active) {
        if (this.state.saving[lineId]) return;
        this.state.saving[lineId] = true;
        try {
            await this._writeSessionLine(lineId, { active });
            // The server decides the reason: removed again, a reason that still applies comes back
            // (issue #844, e.g. a student walkout), with its label. Reload the session's lines.
            await this._loadLines(this._parseSelectedId());
        } finally {
            this.state.saving[lineId] = false;
        }
    }

    onNotesClick(lineId, studentName, notes) {
        this.state.editingLineId = lineId;
        this.state.editingStudentName = studentName;
        this.notesTextarea.el.value = notes || "";
        this.notesDialog.el.showModal();
        this.notesTextarea.el.focus();
    }

    onNotesCancel() {
        this.notesDialog.el.close();
        this.state.editingLineId = null;
    }

    async onNotesSave() {
        const lineId = this.state.editingLineId;
        const notes  = this.notesTextarea.el.value.trim();
        await this._writeSessionLine(lineId, { notes: notes || false });
        const line = this.state.lines.find(l => l.id === lineId);
        if (line) line.notes = notes || false;
        this.notesDialog.el.close();
        this.state.editingLineId = null;
    }

    // ── Phone closet (issue #463) ────────────────────────────────────────────

    isAbsent(line) {
        return this.phoneAbsentStatuses.includes(line.status_id);
    }

    /** Whether the phone column is drawn at all: some student of this roll-call stores their phone. */
    get showPhone() {
        return this.state.lines.some(line => line.phone_state !== "not_applicable");
    }

    phoneTitle(line) {
        const strings = this.strings;
        if (line.phone_state === "authorized") return strings.phoneAuthorized;
        if (!line.active || this.isAbsent(line)) return strings.phoneAbsent;
        const base = { pending: strings.phonePending, stored: strings.phoneStored, not_stored: strings.phoneNotStored }[line.phone_state];
        return line.phone_note ? `${base} (${line.phone_note})` : base;
    }

    phoneDisabled(line) {
        return line.phone_state === "authorized" || !line.active || this.isAbsent(line) || !!this.state.phoneSending[line.id];
    }

    onPhoneClick(line) {
        if (this.phoneDisabled(line)) return;
        this.state.phoneOpenLineId = this.state.phoneOpenLineId === line.id ? null : line.id;
    }

    async onPhoneChoose(line, phoneState) {
        if (this.state.phoneSending[line.id]) return;
        this.state.phoneSending[line.id] = true;
        this.state.phoneOpenLineId = null;
        try {
            await this.orm.call("ems.student_phone_check", "set_state", [line.id, phoneState]);
            // The server tells the final state and who marked it: read the line's two fields again.
            const [fresh] = await this.orm.read("ems.attendance_session_line", [line.id], ["phone_state", "phone_note"]);
            Object.assign(line, fresh);
        } finally {
            this.state.phoneSending[line.id] = false;
        }
    }

    onStrikeClick(lineId, studentId, studentName) {
        this.state.editingStrikeLineId = lineId;
        this.state.editingStrikeStudentId = studentId;
        this.state.editingStrikeStudentName = studentName;
        this.strikeReasonSelect.el.value = this.strikeReasons.length ? this.strikeReasons[0].id : "";
        this.strikeNotesTextarea.el.value = "";
        this.strikeKickoutRadioWarning.el.checked = true;
        this.strikeKickoutRadioExpelled.el.checked = false;
        this.strikeDialog.el.showModal();
    }

    onStrikeCancel() {
        this.strikeDialog.el.close();
        this.state.editingStrikeLineId = null;
        this.state.editingStrikeStudentId = null;
    }

    async onStrikeSend() {
        // Issue #554: create() emails everyone right away, so it takes a few seconds; a second
        // click meanwhile used to issue the same strike twice.
        if (this.state.strikeSending) return;
        this.state.strikeSending = true;
        try {
            const lineId    = this.state.editingStrikeLineId;
            const studentId = this.state.editingStrikeStudentId;
            const warning = await this.orm.call("ems.strike", "get_duplicate_warning", [studentId], { line_id: lineId });
            if (warning && !(await this._confirmDuplicateStrike(warning))) return;
            const reasonId  = parseInt(this.strikeReasonSelect.el.value);
            const notes     = this.strikeNotesTextarea.el.value.trim();
            const kickedOut = this.strikeKickoutRadioExpelled.el.checked;
            const strikeId = await this.orm.create("ems.strike", [{
                student_id: studentId,
                reason_id: reasonId,
                notes: notes || false,
                kicked_out: kickedOut,
                attendance_session_line_id: lineId,
            }]);
            const line = this.state.lines.find(l => l.id === lineId);
            if (line) line.strike_ids = [...line.strike_ids, ...strikeId];
            this.strikeDialog.el.close();
            this.state.editingStrikeLineId = null;
            this.state.editingStrikeStudentId = null;
        } finally {
            this.state.strikeSending = false;
        }
    }

    /** Resolves to whether the teacher still wants to send a possibly duplicated strike. The
     *  native <dialog> sits in the browser's top layer, above Odoo's dialogs, so it is hidden
     *  while asking and shown again, with what was typed, if the teacher declines. */
    async _confirmDuplicateStrike(body) {
        this.strikeDialog.el.close();
        const confirmed = await new Promise((resolve) => {
            this.dialog.add(ConfirmationDialog, {
                body,
                confirmLabel: this.strings.send,
                confirm: () => resolve(true),
                cancel: () => resolve(false),
            }, { onClose: () => resolve(false) });
        });
        if (!confirmed) this.strikeDialog.el.showModal();
        return confirmed;
    }

    onDeleteSession() {
        if (!this.selectedSession) return;
        const sessionId = this.selectedSession.id;
        this.dialog.add(ConfirmationDialog, {
            body: this.strings.deleteSessionConfirm,
            confirm: async () => {
                this.state.loading = true;
                try {
                    await this.orm.unlink("ems.attendance_session_header", [sessionId]);
                    this.state.selected = null;
                    await this._loadAll();
                } finally {
                    this.state.loading = false;
                }
            },
        });
    }

    async onStartSession(scheduleId) {
        this.state.loading = true;
        try {
            const { id: newId, is_continuation } = await this.orm.call(
                "ems.attendance_session_header", "create_scheduled_session",
                [this.state.date, scheduleId]
            );
            await this._loadAll(newId);
            this.state.showContinuationBanner = is_continuation;
        } finally {
            this.state.loading = false;
        }
    }

    dismissContinuationBanner() {
        this.state.showContinuationBanner = false;
    }
}

registry.category("actions").add("ems_attendance_session_view", AttendanceSessionView);
