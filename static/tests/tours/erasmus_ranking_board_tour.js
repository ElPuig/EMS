/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS } from "@ems/../tests/tours/erasmus_call_form_helpers";

// Issue #1065 - a call's ranking, as the Mobility technician: the tabs, the places line, one
// application, the full list and the button.
registry.category("web_tour.tours").add("ems_erasmus_ranking_board", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view button[name='action_view_ranking']",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_ranking:not(:has(.o_kanban_record:contains('Delta'))) .o_kanban_record:contains('Beta'):contains('Up to here, the 2 places')",
            content: "The first modality, with the line after the last place",
        },
        {
            trigger: ".o_ems_app_tabs button:contains('Other modality')",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_ranking:not(:has(.o_kanban_record:contains('Beta'))) .o_kanban_record:contains('Delta'):contains('Among the places')",
            content: "Only the other modality",
            run: "click",
        },
        {
            trigger: ".o_form_view.o_ems_application_form",
        },
        {
            trigger: ".breadcrumb-item a:contains('Ranking')",
            run: "click",
        },
        {
            trigger: ".o_switch_view.o_list",
            run: "click",
        },
        {
            trigger: ".o_list_view th[data-name='score_a']",
            content: "The full list, with every criterion",
        },
        {
            trigger: ".o_switch_view.o_kanban",
            run: "click",
        },
        {
            trigger: ".o_ems_app_admit:contains('Prepare the provisional resolution')",
            content: "The button of the call's next step",
        },
    ],
});
