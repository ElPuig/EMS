/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

// The classwork of an absence is optional (issue #598), but a guard teacher without it does not know
// what to do with the students: whoever leaves it empty is asked once, and may go on. Shared by the
// absence request and the detected absence, whose fields are named differently.

export function classworkMissing(data, text, classes) {
    // No class left without its teacher (non-teaching staff, hours without lessons): nothing to ask.
    return Boolean(data[classes]) && !(data[text] || "").trim();
}

export function emptyClassworkProps(confirmLabel) {
    return {
        title: _t("The classwork is empty"),
        body: _t(
            "The guard teachers will not know what to do with the students. Please consider filling in the classwork field. Do you want to keep it empty and go on anyway?"
        ),
        confirmLabel,
        cancelLabel: _t("Fill in the classwork"),
    };
}

// For a form controller's onWillSaveRecord: false stops the save. Asked for a new record, or when its
// dates changed; never again for any other edit.
export function askClassworkOnSave(dialog, record, changes, { text, classes, dates }) {
    const asks = record.isNew || dates.some((name) => name in changes);
    if (!asks || !classworkMissing(record.data, text, classes)) {
        return true;
    }
    return new Promise((resolve) => {
        dialog.add(
            ConfirmationDialog,
            {
                ...emptyClassworkProps(_t("Save without classwork")),
                confirm: () => resolve(true),
                cancel: () => resolve(false),
            },
            { onClose: () => resolve(false) }
        );
    });
}
