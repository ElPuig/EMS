/** @odoo-module **/

import { registry } from "@web/core/registry";

// The Head of Studies creates the sessions of one group (issue #916): the proposal comes from what
// already exists, can be changed per group, and a group with an unfinished evaluation is left out.
// The full creation logic is covered by the backend TransactionCase tests.
registry.category("web_tour.tours").add("ems_grade_session_ui", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            // The user's own search, which must survive the wizard.
            trigger: ".o_searchview_input",
            content: "Search the tour's group",
            run: "edit TGSUI",
        },
        { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
        { trigger: ".o_searchview_facet:contains('TGSUI')", content: "The search is applied" },
        {
            trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_grades']",
            content: "Open the Grades menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu [data-menu-xmlid='ems.menu_grade_session_wizard']",
            content: "Open the wizard from its menu",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='mode']",
            content: "Wizard loaded — mode field present",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='study_ids']",
            content: "Study selector present (default mode)",
        },
        {
            trigger: ".modal-footer button[name='action_create_sessions'], .o_form_view button[name='action_create_sessions']",
            content: "Create without the required fields",
            run: "click",
        },
        {
            // The save stops on the empty field: the "creating" overlay must not appear (issue #878).
            trigger: ".o_form_view .o_field_widget[name='study_ids'].o_field_invalid",
            content: "Study selector flagged, no blocking overlay",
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
            trigger: ".o_field_widget[name='group_ids'] .o_tag:contains('TGSUI')",
            content: "First group added",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Search the second group",
            run: "edit TGSUI1B",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSUI1B')",
            content: "Pick it",
            run: "click",
        },
        {
            // The proposal, before anything is created: the second group gets the 1st evaluation.
            trigger: ".o_field_widget[name='line_ids'] .o_data_row:contains('TGSUI1B') td[name='action']:contains('1a')",
            content: "Edit its proposal",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='line_ids'] td[name='action'] select",
            content: "It can be left as proposed or not created",
            run: "selectByLabel 1a",
        },
        {
            trigger: ".modal .alert-warning .o_field_widget[name='blocked_warning']:contains('TGSUI1A')",
            content: "The group with an unfinished evaluation is announced",
        },
        {
            trigger: ".modal-footer button[name='action_create_sessions']",
            content: "Create",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('Groups left out: 1')",
            content: "The group left out is reported",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_searchview_facet:contains('TGSUI')",
            content: "Back where the wizard was opened, with the search kept",
        },
        {
            trigger: ".o_list_view .o_group_header",
            content: "Same screen, grouped as before",
        },
    ],
});
