/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

/**
 * Issue #1066: the Erasmus+ application form counts the files chosen and the link pasted before
 * they are sent, so a student never has to save a draft first: the file's name, how many required
 * documents are done, what is still missing and the send button. The server renders the same state
 * and checks it again (action_submit); without this script the button simply works.
 */
publicWidget.registry.EmsErasmusApplicationForm = publicWidget.Widget.extend({
    selector: ".o_ems_erasmus_form[data-ems-missing-one]",
    events: {
        "change input": "_update",
        "input input[type='url']": "_update",
    },

    start() {
        this.el.classList.add("o_ems_ep_js");
        this._update();
        return this._super(...arguments);
    },

    destroy() {
        this.el.classList.remove("o_ems_ep_js");
        this._super(...arguments);
    },

    _update() {
        const missing = [];
        let done = 0;
        for (const item of this.el.querySelectorAll("[data-ems-when]")) {
            const names = [...item.querySelectorAll("input[type='file']")].flatMap((input) =>
                [...input.files].map((file) => file.name)
            );
            const link = item.querySelector("input[type='url']");
            const chosen = names.length > 0 || Boolean(link && link.value.trim() && link.checkValidity());
            const shown = item.querySelector(".o_ems_ep_chosen");
            if (shown) {
                shown.textContent = names.join(", ");
            }
            const when = item.dataset.emsWhen;
            if (when === "always" && (chosen || item.dataset.emsDone)) {
                done++;
            }
            if (this._isAsked(when) && !chosen && !item.dataset.emsHasFile) {
                missing.push(item.dataset.emsLabel);
            }
        }
        const count = this.el.querySelector(".o_ems_ep_done_count");
        if (count) {
            count.textContent = done;
        }
        const status = this.el.querySelector(".o_ems_ep_missing");
        if (status) {
            status.textContent = this._missingText(missing);
        }
        const send = this.el.querySelector(".o_ems_erasmus_submit");
        if (send) {
            send.disabled = missing.length > 0;
        }
    },

    /** A document asked for only with an answer: the fewer opportunities "Yes", or a language level. */
    _isAsked(when) {
        if (when === "fewer") {
            return Boolean(this.el.querySelector("#fewer_opportunities:checked"));
        }
        if (when === "language") {
            const level = this.el.querySelector("input[name='declared_language_level']:checked");
            return Boolean(level && level.value !== "none");
        }
        return true;
    },

    /** The server's own sentences (the form's data attributes), so they are translated there. */
    _missingText(labels) {
        if (!labels.length) {
            return "";
        }
        const { emsMissingOne, emsMissingMany, emsMissingAnd } = this.el.dataset;
        if (labels.length === 1) {
            return emsMissingOne.replace("%s", labels[0]);
        }
        const joined = emsMissingAnd
            .replace("%(most)s", labels.slice(0, -1).join(", "))
            .replace("%(last)s", labels[labels.length - 1]);
        return emsMissingMany.replace("%s", joined);
    },
});
