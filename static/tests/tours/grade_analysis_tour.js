/** @odoo-module **/

import { registry } from "@web/core/registry";
import { editGradeMatrixCell, openEvaluationSubject } from "@ems/../tests/tours/grade_matrix_helpers";

// Issue #917. Structural selectors only.
const FIRST_CELL = ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell";
const NOTICE = ".o_form_view .o_ems_analysis_notice";

// The teacher grades while somebody else grades the same cell, is warned before overwriting, is
// asked for the evaluation analysis, leaves it for later and then writes it.
registry.category("web_tour.tours").add("ems_grade_analysis_teacher", {
    test: true,
    steps: () => [
        ...openEvaluationSubject("", "", null),
        { trigger: NOTICE, content: "The analysis is announced as mandatory while grading" },
        {
            trigger: FIRST_CELL,
            content: "Somebody else changes the first grade meanwhile",
            async run() {
                const call = async (method, args) => {
                    const response = await fetch(`/web/dataset/call_kw/ems.grade_outcome_line/${method}`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            jsonrpc: "2.0",
                            method: "call",
                            params: { model: "ems.grade_outcome_line", method, args, kwargs: {} },
                        }),
                    });
                    return (await response.json()).result;
                };
                const ids = await call("search", [[["student_id.name", "=", "Claim Student"], ["outcome_id.acronym", "=", "RA1"]]]);
                await call("write", [ids, { score: 9 }]);
            },
        },
        editGradeMatrixCell(FIRST_CELL, "5"),
        {
            trigger: ".modal .modal-footer button:not(.btn-primary)",
            content: "Warned: cancel",
            run: "click",
        },
        { trigger: `body:not(:has(.modal)) ${FIRST_CELL} span:contains('5')`, content: "What was typed stays on screen" },
        { trigger: ".o_grade_autosave[data-state='failed'] button", content: "Not saved: retry", run: "click" },
        { trigger: ".modal .modal-footer button.btn-primary", content: "Overwrite", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_grade_autosave[data-state='saved']", content: "Saved" },
        { trigger: ".o_grade_evaluation_back", content: "Leave the subject", run: "click" },
        {
            trigger: ".modal .o_field_widget[name='analysis_results'] textarea",
            content: "The analysis is asked for on leaving, once grades have been saved",
        },
        { trigger: ".modal footer button.btn-secondary", content: "Later", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_list_view", content: "Left" },
        ...openEvaluationSubject("", "", null),
        { trigger: `body:not(:has(.modal)) ${NOTICE} button`, content: "Write it now", run: "click" },
        {
            trigger: "div[name='ems_analysis'] [name='analysis_results'] textarea",
            content: "Results",
            run: "edit Half passed",
        },
        {
            trigger: "div[name='ems_analysis'] [name='analysis_improvements'] textarea",
            content: "Improvements",
            run: "edit More practice",
        },
        {
            trigger: "div[name='ems_analysis'] [name='analysis_planning'] textarea",
            content: "Planning",
            run: "edit Complete",
        },
        { trigger: ".o_grade_evaluation .o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved" },
        { trigger: ".o_form_view:not(:has(.o_ems_analysis_notice))", content: "Nothing is missing any more" },
    ],
});

// The Head of Studies is told what is missing before the board, and may force the step.
registry.category("web_tour.tours").add("ems_grade_analysis_state_wizard", {
    test: true,
    steps: () => [
        {
            trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_grades']",
            content: "Open the Grades menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu [data-menu-xmlid='ems.menu_grade_evaluation_state_wizard']",
            content: "Open the wizard from its menu",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
            content: "By group",
            run: "click",
        },
        { trigger: ".o_field_widget[name='group_ids'] input", content: "Search the group", run: "edit TGC" },
        { trigger: ".o-autocomplete--dropdown-item:contains('TGC1A')", content: "Pick it", run: "click" },
        { trigger: ".modal .o_field_widget[name='target_state'] select", content: "To the board", run: "selectByLabel Board" },
        // Listed once the new target state is applied, which also rebuilds the board lines.
        { trigger: "div[name='analysis_warning']", content: "What is missing is listed" },
        { trigger: ".modal [name='board_meetings'] .o_data_row td[name='start_datetime']", content: "The board's date", run: "click" },
        { trigger: ".modal [name='board_meetings'] .o_selected_row [name='start_datetime'] input", content: "Type it", run: "edit 12/20/2030 10:00:00 && press Tab" },
        {
            trigger: ".modal footer:not(:has(button[name='action_apply_state'])) button[name='action_force_state']",
            content: "Apply gives way to Force next step",
            run: "click",
        },
        { trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_list_view", content: "Applied" },
    ],
});

// Issue #951: in the board the subject's teacher reads the analysis and sends it to the tutor.
registry.category("web_tour.tours").add("ems_grade_analysis_teacher_board", {
    test: true,
    steps: () => [
        { trigger: `${NOTICE} .o_ems_analysis_send`, content: "Told to send it to the tutor" },
        {
            trigger: "div[name='ems_analysis']:not(:has(textarea))",
            content: "Read only",
        },
    ],
});

// While the board is open the minute is not sent from here (issue #949: finishing the session sends
// it, and a missing analysis stops that), and what is missing is announced.
registry.category("web_tour.tours").add("ems_grade_analysis_minute", {
    test: true,
    steps: () => [
        { trigger: ".o_form_view div[name='board_analysis_alert']", content: "The missing analyses are announced" },
        { trigger: ".o_form_view div[name='block_board_analysis'] .o_data_row", content: "One row per subject" },
        {
            // Issue #958: the evaluation sends it; the tutor has no action of their own left.
            trigger: ".o_form_view:not(:has(button[name='action_open_submit_dialog'])):not(:has(.o_ems_actions_toggle))",
            content: "Send for approval is not offered",
        },
        // Issue #959: the tutor writes what the subject's teachers left, from the minute itself.
        {
            trigger: "div[name='block_board_analysis'] .o_data_row td[name='subject_id']",
            content: "Open the subject's analysis",
            run: "click",
        },
        { trigger: ".modal [name='analysis_results'] textarea", content: "Results", run: "edit Half passed" },
        { trigger: ".modal [name='analysis_improvements'] textarea", content: "Improvements", run: "edit More practice" },
        { trigger: ".modal [name='analysis_planning'] textarea", content: "Planning", run: "edit Complete" },
        { trigger: ".modal footer button.btn-primary", content: "Save analysis", run: "click" },
        {
            trigger: "body:not(:has(.modal)) div[name='block_board_analysis'] td[name='analysis_results']:contains('Half passed')",
            content: "The minute shows it",
        },
        { trigger: ".o_form_view:not(:has(div[name='board_analysis_alert']))", content: "Nothing is missing any more" },
    ],
});

// The analyses of past evaluations, from their menu.
registry.category("web_tour.tours").add("ems_grade_analysis_archive", {
    test: true,
    steps: () => [
        { trigger: ".o_list_view .o_group_header", content: "Grouped by course", run: "click" },
        { trigger: ".o_list_view .o_group_header + .o_group_header", content: "... and study", run: "click" },
        { trigger: ".o_list_view .o_data_row td[name='subject_id']", content: "Open one", run: "click" },
        {
            trigger: ".o_form_view [name='analysis_results']:contains('Archived text')",
            content: "Its texts are readable",
        },
    ],
});
