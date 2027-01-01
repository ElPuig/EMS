/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #880: the tutor opens the evaluation board minute EMS created when the group's sessions
// reached the board, finds its sections filled in and writes a comment for a family.
// Structural selectors only.
registry.category("web_tour.tours").add("ems_minute_board", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view div[name='block_board_difficulties'] .o_data_row:nth-child(4)",
            content: "The four difficulty areas are there",
        },
        {
            trigger: ".o_form_view div[name='block_board_statistics']:not(:has(input, textarea)) .o_field_widget[name='board_working_count']",
            content: "The statistics are there",
        },
        {
            trigger: ".o_form_view .o_ems_board_students tfoot td.o_ems_board_total_label + td.o_list_number:not(:empty)",
            content: "The students' table ends with the group's totals",
        },
        {
            trigger: ".o_form_view .o_ems_board_students tfoot td.o_ems_board_total_rate:contains('%')",
            content: "... and the group's pass rate",
        },
        {
            trigger: ".o_form_view div[name='block_board_students'] .o_data_row td[name='family_comment']",
            content: "Edit the first student's comment for the family",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='block_board_students'] .o_data_row .o_field_widget[name='family_comment'] textarea",
            content: "Write it",
            run: "edit Keep working on RA2.",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// Issue #881: in the second sitting's minute the dropdown offers only that round's decisions; a
// student who repeats gets the button that generates the enrollment proposal (one who gets the
// title does not); the tutor can mark that a student drops out, and cannot remove a student.
const BOARD_ROW = ".o_form_view div[name='block_board_students'] .o_data_row";
registry.category("web_tour.tours").add("ems_minute_board_decision", {
    test: true,
    steps: () => [
        {
            trigger: `${BOARD_ROW} button[name='action_board_enrollment_proposal']`,
            content: "The proposed decision (repeats) offers the enrollment proposal",
        },
        {
            trigger: `${BOARD_ROW} td[name='decision']`,
            content: "Edit the first student's decision",
            run: "click",
        },
        {
            trigger: `${BOARD_ROW} .o_field_widget[name='decision'] select:has(option)`,
            content: "Only the second sitting's decisions are offered: choose Gets the title",
            run() {
                const select = this.anchor;
                const values = [...select.options].map((option) => option.value).filter((value) => value !== "false");
                if (values.length !== 2 || !values.includes('"graduate"') || values.includes('"repeat_risk"')) {
                    throw new Error(`Unexpected decisions offered: ${values}`);
                }
                select.value = '"graduate"';
                select.dispatchEvent(new Event("change"));
            },
        },
        {
            trigger: `${BOARD_ROW}:not(:has(button[name='action_board_enrollment_proposal']))`,
            content: "A student who gets the title has no enrollment proposal",
        },
        {
            trigger: `${BOARD_ROW} .o_field_widget[name='dropout'] input`,
            content: "Mark that the student drops out",
            run: "click",
        },
        {
            trigger: `${BOARD_ROW}:not(:has(.o_list_record_remove))`,
            content: "The students cannot be removed from the minute",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});
