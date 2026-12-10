/** @odoo-module **/

// The steps of an evaluation board (issue #949): start the session, work student by student (the
// tutors' view) or on the whole group (the board minute's own form), and finish it. The same header
// in both screens; the server decides what each action does.
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export function backToEvaluations(action) {
    // The action's own leave checks apply (or ask about) what is pending.
    return action.doAction("ems.action_grade_evaluations", { clearBreadcrumbs: true });
}

export class BoardStepper extends Component {
    static template = "ems.BoardStepper";
    static props = {
        // What ems.minute.ems_board_session_data returns.
        minute: Object,
        mode: String, // "student" or "group"
        back: { type: Boolean, optional: true }, // false: the bar above already offers the way back
        // Saves what is pending on the screen; false keeps the user there.
        save: Function,
        // Reads the screen again once the session has started.
        reload: Function,
        // Kept to come back to the same group and student.
        context: { type: Object, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
    }

    get canStart() {
        return this.props.minute.state === "draft" && this.props.minute.can_edit;
    }

    get canFinish() {
        const { state, can_edit, sessions_state } = this.props.minute;
        return state === "meeting" && can_edit && sessions_state === "board";
    }

    _confirm(title, body, confirmLabel) {
        return new Promise((resolve) => {
            this.dialog.add(
                ConfirmationDialog,
                { title, body, confirmLabel, confirm: () => resolve(true), cancel: () => resolve(false) },
                { onClose: () => resolve(false) }
            );
        });
    }

    async start() {
        const confirmed = await this._confirm(
            _t("Start the session"),
            _t("The board starts now and its minute opens for writing. Start it?"),
            _t("Start the session")
        );
        if (confirmed && (await this.props.save())) {
            await this.orm.call("ems.minute", "action_board_start_session", [[this.props.minute.id]]);
            await this.props.reload();
        }
    }

    async finish() {
        const { id } = this.props.minute;
        // Read again: what is missing changes while the board is held.
        const { can_force, missing_analysis, unseen } = await this.orm.call("ems.minute", "ems_board_step_data", [[id]]);
        const missing = [];
        if (unseen.length) {
            missing.push(`${_t("These students have not been seen yet:")}\n${unseen.join("\n")}`);
        }
        if (missing_analysis) {
            missing.push(`${_t("The evaluation analysis is missing:")}\n${missing_analysis}`);
        }
        const force = can_force && missing.length > 0;
        let body = _t(
            "The evaluation moves to ready to publish: only the Head of Studies can still change the grades and the comments for the families. The draft of the minute is emailed to everybody convened. Finish the session?"
        );
        if (force) {
            body = [...missing, body].join("\n\n");
        }
        const confirmed = await this._confirm(_t("Finish the session"), body, _t("Finish the session"));
        if (!confirmed || !(await this.props.save())) {
            return;
        }
        await this.orm.call("ems.minute", "action_board_finish_session", [[id]], { force });
        this.notification.add(_t("Session finished: the evaluation is ready to publish."), { type: "success" });
        await this.action.doAction(
            { type: "ir.actions.act_window", res_model: "ems.minute", res_id: id, views: [[false, "form"]] },
            { stackPosition: "replaceCurrentAction" }
        );
    }

    // The two modes replace each other: no breadcrumb piles up while switching.
    back() {
        return backToEvaluations(this.action);
    }

    async setMode(mode) {
        if (mode === this.props.mode || !(await this.props.save())) {
            return;
        }
        const additionalContext = this.props.context || {};
        const action =
            mode === "group"
                ? await this.orm.call("ems.minute", "action_board_open_group_step", [[this.props.minute.id]])
                : { type: "ir.actions.client", tag: "ems.grade_evaluation", context: additionalContext };
        await this.action.doAction(action, { additionalContext, stackPosition: "replaceCurrentAction" });
    }
}

// The header on the group step, which is a form of the minute.
export class BoardStepperWidget extends Component {
    static template = "ems.BoardStepperWidget";
    static components = { BoardStepper };
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ minute: null });
        onWillStart(() => this._load(this.props.record.resId));
        onWillUpdateProps((props) => this._load(props.record.resId));
    }

    async _load(resId) {
        this.state.minute = resId ? await this.orm.call("ems.minute", "ems_board_step_data", [[resId]]) : null;
    }

    get context() {
        const { ems_board_group, ems_board_round, ems_board_student } = this.props.record.context;
        return { ems_board_group, ems_board_round, ems_board_student };
    }

    save() {
        return this.props.record.save();
    }

    async reload() {
        await this.props.record.load();
        await this._load(this.props.record.resId);
    }
}

registry.category("view_widgets").add("ems_board_stepper", { component: BoardStepperWidget });
