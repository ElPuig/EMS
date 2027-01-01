/** @odoo-module **/

// An integer rated on a scale (issue #889): a dropdown with the values from 1 to the option `max`,
// blank while it is 0, not rated. Odoo's own dropdown takes selections and many2ones only, and as a
// selection the factors of a rating could not be multiplied or sorted.
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class ScaleField extends Component {
    static template = "ems.ScaleField";
    static props = { ...standardFieldProps, max: { type: Number, optional: true } };
    static defaultProps = { max: 10 };

    get value() {
        return this.props.record.data[this.props.name];
    }

    get values() {
        return Array.from({ length: this.props.max }, (_item, index) => index + 1);
    }

    onChange(ev) {
        this.props.record.update({ [this.props.name]: Number(ev.target.value) });
    }
}

registry.category("fields").add("ems_scale", {
    component: ScaleField,
    supportedTypes: ["integer"],
    extractProps: ({ options }) => ({ max: options.max }),
});
