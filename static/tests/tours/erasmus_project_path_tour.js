/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openRecord, pathBlock } from "@ems/../tests/tours/erasmus_path_helpers";
import { checkActions, clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #1017 - a project's path. Seeded by tests/test_erasmus_project_path.py
// (TestErasmusProjectPathTour). Structural selectors and fixture names only.

const CARD = ".o_form_view .o_ems_path_card";

// The team writes the grant in its step and is asked for the agreement next.
registry.category("web_tour.tours").add("ems_erasmus_project_path_team", {
    test: true,
    steps: () => [
        pathBlock("grant", "now", "The project starts with its grant"),
        {
            trigger: `${CARD} .o_field_widget[name='budget'] input`,
            content: "Write it in the step itself",
            run: "edit 6000",
        },
        {
            trigger: `${CARD} button[name='action_ems_confirm_budget']`,
            content: "The step's only button",
            run: "click",
        },
        {
            trigger: `${CARD} button[name='action_add_agreement']`,
            content: "The agreement comes next",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='document_type']",
            content: "Its dialog opens with the type already chosen",
        },
        {
            trigger: ".modal .btn-close",
            content: "Not now",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_path_how > summary",
            content: "How the six figures are calculated",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_path_how .o_field_widget[name='requested_amount']",
            content: "What is requested is apart from what is pending",
        },
        openRecord(),
        {
            trigger: ".o_form_view .o_notebook a[name='invoices']",
            content: "The services tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='all_invoice_ids'] .o_data_row td:contains('F-TOUR-1017')",
            content: "lists the invoice still to review",
        },
    ],
});

// The invoice's own form: reviewing it requests the payment.
registry.category("web_tour.tours").add("ems_erasmus_project_path_review", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='name']:contains('F-TOUR-1017')",
            content: "Open the invoice from its list",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='to_review']",
            content: "It is still to review",
        },
        ...clickAction("action_review", "Review it and request the payment"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='to_pay']",
            content: "The payment is requested, not made",
        },
    ],
});

// The expense paid above its corrected amount.
registry.category("web_tour.tours").add("ems_erasmus_project_path_reconcile", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='concept']:contains('Tour translation')",
            content: "Open the expense paid in excess",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert .o_field_widget[name='to_reconcile_amount']:contains('40')",
            content: "It says what is left to reconcile",
        },
        ...clickAction("action_open_reconcile_wizard", "Reconcile it"),
        {
            trigger: ".modal .o_field_widget[name='note'] input",
            content: "The reference of the money that came back",
            run: "edit TR-BACK-1",
        },
        {
            trigger: ".modal-footer button[name='action_confirm']",
            content: "Reconcile the difference",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='reconciliation_ids'] .o_data_row td[name='note']:contains('TR-BACK-1')",
            content: "The refund is on the expense",
        },
    ],
});

// The Secretary reads the project's path and figures, with no button of the team.
registry.category("web_tour.tours").add("ems_erasmus_project_path_secretary", {
    test: true,
    steps: () => [
        pathBlock("payments", "now", "The payments are under way"),
        {
            trigger: `${CARD} .o_ems_path_waiting`,
            content: "The step waits for the transfers",
        },
        {
            trigger: `${CARD} .o_ems_path_documents li:contains('F-TOUR-1017')`,
            content: "with what there is to transfer",
        },
        {
            trigger: `${CARD}:not(:has(.o_ems_path_primary))`,
            content: "and no button of the team",
        },
        ...checkActions({ offered: ["action_export_economy"], notOffered: ["action_open_balance_wizard"] },
            "The downloads only"),
    ],
});

// On a phone, the six figures two per row, whole (issue #1047).
registry.category("web_tour.tours").add("ems_erasmus_project_path_phone", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_budget > summary",
            content: "Unfold the budget",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_path_figures .o_field_widget[name='pending_amount']",
            content: "The six figures fit the screen",
            run() {
                const grid = this.anchor.closest(".o_ems_path_figures");
                const columns = new Set([...grid.children].map((figure) => Math.round(figure.getBoundingClientRect().left)));
                const cut = [...grid.querySelectorAll(".o_field_widget")].filter(
                    (figure) => figure.scrollWidth > figure.parentElement.clientWidth + 1 ||
                        figure.getBoundingClientRect().right > window.innerWidth);
                if (grid.children.length !== 6 || columns.size !== 2 || cut.length) {
                    throw new Error(`${grid.children.length} figures, ${columns.size} columns, cut: ${cut.map((figure) => figure.textContent)}`);
                }
            },
        },
    ],
});

// A new project only asks what it is; its path starts once saved.
registry.category("web_tour.tours").add("ems_erasmus_project_path_new", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view:not(:has(.o_ems_path_banner)) div[name='new_project'] .o_field_widget[name='name'] input",
            content: "The agreement number",
            run: "edit 2019-1-ES01-KA121-VET-TOUR",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save it",
            run: "click",
        },
        pathBlock("grant", "now", "Its path starts"),
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});
