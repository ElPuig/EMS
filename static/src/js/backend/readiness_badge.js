/** @odoo-module **/

// "Ready for the board" of an evaluation (issue #958): yes in green, no in red, and on hover the
// subjects still to check. Odoo's badge has no text of its own to show on hover.
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class ReadinessBadgeField extends Component {
    static template = "ems.ReadinessBadgeField";
    static props = { ...standardFieldProps };

    get value() {
        return this.props.record.data[this.props.name];
    }

    get label() {
        const selection = this.props.record.fields[this.props.name].selection;
        return (selection.find(([value]) => value === this.value) || [])[1];
    }

    get missing() {
        return this.props.record.data.board_missing || "";
    }
}

registry.category("fields").add("ems_readiness_badge", {
    component: ReadinessBadgeField,
    supportedTypes: ["selection"],
    fieldDependencies: [{ name: "board_missing", type: "text" }],
});
