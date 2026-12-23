/** @odoo-module **/

import { registry } from "@web/core/registry";
import { RadioField, radioField } from "@web/views/fields/radio/radio_field";

/** The native radio, carrying the status's own color (set in the settings) for the style sheet. */
export class EmsStatusRadioField extends RadioField {
    static template = "ems.StatusRadioField";
}

registry.category("fields").add("ems_status_radio", {
    ...radioField,
    component: EmsStatusRadioField,
    additionalClasses: ["o_field_radio"],
});
