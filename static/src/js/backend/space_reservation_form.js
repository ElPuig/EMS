/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// A reservation is only made through the wizard, which offers the free spaces (the list's New
// button opens it, the list itself has create="false"). The form's New opens that same wizard
// instead of an empty reservation (issue #913), after saving pending changes as Odoo's own New
// does. Odoo has no arch option for this on a form (a kanban's on_create has no form equivalent),
// and create="false" would take New away instead of pointing it at the wizard.
export class EmsSpaceReservationFormController extends FormController {
    setup() {
        super.setup();
        this.action = useService("action");
    }

    async create() {
        const dirty = await this.model.root.isDirty();
        if (dirty && !(await this.model.root.save({ onError: this.onSaveError.bind(this) }))) {
            return;
        }
        await this.action.doAction("ems.action_space_reservation_wizard");
    }
}

registry.category("views").add("ems_space_reservation_form", {
    ...formView,
    Controller: EmsSpaceReservationFormController,
});
