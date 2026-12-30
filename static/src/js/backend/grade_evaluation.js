/** @odoo-module **/

import { Chatter } from "@mail/chatter/web_portal/chatter";
import { Component, onWillStart, useChildSubEnv, useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { View } from "@web/views/view";
import { useSetupAction } from "@web/search/action_hook";
import { BoardStepper } from "./board_stepper";
import { GradeTutorMatrix } from "./grade_tutor_matrix";

// What opens when an evaluation (group and round) is chosen (issue #958), by its state and the user:
// - open: the user's subjects one by one, in the session form; the tutor also has the students' view,
//   one click away and read only (issue #973);
// - from the board on: the students one by one, the tutors' view, read only for whoever cannot edit.
// The evaluation is the one in the address (active_id); the view and the student on screen are
// remembered in the tab, so that reloading it comes back to them.
export class GradeEvaluation extends Component {
    static template = "ems.GradeEvaluation";
    static components = { BoardStepper, Chatter, Dropdown, DropdownItem, GradeTutorMatrix, View };
    static props = { "*": true };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const context = this.props.action?.context || {};
        // The forms embedded below would rename this screen after their record in the breadcrumbs
        // (to "Unnamed" while it loads, or when they go).
        useChildSubEnv({ config: { ...this.env.config, setDisplayName: () => {} } });
        this.evaluationId = context.active_id;
        this.memory = `ems.grade_evaluation.${this.evaluationId}`;
        const remembered = JSON.parse(browser.sessionStorage.getItem(this.memory) || "{}");
        this.studentId = remembered.studentId;
        this.state = useState({ view: null, idx: 0, tab: null, mode: "student", groupViewId: null });
        // Shared with the students' view: the board's data (and the student on screen) and the state
        // of its automatic save.
        this.board = useState({ minute: false, studentId: this.studentId });
        this.saveStatus = useState({ value: "idle" });
        this.students = { save: null, reload: null };
        // The subject form's leave check for unapplied changes (grade_subject_form.js).
        this.leaveGuard = useState({ check: null, dirty: false, save: null, reload: null, status: null });
        // The embedded subject form does not hear the screen being left: this does, so what is pending
        // is saved however the user leaves (the way back, a menu).
        useSetupAction({ beforeLeave: () => this.leaveGuard.check?.() });
        useEffect(
            () => this.remember(),
            () => [this.state.tab, this.state.idx, this.state.mode, this.board.studentId, this.board.minute?.id]
        );
        onWillStart(async () => {
            this.state.view = await this.orm.call("ems.grade_evaluation", "get_screen", [this.evaluationId]);
            this.state.tab = this.state.view ? this.state.view.mode : null;
            if (this.state.view) {
                this.env.config.setDisplayName(`${this.state.view.group_name} - ${this.state.view.round_label}`);
                await this.restore(remembered);
            }
        });
    }

    // What was on screen before the tab was reloaded.
    async restore({ tab, idx, mode, minuteId }) {
        if (tab === "students" && this.hasTabs) {
            this.state.tab = tab;
        }
        if (idx > 0 && idx < this.state.view.sessions.length) {
            this.state.idx = idx;
        }
        if (mode === "group" && minuteId) {
            const minute = await this.orm.call("ems.minute", "ems_board_session_data", [this.state.view.group_id, this.state.view.round]);
            if (minute && minute.id === minuteId) {
                this.board.minute = minute;
                await this.setMode("group");
            }
        }
    }

    remember() {
        const { tab, idx, mode } = this.state;
        browser.sessionStorage.setItem(this.memory, JSON.stringify({
            tab, idx, mode, studentId: this.board.studentId, minuteId: this.board.minute?.id,
        }));
    }

    get sessions() {
        return this.state.view ? this.state.view.sessions : [];
    }

    get current() {
        return this.sessions[this.state.idx];
    }

    // The same object while the subject is the same: new props would make the form reload and drop what was typed.
    get formProps() {
        if (!this._formProps || this._formProps.resId !== this.current.id) {
            this._formProps = {
                type: "form", resModel: "ems.grade_subject", resId: this.current.id, display: { controlPanel: false },
                leaveGuard: this.leaveGuard,
                // The screen's bar already shows the evaluation's state.
                context: { ems_in_evaluation: true },
            };
        }
        return this._formProps;
    }

    get hasTabs() {
        return !!this.state.view?.tabs;
    }

    // Whether what is on screen can be changed, so that it has a save state to show.
    get isReadonly() {
        const { readonly, students_readonly } = this.state.view;
        return this.state.tab === "students" ? students_readonly : readonly;
    }

    // Whether the subject on screen offers its actions: only to who can edit its grades.
    get hasSessionActions() {
        return this.state.tab === "subjects" && !!this.current?.can_edit;
    }

    get canRequestChange() {
        return !!this.state.view?.can_request_change;
    }

    // For the student on screen, if the students are; the box offers the others too.
    requestChange() {
        const { evaluation_id } = this.state.view;
        return this.action.doAction("ems.action_grade_change_request_wizard", {
            additionalContext: {
                default_evaluation_id: evaluation_id,
                default_student_id: (this.state.tab === "students" && this.students?.studentId?.()) || false,
            },
        });
    }

    // They work on what is saved: the grid's pending grades and the analysis are written first, and the
    // form is read again when their dialog closes. The server checks the permission again.
    async runSessionAction(method) {
        const { check, save, dirty } = this.leaveGuard;
        if ((check && (await check()) === false) || (dirty && (await save()) === false)) {
            return;
        }
        // As a form button, so the server completes the action it returns.
        await this.action.doActionButton({
            type: "object", name: method, resModel: "ems.grade_subject", resId: this.current.id,
            onClose: () => this.leaveGuard.reload?.(),
        });
    }

    // The board's steps, once the evaluation has a minute, over the students and the whole group.
    get hasSteps() {
        return !!this.board.minute && this.state.tab === "students";
    }

    get showsGroup() {
        return this.hasSteps && this.state.mode === "group";
    }

    get groupFormProps() {
        const resId = this.board.minute.id;
        if (!this._groupFormProps || this._groupFormProps.resId !== resId) {
            this._groupFormProps = {
                type: "form", resModel: "ems.minute", resId, viewId: this.state.groupViewId,
                display: { controlPanel: false }, leaveGuard: this.leaveGuard,
            };
        }
        return this._groupFormProps;
    }

    // What the board's steps save and read again: the students' view or the group's form.
    async saveBoard() {
        if (this.showsGroup) {
            return this.leaveGuard.save ? this.leaveGuard.save() : true;
        }
        return this.students.save ? this.students.save() : true;
    }

    async reloadBoard() {
        // Starting or finishing the session changes who may write: the students' view is then
        // mounted again (its t-key), reading everything anew.
        const view = await this.orm.call("ems.grade_evaluation", "get_screen", [this.evaluationId]);
        const changed = this.editKey(view) !== this.editKey(this.state.view);
        this.state.view = view;
        if (!this.showsGroup) {
            return changed ? undefined : this.students.reload?.();
        }
        await this.leaveGuard.reload?.();
        this.board.minute = await this.orm.call("ems.minute", "ems_board_step_data", [[this.board.minute.id]]);
    }

    editKey(view) {
        return `${view.students_readonly} ${view.editable_states.join()}`;
    }

    async setMode(mode) {
        if (mode === "group" && !this.state.groupViewId) {
            const action = await this.orm.call("ems.minute", "action_board_open_group_step", [[this.board.minute.id]]);
            this.state.groupViewId = action.views[0][0];
        }
        if (mode === "student") {
            // What the group's form changed (the session may have moved on) is read again.
            this._groupFormProps = null;
        }
        this.state.mode = mode;
    }

    setStudentsApi(api) {
        this.students = api;
    }

    openMinute() {
        return this.action.doAction({ type: "ir.actions.act_window", res_model: "ems.minute", res_id: this.board.minute.id, views: [[false, "form"]] });
    }

    // Leaving a subject or a view asks what leaving the screen would (the form saves or asks about its changes).
    async _mayLeave() {
        if (this.leaveGuard.check && (await this.leaveGuard.check()) === false) {
            return false;
        }
        for (const callback of this.env.__beforeLeave__?.callbacks || []) {
            if ((await callback()) === false) {
                return false;
            }
        }
        return true;
    }

    async goTo(idx) {
        if (idx >= 0 && idx < this.sessions.length && idx !== this.state.idx && (await this._mayLeave())) {
            this.state.idx = idx;
        }
    }

    async setTab(tab) {
        if (tab !== this.state.tab && (await this._mayLeave())) {
            this.state.tab = tab;
        }
    }

    // Back to the list as it was left (its filters and groups); the action's own leave checks save
    // (or ask about) what is pending.
    back() {
        const crumbs = this.env.config.breadcrumbs || [];
        return crumbs.length > 1
            ? this.action.restore(crumbs[crumbs.length - 2].jsId)
            : this.action.doAction("ems.action_grade_evaluation_list", { clearBreadcrumbs: true });
    }

    // The same save indicator for every view. The students' view and the group's minute save on
    // their own; a subject's analysis on leaving, or from the indicator.
    get autosave() {
        const form = this.state.tab === "subjects" || this.showsGroup;
        if (form) {
            const { dirty, status } = this.leaveGuard;
            const value = status === "saving" || status === "failed" ? status : dirty ? "pending" : status || "idle";
            return { manual: true, status: { value }, flush: () => this.leaveGuard.save?.() };
        }
        return { status: this.saveStatus, flush: () => this.students.save?.() };
    }

    onSelect(ev) {
        return this.goTo(Number(ev.target.value));
    }
}

registry.category("actions").add("ems.grade_evaluation", GradeEvaluation);
