/** @odoo-module **/

import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// Whoever may only read the record (an attendee, a department colleague) gets it as plain
// reading, not fields that the save would then refuse. Decided per record, on every load, since
// the pager moves between records this user may and may not write. The model provides can_edit
// (ems.quality.can.edit). canEditModes adds the same to a form that already has a controller of
// its own (contacts, employees).
export const canEditModes = (Controller) => class extends Controller {
    get modelParams() {
        const params = super.modelParams;
        const onRootLoaded = params.hooks.onRootLoaded;
        params.hooks.onRootLoaded = async (...args) => {
            await onRootLoaded?.(...args);
            const record = this.model.root;
            const mode = record.isNew || record.data.can_edit ? "edit" : "readonly";
            if (this.canEdit && record.config.mode !== mode) {
                record._switchMode(mode);
            }
        };
        return params;
    }
};

export const EmsCanEditFormController = canEditModes(FormController);

registry.category("views").add("ems_can_edit_form", { ...formView, Controller: EmsCanEditFormController });
