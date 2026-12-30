/** @odoo-module **/

import { Component, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * A computed, read-only Html field whose table has rows to unfold (issue #924): a button with
 * `data-unfold` shows or hides the row after its own, one with `data-unfold-all` every such row.
 * Bootstrap's collapse was ruled out: with some rows open, its "all" button flips each one instead
 * of opening them.
 */
export class EmsUnfoldableHtmlField extends Component {
    static template = xml`<div t-on-click="onClick" t-out="props.record.data[props.name] or ''"/>`;
    static props = { ...standardFieldProps };

    onClick(ev) {
        const button = ev.target.closest("[data-unfold], [data-unfold-all]");
        if (!button) {
            return;
        }
        const root = ev.currentTarget;
        const isUnfolded = (item) => item.getAttribute("aria-expanded") === "true";
        const unfold = !isUnfolded(button);
        const rows = [...root.querySelectorAll("[data-unfold]")];
        for (const item of "unfold" in button.dataset ? [button] : rows) {
            item.setAttribute("aria-expanded", unfold);
            item.closest("tr").nextElementSibling.classList.toggle("d-none", !unfold);
        }
        root.querySelector("[data-unfold-all]")?.setAttribute("aria-expanded", rows.every(isUnfolded));
    }
}

registry.category("fields").add("ems_unfoldable_html", {
    component: EmsUnfoldableHtmlField,
    supportedTypes: ["html"],
});
