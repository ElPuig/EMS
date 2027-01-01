/** @odoo-module **/

import { registry } from "@web/core/registry";
import {
    clickGradeMatrixCell, editGradeMatrixCell, pressInGradeMatrixCell, typeInGradeMatrixCell,
    openEvaluation, studentLinkSteps, typedWhileSavingSteps,
} from "@ems/../tests/tours/grade_matrix_helpers";

// The students' view of an evaluation ("Planning and Grading > Grades > Evaluation") is a
// bespoke OWL component, structurally unrelated to the standard list/form views - like the
// daily roll-call screen (ems_attendance_session_view), a crash here would fail the whole
// screen, not just a widget. It had zero tour coverage before this. Renders one student at a
// time (paginated), aggregating every subject the tutor's group has an open grade session for.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_entry", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        {
            trigger: ".o_grade_tutor_pager",
            content: "The tutor matrix loaded with the first (only) tutored group/student",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child:has(td:nth-child(3)[title^='RA2 ']):has(td:nth-child(4)[title^='RA10 '])",
            content: "Issue #934: the outcomes in natural order",
        },
        {
            trigger: ".o_grade_tutor_name:contains('Alpha')",
            content: "First student (sorted by lastname) is shown",
        },
        editGradeMatrixCell(".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell", "7"),
        {
            trigger: ".o_grade_autosave:not([data-state='idle'])",
            content: "The buffer is dirty: the automatic save is pending",
        },
        {
            trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)",
            content: "Page to the second student without waiting for the save",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor_name:contains('Beta')",
            content: "Second student is now shown - pagination renders correctly too",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Issue #954: switching student applied the first one's grade, nothing is pending",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_cell_pending:contains('Pending')",
            content: "Issue #934: an outcome without a grade says so",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_sep.o_grade_cell_pending:contains('Pending')",
            content: "And so does the work placement",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_final.o_grade_cell_pending:contains('Pending')",
            content: "And the final grade that cannot be computed yet",
        },
        // Issue #934: "P" in the tutors' view too.
        editGradeMatrixCell(".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell", "p"),
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell span:contains('PDAC')",
            content: "The cell reads PDAC",
        },
        {
            trigger: ".o_grade_tutor_student_select",
            content: "Issue #954: back to the first student from the list, without applying",
            run: "select 0",
        },
        {
            trigger: ".o_grade_tutor_name:contains('Alpha')",
            content: "The first student is shown again",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell span:contains('7')",
            content: "With the grade applied when leaving them",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "And the second student's PDAC applied too: nothing pending",
        },
    ],
});

// Issue #954 with the one entry of #958: leaving the evaluation for another group's applies the
// pending grades, without asking.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_group_switch", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_data_row:contains('TGTM1A') td[name='group_id']", content: "The first group", run: "click" },
        { trigger: ".o_grade_tutor_name:contains('Alpha')", content: "Its first student" },
        editGradeMatrixCell(".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell", "7"),
        { trigger: ".o_grade_autosave:not([data-state='idle'])", content: "A grade is pending" },
        { trigger: ".o_grade_evaluation_back", content: "Back to the list without applying", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_data_row:contains('TGTM1B') td[name='group_id']", content: "No dialog: open the other group", run: "click" },
        { trigger: ".o_grade_tutor_name:contains('Gamma')", content: "The other group's student" },
    ],
});

// Issue #958: the orientative outcomes are ticked from the subject's row, for the whole group.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_requested", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        {
            trigger: ".o_grade_tutor tbody tr:first-child:not(:has(td.o_grade_cell_pending)) td.o_grade_matrix_cell.o_grade_cell_requested.o_grade_cell_locked:contains(/^VR$/)",
            content: "Issue #1091: the outcomes read VR and are locked",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_sep.o_grade_cell_requested:contains(/^VR$/)",
            content: "So does the work placement",
            run: (helpers) => helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true })),
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child:not(:has(input.o_grade_matrix_input)) td.o_grade_matrix_final.o_grade_cell_requested[title*='Convalidation requested']:contains(/^VR$/)",
            content: "And the final grade; no cell opens to type",
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_tutor_matrix_orientative", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        editGradeMatrixCell(".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell", "7"),
        { trigger: ".o_grade_tutor tbody tr:first-child .o_grade_tutor_provisional", content: "The subject's menu", run: "click" },
        { trigger: ".o_grade_tutor_provisional_menu input[data-outcome='RA1']", content: "RA1 is orientative", run: "click" },
        { trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell span:contains('7*')", content: "Shown at once" },
        { trigger: ".o_grade_autosave[data-state='saved']", content: "Saved on its own" },
        { trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']", content: "Applied" },
        { trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell span:contains('7*')", content: "And kept after reloading" },
    ],
});

registry.category("web_tour.tours").add("ems_grade_tutor_matrix_typed_while_saving", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        ...typedWhileSavingSteps(
            ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell:nth-child(2)",
            ".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell:nth-child(3)"),
    ],
});

// Issue #958: opening the minute from the whole group's view keeps the evaluation's name on the way back.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_minute_breadcrumb", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_ems_board_mode_group", content: "The whole group", run: "click" },
        { trigger: ".o_grade_evaluation_group .o_form_view", content: "Its form is embedded" },
        { trigger: ".o_grade_evaluation_minute", content: "Open the minute", run: "click" },
        { trigger: ".o_control_panel .breadcrumb-item:contains('TGTM1A')", content: "The evaluation keeps its name" },
    ],
});

// Issue #1014: the teachers who graded each subject, under its name, hidden from a checkbox that the
// browser remembers.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_teachers", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Start with the teachers shown, whatever an earlier run left",
            run() {
                window.localStorage.removeItem("ems.grade_tutor_matrix.hide_teachers");
            },
        },
        openEvaluation("TGTM1A"),
        {
            trigger: ".o_grade_tutor tbody tr:first-child .o_grade_tutor_teachers:contains('Test Teacher (Grade Tutor Matrix Tour)')",
            content: "The subject's teacher is under its name",
        },
        {
            trigger: ".o_grade_tutor tbody tr.o_grade_tutor_row_closed .o_grade_tutor_teachers:contains('Other Group Teacher (Grade Tutor Matrix Tour)')",
            content: "And the teacher of the module taken with another group",
        },
        {
            trigger: ".o_grade_tutor_teachers_toggle input:checked",
            content: "Hide the teachers",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child .o_grade_tutor_subject:not(:has(.o_grade_tutor_teachers))",
            content: "The teachers are gone",
        },
        {
            trigger: ".o_grade_evaluation",
            content: "Reload the screen",
            run() {
                window.location.reload();
            },
            expectUnloadPage: true,
        },
        {
            trigger: ".o_grade_tutor_teachers_toggle input:not(:checked)",
            content: "The choice is remembered",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child .o_grade_tutor_subject:not(:has(.o_grade_tutor_teachers))",
            content: "Still without the teachers",
        },
        {
            trigger: ".o_grade_tutor_teachers_toggle input",
            content: "Show them again",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child .o_grade_tutor_teachers:contains('Test Teacher (Grade Tutor Matrix Tour)')",
            content: "The teachers are back",
        },
    ],
});

// Issue #958: the screen has its own address (what a reload asks for), and comes back to the student.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_reload", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)", content: "Second student", run: "click" },
        { trigger: ".o_grade_tutor_name:contains('Beta')", content: "Shown" },
        {
            trigger: ".o_grade_evaluation",
            content: "The address names the evaluation",
            run() {
                if (!/\/evaluations\/\d+\/evaluation$/.test(window.location.pathname)) {
                    throw new Error(`Unexpected address ${window.location.pathname}`);
                }
                window.location.reload();
            },
            expectUnloadPage: true,
        },
        { trigger: ".o_grade_tutor_name:contains('Beta')", content: "Back on the same evaluation and student" },
    ],
});

// Issue #958: a module another group has already closed stays in sight, read only.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_closed_elsewhere", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation("TGTM1A"),
        { trigger: ".o_grade_tutor tbody tr.o_grade_tutor_row_closed:contains('Zzz closed elsewhere')", content: "Shown as closed" },
        {
            trigger: ".o_grade_tutor tbody tr.o_grade_tutor_row_closed td.o_grade_matrix_cell",
            content: "A closed cell opens no edit box",
            run: async (helpers) => {
                helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
                await new Promise((resolve) => setTimeout(resolve, 200));
                if (document.querySelector("input.o_grade_matrix_input")) {
                    throw new Error("A closed module opened an edit box.");
                }
            },
        },
        editGradeMatrixCell(".o_grade_tutor tbody tr:not(.o_grade_tutor_row_closed) td.o_grade_matrix_cell", "7"),
        { trigger: ".o_grade_autosave:not([data-state='idle'])", content: "The open module is still editable" },
    ],
});

// Issue #898: once the evaluation is in the board, the student's two comments of the board minute are
// written below the grid and applied with the grades.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_board_comments", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        {
            trigger: ".o_grade_tutor_name:contains('Alpha')",
            content: "The first student is shown",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_tutor_notes",
            content: "The teacher's comment is typed on click",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child input.o_grade_tutor_notes_edit",
            content: "Type it",
            run: "edit Teacher note from the tour",
        },
        {
            trigger: ".o_grade_tutor_board_summary:has(strong:contains('-'))",
            content: "The outcomes summary of the student: evaluated, passed and the rate",
        },
        {
            trigger: ".o_grade_tutor_board input[name='works']:not(:disabled)",
            content: "Tick that the student has a job",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor_board select[name='decision']:not(:disabled)",
            content: "The 2nd evaluation's forecast",
            run: "select repeat_risk",
        },
        {
            trigger: ".o_grade_tutor_board input[name='dropout']:not(:disabled)",
            content: "Tick that the student drops out",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor_board textarea[name='comments']:not([readonly])",
            content: "Type the teaching team's comment",
            run: "edit Team comment from the tour",
        },
        {
            trigger: ".o_grade_tutor_board textarea[name='family_comment']:not([readonly])",
            content: "Type the comment for the family",
            run: "edit Family comment from the tour",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply the changes",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied and reloaded",
        },
        {
            trigger: ".o_grade_tutor tbody tr:first-child td.o_grade_tutor_notes[data-tooltip='Teacher note from the tour'] .o_grade_tutor_notes_text:contains('Teacher note from the tour')",
            content: "The comment is shown wrapped in the row, whole in its tooltip",
        },
        {
            trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)",
            content: "Page to the second student",
            run: "click",
        },
        {
            trigger: ".o_grade_tutor_name:contains('Beta')",
            content: "Second student shown",
        },
        {
            trigger: ".o_grade_tutor_board textarea[name='comments']",
            content: "The second student's boxes are their own (empty)",
            run() {
                if (this.anchor.value) {
                    throw new Error(`Expected an empty comment, got "${this.anchor.value}"`);
                }
            },
        },
    ],
});

// Issue #949: the tutor starts the board, writes on the whole group, comes back to the same student
// and finishes the session.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_board_session", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_ems_board_stepper .o_ems_board_start", content: "Start the session", run: "click" },
        { trigger: ".modal-footer .btn-primary", content: "Confirm", run: "click" },
        { trigger: ".o_ems_board_started", content: "Started" },
        { trigger: ".o_ems_board_seen:contains('1 / 2')", content: "The student on screen counts as seen" },
        { trigger: ".o_ems_board_finish", content: "Finishing too soon", run: "click" },
        { trigger: ".modal-footer .btn-primary", content: "Confirm", run: "click" },
        { trigger: ".modal div[role='alert']:contains('Beta')", content: "Refused, saying who is missing" },
        { trigger: ".modal-footer .btn-primary", content: "Close", run: "click" },
        { trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)", content: "Second student", run: "click" },
        { trigger: ".o_grade_tutor_name:contains('Beta')", content: "Shown" },
        { trigger: "body:not(:has(.modal)) .o_ems_board_seen:contains('2 / 2')", content: "Everybody seen" },
        { trigger: ".o_grade_tutor_board textarea[name='comments']", content: "Pending on the student", run: "edit Applied on switching" },
        { trigger: ".o_grade_evaluation_progress [data-value='board'].o_arrow_button_current", content: "The evaluation's progress in the bar" },
        { trigger: ".o_grade_evaluation_minute", content: "And the way to the minute, while on the students" },
        { trigger: ".o_ems_board_mode_group", content: "The whole group", run: "click" },
        { trigger: ".o_grade_evaluation_group:not(:has(.o_statusbar_status:visible)) .o_form_view", content: "The same bar: the form shows no progress of its own" },
        {
            trigger: ".o_form_view:not(:has(div[name='block_board_students'])) div[name='block_board_difficulties'] td[name='tests']",
            content: "The group's difficulties, without the students",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='block_board_difficulties'] .o_field_widget[name='tests'] textarea",
            content: "Write a test",
            run: "edit Written by the tour",
        },
        // Issue #1022: saved on its own, without leaving the view or the field.
        { trigger: ".o_grade_autosave[data-state='saved']", content: "Saved while staying on the group" },
        {
            trigger: ".o_form_view div[name='block_board_difficulties'] .o_field_widget[name='tests'] textarea",
            content: "Still writing where one was",
            run() {
                if (document.activeElement !== this.anchor) {
                    throw new Error("The automatic save took the cursor out of the field.");
                }
            },
        },
        { trigger: ".o_ems_board_mode_student", content: "Back to the students", run: "click" },
        { trigger: ".o_grade_tutor_name:contains('Beta')", content: "The same student" },
        { trigger: ".o_ems_board_finish", content: "Finish the session", run: "click" },
        { trigger: ".modal-footer .btn-primary", content: "Confirm", run: "click" },
        { trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='to_approve']", content: "The minute waits for approval" },
    ],
});

// Issue #1022: a refused automatic save says so and can be retried, and what is pending can be saved
// by hand, from the bar.
const testsBox = ".o_form_view div[name='block_board_difficulties'] .o_field_widget[name='tests'] textarea";
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_board_group_save_failed", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_ems_board_mode_group", content: "The whole group", run: "click" },
        {
            trigger: ".o_form_view div[name='block_board_difficulties'] td[name='tests']",
            content: "The group's difficulties",
            run: "click",
        },
        { trigger: testsBox, content: "Write a test", run: "edit Refused once" },
        { trigger: ".o_grade_autosave[data-state='failed']", content: "Not saved" },
        { trigger: ".o_grade_autosave[data-state='failed'] button", content: "Retry", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_grade_autosave[data-state='saved']", content: "Saved on the retry" },
        {
            trigger: ".o_form_view div[name='block_board_difficulties'] td[name='tests']",
            content: "Back to the cell",
            run: "click",
        },
        { trigger: testsBox, content: "Write again", run: "edit Saved by hand" },
        { trigger: ".o_grade_autosave[data-state='pending'] button", content: "Save from the bar", run: "click" },
        { trigger: ".o_grade_autosave[data-state='saved']", content: "Saved by hand" },
    ],
});

// Issue #949: the 3rd evaluation reads the grades again and proposes the enrollment from this view.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_decision_round", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_grade_tutor_board select[name='decision']", content: "Repeats", run: "select repeat" },
        { trigger: ".o_grade_tutor_propose", content: "The proposal is offered" },
        { trigger: ".o_grade_tutor_refresh", content: "Read the grades again", run: "click" },
        { trigger: ".modal-footer .btn-primary", content: "Confirm", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_grade_tutor_refresh", content: "Read" },
        { trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']", content: "Nothing pending" },
    ],
});

// Issue #936: 2 students with 3 outcomes, one of them graded right before finishing: 5 are missing.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_finish_third", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_ems_board_seen:contains('1 / 2')", content: "The first student seen" },
        { trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)", content: "Second student", run: "click" },
        { trigger: ".o_ems_board_seen:contains('2 / 2')", content: "Everybody seen" },
        editGradeMatrixCell(".o_grade_tutor tbody tr:first-child td.o_grade_matrix_cell", "7"),
        { trigger: ".o_ems_board_finish", content: "Finish the session", run: "click" },
        {
            trigger: ".modal-body:contains('cannot be finalised'):contains('5 without a grade (TGTM)')",
            content: "What is missing, without the grade just typed",
        },
        { trigger: ".modal-footer .btn-primary", content: "Finish anyway", run: "click" },
        { trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='to_approve']", content: "Finished" },
    ],
});

// Issue #960: a grade typed in a cell is kept when another cell is clicked and with Shift+Tab, which
// moves to the left. One subject, so one row: columns 2 = RA1, 3 = RA2.
const tutorCell = (col) => `.o_grade_tutor tbody tr:first-child td:nth-child(${col})`;
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_keyboard", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        {
            trigger: ".o_grade_tutor_name:contains('Alpha')",
            content: "The first student is shown",
        },
        typeInGradeMatrixCell(tutorCell(2), "6"),
        clickGradeMatrixCell(tutorCell(3)),
        {
            trigger: `${tutorCell(2)} span:contains('6')`,
            content: "The 6 is kept",
        },
        {
            trigger: `${tutorCell(3)}.o_grade_cell_anchor`,
            content: "And the clicked cell is selected",
        },
        typeInGradeMatrixCell(tutorCell(3), "7"),
        pressInGradeMatrixCell("Tab", { shiftKey: true }),
        {
            trigger: `${tutorCell(3)} span:contains('7')`,
            content: "The 7 is kept",
        },
        {
            trigger: `${tutorCell(2)}.o_grade_cell_anchor`,
            content: "Shift+Tab went to the left",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply both grades",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied",
        },
    ],
});

// Issue #1012: the student's photo and name open their form in EMS.
registry.category("web_tour.tours").add("ems_grade_tutor_matrix_student_link", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        { trigger: ".o_grade_tutor_name:contains('Alpha')", content: "The first student is shown" },
        ...studentLinkSteps(".o_grade_tutor_student", ".o_grade_tutor_avatar", ".o_grade_tutor_name:contains('Alpha')", "Alpha"),
    ],
});
