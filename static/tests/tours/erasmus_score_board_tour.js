/** @odoo-module **/

import { registry } from "@web/core/registry";

const LIST = ".o_ems_erasmus_scores";

// Issue #1065 - a plain teacher, as evaluator: from Erasmus+ > Home to their interviews, the next one
// with the button, and back.
registry.category("web_tour.tours").add("ems_erasmus_score_board", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_pending",
    steps: () => [
        {
            trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_erasmus_section_mine']",
            content: "My participation",
            run: "click",
        },
        {
            trigger: ".o-dropdown-item[data-menu-xmlid='ems.menu_erasmus_my_interviews']",
            run: "click",
        },
        {
            trigger: `${LIST} .o_ems_scores_bar:has(.o_ems_seg_done):has(.o_ems_seg_next)`,
            content: "One done, one next",
        },
        { trigger: `${LIST} .o_ems_scores_line:contains('Board Alpha') .o_ems_scores_points` },
        {
            trigger: `${LIST} .o_ems_scores_next`,
            content: "Continue with the next one",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_interview_scoring h1:contains('Board Beta')",
            content: "The next interview's screen",
        },
        {
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li.o_back_button a",
            run: "click",
        },
        {
            trigger: `${LIST} .o_ems_scores_line:contains('Board Alpha')`,
            content: "Back on the list; the whole line opens it",
            run: "click",
        },
        { trigger: ".o_form_view .o_ems_interview_scoring h1:contains('Board Alpha')" },
    ],
});
