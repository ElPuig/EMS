/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openQuality } from "@ems/../tests/tours/erasmus_path_helpers";

function unfold(block) {
    return {
        trigger: `.o_ems_erasmus_quality details.o_ems_quality_${block} > summary`,
        content: `Unfold ${block}`,
        run: "click",
    };
}

// Issue #1044 - the quality screen. Seeded by tests/test_erasmus_quality_tour.py.
registry.category("web_tour.tours").add("ems_erasmus_quality", {
    test: true,
    steps: () => [
        openQuality(),
        {
            trigger: ".o_menu_sections:not(:has([data-menu-xmlid='ems.menu_erasmus_pending'].o_ems_section_active)) .o_ems_section_active[data-menu-xmlid='ems.menu_erasmus_section_quality']",
            content: "The bar marks Quality, and only it",
        },
        {
            trigger: ".o_ems_quality_cards .o_ems_quality_card:contains('Student interest'):contains('2 individual and 2 group (1 in both)')",
            content: "The student interest, by person",
        },
        {
            trigger: ".o_ems_quality_cards .o_ems_quality_card:contains('8,0') .o_ems_quality_not_met:contains('Not met')",
            content: "The satisfaction, below its target",
        },
        {
            trigger: ".o_ems_quality_card:contains('Student interest') canvas[aria-label*='2092-2093: 5,4']",
            content: "Its evolution, drawn in its card",
        },
        {
            trigger: ".o_ems_quality_card:contains('Satisfaction') canvas[aria-label*='2092-2093: 8,1']",
            content: "And the satisfaction's in its own",
        },
        {
            trigger: ".o_ems_quality_card:contains('Student interest') .o_field_widget[name='criterion_note']:contains('Up to 2092-2093')",
            content: "Why the line is cut",
        },
        unfold("table"),
        {
            trigger: ".o_ems_quality_table[open] td:contains('2092-2093 (manual load)')",
            content: "Every course's figures, in a table",
        },
        unfold("surveys"),
        {
            trigger: ".o_ems_quality_surveys[open] .o_data_row:contains('Quality CFGM 2')",
            content: "The surveys, with the participant",
        },
        unfold("breakdown"),
        {
            trigger: ".o_ems_quality_breakdown[open] .o_field_widget[name='participant_type'] select",
            content: "Filter by the staff",
            run: "selectByLabel Staff",
        },
        {
            trigger: ".o_ems_quality_breakdown td:contains('Survey response rate') ~ td:contains('0 / 0')",
            content: "Only the breakdown changes",
        },
        {
            trigger: ".o_ems_quality_cards .o_ems_quality_card:contains('8,0')",
            content: "The course's figures do not",
        },
        unfold("diffusion"),
        {
            trigger: ".o_ems_quality_diffusion[open] .o_field_widget[name='news_url'] input",
            content: "Paste the link",
            run: "edit https://news.example.com/erasmusdays",
        },
        {
            trigger: ".o_ems_quality_diffusion button[name='action_add_news']",
            content: "Add it",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='name'] input:value('ErasmusDays at school')",
            content: "The title read from the page",
        },
        {
            trigger: ".modal .modal-footer button.btn-primary",
            content: "Add",
            run: "click",
        },
        {
            trigger: ".o_ems_quality_diffusion .o_data_row:contains('ErasmusDays at school')",
            content: "It is in the list",
        },
        {
            trigger: ".o_ems_quality_low:contains('1 low score without improvement') button:contains('Review')",
            content: "The low scores",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Quality CFGM 2')",
            content: "The low score",
        },
        {
            trigger: ".o_breadcrumb .o_back_button, .breadcrumb-item a:contains('Quality')",
            content: "Back to the screen",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_quality select",
            content: "A course with no data",
            run: "selectByLabel 2094-2095",
        },
        {
            trigger: ".o_ems_quality_cards .o_ems_quality_card:contains('No data yet'):not(:has(.o_ems_quality_badge))",
            content: "It says so, with no badge",
        },
        {
            trigger: ".o_form_view .o_form_saved, .o_form_view .o_form_button_save",
            content: "Save the selection",
            run() {
                document.querySelector(".o_form_view .o_form_button_save")?.click();
            },
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});
