/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #958: one line per evaluation for a teacher, and what opens inside depends on its state.
registry.category("web_tour.tours").add("ems_grade_evaluation_open_subjects", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluations",
    steps: () => [
        {
            trigger: ".o_grade_evaluations_row",
            content: "One line for the group's evaluation, however many subjects the teacher gives it",
            run() {
                const rows = document.querySelectorAll(".o_grade_evaluations_row");
                if (rows.length !== 1) {
                    throw new Error(`Expected one line per evaluation, found ${rows.length}`);
                }
                this.anchor.click();
            },
        },
        {
            trigger: ".o_grade_evaluation .o_grade_tutor_count:contains('(1 / 2)')",
            content: "In grading stage: only their two subjects, paged like the students' view",
        },
        {
            trigger: ".o_grade_evaluation:not(:has(.o_grade_evaluation_tabs))",
            content: "No students' view while the evaluation is open (the teacher is not the tutor)",
        },
        {
            trigger: ".o_grade_evaluation .o_field_widget[name='subject_id']:contains('Alpha Subject')",
            content: "The first subject, alphabetically",
        },
        {
            trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)",
            content: "Next subject",
            run: "click",
        },
        {
            trigger: ".o_grade_evaluation .o_grade_tutor_count:contains('(2 / 2)')",
            content: "The second subject",
        },
        {
            trigger: ".o_grade_evaluation .o_field_widget[name='subject_id']:contains('Beta Subject')",
            content: "Its form is loaded",
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_evaluation_board_read_only", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluations",
    steps: () => [
        { trigger: ".o_grade_evaluations_row", content: "Open the evaluation", run: "click" },
        {
            trigger: ".o_grade_evaluation .o_grade_tutor",
            content: "From the board on: the students' view, as the tutor sees it",
        },
        {
            trigger: ".o_grade_matrix_toolbar:not(:has(button))",
            content: "Read only: nothing to apply",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell",
            content: "A cell opens no edit box",
            run: async (helpers) => {
                helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
                await new Promise((resolve) => setTimeout(resolve, 200));
                if (document.querySelector("input.o_grade_matrix_input")) {
                    throw new Error("A read only evaluation opened an edit box.");
                }
            },
        },
        {
            trigger: ".o_grade_evaluation_tab_subjects",
            content: "The subjects' form is one click away",
            run: "click",
        },
        {
            trigger: ".o_grade_evaluation .o_grade_tutor_count:contains('(1 / 3)')",
            content: "From the board on a teacher reads the whole group's subjects, not only their own",
        },
        {
            trigger: ".o_grade_evaluation .o_field_widget[name='subject_id']",
            content: "Its form",
        },
    ],
});
