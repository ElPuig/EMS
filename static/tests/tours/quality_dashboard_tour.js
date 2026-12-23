/** @odoo-module **/

import { registry } from "@web/core/registry";
import { stepUtils } from "@web_tour/tour_service/tour_utils";

// Quality > Records > Dashboard (issue #889): what clicking Quality opens. Structural selectors and
// text the test itself typed, whatever the session's language.
registry.category("web_tour.tours").add("ems_quality_dashboard", {
    steps: () => [
        stepUtils.showAppsMenuItem(),
        {
            trigger: ".o_app[data-menu-xmlid='ems.menu_quality']",
            content: "Open Quality",
            run: "click",
        },
        {
            trigger: ".o_ems_quality_dashboard .o_ems_qd_my_processes:checked",
            content: "The dashboard, on the user's own processes",
        },
        {
            trigger: ".o_ems_qd_see_all",
            content: "None of them: see every process",
            run: "click",
        },
        {
            trigger: ".o_ems_qd_origin",
            content: "One origin",
            run: "selectByLabel Tour origin",
        },
        {
            trigger: ".o_ems_qd_card[data-type='nc'] .o_ems_qd_card_head .o_ems_qd_number:contains(/^2$/)",
            content: "Its two nonconformities",
        },
        {
            trigger: ".o_ems_qd_rating",
            content: "Only the high ones",
            run: "select high",
        },
        {
            trigger: ".o_ems_qd_card[data-type='nc'] .o_ems_qd_card_head .o_ems_qd_number:contains(/^1$/)",
            content: "One left",
        },
        {
            trigger: ".o_ems_qd_card[data-type='nc'] .o_ems_qd_row[data-state='new']",
            content: "See it",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('Tour high nonconformity')",
            content: "The list, on that record",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row ~ .o_data_row))",
            content: "And nothing else",
        },
        {
            trigger: ".breadcrumb-item a, .o_back_button",
            content: "Back to the dashboard",
            run: "click",
        },
        {
            trigger: ".o_ems_qd_card[data-type='nc'] .o_ems_qd_card_head .o_ems_qd_number:contains(/^1$/)",
            content: "With the filters it had",
        },
    ],
});
