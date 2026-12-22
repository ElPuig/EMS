/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openQuality } from "@ems/../tests/tours/erasmus_path_helpers";

// Issue #789 (12.6) - from the quality panel to the low scores still without an improvement action.
// Seeded by tests/test_erasmus_polish_menus.py (TestErasmusPolishMenusTour).
registry.category("web_tour.tours").add("ems_erasmus_polish_menus_low_scores", {
    test: true,
    steps: () => [
        openQuality(),
        {
            trigger: ".o_ems_quality_low button[name='action_open_low_scores']",
            content: "The low scores, under the evolution",
            run: "click",
        },
        {
            trigger: ".o_searchview_facet:contains('Without an improvement action')",
            content: "Those without an action, filtered",
        },
        {
            trigger: ".o_list_view .o_data_row",
            content: "The low score",
        },
    ],
});
