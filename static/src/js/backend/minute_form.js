/** @odoo-module **/

import { onMounted, onWillUnmount, useExternalListener } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { getFieldsSpec } from "@web/model/relational_model/utils";
import { formView } from "@web/views/form/form_view";
import { EmsCanEditFormController } from "./can_edit_form";

// How often the form looks whether there is something to save, how long the writer must have
// been still for it to save (so it never cuts in between two keystrokes), and the least time
// between two saves.
const TICK = 4000;
const IDLE = 2500;
const BETWEEN_SAVES = 12000;

// While attendance is taken at the kiosk, the server writes every tag passed into the minute's
// lists (issue #1059): the form reads them again this often, and nothing else of the minute.
const KIOSK_LISTS = ["attendee_ids", "absentee_ids", "absence_notes"];
const KIOSK_REFRESH = 15000;

// What the writer is typing in, as something that survives the form being redrawn: its position
// among the form's text boxes (the same after a save, which adds or removes none) and the caret's
// offset in its text.
const TEXT_BOXES = ".odoo-editor-editable, input:not([type='hidden']), textarea";

function rememberCaret(root) {
    const active = document.activeElement;
    const box = active && active.closest && active.closest(TEXT_BOXES);
    if (!box || !root.contains(box)) {
        return null;
    }
    const index = [...root.querySelectorAll(TEXT_BOXES)].indexOf(box);
    if (!box.isContentEditable) {
        return { index, offset: box.selectionEnd };
    }
    const selection = document.getSelection();
    if (!selection.rangeCount) {
        return { index, offset: null };
    }
    const before = selection.getRangeAt(0).cloneRange();
    before.selectNodeContents(box);
    const range = selection.getRangeAt(0);
    before.setEnd(range.endContainer, range.endOffset);
    return { index, offset: before.toString().length };
}

function restoreCaret(root, caret) {
    const box = root.querySelectorAll(TEXT_BOXES)[caret.index];
    if (!box || box.contains(document.activeElement)) {
        return;
    }
    box.focus();
    if (!box.isContentEditable) {
        const offset = caret.offset ?? box.value.length;
        box.setSelectionRange(offset, offset);
        return;
    }
    // The text node holding the offset, or the end of the text when it no longer has that many characters.
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
    let left = caret.offset ?? Infinity;
    let node = walker.nextNode();
    let last = null;
    while (node && left > node.length) {
        left -= node.length;
        last = node;
        node = walker.nextNode();
    }
    const range = document.createRange();
    if (node) {
        range.setStart(node, left);
    } else if (last) {
        range.setStart(last, last.length);
    } else {
        range.selectNodeContents(box);
        range.collapse(false);
    }
    range.collapse(true);
    const selection = document.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
}

/** Whether the changes add lines to a one2many: those need the save to reload, for their ids. */
function addsLines(changes) {
    return Object.values(changes).some(
        (value) => Array.isArray(value) && value.some((command) => Array.isArray(command) && command[0] === 0)
    );
}

// A minute is written live, during the meeting, often on a laptop on its battery. Odoo saves a
// form when the user leaves it, not while they stay on it writing - an hour of meeting would
// hang on one click. This form saves by itself, in the pauses of whoever is writing.
export class EmsMinuteFormController extends EmsCanEditFormController {
    setup() {
        super.setup();
        this.lastInput = 0;
        this.lastAutosave = 0;
        this.autosaving = false;
        const noteInput = () => {
            this.lastInput = Date.now();
        };
        useExternalListener(window, "keydown", noteInput, { capture: true });
        useExternalListener(window, "pointerdown", noteInput, { capture: true });
        this.lastKioskRefresh = Date.now();
        this.refreshingKioskLists = false;
        let timer;
        onMounted(() => {
            // One after the other: the lists are read once the save of this tick, if any, is over.
            timer = browser.setInterval(async () => {
                await this.autosave();
                await this.refreshKioskLists();
            }, TICK);
        });
        onWillUnmount(() => browser.clearInterval(timer));
    }

    async autosave() {
        const record = this.model.root;
        const now = Date.now();
        // Not a minute that was never saved (saving it issues its code: that is the writer's
        // call), not while a dialog is open, and not while the writer is at it.
        if (this.autosaving || record.isNew || !record.isInEdition || now - this.lastInput < IDLE || now - this.lastAutosave < BETWEEN_SAVES
                || document.querySelector(".modal.show, .o_dialog")) {
            return;
        }
        this.autosaving = true;
        // Null while nothing was attempted, then whether it was written.
        let saved = null;
        try {
            // isDirty() also collects what is still only in an editor, so nothing typed is missed.
            if ((await record.isDirty()) && record._checkValidity({ silent: true })) {
                this.lastAutosave = Date.now();
                saved = false;
                this.onAutosaveStatus("saving");
                // Saving must not take the cursor out of the text being written (issue #755). When
                // only existing lines changed the form is not reloaded, so nothing is redrawn; new
                // lines need the reload for their ids, and the cursor is put back where it was.
                if (!addsLines(record._getChanges())) {
                    saved = await record.save({ reload: false, onError: () => {} });
                } else {
                    const root = this.rootRef.el;
                    const caret = root && rememberCaret(root);
                    saved = await record.save({ onError: () => {} });
                    if (caret) {
                        // After the redraw the save causes, which happens on the next frame.
                        await new Promise((resolve) => browser.requestAnimationFrame(() => browser.setTimeout(resolve)));
                        restoreCaret(root, caret);
                    }
                }
            }
        } catch {
            // A failed attempt is not the writer's problem to dismiss every few seconds: what they
            // wrote is still on screen, and the next pause tries again.
        } finally {
            this.autosaving = false;
            if (saved !== null) {
                this.onAutosaveStatus(saved ? "saved" : "failed");
            }
        }
    }

    /** Whether the lists follow the kiosk now: a meeting being held, attendance taken with the tag, its session open. */
    followsKiosk(record) {
        const data = record.data;
        return !record.isNew && data.state === "meeting" && data.attendance_mode === "nfc" && data.presence_state === "open"
            && KIOSK_LISTS.every((fieldName) => fieldName in record.activeFields);
    }

    // The lists are read-only with the tag, so whoever writes the minute never has changes of
    // their own in them: the values read replace the ones on screen as the server's own, the
    // record is not marked as modified, and the field being written in is not redrawn (#755).
    async refreshKioskLists() {
        const record = this.model.root;
        if (this.refreshingKioskLists || this.autosaving || Date.now() - this.lastKioskRefresh < KIOSK_REFRESH
                || document.hidden || !this.followsKiosk(record)) {
            return;
        }
        this.refreshingKioskLists = true;
        this.lastKioskRefresh = Date.now();
        try {
            const activeFields = Object.fromEntries(KIOSK_LISTS.map((fieldName) => [fieldName, record.activeFields[fieldName]]));
            const specification = getFieldsSpec(activeFields, record.fields, record.evalContext);
            // In the model's queue, so it never lands in the middle of a save.
            await this.model.mutex.exec(async () => {
                const [values] = await this.model.orm.silent.webRead(record.resModel, [record.resId], {
                    specification,
                    context: record.context,
                });
                // Not if the form moved to another minute meanwhile (the pager) or the session closed.
                const root = this.model.root;
                if (values && root.resId === record.resId && this.followsKiosk(root)) {
                    root._applyValues(values);
                }
            });
        } catch {
            // Like the automatic save: a missed reading (the connection dropped) is not the
            // writer's problem, the next one tries again.
        } finally {
            this.refreshingKioskLists = false;
        }
    }

    // How the automatic save goes ("saving", "saved", "failed"), for a screen that shows it: the
    // minute's own page does not, the board's group step does.
    onAutosaveStatus() {}
}

registry.category("views").add("ems_minute_form", { ...formView, Controller: EmsMinuteFormController });
