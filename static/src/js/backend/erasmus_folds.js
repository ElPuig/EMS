/** @odoo-module **/

import { useEffect, useRef } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { FormRenderer } from "@web/views/form/form_renderer";

// Issue #1065 - the folded blocks of an Erasmus+ form (<details>) that have to open by themselves:
// the one of a field the save refuses (Odoo only says which fields are missing), and, once per
// record, the one carrying .o_ems_fold_open (a draft call's configuration, what comes now). A view
// cannot set a <details> open by the record's values, and Odoo has no folding block of its own.
patch(FormRenderer.prototype, {
    setup() {
        super.setup();
        this.emsRoot = useRef("compiled_view_root");
        // A refused save only re-renders the fields, not this renderer: watch the form's DOM.
        useEffect(
            (root) => {
                if (!root?.closest(".o_ems_erasmus_path")) {
                    return;
                }
                const observer = new MutationObserver(() => this.emsOpenFolds(root));
                observer.observe(root, { subtree: true, childList: true, attributeFilter: ["class"] });
                this.emsOpenFolds(root);
                return () => observer.disconnect();
            },
            () => [this.emsRoot.el]
        );
    },

    emsOpenFolds(form) {
        for (const invalid of form.querySelectorAll("details .o_field_invalid")) {
            for (let fold = invalid.closest("details"); fold; fold = fold.parentElement.closest("details")) {
                fold.open = true;
            }
        }
        const record = String(this.props.record.resId);
        for (const fold of form.querySelectorAll("details.o_ems_path_fold")) {
            const marked = fold.querySelector(":scope > .o_ems_fold_open");
            if (marked && fold.dataset.emsOpened !== record) {
                fold.open = true;
                fold.dataset.emsOpened = record;
            } else if (!marked && fold.dataset.emsOpened) {
                fold.open = false;
                delete fold.dataset.emsOpened;
            }
        }
    },
});
