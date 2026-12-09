/** @odoo-module **/

// Shared by every tour driving one of the bespoke "grade matrix" grids
// (widget="grade_matrix" on ems.grade_session's form, and the ems.grade_tutor_matrix client
// action) - both render cells as plain <td>s (not standard field widgets), edited via a
// dblclick that renders a floating <input class="o_grade_matrix_input"> only while that one
// cell is active (removed again when the cell is left). The tour engine's generic "click"/"edit"
// actions have no concept of this - the whole interaction (dblclick, wait for the input to render,
// focus it, type, leave the cell to commit into the widget's own buffer) has to be driven by hand.
async function openEditBox(anchor) {
    anchor.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    // OWL patches the DOM asynchronously after the dblclick handler flips edit.active - one
    // requestAnimationFrame isn't reliably enough, poll for a bit instead of assuming a fixed
    // number of frames covers it.
    let input = null;
    for (let i = 0; i < 50 && !input; i++) {
        input = anchor.querySelector("input.o_grade_matrix_input");
        if (!input) {
            await new Promise((resolve) => setTimeout(resolve, 20));
        }
    }
    if (!input) {
        throw new Error("The grade matrix's floating edit input never appeared after the dblclick.");
    }
    input.focus();
    return input;
}

// Types the value and leaves the edit box open: the next step decides how the cell is left.
export function typeInGradeMatrixCell(selector, value) {
    return {
        trigger: selector,
        content: `Double-click a grade matrix cell and type ${value}`,
        run: async (helpers) => {
            const input = await openEditBox(helpers.anchor);
            input.value = value;
            input.dispatchEvent(new Event("input", { bubbles: true }));
        },
    };
}

export function editGradeMatrixCell(selector, value) {
    const step = typeInGradeMatrixCell(selector, value);
    return {
        ...step,
        content: `Double-click a grade matrix cell and enter ${value}`,
        run: async (helpers) => {
            await step.run(helpers);
            helpers.anchor.querySelector("input.o_grade_matrix_input").blur();
        },
    };
}

// A key pressed in the open edit box (Enter, Tab, the arrows, Escape).
export function pressInGradeMatrixCell(key, { shiftKey = false } = {}) {
    return {
        trigger: "input.o_grade_matrix_input",
        content: `Press ${shiftKey ? "Shift+" : ""}${key} in the edit box`,
        run: (helpers) => {
            helpers.anchor.dispatchEvent(new KeyboardEvent("keydown", { key, shiftKey, bubbles: true, cancelable: true }));
        },
    };
}

// A click on another cell: the grid acts on mousedown (selection and drag).
export function clickGradeMatrixCell(selector) {
    return {
        trigger: selector,
        content: "Click another cell of the grade matrix",
        run: (helpers) => {
            helpers.anchor.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
            document.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
        },
    };
}
