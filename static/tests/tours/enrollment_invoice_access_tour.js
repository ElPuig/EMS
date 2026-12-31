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
