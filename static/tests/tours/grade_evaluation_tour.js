/** @odoo-module **/

import { registry } from "@web/core/registry";
import { editGradeMatrixCell } from "./grade_matrix_helpers";

// Issue #958: one line per evaluation for a teacher, and what opens inside depends on its state.
registry.category("web_tour.tours").add("ems_grade_evaluation_open_subjects", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        {
            trigger: ".o_data_row .o_ems_readiness.text-bg-danger[title*='Alpha Subject']",
            content: "Not ready for the board, and which subjects to check on hover",
        },
        {
            trigger: ".o_data_row",
            content: "One line for the group's evaluation, however many subjects the teacher gives it",
            run() {
                const rows = document.querySelectorAll(".o_data_row");
                if (rows.length !== 1) {
                    throw new Error(`Expected one line per evaluation, found ${rows.length}`);
                }
                this.anchor.querySelector("td[name='group_id']").click();
            },
        },
        { trigger: ".o_grade_evaluation_progress [data-value='open'].o_arrow_button_current", content: "The evaluation's progress, also while open" },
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

// Issue #973: while it is open the tutor starts on the subjects they teach and may look at all their
// students, read only. None of the board's steps, although it already has its minute, and the states shown once.
registry.category("web_tour.tours").add("ems_grade_evaluation_reopened_tutor", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row td[name='group_id']", content: "Open the evaluation", run: "click" },
        { trigger: ".o_grade_evaluation .o_field_widget[name='subject_id']:contains('Beta Subject')", content: "The subject's form" },
        { trigger: ".o_grade_evaluation .o_grade_tutor_count:contains('(1 / 1)')", content: "Only the one they teach" },
        { trigger: ".o_grade_evaluation_progress [data-value='open'].o_arrow_button_current", content: "The state, on the bar" },
        { trigger: ".o_grade_evaluation_content:not(:has(.o_statusbar_status))", content: "No second state bar on the form" },
        { trigger: ".o_grade_evaluation_tab_subjects.active", content: "By subject by default" },
        { trigger: ".o_grade_evaluation_tab_students", content: "The students", run: "click" },
        { trigger: ".o_grade_tutor tbody tr:contains('Gamma Subject') td.o_grade_matrix_cell", content: "The student's grades, of every subject" },
        {
            trigger: ".o_grade_evaluation:not(:has(.o_ems_board_stepper)):not(:has(.o_grade_tutor_board_title)):not(:has(.o_grade_evaluation_minute))",
            content: "Nothing of the board: nothing to start, no data of the minute",
        },
        { trigger: ".o_grade_tutor_board_hint", content: "Issue #898: the view says where the board's data will be" },
        { trigger: ".o_grade_evaluation_bar:not(:has(.o_grade_autosave))", content: "Nothing to save" },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell",
            content: "A cell opens no edit box",
            run: async (helpers) => {
                helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
                await new Promise((resolve) => setTimeout(resolve, 200));
                if (document.querySelector("input.o_grade_matrix_input")) {
                    throw new Error("The students' view of an open evaluation opened an edit box.");
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_evaluation_board_read_only", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row td[name='group_id']", content: "Open the evaluation", run: "click" },
        {
            trigger: ".o_grade_evaluation .o_grade_tutor",
            content: "From the board on: the students' view, as the tutor sees it",
        },
        {
            trigger: ".o_grade_evaluation_bar:not(:has(.o_grade_autosave))",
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
        // The evaluation's conversation: a teacher who only reads the grades writes in it.
        { trigger: ".o_grade_evaluation_chatter .o-mail-Chatter-logNote", content: "A note", run: "click" },
        { trigger: ".o_grade_evaluation_chatter .o-mail-Composer-input", content: "Write it", run: "edit Seen from home" },
        { trigger: ".o_grade_evaluation_chatter .o-mail-Composer-send:not(:disabled)", content: "Send", run: "click" },
        { trigger: ".o_grade_evaluation_chatter .o-mail-Message-body:contains('Seen from home')", content: "Written" },
        {
            trigger: ".o_grade_evaluation:not(:has(.o_grade_evaluation_tabs)) .o_grade_evaluation_back",
            content: "From the board on there are no tabs, and the way back is on the one bar",
            run: "click",
        },
        { trigger: ".o_data_row", content: "Back on the list" },
    ],
});

// Issue #956: guidance and coexistence follow a board they take no part in, with what it writes down.
registry.category("web_tour.tours").add("ems_grade_evaluation_board_support_reader", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row:contains('TGEV') td[name='group_id']", content: "Open the evaluation", run: "click" },
        { trigger: ".o_grade_tutor textarea[name='comments'][readonly]", content: "The board's data of the student, read only" },
        { trigger: ".o_ems_board_stepper:not(:has(.o_ems_board_start))", content: "Nothing to start" },
        { trigger: ".o_ems_board_mode_group", content: "The whole group", run: "click" },
        { trigger: ".o_grade_evaluation_group .o_form_renderer.o_form_readonly", content: "The minute, read only" },
        { trigger: ".o_grade_evaluation_minute", content: "Open the minute", run: "click" },
        { trigger: ".o_form_view .o_form_renderer.o_form_readonly", content: "Also read only on its own page" },
    ],
});

// Issue #977: the Head of Studies grades, from the student's own group, a module taken with another one.
registry.category("web_tour.tours").add("ems_grade_evaluation_head_of_studies_elsewhere", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row:contains('TGEV1A') td[name='group_id']", content: "The student's own group", run: "click" },
        { trigger: ".o_grade_tutor tbody tr:contains('Delta Subject'):not(:has(.fa-lock))", content: "The other group's module is not locked" },
        editGradeMatrixCell(".o_grade_tutor tbody tr:contains('Delta Subject') td.o_grade_matrix_cell", "8"),
        { trigger: ".o_grade_autosave[data-state='saved']", content: "Saved" },
    ],
});

// Issue #989: the teacher of a reinforcement group has its own evaluation to grade while it is open.
registry.category("web_tour.tours").add("ems_grade_evaluation_reinforcement_teacher", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row td[name='group_id']:contains('Tgrf Reinforcement')", content: "The reinforcement group's own evaluation", run: "click" },
        { trigger: ".o_grade_evaluation .o_field_widget[name='subject_id']:contains('Reinforced Subject')", content: "Their subject, ready to grade" },
        { trigger: ".o_grade_evaluation:not(:has(.o_ems_board_stepper))", content: "No board for a reinforcement group" },
    ],
});

// Issue #989: from the board on, the subject of the reinforcement group is among the student's grades in the main group.
registry.category("web_tour.tours").add("ems_grade_evaluation_reinforcement_tutor", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row td[name='group_id']:not(:contains('Tgrf Reinforcement'))", content: "The main group's evaluation", run: "click" },
        { trigger: ".o_grade_tutor tbody tr:contains('Reinforced Subject') td.o_grade_matrix_cell", content: "The reinforcement's subject, with the others" },
        { trigger: ".o_grade_tutor tbody tr:contains('Main Subject') td.o_grade_matrix_cell", content: "And the main group's own subject" },
    ],
});
