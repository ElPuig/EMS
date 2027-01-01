/** @odoo-module **/

import { registry } from "@web/core/registry";

const chatterLoaded = {
    trigger: ".o_form_view .o-mail-Chatter .o-mail-Message",
    content: "The enrollment opens, with its messages",
};

// Issue #544: the student's tutor reads the enrollment, not what was billed.
registry.category("web_tour.tours").add("ems_enrollment_invoice_hidden", {
    steps: () => [
        chatterLoaded,
        {
            trigger: ".o_form_view:not(:has(button[name='action_view_invoice']))",
            content: "No way to the invoices",
        },
        {
            trigger: ".o-mail-Chatter:not(:has(.o-mail-Message:contains('Payment received')))",
            content: "Nor the payment notice",
        },
    ],
});

registry.category("web_tour.tours").add("ems_enrollment_invoice_visible", {
    steps: () => [
        chatterLoaded,
        {
            trigger: ".o-mail-Chatter .o-mail-Message:contains('Payment received')",
            content: "The payment notice is there",
        },
        {
            trigger: ".o_form_view button[name='action_view_invoice']:contains('Invoices')",
            content: "And so are the invoices",
        },
    ],
});

// Nor what it costs, and the lines are added as always, by hand or from the catalog.
registry.category("web_tour.tours").add("ems_enrollment_price_hidden", {
    steps: () => [
        {
            trigger: ".o_field_widget[name='order_line']:not(:has(.o_data_row:contains('Fee 544'))) .o_data_row:contains('Module 544')",
            content: "The draft enrollment opens with its module, and without the line of the fee",
        },
        {
            trigger: ".o_form_view:not(:has([name='price_unit'], [name='price_subtotal'], [name='tax_id'], [name='tax_totals']))",
            content: "Without prices, taxes or totals",
        },
        {
            trigger: ".o_field_widget[name='order_line'] .o_field_x2many_list_row_add a:contains('Add a product')",
            content: "Add a line",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='order_line'] .o_selected_row .o_field_widget[name^='product_'] input",
            content: "Look for another module",
            run: "edit Extra 544",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Extra 544')",
            content: "Choose it",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='order_line'] .o_selected_row .o_external_button",
            content: "It is taken by the line",
        },
        {
            trigger: ".o_field_widget[name='order_line'] th:contains('Enrollment Item')",
            content: "Leave the line",
            // A click that lands while the product is still filling the line is lost, and nothing on the
            // screen tells when it is done.
            async run(helpers) {
                const isEdited = () => document.querySelector(".o_field_widget[name='order_line'] .o_selected_row");
                for (let attempt = 0; attempt < 40 && isEdited(); attempt++) {
                    await helpers.click();
                    await new Promise((resolve) => setTimeout(resolve, 200));
                }
            },
        },
        {
            trigger: ".o_field_widget[name='order_line']:not(:has(.o_selected_row)) .o_data_row:contains('Extra 544')",
            content: "The line is finished",
        },
        { trigger: ".o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved" },
        {
            trigger: ".o_field_widget[name='order_line'] .o_data_row:contains('Extra 544')",
            content: "With the new line",
        },
        {
            trigger: ".o_field_widget[name='order_line'] button[name='action_add_from_catalog']",
            content: "Open the catalog",
            run: "click",
        },
        {
            trigger: ".o_kanban_renderer:has(.o_kanban_record button:contains('Add')):not(:has(.o_product_catalog_price))",
            content: "The products come without their price",
        },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No client-side error" },
    ],
});

registry.category("web_tour.tours").add("ems_enrollment_price_visible", {
    steps: () => [
        {
            trigger: ".o_field_widget[name='order_line'] .o_data_row:contains('Fee 544') [name='price_subtotal']:contains('100.00')",
            content: "The price of the line",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='tax_totals']:contains('100.00')",
            content: "And the total of the enrollment",
        },
    ],
});

registry.category("web_tour.tours").add("ems_enrollment_catalog_price", {
    steps: () => [
        {
            trigger: ".o_field_widget[name='order_line'] button[name='action_add_from_catalog']",
            content: "Open the catalog",
            run: "click",
        },
        {
            trigger: ".o_kanban_renderer .o_kanban_record .o_product_catalog_price",
            content: "The products come with their price",
        },
    ],
});
