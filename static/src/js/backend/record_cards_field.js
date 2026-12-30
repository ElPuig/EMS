/** @odoo-module **/

import { Component } from "@odoo/owl";
import { makeContext } from "@web/core/context";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { Field } from "@web/views/fields/field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// <Field> makes every field of a one2many line read-only unless the line is the one "being
// edited", which is how the rows of a list work: one at a time. In a card every field of every
// line is open at once, so this one only follows the field's own readonly, as a form does.
export class EmsOpenField extends Field {
    get fieldComponentProps() {
        const props = super.fieldComponentProps;
        let readonly = this.props.readonly || false;
        if (this.props.fieldInfo) {
            readonly = readonly || evaluateBooleanExpr(this.props.fieldInfo.readonly, this.props.record.evalContextWithVirtualIds);
        }
        return { ...props, readonly };
    }
}

// A one2many shown as cards, one per line: a short header with the brief facts (a code, a date,
// who is responsible) and, underneath, the texts at full width. For lines whose point is what
// they say - an agreement, what a meeting said about it - a list gives the text one narrow
// column among many.
//
// The embedded <list> in the arch declares the lines' fields, each with the widget and attributes
// it would have in a list; the options say where each goes: header_fields, body_fields, can_add,
// can_delete. With slot_field, a selection of the line, there is at most one card for each value listed
// in the context's ems_card_slots, in that order, and a button to add each one missing. With hide_empty, whoever only reads the cards does not see the facts left blank.
export class EmsRecordCardsField extends Component {
    static template = "ems.RecordCardsField";
    static components = { EmsOpenField };
    static props = {
        ...standardFieldProps,
        headerFields: { type: Array },
        bodyFields: { type: Array },
        canAdd: { type: Boolean, optional: true },
        canDelete: { type: Boolean, optional: true },
        hideEmpty: { type: Boolean, optional: true },
        slotField: { type: String, optional: true },
        context: { type: Object, optional: true },
        subFieldNodes: { type: Object, optional: true },
    };

    get list() {
        return this.props.record.data[this.props.name];
    }

    get slots() {
        return (this.props.slotField && this.props.context.ems_card_slots) || [];
    }

    get lines() {
        const { slotField } = this.props;
        const position = (line) => this.slots.indexOf(line.data[slotField]);
        return slotField ? [...this.list.records].sort((a, b) => position(a) - position(b)) : this.list.records;
    }

    /** The buttons to add a card: one, or one for each slot still empty. */
    get addButtons() {
        const { slotField } = this.props;
        if (!slotField) {
            return [{ key: "add", label: _t("Add"), context: {} }];
        }
        const taken = this.list.records.map((line) => line.data[slotField]);
        const labels = Object.fromEntries(this.list.fields[slotField].selection);
        return this.slots
            .filter((slot) => !taken.includes(slot))
            .map((slot) => ({ key: slot, label: labels[slot], context: { [`default_${slotField}`]: slot } }));
    }

    get deleteLabel() {
        return _t("Remove");
    }

    fieldInfo(fieldName) {
        return Object.values(this.props.subFieldNodes || {}).find((node) => node.name === fieldName);
    }

    label(fieldName) {
        const info = this.fieldInfo(fieldName);
        return (info && info.string) || this.list.fields[fieldName].string;
    }

    isShown(line, fieldName) {
        if (!this.props.hideEmpty || !this.props.readonly) {
            return true;
        }
        const value = line.data[fieldName];
        return Boolean(value && value.records ? value.count : value);
    }

    async add(context) {
        await this.list.addNewRecord({ position: "bottom", context: makeContext([this.props.context, context]) });
    }

    remove(line) {
        this.list.delete(line);
    }
}

export const emsRecordCardsField = {
    component: EmsRecordCardsField,
    supportedTypes: ["one2many"],
    useSubView: true,
    extractProps: ({ options, views }, dynamicInfo) => ({
        headerFields: options.header_fields || [],
        bodyFields: options.body_fields || [],
        canAdd: Boolean(options.can_add),
        canDelete: Boolean(options.can_delete),
        hideEmpty: Boolean(options.hide_empty),
        slotField: options.slot_field,
        context: dynamicInfo.context,
        subFieldNodes: (views && views.list && views.list.fieldNodes) || {},
    }),
};

registry.category("fields").add("ems_record_cards", emsRecordCardsField);
