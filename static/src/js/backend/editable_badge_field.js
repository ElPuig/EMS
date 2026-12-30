/** @odoo-module **/

// A selection shown as a coloured label and chosen from a dropdown while its row is being edited
// (issue #889). Odoo's own badge can never be edited, not even in the row of an editable list.
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { BadgeField, badgeField } from "@web/views/fields/badge/badge_field";
import { SelectionField } from "@web/views/fields/selection/selection_field";

export class EditableBadgeField extends Component {
    static template = "ems.EditableBadgeField";
    static components = { BadgeField, SelectionField };
    static props = { ...BadgeField.props, required: { type: Boolean, optional: true } };

    get badgeProps() {
        const { required, ...props } = this.props;
        return props;
    }

    get selectionProps() {
        const { decorations, ...props } = this.props;
        return props;
    }
}

registry.category("fields").add("ems_editable_badge", {
    ...badgeField,
    component: EditableBadgeField,
    supportedTypes: ["selection"],
    extractProps: (fieldInfo, dynamicInfo) => ({
        ...badgeField.extractProps(fieldInfo),
        required: dynamicInfo.required,
    }),
});
