/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

// The evaluation analyses in a board's minute (issue #959). Each line is a copy of a grade session's
// analysis, so clicking it opens the session's analysis to write it there, for whoever may (the
// subject's teachers, the group's tutor and their chain), and reads the minute again once closed.
// Anybody else gets Odoo's read-only dialog of the line.
export class BoardAnalysisField extends X2ManyField {
    setup() {
        super.setup();
        this.action = useService("action");
    }

    async openRecord(record) {
        if (!record.data.can_edit) {
            return super.openRecord(record);
        }
        // What is being written in the minute is kept first: reading it again would drop it.
        if (!(await this.props.record.save())) {
            return;
        }
        await this.action.doActionButton({
            type: "object",
            name: "action_open_analysis",
            resModel: record.resModel,
            resId: record.resId,
            onClose: () => this.props.record.load(),
        });
    }
}

registry.category("fields").add("ems_board_analysis", {
    ...x2ManyField,
    component: BoardAnalysisField,
});
