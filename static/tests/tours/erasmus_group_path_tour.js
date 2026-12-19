/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openRecord, pathBlock } from "@ems/../tests/tours/erasmus_path_helpers";

// Issue #1002 - a group mobility's path. Records are seeded by tests/test_erasmus_group_path.py.

const MOBILITY = "Test SMX2 morning";

// The leader teacher: the ranking in the card, one button to send the proposal, and then somebody else's turn.
registry.category("web_tour.tours").add("ems_erasmus_group_path_leader", {
    test: true,
    steps: () => [
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${MOBILITY}')`,
            content: "Open the group from its card",
            run: "click",
        },
        pathBlock("selection", "now", "The selection is the current block"),
        {
            trigger: ".o_form_view .o_ems_path_work .o_field_widget[name='path_people_html'] li:nth-child(10)",
            content: "The ten students, in their order",
        },
        {
            trigger: ".o_form_view .o_ems_path_now_buttons:has(button:only-child) button[name='action_submit_proposal']",
            content: "One button: send the proposal",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_path_now:not(:has(.o_ems_path_primary)) .o_ems_path_waiting",
            content: "Now it waits for the coordinator",
        },
        openRecord(),
        {
            trigger: ".o_form_view .o_ems_path_record .o_notebook a.nav-link[name='stay']",
            content: "The rest is in the record",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='log_ids']",
            content: "The follow-up",
        },
    ],
});

// The averages entered by hand, one row after the other: the other rows' positions follow each one.
const student = (number) => `.o_list_view .o_data_row:contains('Group Test Student ${number}')`;

function writeAverage(number, average) {
    return [
        {
            trigger: `${student(number)} td[name='grade_average_manual']`,
            content: `Student ${number}`,
            run: "click",
        },
        {
            trigger: `${student(number)} td[name='grade_average_manual'] input`,
            content: "Their average",
            run: `edit ${average}`,
        },
    ];
}

function ranked(number, rank, result) {
    return {
        trigger: `${student(number)}:has(td[name='rank']:contains('${rank}')) td[name='proposed_result']:contains('${result}')`,
        content: `Student ${number}: ${rank}, ${result}`,
    };
}

registry.category("web_tour.tours").add("ems_erasmus_group_ranking_list", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_primary[name='action_view_registrations']",
            content: "Open the enrolments",
            run: "click",
        },
        ...writeAverage("00", 8),
        // Going to another row saves this one, and that row is the one being edited.
        ...writeAverage("01", 7),
        ranked("00", 1, "Selected"),
        ...writeAverage("02", 9),
        ranked("01", 2, "Selected"),
        {
            trigger: ".o_list_view .o_list_button_save",
            content: "Save the last one",
            run: "click",
        },
        ranked("02", 1, "Selected"),
        ranked("00", 2, "Selected"),
        ranked("01", 3, "Reserve"),
        {
            trigger: ".o_list_view:not(:has(.o_selected_row))",
            content: "Saved",
        },
    ],
});

// The Erasmus team: a new group from its dialog, in the kanban and the list.
registry.category("web_tour.tours").add("ems_erasmus_group_path_new", {
    test: true,
    steps: () => [
        {
            trigger: ".o_kanban_view .o_control_panel button:contains('New group')",
            content: "The button is in the kanban",
        },
        {
            trigger: ".o_switch_view.o_list",
            content: "Switch to the list",
            run: "click",
        },
        {
            trigger: `.o_list_view .o_data_row:contains('${MOBILITY}') td[name='step_label']:contains('Students enrol')`,
            content: "The list says the next step of each group",
        },
        {
            trigger: ".o_list_view .o_control_panel button:contains('New group')",
            content: "A new group",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='name'] input",
            content: "Its name",
            run: "edit Test tour group",
        },
        {
            trigger: ".modal .o_field_widget[name='project_id'] input",
            content: "Its project",
            run: "edit TEST-GROUP-VET",
        },
        {
            trigger: ".modal .o_field_widget[name='project_id'] .dropdown-item:contains('TEST-GROUP-VET')",
            content: "Choose it",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='group_ids'] input",
            content: "The eligible group",
            run: "edit TGMG",
        },
        {
            trigger: ".modal .o_field_widget[name='group_ids'] .dropdown-item:contains('TGMG')",
            content: "Choose the first one",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='leader_id'] input",
            content: "The leader teacher",
            run: "edit Group Leader Teacher",
        },
        {
            trigger: ".modal .o_field_widget[name='leader_id'] .dropdown-item:contains('Group Leader Teacher')",
            content: "Choose them",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='travel_paid_by'] input[data-value='participant']",
            content: "Each participant pays",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='grade_source'] input[data-value='manual']",
            content: "The group has no grades",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='grade_source_note'] input",
            content: "Where the averages come from",
            run: "edit Final records",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Create it",
            run: "click",
        },
        pathBlock("enrolment", "now", "The new group starts at the enrolment"),
        {
            trigger: ".o_form_view .o_ems_path_primary[name='action_open_enrolment']",
            content: "Its first step",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// The Secretary: the refund of who left after being paid, in part.
registry.category("web_tour.tours").add("ems_erasmus_group_path_refund", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_primary[name='action_open_refund_wizard']",
            content: "Record a refund",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='amount'] input",
            content: "Only a part",
            run: "edit 50",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Record it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_ems_path_now",
            content: "Back on the group, with the rest still to give back",
        },
    ],
});
