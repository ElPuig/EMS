/** @odoo-module **/

import { registry } from "@web/core/registry";
import { AceField, aceField } from "@web/views/fields/ace/ace_field";

// The native code editor grows up to 200 lines and takes no option to change it: a whole style
// sheet made the settings page endless. Same field, with a shorter editor that scrolls.
export class CssCodeField extends AceField {
    static template = "ems.CssCodeField";
}

registry.category("fields").add("ems_css_code", { ...aceField, component: CssCodeField });
