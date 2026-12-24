/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS, CONFIG } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { checkActions, clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #685 - Erasmus+ resolutions, place offers and claims. Every tour runs against records
// seeded by tests/test_erasmus_resolution_tour.py and uses structural selectors (field names,
// values, classes), so the logged-in user's language does not matter.

// The Erasmus team prepares the provisional resolution and publishes it.
registry.category("web_tour.tours").add("ems_erasmus_resolution_publish", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_resolution",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:has(td[name='call_id']:contains('Test Erasmus Call')) td[name='kind']",
            content: "Open the draft resolution",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_rail li[data-block='admission'][data-state='past'] ~ li[data-block='provisional'][data-state='now'][aria-current]",
            content: "The admission list is published, the provisional one is the one on screen",
        },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_prepare']",
            content: "Prepare the lines",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_path_now:has(button[name='action_publish']):not(:has(button[name='action_prepare']))",
            content: "Now it can be published, and nothing else is asked for",
        },
        ...checkActions({ offered: ["action_prepare", "action_print"] }, "Updating and printing stay in Actions"),
        openFold("o_ems_fold_reserve", "The reserves"),
        {
            trigger: ".o_form_view .o_field_widget[name='reserve_line_ids'] .o_data_row td[name='public_id']:contains('****4567*')",
            content: "The reserve",
        },
        openFold("o_ems_fold_selected", "The selected"),
        {
            trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] .o_data_row td[name='public_id']:contains('***4567**')",
            content: "The lines show the masked identity document",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] table:has(th[data-name='rank']):has(th[data-name='score_total']) .o_optional_columns_dropdown button",
            content: "With their rank and score, and the criteria to choose",
        },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_publish']",
            content: "Publish",
            run: "click",
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm the publication",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(button[name='action_publish'])) .o_ems_rail li[data-block='provisional'][data-state='past']",
            content: "The resolution is published",
        },
    ],
});

// Issue #1065: the ranking's button, to the end: the provisional resolution is prepared, never published.
registry.category("web_tour.tours").add("ems_erasmus_resolution_from_ranking", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        { trigger: ".o_form_view button[name='action_view_ranking']", content: "Open the ranking", run: "click" },
        {
            trigger: ".o_ems_erasmus_ranking .o_ems_app_admit",
            content: "Prepare the provisional resolution, pressed twice in a row",
            run() {
                this.anchor.click();
                this.anchor.click();
            },
        },
        {
            trigger: ".o_form_view .o_ems_rail li[data-block='provisional'][data-state='now'][aria-current]",
            content: "The provisional resolution opens",
        },
        {
            trigger: ".o_form_view .o_ems_path_now:has(button[name='action_publish']):not(:has(button[name='action_prepare']))",
            content: "Its list is ready, and publishing it still has to be decided",
        },
        openFold("o_ems_fold_selected", "The selected"),
        { trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] .o_data_row", content: "The list has its people" },
        {
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li.o_back_button a",
            content: "Back to the ranking",
            run: "click",
        },
        { trigger: ".o_ems_erasmus_ranking .o_ems_app_line", content: "The ranking again" },
    ],
});

// Issue #1065: a rectification, created from the list of resolutions: what it corrects has to be
// written before its button to publish shows.
registry.category("web_tour.tours").add("ems_erasmus_resolution_rectification", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_resolution",
    steps: () => [
        { trigger: ".o_list_button_add", content: "A new resolution", run: "click" },
        {
            trigger: ".o_form_view details.o_ems_fold_record[open] .o_field_widget[name='call_id'] input",
            content: "The details are open: which call",
            run: "edit Test Erasmus Call",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Test Erasmus Call')",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='kind'] select",
            content: "A rectification",
            run: 'select "rectification"',
        },
        { trigger: ".o_form_view .o_form_button_save", content: "Save", run: "click" },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_prepare']",
            content: "Prepare the list",
            run: "click",
        },
        {
            trigger: ".o_form_view:has(.o_ems_rail li[data-block='rectification'][aria-current]) .o_ems_path_now:not(:has(button))",
            content: "Not to publish yet: it says what is missing",
        },
        {
            trigger: ".o_form_view details.o_ems_fold_notes[open] .o_field_widget[name='notes'] textarea",
            content: "What it corrects",
            run: "edit The score of an interview",
        },
        { trigger: ".o_form_view .o_ems_call_head h1", content: "Leave the field", run: "click" },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_publish']",
            content: "Now it can be published",
        },
        { trigger: ".o_form_view .o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

// The Head of Studies reads a list: who is on it, and nothing to do.
registry.category("web_tour.tours").add("ems_erasmus_resolution_reader", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_now:not(:has(button))",
            content: "Whose turn it is, with no button",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_statusbar button)) details.o_ems_fold_notes",
            content: "No action in the header either",
        },
        openFold("o_ems_fold_selected", "The selected"),
        {
            trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] .o_data_row td[name='score_total']",
            content: "With their total",
        },
    ],
});

// A selected student renounced: the team offers the free place to the next reserve.
registry.category("web_tour.tours").add("ems_erasmus_offer_place", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Call')",
            content: "Open the call",
            run: "click",
        },
        openFold(CONFIG, "The configuration"),
        {
            trigger: ".o_form_view .o_notebook a[name='resolutions']",
            content: "Open the resolutions tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] td[name='next_reserve_id']:contains('Erasmus Second Student')",
            content: "EMS proposes the next reserve",
        },
        ...clickAction("action_offer_place", "Offer a free place"),
        {
            trigger: ".modal .o_field_widget[name='application_id']:contains('Erasmus Second Student')",
            content: "The wizard proposes the next reserve",
        },
        {
            trigger: ".modal .o_field_widget[name='deadline'] input",
            content: "Set the answer deadline",
            run: "edit 12/31/2099 10:00:00",
        },
        {
            trigger: ".modal .modal-footer button[name='action_confirm']",
            content: "Offer the place",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The wizard closes",
        },
    ],
});

// The team's list of place offers, and one of them.
registry.category("web_tour.tours").add("ems_erasmus_offers", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_offer",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The offer is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='deadline']",
            content: "The offer form opens",
        },
    ],
});

// The team answers a claim recorded against the provisional resolution.
registry.category("web_tour.tours").add("ems_erasmus_claims", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_claim",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The open claim is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='response'] textarea",
            content: "Write the response",
            run: "edit The score stands.",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='outcome'] input[data-value='dismissed']",
            content: "Choose the result (issue #792)",
            run: "click",
        },
        ...clickAction("action_resolve", "Resolve the claim"),
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='resolved'].o_arrow_button_current",
            content: "The claim is resolved",
        },
    ],
});

// The 2026-11-03 review: the student's own Head of Studies answers an appeal against the
// definitive resolution, writing only the response (the rest of the form is read-only for them).
registry.category("web_tour.tours").add("ems_erasmus_appeal_answer", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='description']:not(:has(textarea))",
            content: "What is appealed is read-only",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='response'] textarea",
            content: "Write the response",
            run: "edit The appeal is dismissed.",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='outcome'] input[data-value='dismissed']",
            content: "Choose the result (issue #792)",
            run: "click",
        },
        ...clickAction("action_resolve", "Resolve the appeal"),
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='resolved'].o_arrow_button_current",
            content: "The appeal is resolved",
        },
    ],
});

// The selected student accepts the place from the portal.
registry.category("web_tour.tours").add("ems_erasmus_portal_accept", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_erasmus_results .o_ems_erasmus_result_selected",
            content: "The result is shown",
        },
        {
            trigger: ".o_ems_erasmus_breakdown",
            content: "With the score breakdown",
        },
        {
            trigger: ".o_ems_erasmus_offer .o_ems_erasmus_accept",
            content: "Accept the place",
            run: "click",
            expectUnloadPage: true,
        },
        {
            trigger: ".o_ems_erasmus_answered",
            content: "The answer is recorded",
        },
        {
            trigger: ".o_ems_erasmus_mobility .o_ems_erasmus_mobility_choosing",
            content: "The place is accepted: the mobility starts (issue #687)",
        },
        {
            trigger: ".o_ems_erasmus_list_link",
            content: "See the published list",
            run: "click",
            expectUnloadPage: true,
        },
        {
            trigger: ".o_ems_erasmus_resolution_table td:contains('***4567**')",
            content: "The list shows only four digits of the identity document",
        },
    ],
});
