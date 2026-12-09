/** @odoo-module **/

// Shared by every tour driving one of the bespoke "grade matrix" grids
// (widget="grade_matrix" on ems.grade_session's form, and the ems.grade_tutor_matrix client
// action) - both render cells as plain <td>s (not standard field widgets), edited via a
// dblclick that renders a floating <input class="o_grade_matrix_input"> only while that one
// cell is active (removed again on blur). The tour engine's generic "click"/"edit" actions have
// no concept of this - the whole interaction (dblclick, wait for the input to render, focus it,
// type, blur to commit into the widget's own buffer) has to be driven by hand.
export function editGradeMatrixCell(selector, value) {
    return {
        trigger: selector,
        content: `Double-click a grade matrix cell and enter ${value}`,
        run: async (helpers) => {
            helpers.anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
            // OWL patches the DOM asynchronously after the dblclick handler flips edit.active -
            // one requestAnimationFrame isn't reliably enough, poll for a bit instead of
            // assuming a fixed number of frames covers it.
            let input = null;
            for (let i = 0; i < 50 && !input; i++) {
                input = helpers.anchor.querySelector("input.o_grade_matrix_input");
                if (!input) {
                    await new Promise((resolve) => setTimeout(resolve, 20));
                }
            }
            if (!input) {
                throw new Error("The grade matrix's floating edit input never appeared after the dblclick.");
            }
            input.focus();
            input.value = value;
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.blur();
        },
    };
}

// Issue #958: the grades have one entry, a line per evaluation (group and round). The steps that open
// one subject's session form from it: the evaluation, then (where the students' view is the default,
// from the board on) the "By subject" tab, then the subject in the pager. A null round takes any.
export function openEvaluationSubject(group, subject, round = "1") {
    return [
        {
            trigger: `.o_grade_evaluations_row${round ? `[data-round='${round}']` : ""}${group ? `:contains('${group}')` : ""}`,
            content: `Open the evaluation of ${group}`,
            run: "click",
        },
        {
            trigger: ".o_grade_evaluation",
            content: "The evaluation screen loaded",
            run: async (helpers) => {
                for (let i = 0; i < 50; i++) {
                    const tab = helpers.anchor.querySelector(".o_grade_evaluation_tab_subjects");
                    const select = helpers.anchor.querySelector(".o_grade_evaluation_subject_select");
                    if (tab && !select) {
                        tab.click();
                    }
                    if (select) {
                        const option = [...select.options].find((o) => o.textContent.includes(subject));
                        if (option && select.value !== option.value) {
                            select.value = option.value;
                            select.dispatchEvent(new Event("change", { bubbles: true }));
                        }
                        return;
                    }
                    await new Promise((resolve) => setTimeout(resolve, 100));
                }
                throw new Error("The subject pager never appeared.");
            },
        },
        {
            trigger: `.o_grade_evaluation .o_field_widget[name='subject_id']${subject ? `:contains('${subject}')` : ""}`,
            content: `The session of ${subject} is shown`,
        },
    ];
}

// The first (or the named group's) evaluation of the list, whatever its subjects: the students' view of
// the tutors, or the subjects' one while it is open.
export function openEvaluation(group = "") {
    return {
        trigger: group ? `.o_grade_evaluations_row:contains('${group}')` : ".o_grade_evaluations_row",
        content: "Open the evaluation from the list",
        run: "click",
    };
}
