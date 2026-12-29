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

// Cards: the photo's room only on cards with a photo, and no empty half on a teacher's.
registry.category("web_tour.tours").add("ems_screen_layout_cards", {
    test: true,
    url: "/odoo/action-ems.action_employee_kanban",
    steps: () => [
        {
            content: "A teacher's card is as tall as the photo, not more",
            trigger: ".o_kanban_record:contains('0000 Layout teacher') .o_kanban_aside_full",
            run() {
                const card = this.anchor.closest(".o_kanban_record").getBoundingClientRect().height;
                if (card > 190) {
                    throw new Error(`The teacher's card is ${card}px tall`);
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("ems_screen_layout_plain_cards", {
    test: true,
    url: "/odoo/action-hr.hr_department_kanban_action",
    steps: () => [
        {
            content: "A card without a photo doesn't keep its room",
            trigger: ".o_kanban_record:not(.o_kanban_ghost):not(:has(.o_kanban_aside_full))",
            run() {
                if (getComputedStyle(this.anchor).minHeight === "158px") {
                    throw new Error("The card keeps the room of a photo");
                }
            },
        },
    ],
});
