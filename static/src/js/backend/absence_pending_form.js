/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { askClassworkOnSave } from "./absence_classwork";

// An absence announced on the teacher's behalf: saving it without classwork asks first (issue #598).
export class AbsencePendingFormController extends FormController {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
    }

    async onWillSaveRecord(record, changes) {
        return askClassworkOnSave(this.dialogService, record, changes, {
            general: "classwork",
            rows: "classwork_rows",
            texts: "classwork_texts",
            dates: ["employee_id", "date_from", "date_to"],
        });
    }
}

registry.category("views").add("ems_absence_pending_form", {
    ...formView,
    Controller: AbsencePendingFormController,
});
