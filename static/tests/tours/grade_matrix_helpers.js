/** @odoo-module **/

// Shared by every tour driving one of the bespoke "grade matrix" grids
// (widget="grade_matrix" on ems.grade_subject's form, and the ems.grade_tutor_matrix client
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

// Issue #958: the grades have one entry, a line per evaluation (group and round). The steps that open
// one subject's session form from it: the open evaluation, then the subject in the pager. A null round
// takes any.
// The rows are told apart by the round's name, which for the second sitting (round "4") is translated.
function roundLabels(round) {
    const names = round === "4" ? ["Second sitting", "Segona", "Segunda"] : round ? [round] : [];
    return names.length ? names.map((name) => `:has(td[name='round']:contains('${name}'))`) : [""];
}

export function openEvaluationSubject(group, subject, round = "1") {
    return [
        {
            trigger: roundLabels(round).map((label) => `.o_data_row${group ? `:contains('${group}')` : ""}${label}` + " td[name='group_id']").join(", "),
            content: `Open the evaluation of ${group}`,
            run: "click",
        },
        {
            trigger: ".o_grade_evaluation",
            content: "The evaluation screen loaded",
            run: async (helpers) => {
                for (let i = 0; i < 50; i++) {
                    const select = helpers.anchor.querySelector(".o_grade_evaluation_subject_select");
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

// The first (or the named group's) evaluation of the list: the subjects' view while it is open, the
// students' one from the board on.
export function openEvaluation(group = "") {
    return {
        trigger: group ? `.o_data_row:contains('${group}') td[name='group_id']` : ".o_data_row td[name='group_id']",
        content: "Open the evaluation from the list",
        run: "click",
    };
}

// Issue #958: what is typed while a save is running is neither lost nor overwritten by its reload.
// The save is held back for a moment so that the second grade is typed in the middle of it.
export function typedWhileSavingSteps(firstCell, secondCell) {
    return [
        {
            trigger: firstCell,
            content: "Make the next save slow",
            run() {
                const { open, send } = XMLHttpRequest.prototype;
                XMLHttpRequest.prototype.open = function (method, url, ...args) {
                    this._slow = String(url).includes("apply_grade_changes");
                    return open.call(this, method, url, ...args);
                };
                XMLHttpRequest.prototype.send = function (body) {
                    if (this._slow) {
                        XMLHttpRequest.prototype.open = open;
                        XMLHttpRequest.prototype.send = send;
                        setTimeout(() => send.call(this, body), 2500);
                        return;
                    }
                    return send.call(this, body);
                };
            },
        },
        editGradeMatrixCell(firstCell, "6"),
        { trigger: ".o_grade_autosave[data-state='saving']", content: "The first grade is being saved" },
        editGradeMatrixCell(secondCell, "8"),
        { trigger: `.o_grade_autosave[data-state='saved']`, content: "Both end up saved", timeout: 15000 },
        { trigger: `${firstCell} span:contains('6')`, content: "The first one" },
        { trigger: `${secondCell} span:contains('8')`, content: "And the one typed meanwhile" },
    ];
}

// Issue #1012: a student's photo and name in a grade matrix open their form in a new tab. A tour can't
// follow a new tab, so it clicks the photo with the browser's "open" caught, checks it asked for a new
// tab while this one stays on the evaluation, and then loads that address here: the form must open,
// as the role running the tour, on the student named. Also used by the roll-call (issue #1042), whose
// link is the name alone: no photo inside it to click (an empty string).
export function studentLinkSteps(link, photo, stays, name) {
    const opened = [];
    return [
        {
            trigger: `${link}[target='_blank'][href*='/odoo/action-ems.action_student_kanban/'] ${photo}`.trim(),
            content: "Click the student's link",
            run(helpers) {
                odoo.loader.modules.get("@web/core/browser/browser").browser.open = (...args) => opened.push(args);
                return helpers.click();
            },
        },
        {
            trigger: stays,
            content: "The screen stays in this tab, and the form was asked for in a new one",
            run() {
                const [url, target] = opened[0] || [];
                if (target !== "_blank" || !url?.includes("/odoo/action-ems.action_student_kanban/")) {
                    throw new Error(`The student's form did not open in a new tab: ${JSON.stringify(opened)}`);
                }
                window.location.href = url;
            },
        },
        {
            trigger: `.o_form_view .o_breadcrumb .active:contains('${name}')`,
            content: "The student's form opened",
        },
    ];
}
