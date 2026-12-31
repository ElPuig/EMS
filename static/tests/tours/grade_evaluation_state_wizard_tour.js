/** @odoo-module **/

import { registry } from "@web/core/registry";

// ems.grade_evaluation_state_wizard: bulk state transition (open -> board/final) by level,
// study or group. Its sibling ems.grade_evaluation_wizard already has a shallow smoke test
// (grade_subject_tour.js), but neither wizard's widget="radio" mode field had ever actually
// been clicked/switched in a real browser - this tour does that (default 'study' mode ->
// 'level' mode, revealing level_ids and hiding study_ids, then 'group' mode) and drives the whole flow through
// to a real state change, verified against the DB afterward.
registry.category("web_tour.tours").add("ems_grade_evaluation_state_wizard_apply", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        { trigger: ".o_group_header", content: "The evaluation list loaded" },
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
            trigger: ".o_form_view .o_field_widget[name='mode'] input[type='radio']:checked",
            content: "Wizard loaded, 'By study' selected by default",
        },
        {
            // Selected by value, not by label: the labels are translated (this centre runs
            // in Catalan, where it reads "Per nivell"), so a :contains() on the English
            // string only passes until the .po files catch up.
            trigger: ".o_form_view .o_field_widget[name='mode'] input[type='radio'][data-value='level']",
            content: "Switch to 'By level' mode",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids']",
            content: "level_ids is now visible",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids'] input",
            content: "Pick the seeded level",
            run: "edit Test Level (Grade Session State Wizard Tour)",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Test Level (Grade Session State Wizard Tour)')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids'] .o_tag",
            content: "Level tag added",
        },
        {
            trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
            content: "Switch to 'By group' mode (issue #916)",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Pick the seeded group",
            run: "edit TGSSW",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] .o_tag",
            content: "Group tag added",
        },
        {
            // The new target state rebuilds the board lines (issue #976): mark the current one so the
            // next steps don't click a row about to be replaced.
            trigger: ".modal [name='board_meetings'] .o_data_row",
            content: "The board is already listed",
            run() {
                this.anchor.classList.add("ems_before_target");
            },
        },
        {
            // Nothing moves unless asked (issue #917).
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To the board",
            run: "selectByLabel Board",
        },
        { trigger: ".modal [name='board_meetings'] .o_data_row:not(.ems_before_target) td[name='start_datetime']", content: "The board's date", run: "click" },
        { trigger: ".modal [name='board_meetings'] .o_selected_row [name='start_datetime'] input", content: "Type it", run: "edit 12/20/2030 10:00:00 && press Tab" },
        // Issue #1015: the end follows the start, an hour later, and can be changed.
        { trigger: ".modal [name='board_meetings'] .o_selected_row [name='end_datetime'] input:value(11:00)", content: "The end it gets", run: "edit 12/20/2030 10:30:00 && press Tab" },
        {
            trigger: ".modal footer button[name='action_apply_state']",
            // This is a target="new" dialog (action_grade_evaluation_state_wizard) - the
            // <footer> from the form's arch ends up a sibling of .o_form_view inside
            // .modal-content, not nested under it, unlike a directly-navigated action's own
            // page. A ".o_form_view footer ..." selector (which does work for a plain page)
            // silently never matches here - scope through ".modal" instead for any
            // dialog-rendered form's footer buttons.
            content: "Apply",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_group_header",
            content: "Back at the evaluation list, reloaded",
        },
    ],
});

// Publishing, from the menu on a whole group: the claims period is asked here (issue #916). The
// last step also proves the screen is usable again: while the overlay is up, no trigger matches.
registry.category("web_tour.tours").add("ems_grade_subject_state_publish", {
    test: true,
    steps: () => [
        { trigger: ".o_group_header", content: "The evaluation list loaded" },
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
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Pick the seeded group",
            run: "edit TGSSW",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To published",
            run: "selectByLabel Published",
        },
        {
            // Publishing asks for its claims period.
            trigger: ".modal .o_field_widget[name='claim_date_from'].o_required_modifier input",
            content: "Claims from",
            run: "edit 01/10/2099",
        },
        {
            trigger: ".modal .o_field_widget[name='claim_date_to'] input",
            content: "Claims until",
            run: "edit 01/15/2099 12:00:00",
        },
        {
            trigger: ".modal footer button[name='action_apply_state']",
            content: "Publish",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_group_header",
            content: "Back at the evaluation list, reloaded",
        },
    ],
});

// Issue #917: provisional grades are forbidden for the whole evaluation, once confirmed; and an
// evaluation nothing has been done in is deleted.
const openForGroup = () => [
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
    { trigger: ".o_field_widget[name='group_ids'] input", content: "Search the group", run: "edit TGSSW" },
    { trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')", content: "Pick it", run: "click" },
];
const APPLY = ".modal footer button[name='action_apply_state']";
const DONE = "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_list_view";

registry.category("web_tour.tours").add("ems_grade_subject_forbid_provisional", {
    test: true,
    steps: () => [
        ...openForGroup(),
        {
            trigger: ".modal .o_field_widget[name='provisional'] select",
            content: "Don't allow provisional grades",
            run: "selectByLabel Don't allow",
        },
        { trigger: ".modal div[name='delete_blockers']", content: "It has grades: it says why it cannot be deleted" },
        { trigger: ".modal div[name='provisional_warning']", content: "Some are given: warned" },
        { trigger: ".modal .o_field_widget[name='confirm_provisional'] input", content: "Confirm", run: "click" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Applied" },
    ],
});

// Issue #936: what stops the 3rd evaluation from being finalised, and the way to each grade.
registry.category("web_tour.tours").add("ems_grade_evaluation_closing_gaps", {
    test: true,
    steps: () => [
        ...openForGroup(),
        {
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To finalised",
            run: "selectByLabel Finalised",
        },
        { trigger: ".modal div[name='closing_warning'] [name='closing_warning']:contains('TGSSW')", content: "The group and its count" },
        { trigger: ".modal button[name='action_show_closing_gaps']", content: "One by one", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_list_view .o_group_header:contains('TGSSW')", content: "By group", run: "click" },
        {
            trigger: ".o_data_row:contains('TGSSW Student'):contains('RA1') td[name='closing_gap']:contains('Not graded')",
            content: "Student, outcome and reason: opens the session",
            run: "click",
        },
        { trigger: ".o_ems_grade_subject_form .o_grade_matrix td.o_grade_cell_pending", content: "The grade is missing here" },
    ],
});

// Issue #976: a board not started yet is moved to another day.
registry.category("web_tour.tours").add("ems_grade_subject_reschedule_board", {
    test: true,
    steps: () => [
        ...openForGroup(),
        { trigger: ".modal [name='board_meetings'] .o_data_row td[name='start_datetime']:contains('2030')", content: "The date it has", run: "click" },
        { trigger: ".modal [name='board_meetings'] .o_selected_row [name='start_datetime'] input", content: "Another day", run: "edit 12/22/2030 11:00:00 && press Tab" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Applied" },
    ],
});

registry.category("web_tour.tours").add("ems_grade_subject_delete_unused", {
    test: true,
    steps: () => [
        ...openForGroup(),
        { trigger: ".modal .o_field_widget[name='delete_evaluation'] input", content: "Delete it", run: "click" },
        { trigger: ".modal div[name='delete_warning']", content: "Warned" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Deleted" },
    ],
});

// Issue #1020: the wizard from the list's selection, with the groups already chosen.
registry.category("web_tour.tours").add("ems_grade_evaluation_modify_selected", {
    test: true,
    steps: () => [
        {
            trigger: ".o_data_row:contains('TGSSW') .o_list_record_selector input",
            content: "Select the group's evaluation",
            run: "click",
        },
        {
            trigger: ".o_cp_action_menus button",
            content: "Actions",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .o_menu_item:contains('Modify evaluation')",
            content: "Modify evaluation",
            run: "click",
        },
        { trigger: ".modal .o_field_widget[name='group_ids'] .o_tag:contains('TGSSW')", content: "Its group is chosen" },
        {
            // The new target state rebuilds the board lines: mark the current one.
            trigger: ".modal [name='board_meetings'] .o_data_row",
            content: "The board is already listed",
            run() {
                this.anchor.classList.add("ems_before_target");
            },
        },
        {
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To the board",
            run: "selectByLabel Board",
        },
        { trigger: ".modal [name='board_meetings'] .o_data_row:not(.ems_before_target) td[name='start_datetime']", content: "The board's date", run: "click" },
        { trigger: ".modal [name='board_meetings'] .o_selected_row [name='start_datetime'] input", content: "Type it", run: "edit 12/20/2030 10:00:00 && press Tab" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Applied" },
    ],
});
