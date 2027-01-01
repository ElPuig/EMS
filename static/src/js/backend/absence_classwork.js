/** @odoo-module **/

import { Component, onWillUpdateProps, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useAutoresize } from "@web/core/utils/autoresize";
import { useBus } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// The classwork of an absence (issue #598): a text for all the groups and, if the teacher wants, one
// for some of the groups and modules the absence affects. It is optional, but a guard teacher without
// it does not know what to do with the students: whoever leaves a group with neither is asked once, and
// may go on. Shared by the absence request and the detected absence, whose fields are named differently.

const rowName = (row) => [row.group, row.module].filter(Boolean).join(" · ");
const isBlank = (text) => !(text || "").trim();

// The groups with some class still to come and neither a text of their own nor the one for all. None
// for non-teaching staff or hours without lessons: nothing to ask then.
export function groupsWithoutClasswork(data, { general, rows, texts }) {
    if (!isBlank(data[general])) {
        return [];
    }
    return (data[rows]?.rows || [])
        .filter((row) => row.to_come && isBlank(data[texts]?.[row.key]))
        .map(rowName);
}

// Going back to fill it in is the highlighted button, the one that has the focus: going on without
// classwork takes a deliberate click. Hence 'dismiss': closing the dialog must not count as the second one.
export function missingClassworkProps(missing, goOnLabel, { goOn, goBack = () => {} }) {
    return {
        title: _t("There are groups without classwork"),
        body: _t(
            "The guard teachers will not know what to do with the students of:\n\n%(groups)s\n\nYou can write a text for all the groups or one for each. Do you want to go on without it anyway?",
            { groups: missing.map((name) => `•  ${name}`).join("\n") }
        ),
        confirmLabel: _t("Fill in the classwork"),
        confirm: goBack,
        cancelLabel: goOnLabel,
        cancel: goOn,
        dismiss: goBack,
    };
}

// For a form controller's onWillSaveRecord: false stops the save. Asked for a new record, or when its
// dates changed; never again for any other edit.
export function askClassworkOnSave(dialog, record, changes, { dates, ...fields }) {
    const asks = record.isNew || dates.some((name) => name in changes);
    const missing = asks ? groupsWithoutClasswork(record.data, fields) : [];
    if (!missing.length) {
        return true;
    }
    return new Promise((resolve) => {
        dialog.add(
            ConfirmationDialog,
            missingClassworkProps(missing, _t("Save without classwork"), {
                goOn: () => resolve(true),
                goBack: () => resolve(false),
            }),
            { onClose: () => resolve(false) }
        );
    });
}

// The text of one group. Kept while it is typed and handed over like Odoo's own text field: on leaving
// it, and whenever the form needs what is still being typed (sending, saving, closing the tab).
class ClassworkText extends Component {
    static template = "ems.AbsenceClassworkText";
    static props = { value: String, label: String, placeholder: String, bus: Object, commit: Function };

    setup() {
        this.textarea = useRef("textarea");
        this.dirty = false;
        useAutoresize(this.textarea, { minimumHeight: 32 });
        useEffect(() => {
            if (!this.dirty && this.textarea.el.value !== this.props.value) {
                this.textarea.el.value = this.props.value;
            }
        });
        useBus(this.props.bus, "NEED_LOCAL_CHANGES", (ev) => ev.detail.proms.push(this.commit()));
        useBus(this.props.bus, "WILL_SAVE_URGENTLY", () => this.commit());
    }

    onInput() {
        this.dirty = true;
        this.props.bus.trigger("FIELD_IS_DIRTY", true);
    }

    async commit() {
        if (this.dirty) {
            this.dirty = false;
            await this.props.commit(this.textarea.el.value);
        }
    }
}

// The table of the groups and modules the absence affects. Its rows come from the timetable and the
// dates, on the server; the texts are this field, apart from them, so a change of the dates never
// touches them: the one of a group no longer affected stays at the end of the table, marked as not in
// use.
export class AbsenceClassworkField extends Component {
    static template = "ems.AbsenceClassworkField";
    static components = { ClassworkText };
    static props = { ...standardFieldProps, general: String, rows: String };

    setup() {
        // null: as the length of the absence says (see isOpen) until the user folds or unfolds it.
        this.state = useState({ open: null });
        this.pending = {};
        onWillUpdateProps((props) => {
            if (props.record.id !== this.props.record.id) {
                this.state.open = null;
                this.pending = {};
            }
        });
    }

    get data() {
        return this.props.record.data;
    }

    get isLong() {
        return Boolean(this.data[this.props.rows]?.long);
    }

    get isOpen() {
        return this.state.open ?? !this.isLong;
    }

    get rows() {
        const rows = this.data[this.props.rows]?.rows || [];
        return [
            ...rows.filter((row) => row.affected),
            ...rows.filter((row) => !row.affected && this.text(row)),
        ];
    }

    get affectedLabel() {
        return _t("(%s affected)", this.rows.filter((row) => row.affected).length);
    }

    get ownCount() {
        return this.rows.filter((row) => row.affected && !isBlank(this.text(row))).length;
    }

    get missing() {
        const { name, general, rows, record, readonly } = this.props;
        return readonly || !record.resId ? "" : groupsWithoutClasswork(this.data, { general, rows, texts: name }).join(", ");
    }

    get placeholder() {
        return isBlank(this.data[this.props.general]) ? _t("Optional") : _t("The text for all the groups");
    }

    label(row) {
        return rowName(row);
    }

    text(row) {
        return this.data[this.props.name]?.[row.key] || "";
    }

    toggle() {
        this.state.open = !this.isOpen;
    }

    // Two texts handed over at once must not overwrite each other: each update carries those still on
    // their way to the record, and no longer: what is discarded afterwards must not come back.
    async commit(row, text) {
        this.pending[row.key] = text;
        const { record, name } = this.props;
        await record.update({ [name]: { ...(record.data[name] || {}), ...this.pending } });
        if (this.pending[row.key] === text) {
            delete this.pending[row.key];
        }
        record.model.bus.trigger("FIELD_IS_DIRTY", false);
    }
}

registry.category("fields").add("ems_absence_classwork", {
    component: AbsenceClassworkField,
    supportedTypes: ["json"],
    extractProps: ({ options }) => ({ general: options.general, rows: options.rows }),
});
