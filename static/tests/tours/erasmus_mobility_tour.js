/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, CONFIG } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { openMobility, openRecord, pathBlock } from "@ems/../tests/tours/erasmus_path_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #687 - Erasmus+ mobility preparation. Every tour runs against records seeded by
// tests/test_erasmus_mobility_tour.py and uses structural selectors (field names, values,
// classes), so the logged-in user's language does not matter.

// The Erasmus team checks the call's destinations, mobility documents and checklist, then
// opens the destination choice.
registry.category("web_tour.tours").add("ems_erasmus_open_choice", {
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
            trigger: ".o_form_view .o_notebook a[name='preparation_documents']",
            content: "Open the mobility documents tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='preparation_document_ids'] .o_data_row td[name='handled_by']",
            content: "The documents say who handles them",
        },
        {
            trigger: ".o_form_view .o_notebook a[name='checklist']",
            content: "Open the checklist tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='task_ids'] .o_data_row",
            content: "The checklist has its steps",
        },
        {
            trigger: ".o_form_view .o_notebook a[name='destinations']",
            content: "Open the destinations tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='destination_ids'] td[name='name']:contains('Test destination 1')",
            content: "The destinations are listed",
        },
        ...clickAction("action_open_destination_choice", "Open destination choice"),
        {
            trigger: ".o_form_view .o_field_widget[name='choice_open'] input:checked",
            content: "The choice is open",
        },
    ],
});

// The Erasmus team reviews a document and ticks a step of a mobility in preparation.
registry.category("web_tour.tours").add("ems_erasmus_mobility_team", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_mobility",
    steps: () => [
        ...openMobility("Erasmus Test Student"),
        openRecord(),
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row button[name='action_mark_valid']",
            content: "Mark the uploaded document as valid",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row td[name='todo_state'] .badge.text-bg-success",
            content: "The document is complete once valid",
        },
        {
            trigger: ".o_form_view .o_notebook a[name='checklist']",
            content: "Open the checklist",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='task_ids'] .o_data_row:first td[name='done']",
            content: "Tick the first step (a boolean cell toggles on click)",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='task_ids'] .o_data_row:first td[name='done'] input:checked",
            content: "The step is ticked",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        ...clickAction("action_export_record", "Ask for the record's export"),
        {
            trigger: ".modal .o_form_view .o_field_widget[name='scope']",
            content: "The export dialog opens",
        },
        {
            trigger: ".modal .modal-footer .btn-secondary",
            content: "Cancel it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog is closed",
        },
    ],
});

// The Director validates a staff member's activity.
registry.category("web_tour.tours").add("ems_erasmus_mobility_director", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_mobility",
    steps: () => [
        ...openMobility("Erasmus Staff 1"),
        // Issue #1065: what is proposed, where and when, instead of the path.
        {
            trigger: ".o_ems_decision_card:contains('Job shadowing'):contains('Test VET School, Porto (Portugal)'):contains('5 days')",
            content: "The proposal is shown",
        },
        {
            trigger: ".o_form_view:not(:has(.o_ems_path_banner)):not(:has(.o_ems_path_card)):not(:has(.o_ems_actions))",
            content: "And nothing else to do",
        },
        {
            trigger: ".o_ems_decision button[name='action_validate_proposal']",
            content: "Validate it",
            run: "click",
        },
        // It asks first, and "Not yet" leaves it as it was.
        {
            trigger: ".modal:contains('Do you want to validate this activity?'):contains('EMS requests their absence') .modal-footer button:contains('Not yet')",
            content: "Not yet",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_decision button[name='action_validate_proposal']",
            content: "Still to decide: validate it",
            run: "click",
        },
        {
            trigger: ".modal:contains('Do you want to validate this activity?'):contains('EMS requests their absence') .modal-footer button:contains('Yes, validate it')",
            content: "Yes",
            run: "click",
        },
        pathBlock("destination", "past", "The destination is done: the mobility is in preparation"),
        {
            trigger: ".o_form_view:not(:has(.o_ems_decision))",
            content: "Nothing left to decide",
        },
    ],
});

// Issue #1065: sending it back needs the reason, as always.
registry.category("web_tour.tours").add("ems_erasmus_mobility_director_sends_back", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_mobility",
    steps: () => [
        ...openMobility("Erasmus Staff 1"),
        {
            trigger: ".o_ems_decision button[name='action_reject_proposal']",
            content: "Send it back without saying why",
            run: "click",
        },
        {
            trigger: ".modal:contains('Write the reason of the decision first') .modal-footer button",
            content: "It asks for the reason",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_decision [name='decision_note'] textarea",
            content: "Write it",
            run: "edit The dates clash with the exams",
        },
        {
            trigger: ".o_ems_decision button[name='action_reject_proposal']",
            content: "Send it back",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(.o_ems_decision)) .o_ems_path_card",
            content: "Decided: back to the path",
        },
    ],
});

// The selected student chooses the destination in their turn on the portal.
registry.category("web_tour.tours").add("ems_erasmus_portal_choose", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_erasmus_choose input[name='destination_id']:first",
            content: "Pick the first destination",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_choose_submit",
            content: "Choose it",
            run: "click",
            expectUnloadPage: true,
        },
        {
            trigger: ".o_ems_erasmus_mobility.o_ems_erasmus_mobility_preparing",
            content: "The mobility is in preparation",
        },
        {
            trigger: ".o_ems_erasmus_next.o_ems_erasmus_next_warning[data-ems-task='commitment']",
            content: "The hero knows what is asked first",
        },
        {
            trigger: ".o_ems_erasmus_steps .o_ems_erasmus_step_current",
            content: "The step bar shows where the application is",
        },
        {
            trigger: ".o_ems_erasmus_todo .o_ems_ep_task[data-ems-task='commitment']:first-child summary",
            content: "The first card is that one",
        },
        {
            trigger: ".o_ems_erasmus_todo .o_ems_erasmus_mobility_document summary",
            content: "Then the documents to hand in, one card each: open the first",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_todo .o_ems_erasmus_mobility_document details[open] input[type='file']",
            content: "Its file is asked for right there",
        },
        {
            trigger: ".o_ems_erasmus_destination > summary",
            content: "Open the destination, steps and results",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_destination[open] .o_ems_erasmus_mobility_tasks li",
            content: "And the steps to follow",
        },
    ],
});

// The issue-#682 review: any teacher sees a student's Erasmus+ participations under the academic
// history, without access to the Erasmus+ app.
registry.category("web_tour.tours").add("ems_erasmus_history_teacher", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook a[name='studies']",
            content: "Open the Studies tab of the student",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='erasmus_history_ids'] .o_data_row td[name='name']:contains('Test Erasmus Call')",
            content: "The accepted Erasmus+ place is in the student's history",
        },
    ],
});

// "Mobilities", one screen (issue #1065): the month, the groups and back, with what was unfolded.
registry.category("web_tour.tours").add("ems_erasmus_mobility_board", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_mobility",
    steps: () => [
        {
            trigger: ".o_ems_erasmus_mobilities .o_ems_app_admit",
            content: "A new group from here",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view .o_field_widget[name='name']",
            content: "Its dialog",
        },
        {
            trigger: ".modal-header .btn-close",
            content: "Not now",
            run: "click",
        },
        // Nothing is the reader's turn here: the first line comes unfolded and the others folded.
        {
            trigger: "body:not(:has(.modal)) .o_ems_mob_fold[data-section='no-dates']:not([open]) > summary",
            content: "Those with no dates, folded: unfold them",
            run: "click",
        },
        {
            trigger: ".o_ems_mob_fold[data-section='month-2090-06'] .o_ems_mob_row:contains('Erasmus Test Student')",
            content: "Its student",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_rail",
            content: "The mobility",
        },
        {
            trigger: ".o_breadcrumb .o_back_button",
            content: "Back",
            run: "click",
        },
        {
            trigger: ".o_ems_mob_fold[data-section='no-dates'][open] .o_ems_mob_row",
            content: "What was unfolded still is",
        },
        {
            trigger: ".o_ems_mob_fold[data-section='groups'] > summary",
            content: "The groups",
            run: "click",
        },
        {
            trigger: ".o_ems_mob_fold[data-section='groups'] .o_ems_mob_row:contains('Test SMX2 morning')",
            content: "Open the group",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_rail",
            content: "The group's form",
        },
        {
            trigger: ".o_breadcrumb .o_back_button",
            content: "Back",
            run: "click",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list with its columns is one click away",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Erasmus Test Student')",
            content: "The list",
        },
    ],
});
