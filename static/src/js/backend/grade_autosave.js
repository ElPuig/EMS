/** @odoo-module **/

// Saving the grades typed in a grid on its own (issue #958): a moment after the last change, and at
// once when the screen is left. Shared by the session's grid (grade_matrix_field) and the tutors'
// view (grade_tutor_matrix).
import { onWillUnmount, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";

const DELAY = 1200;

// `save` writes what is pending and leaves `dirty` false when it could; `isTyping` holds the save
// back while a grade is still being typed.
// `status`: the caller's own { value }, when it is shown outside the grid.
export function useGradeAutosave({ dirty, save, isTyping, status: shared }) {
    const status = useState(shared || { value: "idle" }); // idle, pending, saving, saved, failed
    status.value = "idle";
    let timer = null;
    let running = null;
    let changed = false; // something typed since the running save started

    const schedule = () => {
        clearTimeout(timer);
        timer = setTimeout(() => (isTyping() ? schedule() : flush()), DELAY);
    };
    const touch = () => {
        dirty.value = true;
        changed = true;
        status.value = running ? "saving" : "pending";
        schedule();
    };
    const run = async () => {
        changed = false;
        status.value = "saving";
        try {
            await save();
        } finally {
            // Still dirty and nothing new: the server refused it, or a conflict was not overwritten.
            status.value = !dirty.value ? "saved" : changed ? "pending" : "failed";
        }
    };
    // Saves now; resolves once what was typed so far has been written (or could not be).
    const flush = () => {
        clearTimeout(timer);
        if (running) {
            return running.then(() => (changed ? flush() : undefined));
        }
        if (!dirty.value) {
            return Promise.resolve();
        }
        running = run().finally(() => {
            running = null;
            if (changed && dirty.value) {
                schedule();
            }
        });
        return running;
    };
    onWillUnmount(() => clearTimeout(timer));
    return { status, touch, flush };
}

// For the leave hooks: false keeps the user on the screen. Only when something could not be saved is
// there anything to ask.
export async function saveBeforeLeaving(autosave, dirty, dialog) {
    await autosave.flush();
    if (!dirty.value) {
        return true;
    }
    const discard = await new Promise((resolve) => {
        dialog.add(
            ConfirmationDialog,
            {
                title: _t("Unapplied grade changes"),
                body: _t("You have grade changes that have not been applied. If you leave now they will be lost."),
                confirmLabel: _t("Leave and discard"),
                confirm: () => resolve(true),
                cancelLabel: _t("Stay"),
                cancel: () => resolve(false),
            },
            { onClose: () => resolve(false) }
        );
    });
    if (discard) {
        dirty.value = false;
    }
    return discard;
}

// What was typed while the save was running stays on the screen: `sent` is the buffer as it was
// written, `current` the buffer now and `fresh` the one just read back. True if anything was kept.
export function keepTypedSince(sent, current, fresh) {
    let kept = false;
    for (const kind of Object.keys(sent)) {
        for (const [id, value] of Object.entries(current[kind] || {})) {
            const before = sent[kind][id];
            if (before === undefined || fresh[kind]?.[id] === undefined) {
                continue;
            }
            if (Array.isArray(value)) {
                if (value.join() !== before.join()) {
                    fresh[kind][id] = [...value];
                    kept = true;
                }
                continue;
            }
            for (const [field, typed] of Object.entries(value)) {
                if (typed !== before[field]) {
                    fresh[kind][id][field] = typed;
                    kept = true;
                }
            }
        }
    }
    return kept;
}
