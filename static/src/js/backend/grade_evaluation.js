/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { View } from "@web/views/view";
import { useSetupAction } from "@web/search/action_hook";
import { backToEvaluations } from "./board_stepper";
import { GradeTutorMatrix } from "./grade_tutor_matrix";

// What opens when an evaluation (group and round) is chosen (issue #958), by its state and the user:
// - open: the user's subjects one by one, in the session form (the tutor goes on seeing their students);
// - from the board on: the students one by one, the tutors' view, read only for whoever cannot edit.
// Where the students' view is the default, the subject form (statistics, analysis) stays one click away.
// The context is the one the board's steps already pass back and forth: ems_board_group/round/student.
export class GradeEvaluation extends Component {
    static template = "ems.GradeEvaluation";
    static components = { GradeTutorMatrix, View };
    static props = { "*": true };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const context = this.props.action?.context || {};
        this.groupId = context.ems_board_group;
        this.round = context.ems_board_round;
        this.studentId = context.ems_board_student;
        this.state = useState({ view: null, idx: 0, tab: null });
        // The subject form's leave check for unapplied changes (grade_session_form.js).
        this.leaveGuard = useState({ check: null, dirty: false, save: null });
        // The embedded subject form does not hear the screen being left: this does, so what is pending
        // is saved however the user leaves (the way back, a menu).
        useSetupAction({ beforeLeave: () => this.leaveGuard.check?.() });
        onWillStart(async () => {
            this.state.view = await this.orm.call("ems.grade_session", "get_evaluation_view", [this.groupId, this.round]);
            this.state.tab = this.state.view ? this.state.view.mode : null;
        });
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
                type: "form", resModel: "ems.grade_session", resId: this.current.id, display: { controlPanel: false },
                leaveGuard: this.leaveGuard,
            };
        }
        return this._formProps;
    }

    // While it is open, whoever sees the students' view (the tutor) also grades their subjects. From the
    // board on there is only the students' view, whose own bar carries the way back.
    get hasTabs() {
        return !!this.state.view && this.state.view.mode === "students" && this.state.view.state === "open" && this.sessions.length > 0;
    }

    get hasBar() {
        return !this.state.view || this.state.tab !== "students" || this.hasTabs;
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

    back() {
        return backToEvaluations(this.action);
    }

    onSelect(ev) {
        return this.goTo(Number(ev.target.value));
    }
}

registry.category("actions").add("ems.grade_evaluation", GradeEvaluation);
