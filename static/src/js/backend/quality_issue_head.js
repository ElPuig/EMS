/** @odoo-module **/

// The band at the top of a quality record's form (issue #889): the same one its card has
// (views/quality/issue/kanban.xml), code and type on the type's pastel. A widget because a form's arch,
// unlike a kanban's, cannot give an element a class that depends on a value.
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class QualityIssueHeadField extends Component {
    static template = "ems.QualityIssueHeadField";
    static props = { ...standardFieldProps };

    get type() {
        return this.props.record.data[this.props.name];
    }

    get code() {
        return this.props.record.data.code;
    }

    /** The label of a selection field, empty when it has no value or the form does not load it. */
    label(name) {
        const { data, fields } = this.props.record;
        return (data[name] && fields[name].selection.find(([value]) => value === data[name])?.[1]) || "";
    }
}

registry.category("fields").add("ems_quality_issue_head", {
    component: QualityIssueHeadField,
    supportedTypes: ["selection"],
    fieldDependencies: [{ name: "code", type: "char" }],
});
