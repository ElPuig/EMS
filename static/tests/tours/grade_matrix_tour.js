/** @odoo-module **/

import { registry } from "@web/core/registry";
import {
    clickGradeMatrixCell, editGradeMatrixCell, pressInGradeMatrixCell, typeInGradeMatrixCell,
    openEvaluationSubject, studentLinkSteps, typedWhileSavingSteps,
} from "@ems/../tests/tours/grade_matrix_helpers";

// A cell that does not open its edit box.
function editGradeMatrixCellRefused(selector) {
    return {
        trigger: selector,
        content: "Double-clicking opens no edit box",
        run: async (helpers) => {
            helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
            await new Promise((resolve) => setTimeout(resolve, 200));
            if (helpers.anchor.querySelector("input.o_grade_matrix_input")) {
                throw new Error("A saved PDAC opened its edit box for a teacher.");
            }
        },
    };
}

// The seeded session, from the evaluation list (named after ems.group's computed name: study acronym,
// course, acronym).
const openSeededSession = openEvaluationSubject("TGMX1A", "Test Subject (Grade Matrix Tour)");
const openSeededSessionOfRound = (round) => openEvaluationSubject("TGMX1A", "Test Subject (Grade Matrix Tour)", round);

// ems.grade_subject's form is create="0"/duplicate="0" (sessions are only created through the
// grade_evaluation_wizard, already covered by grade_subject_tour.js) - this tour opens a
// pre-seeded session from the evaluation list instead.
// A grade typed and applied in the grid of a session's form.
const gridEntrySteps = () => [
    {
        trigger: ".o_grade_matrix table tbody tr",
        content: "Grade matrix grid rendered with student rows",
    },
    editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "8"),
    {
        trigger: ".o_grade_autosave[data-state='saved']",
        content: "The grade is saved on its own",
    },
    {
        trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('8')",
        content: "The entered score persisted and re-rendered after apply",
    },
];

registry.category("web_tour.tours").add("ems_grade_matrix_entry", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        {
            trigger: ".o_data_row td[name=group_id]",
            content: "Evaluations list loaded: one line per group and round",
        },
        ...openSeededSession,
        ...gridEntrySteps(),
    ],
});

// The same on the form of a session past the open state (opened by its own address).
registry.category("web_tour.tours").add("ems_grade_matrix_ready", {
    test: true,
    steps: gridEntrySteps,
});

// Issue #958: columns 3 and 4 are RA1 and RA2.
registry.category("web_tour.tours").add("ems_grade_matrix_typed_while_saving", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        ...typedWhileSavingSteps(
            ".o_grade_matrix tbody tr:first-child td:nth-child(3)", ".o_grade_matrix tbody tr:first-child td:nth-child(4)"),
    ],
});

// Issue #878: moving to another session with the pager must show that session's grades. The grid
// reused its buffer and showed empty cells until the page was reloaded.
registry.category("web_tour.tours").add("ems_grade_matrix_pager", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openEvaluationSubject("TGMX1A", "Pager Subject (Grade Matrix Tour)"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('9')",
            content: "The first subject of the pager (alphabetical) shows its grade",
        },
        // Issue #958: the pager saves what is pending and moves on, without asking.
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "5"),
        {
            trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-right)",
            content: "Go to the other subject with a change still pending",
            run: "click",
        },
        { trigger: ".modal .modal-footer button.btn-secondary", content: "The pending analysis is offered on leaving: later", run: "click" },
        {
            trigger: "body:not(:has(.modal)) .o_grade_evaluation .o_field_widget[name='subject_id']:contains('Test Subject (Grade Matrix Tour)')",
            content: "The other subject is loaded",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('3')",
            content: "Its grade is shown without reloading the page",
        },
        {
            trigger: ".o_grade_tutor_navbtn:not(:disabled):has(.fa-chevron-left)",
            content: "Back to the first subject",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('5')",
            content: "The grade was saved when leaving it",
        },
    ],
});

// Issue #934: the outcomes' columns in natural order, RA2 before RA10.
registry.category("web_tour.tours").add("ems_grade_matrix_ra_order", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openEvaluationSubject("TGMX1A", "Order Subject (Grade Matrix Tour)"),
        {
            trigger: ".o_grade_matrix thead tr:has(th:nth-child(3):contains('RA1-')):has(th:nth-child(4):contains('RA2-')):has(th:nth-child(5):contains('RA10-'))",
            content: "RA1, RA2, RA10",
        },
    ],
});

// Issue #934: in the second sitting a blank outcome reads "Did not sit", never "Pending".
registry.category("web_tour.tours").add("ems_grade_matrix_second_sitting", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSessionOfRound("4"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child:has(td.o_grade_matrix_final:contains('NP')) td.o_grade_matrix_cell.o_grade_cell_pending:contains('Did not sit')",
            content: "Outcomes not sat, and the final grade NP",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_sep.o_grade_cell_pending:contains('Pending')",
            content: "The work placement still is",
        },
        // Issue #936: the foot tells them apart too.
        stat("not_sat", "RA1", "2"),
        stat("pending", "RA1", "0"),
        stat("not_sat", "internal", "2"),
        stat("not_sat", "final", "2"),
        stat("not_sat", "external", "0"),
        stat("pending", "external", "2"),
        // There is no loss of continuous assessment in the second sitting: "p" writes nothing.
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "p"),
        {
            trigger: ".o_grade_matrix:has(.o_grade_autosave) tbody tr:first-child td.o_grade_matrix_cell.o_grade_cell_pending:contains('Did not sit')",
            content: "Still not sat, and nothing to apply",
        },
    ],
});

// Issue #934: "P" typed in a cell is the loss of continuous assessment; over a selection, it fills it.
registry.category("web_tour.tours").add("ems_grade_matrix_pdac", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "p"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('PDAC')",
            content: "The cell reads PDAC",
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(2) td.o_grade_matrix_cell",
            content: "Select two outcomes of the second student and type P",
            run: async (helpers) => {
                const root = document.querySelector(".o_grade_matrix");
                const key = (name, shiftKey = false) =>
                    root.dispatchEvent(new KeyboardEvent("keydown", { key: name, shiftKey, bubbles: true }));
                helpers.anchor.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
                document.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
                await new Promise((resolve) => setTimeout(resolve, 100));
                key("ArrowRight", true);
                await new Promise((resolve) => setTimeout(resolve, 100));
                key("P");
                let input = null;
                for (let i = 0; i < 50 && !input; i++) {
                    await new Promise((resolve) => setTimeout(resolve, 20));
                    input = root.querySelector("input.o_grade_matrix_input");
                }
                input.focus();
                input.blur();
            },
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(2) td.o_grade_matrix_cell:contains('PDAC') + td.o_grade_matrix_cell:contains('PDAC')",
            content: "Both selected cells are PDAC",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied",
        },
        // In the evaluation it was set in, the teacher corrects it.
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "7"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('7')",
            content: "Corrected in the same evaluation",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply the correction",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied",
        },
    ],
});

// A PDAC carried over from an earlier evaluation: not the teacher's to take back.
registry.category("web_tour.tours").add("ems_grade_matrix_pdac_carried", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSessionOfRound("2"),
        editGradeMatrixCellRefused(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('PDAC')",
            content: "Still PDAC",
        },
    ],
});

// Issue #1091. Beta is the second row by surname; the fixture is the counts tour's.
registry.category("web_tour.tours").add("ems_grade_matrix_requested", {
    test: true,
    steps: () => [
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(2):not(:has(td.o_grade_cell_fail, td.o_grade_cell_pass)) td.o_grade_cell_requested.o_grade_cell_locked[title*='Convalidation requested']:contains(/^VR$/)",
            content: "The outcomes read VR and are locked",
            run: (helpers) => helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true })),
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(2):not(:has(input.o_grade_matrix_input)) td.o_grade_matrix_final.o_grade_cell_requested:contains(/^VR$/)",
            content: "No cell opens to type, and the final grade reads VR too",
        },
        stat("requested", "RA1", "1"),
        stat("failed", "RA1", "0 \\(0%\\)"),
        stat("evaluated", "RA1", "1 \\(100%\\)"),
        stat("requested", "internal", "1"),
        stat("requested", "final", "1"),
        stat("total", "final", "4"),
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(2) input.o_grade_matrix_notesinput",
            content: "The comment can still be written",
            run: "edit Waiting for the resolution && press Enter",
        },
        { trigger: ".o_grade_autosave[data-state='saved']", content: "Saved on its own" },
    ],
});

// Issue #919: the counts at the foot of the grid. Selected by data attributes, never by label.
function stat(row, col, text) {
    return {
        trigger: `.o_grade_matrix tfoot tr[data-stat="${row}"] td[data-col="${col}"]:contains(/^${text}$/)`,
        content: `${row} of ${col} is ${text}`,
    };
}


registry.category("web_tour.tours").add("ems_grade_matrix_stats", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        // Issue #922: neither the claims period (not published yet) nor the provisional switch.
        {
            trigger: ".o_form_sheet:not(:has(.o_field_widget[name='claim_date_from'])):not(:has(.o_field_widget[name='allow_provisional']))",
            content: "No claims period and no provisional check on an open session",
        },
        stat("passed", "RA1", "1 \\(50%\\)"),
        stat("failed", "RA1", "1 \\(50%\\)"),
        stat("evaluated", "RA1", "2 \\(100%\\)"),
        stat("pending", "RA1", "1"),
        stat("convalidated", "RA1", "1"),
        stat("total", "RA1", "4"),
        // Without the override column, the foot has no cell for it either (it shifted the figures).
        {
            trigger: ".o_grade_matrix tfoot tr[data-stat='total']:not(:has(td[data-col='override']))",
            content: "The foot's columns match the grid's",
        },
        stat("passed", "RA2", "2 \\(100%\\)"),
        stat("failed", "RA2", "0 \\(0%\\)"),
        stat("provisional", "RA2", "2"),
        stat("pending", "external", "3"),
        // Issue #924: the convalidated student is counted apart, out of the percentages.
        stat("passed", "internal", "1 \\(50%\\)"),
        stat("failed", "internal", "1 \\(50%\\)"),
        stat("pending", "internal", "1"),
        stat("convalidated", "internal", "1"),
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(3) td.o_grade_matrix_final.o_grade_cell_pass",
            content: "The convalidated final grade still reads as passed",
        },
        // Issue #927: Beta's failed outcome makes the final definitive with the placement pending.
        stat("passed", "final", "0 \\(0%\\)"),
        stat("failed", "final", "1 \\(100%\\)"),
        stat("pending", "final", "2"),
        stat("convalidated", "final", "1"),
        // Issue #934: an outcome or placement without a grade says so (Gamma); not a convalidated
        // student's (Delta, third row).
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(4) td.o_grade_cell_pending:contains('Pending')",
            content: "Gamma's outcomes are pending",
        },
        {
            trigger: ".o_grade_matrix tbody:not(:has(tr:nth-child(3) td.o_grade_cell_pending))",
            content: "Nothing pending for the convalidated student",
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(4) td.o_grade_matrix_sep.o_grade_cell_pending:contains('Pending')",
            content: "Gamma's work placement is pending",
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(4):has(td.o_grade_matrix_subject.o_grade_cell_pending:contains('Pending')) td.o_grade_matrix_final.o_grade_cell_pending:contains('Pending')",
            content: "And the centre and final grades that cannot be computed yet",
        },
        // Gamma is the last row by surname: the outcome's counts follow what is typed.
        editGradeMatrixCell(".o_grade_matrix tbody tr:nth-child(4) td.o_grade_matrix_cell", "2"),
        stat("passed", "RA1", "1 \\(33%\\)"),
        stat("failed", "RA1", "2 \\(67%\\)"),
        stat("pending", "RA1", "0"),
        {
            trigger: ".o_grade_matrix tfoot tr[data-stat='passed'] td[data-col='internal'].o_grade_cell_stale",
            content: "The computed columns wait for the apply",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "The grades are saved on their own",
        },
        stat("failed", "internal", "2 \\(67%\\)"),
        stat("evaluated", "internal", "3 \\(100%\\)"),
        // Issue #929: the provisional RA2 marks the centre and final grades too.
        stat("provisional", "internal", "3"),
        stat("provisional", "final", "1"),
        // Issue #928: a teacher is not offered to override the centre grade.
        {
            trigger: ".o_grade_matrix:not(:has(.o_grade_matrix_override))",
            content: "No override column for a teacher",
        },
    ],
});

// Issue #928: the Head of Studies above the teacher overrides a centre grade, ready to publish.
registry.category("web_tour.tours").add("ems_grade_matrix_override", {
    test: true,
    steps: () => [
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(4) td.o_grade_matrix_override input[type='checkbox']",
            content: "Override Gamma's centre grade",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix tbody tr:nth-child(4) input.o_grade_matrix_subinput",
            content: "Type the overriding grade",
            run: "edit 7 && press Tab",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply the override",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied",
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_matrix_stats_readonly", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_sheet:has(.o_field_widget[name='claim_date_from']):has(.o_field_widget[name='claim_date_to']):not(:has(.o_field_widget[name='allow_provisional']))",
            content: "A published session shows its claims period (issue #922)",
        },
        stat("passed", "RA1", "1 \\(50%\\)"),
        stat("total", "final", "4"),
    ],
});

registry.category("web_tour.tours").add("ems_grade_matrix_stats_no_external", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        stat("passed", "final", "1 \\(50%\\)"),
        {
            trigger: ".o_grade_matrix tfoot tr[data-stat='total'] td[data-col='external']:empty",
            content: "The work placement without weight is not counted",
        },
        {
            trigger: ".o_grade_matrix tbody:not(:has(td.o_grade_matrix_sep.o_grade_cell_pending))",
            content: "Nor pending (issue #934)",
        },
    ],
});

// Issue #923: the padlock is a Font Awesome glyph. The list groups by evaluation, then group: the
// second group header of the grid is the second evaluation's.
registry.category("web_tour.tours").add("ems_grade_matrix_locked", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openEvaluationSubject("TGMX1A", "Test Subject (Grade Matrix Tour)", "2"),
        {
            trigger: ".o_grade_matrix td.o_grade_cell_locked",
            content: "A passed outcome is locked, its padlock drawn with the icon font",
            run() {
                const { content, fontFamily } = window.getComputedStyle(this.anchor, "::after");
                if (!fontFamily.includes("FontAwesome") || content !== '"\uf023"') {
                    console.error(`Locked cell padlock: ${content} in ${fontFamily}`);
                }
            },
        },
    ],
});

// Issue #960: a grade typed in a cell is kept however the cell is left (a click on another cell, the
// up/down arrows, Shift+Tab), and Escape still discards it. Columns: 3 = RA1, 4 = RA2.
const teacherCell = (row, col) => `.o_grade_matrix tbody tr:nth-child(${row}) td:nth-child(${col})`;
function keptAndMoved(row, col, value, toRow, toCol) {
    return {
        trigger: `${teacherCell(row, col)} span:contains('${value}'):not(:has(input))`,
        content: `The ${value} is kept and the selection moved`,
        run: () => {
            if (!document.querySelector(`${teacherCell(toRow, toCol)}.o_grade_cell_anchor`)) {
                throw new Error(`The selection did not move to row ${toRow}, column ${toCol}.`);
            }
        },
    };
}
registry.category("web_tour.tours").add("ems_grade_matrix_keyboard", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        typeInGradeMatrixCell(teacherCell(1, 3), "6"),
        clickGradeMatrixCell(teacherCell(1, 4)),
        keptAndMoved(1, 3, "6", 1, 4),
        typeInGradeMatrixCell(teacherCell(1, 4), "7"),
        pressInGradeMatrixCell("ArrowDown"),
        keptAndMoved(1, 4, "7", 2, 4),
        typeInGradeMatrixCell(teacherCell(2, 4), "5"),
        pressInGradeMatrixCell("Tab", { shiftKey: true }),
        keptAndMoved(2, 4, "5", 2, 3),
        typeInGradeMatrixCell(teacherCell(2, 3), "4"),
        pressInGradeMatrixCell("ArrowUp"),
        keptAndMoved(2, 3, "4", 1, 3),
        typeInGradeMatrixCell(teacherCell(1, 3), "9"),
        pressInGradeMatrixCell("Escape"),
        {
            trigger: `${teacherCell(1, 3)} span:contains('6')`,
            content: "Escape discarded the 9",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved']",
            content: "Apply the four grades",
        },
        {
            trigger: ".o_grade_autosave[data-state='saved'], .o_grade_autosave[data-state='idle']",
            content: "Applied",
        },
    ],
});

// Issue #1012: in the teacher's grid too, the student's photo and name open their form in EMS.
registry.category("web_tour.tours").add("ems_grade_matrix_student_link", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openSeededSession,
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_c_last .o_grade_student_link:contains('Alpha')",
            content: "The surname links to the form too",
        },
        ...studentLinkSteps(
            ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_c_first .o_grade_student_link", ".o_grade_matrix_avatar",
            ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_c_last:contains('Alpha')", "Alpha",
        ),
    ],
});
