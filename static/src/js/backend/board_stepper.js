/** @odoo-module **/

// The steps of an evaluation board (issue #949): start the session, work student by student (the
// tutors' view) or on the whole group (the board minute's own form), and finish it. Part of the
// evaluation screen's bar (grade_evaluation), the same for both; the server decides what each does.
import { Component } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class BoardStepper extends Component {
    static template = "ems.BoardStepper";
    static props = {
        // What ems.minute.ems_board_session_data returns.
        minute: Object,
        mode: String, // "student" or "group"
        // Saves what is pending on the screen; false keeps the user there.
        save: Function,
        // Reads the screen again once the session has started.
        reload: Function,
        // Shows the other mode.
        onMode: Function,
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
        // First of all, so that a grade just typed is not said to be missing.
        if (!(await this.props.save())) {
            return;
        }
        // Read again: what is missing changes while the board is held.
        const { can_force, missing_analysis, unseen, closing_gaps } = await this.orm.call(
            "ems.minute",
            "ems_board_step_data",
            [[id]]
        );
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
        // Issue #936: only said, whoever finishes the board; it is "Modify evaluation" that is stopped.
        const warnings = force ? missing : [];
        if (closing_gaps) {
            warnings.push(
                `${_t("The 3rd evaluation cannot be finalised while these grades are missing or orientative:")}\n${closing_gaps}`
            );
        }
        if (warnings.length) {
            body = [...warnings, body].join("\n\n");
        }
        const confirmed = await this._confirm(_t("Finish the session"), body, _t("Finish the session"));
        if (!confirmed) {
            return;
        }
        await this.orm.call("ems.minute", "action_board_finish_session", [[id]], { force });
        this.notification.add(_t("Session finished: the evaluation is ready to publish."), { type: "success" });
        await this.action.doAction(
            { type: "ir.actions.act_window", res_model: "ems.minute", res_id: id, views: [[false, "form"]] },
            { stackPosition: "replaceCurrentAction" }
        );
    }

    async setMode(mode) {
        if (mode !== this.props.mode && (await this.props.save())) {
            await this.props.onMode(mode);
        }
    }
}
