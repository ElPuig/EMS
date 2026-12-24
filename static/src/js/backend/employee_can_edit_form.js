/** @odoo-module **/

import { registry } from "@web/core/registry";
import { EmployeeFormController } from "@hr/views/form_view";
import { canEditModes } from "./can_edit_form";

// The native employee form, as plain reading to whoever may not write that employee.
registry.category("views").add("ems_hr_employee_form", {
    ...registry.category("views").get("hr_employee_form"),
    Controller: canEditModes(EmployeeFormController),
});
