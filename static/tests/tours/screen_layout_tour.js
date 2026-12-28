/** @odoo-module **/

import { registry } from "@web/core/registry";

// What the style sheet must leave usable: columns laid out by Odoo, long texts on several lines,
// and a contact's values readable.
registry.category("web_tour.tours").add("ems_screen_layout", {
    test: true,
    url: "/odoo/action-ems.action_provider_kanban?view_type=list",
    steps: () => [
        {
            content: "A long text wraps without pushing the other columns out of the screen",
            trigger: ".o_data_row:contains('Long provider') .o_data_cell[name='complete_name'] .o_ems_cell_text",
            run() {
                const table = this.anchor.closest("table");
                const lineHeight = parseFloat(getComputedStyle(this.anchor).lineHeight);
                const lines = Math.round(this.anchor.getBoundingClientRect().height / lineHeight);
                if (lines < 2 || lines > 3) {
                    throw new Error(`The long text takes ${lines} lines`);
                }
                if (table.scrollWidth > table.parentElement.clientWidth + 1) {
                    throw new Error("The list is wider than the screen");
                }
                if (getComputedStyle(table).tableLayout !== "fixed") {
                    throw new Error("The columns can't be resized");
                }
            },
        },
        {
            trigger: ".o_data_row:contains('Long provider') .o_data_cell[name='complete_name']",
            run: "click",
        },
        {
            content: "The provider's data is not squeezed",
            trigger: ".o_form_view .o_field_widget[name='email'] input",
            run() {
                if (this.anchor.scrollWidth > this.anchor.clientWidth) {
                    throw new Error("The email is cut");
                }
                const label = document.querySelector(".o_form_view .o_address_type");
                if (label.getBoundingClientRect().height > 40) {
                    throw new Error("The address label is broken into several lines");
                }
            },
        },
    ],
});
