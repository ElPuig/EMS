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
            trigger: ".o_kanban_view .o_kanban_record:contains('Tour high nonconformity')",
            content: "Its card",
        },
        {
            trigger: ".o_kanban_view:not(:has(.o_kanban_record:contains('Tour low nonconformity')))",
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
        {
            trigger: ".o_ems_qd_rating",
            content: "Whatever the rating",
            // The tour's own select helpers skip an option with no value.
            run({ anchor }) {
                anchor.value = "";
                anchor.dispatchEvent(new Event("change"));
            },
        },
        {
            trigger: ".o_ems_qd_card[data-type='nc'] .o_ems_qd_card_head .o_ems_qd_number:contains(/^2$/)",
            content: "The two again",
        },
        {
            trigger: ".o_ems_qd_tile[data-tile='open']",
            content: "Every open record",
            run: "click",
        },
        {
            trigger: ".o_kanban_group .o_kanban_record:contains('Tour low nonconformity') ~ .o_kanban_record:contains('Tour high nonconformity')",
            content: "In columns by type, the newest first",
        },
        {
            trigger: ".o_ems_issue_sort select",
            content: "Sort them by rating",
            run: "select rating",
        },
        {
            trigger: ".o_kanban_group .o_kanban_record:contains('Tour high nonconformity'):has(~ .o_kanban_record:contains('Tour low nonconformity'))",
            content: "The high one first",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_quality_issue",
            content: "The card opens its record",
        },
        {
            trigger: ".breadcrumb-item:last-of-type a, .o_back_button",
            content: "Back to the cards",
            run: "click",
        },
        {
            trigger: ".o_kanban_group .o_kanban_record:contains('Tour high nonconformity') ~ .o_kanban_record:contains('Tour low nonconformity')",
            content: "Still by rating",
        },
        {
            trigger: ".o_ems_issue_sort select:has(option[value='rating']:checked)",
            content: "As the control says",
        },
    ],
});
