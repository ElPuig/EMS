/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, CONFIG } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { clickAction, checkActions } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #979 - corrections that reach the applicant, as the Mobility technician. Records seeded by
// tests/test_erasmus_corrections_tour.py; structural selectors (field, button and filter names).

function searchStudent() {
    return [
        {
            trigger: ".o_searchview_input",
            content: "Only the test applicant",
            run: "edit Erasmus Test Student",
        },
        { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
        {
            trigger: ".o_facet_values:contains('Erasmus Test Student')",
            content: "Searched",
        },
    ];
}

function openApplication() {
    return [
        {
            trigger: ".o_list_view .o_data_row td[name='documents_to_correct']:contains('1')",
            content: "The list counts the documents to correct",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']",
            content: "Open the application",
            run: "click",
        },
    ];
}

// While the call is open: "Notify the changes", and no "Request corrections".
registry.category("web_tour.tours").add("ems_erasmus_corrections_open", {
    test: true,
    steps: () => [
        ...searchStudent(),
        ...openApplication(),
        ...checkActions({ offered: ["action_notify_changes"], notOffered: ["action_request_subsanation"] },
            "Notify the changes, not Request corrections, while the call is open"),
        ...clickAction("action_notify_changes", "Notify the changes"),
        {
            trigger: ".o_notification:contains('1')",
            content: "One email sent",
        },
    ],
});

// After closing: the form warns, and the list filters them.
registry.category("web_tour.tours").add("ems_erasmus_corrections_closed", {
    test: true,
    steps: () => [
        ...searchStudent(),
        {
            trigger: ".o_control_panel .o_searchview_dropdown_toggler",
            content: "Open the filters",
            run: "click",
        },
        {
            trigger: ".o_filter_menu .o-dropdown-item:contains('With documents to correct')",
            content: "Filter: with documents to correct",
            run: "click",
        },
        ...openApplication(),
        {
            trigger: ".o_form_view .alert-warning:contains('not been requested')",
            content: "The form warns that the corrections were not requested",
        },
        ...checkActions({ offered: ["action_request_subsanation"], notOffered: ["action_notify_changes"] },
            "Request corrections after closing"),
    ],
});

// The call: one request for everybody, its days to correct, the empty deadline.
registry.category("web_tour.tours").add("ems_erasmus_corrections_call", {
    test: true,
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Call')",
            content: "Open the call",
            run: "click",
        },
        openFold(CONFIG, "The configuration"),
        {
            trigger: ".o_form_view details.o_ems_erasmus_call_deadlines > summary",
            content: "Unfold the deadlines",
            run: "click",
        },
        {
            trigger: ".o_form_view details.o_ems_erasmus_call_deadlines[open] .o_field_widget[name='subsanation_deadline'] input[placeholder]",
            content: "The corrections deadline is empty until the corrections are asked for",
            run() {
                if (this.anchor.value) {
                    throw new Error(`The corrections deadline should be empty: ${this.anchor.value}`);
                }
            },
        },
        {
            trigger: ".o_form_view .o_field_widget[name='subsanation_days'] input",
            content: "Three school days by default",
            run() {
                if (this.anchor.value !== "3") {
                    throw new Error(`Days to correct should be 3: ${this.anchor.value}`);
                }
            },
        },
        ...clickAction("action_request_subsanation", "Request corrections"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('1')",
            content: "One application asked (the deadline, checked in Python)",
        },
    ],
});
