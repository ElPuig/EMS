/** @odoo-module **/

// A link in a form that scrolls to the block named in its `target` attribute: the banner asking for
// the evaluation analysis sits at the top, the fields below the grades (issue #917). Odoo has no view
// element that scrolls within a form (its widgets and buttons run actions or follow URLs).
import { Component, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { _t } from "@web/core/l10n/translation";

export class ScrollTo extends Component {
    static template = xml`<button type="button" class="btn btn-sm btn-danger o_ems_scroll_to" t-on-click="onClick"><t t-esc="label"/></button>`;
    static props = { ...standardWidgetProps, target: String };

    setup() {
        this.label = _t("Write it now");
    }

    onClick(ev) {
        const form = ev.target.closest(".o_form_view");
        const block = form && form.querySelector(`[name="${this.props.target}"]`);
        if (block) {
            block.scrollIntoView({ behavior: "smooth", block: "start" });
            block.querySelector("textarea")?.focus({ preventScroll: true });
        }
    }
}

registry.category("view_widgets").add("ems_scroll_to", {
    component: ScrollTo,
    extractProps: ({ attrs }) => ({ target: attrs.target }),
});
