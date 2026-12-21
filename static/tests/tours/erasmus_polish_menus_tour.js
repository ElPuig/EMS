/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openIndicators } from "@ems/../tests/tours/erasmus_path_helpers";

// Issue #789 (12.6) - from the quality panel to the low scores still without an improvement action.
// Seeded by tests/test_erasmus_polish_menus.py (TestErasmusPolishMenusTour).
registry.category("web_tour.tours").add("ems_erasmus_polish_menus_low_scores", {
    test: true,
    steps: () => [
        ...openIndicators(),
        {
            // The quality panel is a server action opened by its URL: recent Odoo versions ask to
            // confirm it first. Either the dialog or the panel comes up; only the dialog is clicked.
            trigger: ".modal .btn-primary:contains('Confirm'), .o_form_view .o_notebook button[name='action_open_low_scores']",
            content: "Confirm the server action, when Odoo asks",
            run() {
                if (this.anchor.matches(".modal .btn-primary")) {
                    this.anchor.click();
                }
            },
        },
        {
            trigger: ".o_form_view .o_notebook button[name='action_open_low_scores']:contains('without an improvement action')",
            content: "The low scores, under the indicators",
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
