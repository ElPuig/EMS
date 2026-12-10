/** @odoo-module **/

// Where a key pressed in a grade matrix's edit box moves the selection, once the grade typed is kept:
// Enter and the up/down arrows change row (Shift+Enter goes up), Tab changes column (Shift+Tab to the
// left), and the left/right arrows only at the edge of the text, so a grade can still be corrected
// inside the box. Null: the key stays in the box. Shared by the teacher's grid (grade_matrix_field)
// and the tutor's (grade_tutor_matrix), which both keep what was typed before moving.
export function editKeyMove(ev) {
    switch (ev.key) {
        case "Enter":
            return { dr: ev.shiftKey ? -1 : 1, dc: 0 };
        case "ArrowDown":
            return { dr: 1, dc: 0 };
        case "ArrowUp":
            return { dr: -1, dc: 0 };
        case "Tab":
            return { dr: 0, dc: ev.shiftKey ? -1 : 1 };
        case "ArrowRight":
        case "ArrowLeft": {
            const input = ev.target;
            const edge = ev.key === "ArrowRight" ? input.value.length : 0;
            if (input.selectionStart === edge && input.selectionEnd === edge) {
                return { dr: 0, dc: ev.key === "ArrowRight" ? 1 : -1 };
            }
            return null;
        }
    }
    return null;
}
