/** @odoo-module **/

// The "whole group" step of an evaluation board: the minute's own form embedded in the evaluation
// screen (issue #958). It saves on its own like the minute's page (issue #1022) and tells the screen
// how it goes through `leaveGuard`, which the screen also asks to save before the form goes. Whoever
// only reads the minute (issue #956) gets it read only, as on its own form.
import { onMounted, onPatched, onWillUnmount, status } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { formView } from "@web/views/form/form_view";
import { EmsMinuteFormController } from "./minute_form";

export class BoardGroupFormController extends EmsMinuteFormController {
    static props = { ...EmsMinuteFormController.props, leaveGuard: { type: Object, optional: true } };

    setup() {
        super.setup();
        const guard = this.props.leaveGuard;
        if (!guard) {
            return;
        }
        // What is still only in the box being written in does not make the record dirty yet.
        this.fieldIsDirty = false;
        useBus(this.model.bus, "FIELD_IS_DIRTY", (ev) => {
            this.fieldIsDirty = ev.detail;
            this.publishDirty();
        });
        const save = async () => {
            if (!(await this.model.root.isDirty())) {
                return true;
            }
            const saved = !!(await this.model.root.save());
            if (saved) {
                this.onAutosaveStatus("saved");
            }
            return saved;
        };
        const publish = () => {
            guard.check = save;
            guard.save = save;
            guard.reload = () => this.model.root.load();
            this.publishDirty();
        };
        onMounted(publish);
        onPatched(publish);
        onWillUnmount(() => Object.assign(guard, { check: null, save: null, reload: null, dirty: false, status: null }));
    }

    publishDirty() {
        this.props.leaveGuard.dirty = this.fieldIsDirty || !!this.model.root?.dirty;
    }

    onAutosaveStatus(state) {
        const guard = this.props.leaveGuard;
        // A save still running when the screen moved on has nothing to tell the next view.
        if (!guard || status(this) === "destroyed") {
            return;
        }
        if (state === "saved") {
            this.fieldIsDirty = false;
        }
        guard.status = state;
        this.publishDirty();
    }
}

registry.category("views").add("ems_board_group_form", { ...formView, Controller: BoardGroupFormController });
