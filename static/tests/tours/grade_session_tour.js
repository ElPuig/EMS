/** @odoo-module **/

import { registry } from "@web/core/registry";

// The Head of Studies creates the sessions of one group (issue #916): the proposal comes from what
// already exists, can be changed per group, and the existing session is announced and then skipped.
// The full creation logic is covered by the backend TransactionCase tests.
registry.category("web_tour.tours").add("ems_grade_session_ui", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_wizard",
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='mode']",
            content: "Wizard loaded — mode field present",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='study_ids']",
            content: "Study selector present (default mode)",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='claim_date_from'].o_required_modifier",
            content: "Claims period present and required (issue #878)",
        },
        {
            trigger: ".modal-footer button[name='action_create_sessions'], .o_form_view button[name='action_create_sessions']",
            content: "Create without the required fields",
            run: "click",
        },
        {
            // The save stops on the empty fields: the "creating" overlay must not appear (issue #878).
            trigger: ".o_form_view .o_field_widget[name='claim_date_from'].o_field_invalid",
            content: "Claims dates flagged, no blocking overlay",
            run() {
                if (document.querySelector(".o_blockUI")) {
                    throw new Error("The creation overlay is shown although nothing is being created.");
                }
            },
        },
        {
            trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
            content: "Switch to 'By group'",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Search the tour's group",
            run: "edit TGSUI",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSUI')",
            content: "Pick it",
            run: "click",
        },
        {
            // The proposal, before anything is created: the group has the 1st evaluation (in one of
            // its two modules), so the 2nd is proposed. Click its cell to change it.
            trigger: ".o_field_widget[name='line_ids'] .o_data_row td[name='action']:contains('2a')",
            content: "Edit the group's proposal",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='line_ids'] td[name='action'] select",
            content: "Choose the 1st evaluation instead, to complete it",
            run: "selectByLabel 1a",
        },
        {
            trigger: ".modal .alert-warning .o_field_widget[name='skipped_warning']:contains('1 of 2')",
            content: "The existing session is announced before creating",
        },
        {
            trigger: ".o_field_widget[name='claim_date_from'] input",
            content: "Claims from",
            run: "edit 01/10/2027",
        },
        {
            trigger: ".o_field_widget[name='claim_date_to'] input",
            content: "Claims until",
            run: "edit 01/15/2027",
        },
        {
            trigger: ".modal-footer button[name='action_create_sessions']",
            content: "Create",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('Already existing, skipped: 1')",
            content: "The skipped session is reported",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_list_view",
            content: "On the list of the created sessions, usable",
        },
    ],
});
