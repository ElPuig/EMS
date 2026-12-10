/** @odoo-module **/

// The "whole group" step of an evaluation board: the minute's own form embedded in the evaluation
// screen (issue #958), which asks it through `leaveGuard` to save before it goes and draws its save
// button. Whoever only reads the minute (issue #956) gets it read only, as on its own form.
import { onMounted, onPatched, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";
import { EmsCanEditFormController } from "./can_edit_form";

export class BoardGroupFormController extends EmsCanEditFormController {
    static props = { ...EmsCanEditFormController.props, leaveGuard: { type: Object, optional: true } };

    setup() {
        super.setup();
        const guard = this.props.leaveGuard;
        if (!guard) {
            return;
        }
        const save = async () => !(await this.model.root.isDirty()) || !!(await this.model.root.save());
        const publish = () => {
            guard.check = save;
            guard.save = save;
            guard.reload = () => this.model.root.load();
            guard.dirty = !!this.model.root && this.model.root.dirty;
        };
        onMounted(publish);
        onPatched(publish);
        onWillUnmount(() => Object.assign(guard, { check: null, save: null, reload: null, dirty: false }));
    }
}

registry.category("views").add("ems_board_group_form", { ...formView, Controller: BoardGroupFormController });
