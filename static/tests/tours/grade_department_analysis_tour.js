/** @odoo-module **/

import { registry } from "@web/core/registry";
import { checkActions } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #924. The chief sees one analysis: that of their department in the fixture's study.
registry.category("web_tour.tours").add("ems_grade_department_analysis_chief", {
    test: true,
    steps: () => [
        { trigger: ".o_group_header:first .o_group_name", content: "Open the course", run: "click" },
        { trigger: ".o_group_header:eq(1) .o_group_name", content: "Open the round", run: "click" },
        { trigger: ".o_data_row td[name='study_id']", content: "Open the analysis", run: "click" },
        {
            trigger: ".o_ems_department_analysis tbody td[data-figure='rate']:contains(/^50%$/)",
            content: "The convalidated and the not evaluated students are out of the percentage",
        },
        ...checkActions({ offered: ["action_download_spreadsheet"] }, "The spreadsheet is offered"),
        { trigger: ".o_field_widget[name='results_analysis'] textarea", content: "Analysis", run: "edit Half passed" },
        { trigger: ".o_field_widget[name='improvement_proposals'] textarea", content: "Proposals", run: "edit More practice" },
        { trigger: ".o_notebook .nav-link[name='teacher_texts']", content: "What the teachers wrote", run: "click" },
        { trigger: ".o_field_widget[name='teacher_texts_html']:contains('Written for the test')", content: "Shown" },
        { trigger: ".o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved" },
    ],
});
