/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1030: Settings > Guard Duty Board Settings > Who is warned in each area, as a settings
// administrator (test_uncovered_duty_tour.py). From the settings screen itself, so its button is
// covered too.
const block = ".app_settings_block[data-key='ems']";
const chiefs = ".modal .o_data_row:contains('TUDT Area') td[name='ems_uncovered_warn_chiefs']";

registry.category("web_tour.tours").add("ems_uncovered_duty_settings", {
    test: true,
    url: "/odoo/action-base_setup.action_general_configuration",
    steps: () => [
        {
            trigger: ".settings_tab a.tab[data-key='ems']",
            content: "Switch to the EMS Management tab",
            run: "click",
        },
        {
            trigger: `${block} #ems_uncovered_duties button`,
            content: "Open who is warned in each area",
            run: "click",
        },
        {
            trigger: `${chiefs}:has(input:checked)`,
            content: "The area of a Deputy Head of Studies starts with its chiefs told too",
        },
        {
            trigger: `${chiefs} .o_boolean_toggle input`,
            content: "Leave them out",
            run: "click",
        },
        {
            trigger: `${chiefs}:not(:has(input:checked))`,
            content: "The chiefs are no longer told",
        },
        {
            trigger: ".modal button[name='action_save']",
            content: "Save",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog closes",
        },
    ],
});
