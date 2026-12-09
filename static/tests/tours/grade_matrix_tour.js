/** @odoo-module **/

import { registry } from "@web/core/registry";
import {
    clickGradeMatrixCell, editGradeMatrixCell, pressInGradeMatrixCell, typeInGradeMatrixCell,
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

// The action groups by round then group (see menu.xml), so the seeded session starts inside a
// collapsed group row, named after ems.group's computed name (study acronym, course, acronym).
const openSeededSession = [
    {
        trigger: ".o_list_view .o_group_header:contains('TGMX1A')",
        content: "Expand the seeded session's group",
        run: "click",
    },
    {
        trigger: ".o_list_view .o_data_row td[name='subject_id']:contains('Test Subject (Grade Matrix Tour)')",
        content: "Open the seeded grade session",
        run: "click",
    },
];

// ems.grade_session's form is create="0"/duplicate="0" (sessions are only created through the
// grade_session_wizard, already covered by grade_session_tour.js) - this tour opens a
// pre-seeded session from the list instead, matching the "existing record from a list" pattern
// already used by strike_tour.js's ems_strike_consult.
registry.category("web_tour.tours").add("ems_grade_matrix_entry", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Grade sessions list loaded",
        },
        ...openSeededSession,
        {
            trigger: ".o_grade_matrix table tbody tr",
            content: "Grade matrix grid rendered with student rows",
        },
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "8"),
        {
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply changes is enabled now that the buffer is dirty",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('8')",
            content: "The entered score persisted and re-rendered after apply",
        },
    ],
});

// Issue #878: moving to another session with the pager must show that session's grades. The grid
// reused its buffer and showed empty cells until the page was reloaded.
registry.category("web_tour.tours").add("ems_grade_matrix_pager", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            trigger: ".o_list_view .o_group_header:contains('TGMX1A')",
            content: "Expand the seeded sessions' group",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='subject_id']:contains('Test Subject (Grade Matrix Tour)')",
            content: "Open the first session (its first cell graded 3)",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('3')",
            content: "The first session's grade is shown",
        },
        // Unapplied changes: the pager asks first (structural selectors, the admin's language varies).
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "5"),
        {
            trigger: ".o_pager_next",
            content: "Try to go to the other session with an unapplied change",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer button:not(.btn-primary)",
            content: "Warned: stay",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='subject_id']:contains('Test Subject (Grade Matrix Tour)')",
            content: "Still on the first session",
        },
        {
            trigger: ".o_pager_next",
            content: "Go to the other session again",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer button.btn-primary",
            content: "Warned: leave and discard",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='subject_id']:contains('Pager Subject (Grade Matrix Tour)')",
            content: "The other session is loaded",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('9')",
            content: "Its grade is shown without reloading the page",
        },
    ],
});

// Issue #934: the outcomes' columns in natural order, RA2 before RA10.
registry.category("web_tour.tours").add("ems_grade_matrix_ra_order", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            trigger: ".o_list_view .o_group_header:contains('TGMX1A')",
            content: "Expand the seeded sessions' group",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='subject_id']:contains('Order Subject (Grade Matrix Tour)')",
            content: "Open the session with ten outcomes or more",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix thead tr:has(th:nth-child(3):contains('RA1-')):has(th:nth-child(4):contains('RA2-')):has(th:nth-child(5):contains('RA10-'))",
            content: "RA1, RA2, RA10",
        },
    ],
});

// Issue #934: in the second sitting a blank outcome reads "Did not sit", never "Pending".
registry.category("web_tour.tours").add("ems_grade_matrix_second_sitting", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        ...openSeededSession,
        {
            trigger: ".o_grade_matrix tbody tr:first-child:has(td.o_grade_matrix_final:contains('NP')) td.o_grade_matrix_cell.o_grade_cell_pending:contains('Did not sit')",
            content: "Outcomes not sat, and the final grade NP",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_sep.o_grade_cell_pending:contains('Pending')",
            content: "The work placement still is",
        },
        // There is no loss of continuous assessment in the second sitting: "p" writes nothing.
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "p"),
        {
            trigger: ".o_grade_matrix:has(.o_grade_matrix_toolbar button:disabled) tbody tr:first-child td.o_grade_matrix_cell.o_grade_cell_pending:contains('Did not sit')",
            content: "Still not sat, and nothing to apply",
        },
    ],
});

// Issue #934: "P" typed in a cell is the loss of continuous assessment; over a selection, it fills it.
registry.category("web_tour.tours").add("ems_grade_matrix_pdac", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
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
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer button.btn-secondary",
            content: "The pending analysis is offered: later",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix_toolbar button:disabled",
            content: "Applied",
        },
        // In the evaluation it was set in, the teacher corrects it.
        editGradeMatrixCell(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell", "7"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('7')",
            content: "Corrected in the same evaluation",
        },
        {
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply the correction",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer button.btn-secondary",
            content: "The pending analysis is offered: later",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix_toolbar button:disabled",
            content: "Applied",
        },
    ],
});

// A PDAC carried over from an earlier evaluation: not the teacher's to take back.
registry.category("web_tour.tours").add("ems_grade_matrix_pdac_carried", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        ...openSeededSession,
        editGradeMatrixCellRefused(".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell"),
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('PDAC')",
            content: "Still PDAC",
        },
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
    url: "/odoo/action-ems.action_grade_session_tree",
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
        stat("passed", "internal", "2 \\(67%\\)"),
        stat("failed", "internal", "1 \\(33%\\)"),
        stat("pending", "internal", "1"),
        // Issue #927: Beta's failed outcome makes the final definitive with the placement pending.
        stat("passed", "final", "1 \\(50%\\)"),
        stat("failed", "final", "1 \\(50%\\)"),
        stat("pending", "final", "2"),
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
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply changes",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer button.btn-secondary",
            content: "The pending analysis is offered: later",
            run: "click",
        },
        stat("failed", "internal", "2 \\(50%\\)"),
        stat("evaluated", "internal", "4 \\(100%\\)"),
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
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        ...openSeededSession,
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
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply the override",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix_toolbar button:disabled",
            content: "Applied",
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_matrix_stats_readonly", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        ...openSeededSession,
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
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        ...openSeededSession,
        stat("passed", "final", "2 \\(67%\\)"),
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
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            trigger: ".o_list_view tbody tr:nth-child(4) .o_group_name",
            content: "Expand the second evaluation's group",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='subject_id']",
            content: "Open the second evaluation's session",
            run: "click",
        },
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
    url: "/odoo/action-ems.action_grade_session_tree",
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
            trigger: ".o_grade_matrix_toolbar button:not(:disabled)",
            content: "Apply the four grades",
            run: "click",
        },
        {
            trigger: ".o_grade_matrix_toolbar button:disabled",
            content: "Applied",
        },
    ],
});
