/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Deleting a record added to the academic history by mistake (issue #984), as the secretariat:
// the entry of the record form's Actions dropdown, the confirmation that says what is deleted, and
// what the user is left on afterwards: the reloaded student form, or the record's own list.

function confirmDeletion(text) {
    return [
        {
            trigger: `.modal div[name='summary']:contains('${text}')`,
            content: "The confirmation says what is deleted",
        },
        {
            trigger: ".modal footer button[name='action_delete']",
            content: "Delete it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "Every dialog is closed",
        },
    ];
}

// From the student's own history: the record opens in a dialog, over the student form, so the
// steps are scoped to the dialog's status bar rather than going through clickAction (the student
// form underneath has an Actions dropdown of its own).
registry.category("web_tour.tours").add("ems_history_record_delete", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook a[name='studies']",
            content: "Open the Studies tab",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='history_line_ids'] .o_data_row:contains('2076-2077') td.o_data_cell",
            content: "Open the wrong record",
            run: "click",
        },
        {
            trigger: ".modal .o_form_statusbar .o_ems_actions_toggle",
            content: "Open the record's Actions dropdown",
            run: "click",
        },
        {
            trigger: ".o_ems_actions_menu .o_ems_grade_review",
            content: "The grade review is offered there too",
        },
        {
            trigger: ".o_ems_actions_menu button[name='action_open_delete_wizard']",
            content: "Delete the record",
            run: "click",
        },
        ...confirmDeletion("2076-2077"),
        {
            // The student form is reloaded underneath: wait for it, whichever tab it comes back on.
            trigger: ".o_form_view .o_notebook a[name='studies']",
            content: "The student form is reloaded: back on its Studies tab",
            async run() {
                const deadline = Date.now() + 8000;
                const done = () => document.querySelector(
                    ".o_form_view div[name='history_line_ids'] .o_data_row") &&
                    ![...document.querySelectorAll(".o_form_view div[name='history_line_ids'] .o_data_row")]
                        .some((row) => row.textContent.includes("2076-2077"));
                while (!done() && Date.now() < deadline) {
                    const tab = document.querySelector(".o_form_view .o_notebook a[name='studies']");
                    if (tab && !tab.classList.contains("active")) {
                        tab.click();
                    }
                    await new Promise((resolve) => setTimeout(resolve, 200));
                }
            },
        },
        {
            trigger: ".o_form_view div[name='history_line_ids']:not(:has(.o_data_row:contains('2076-2077'))):has(.o_data_row:contains('2011-2013'))",
            content: "The deleted record is gone from the history, the other one stays",
        },
    ],
});

// From the Previous curricula list: the record's only action is a plain header button, and the
// deletion goes back to the list.
registry.category("web_tour.tours").add("ems_previous_curriculum_delete", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_cell:contains('History Delete Tour Curriculum')",
            content: "Open the wrong previous curriculum record",
            run: "click",
        },
        ...clickAction("action_open_delete_wizard", "Delete the record"),
        ...confirmDeletion("History Delete Tour Curriculum"),
        {
            trigger: ".o_list_view:has(.o_data_row):not(:has(.o_data_cell:contains('History Delete Tour Curriculum')))",
            content: "Back on the list, without the deleted record",
        },
    ],
});
