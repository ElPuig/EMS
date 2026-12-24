/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1065 - "Projects": the support left on top, a card per project and a line per closed one.
// Seeded by tests/test_erasmus_project_board.py (TestErasmusProjectBoardTour).

const VIEW = ".o_ems_erasmus_projects";
const card = (name) => `${VIEW} .o_kanban_record:has(.o_ems_project_now):contains('${name}')`;
const line = (name) => `${VIEW} .o_kanban_record:has(.o_ems_project_line):contains('${name}')`;

registry.category("web_tour.tours").add("ems_erasmus_project_board", {
    test: true,
    steps: () => [
        {
            trigger: `${VIEW} .o_ems_support_left:contains('15,000'):contains('2019-VET'):contains('2019-HED')`,
            content: "The support left of both, the closed one included",
        },
        {
            trigger: `${VIEW} .o_kanban_group:contains('Closed projects') .o_kanban_record:has(.o_ems_project_line):contains('2019-VET'):contains('13,000')`,
            content: "The closed one, one line, not folded",
        },
        {
            trigger: `${VIEW}:not(:has(.o-kanban-button-new)) .o_ems_app_admit`,
            content: "One button for a new project",
        },
        {
            trigger: `${VIEW} .o_ems_support_left .o_ems_support_add`,
            content: "Add an expense",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='project_id'] input",
            content: "Of which project",
            run: "click",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('2019-HED · 2,000')",
            content: "Each says what it has left",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='concept'] input",
            content: "What for",
            run: "edit Board fair",
        },
        {
            trigger: ".modal .o_field_widget[name='amount'] input",
            content: "How much",
            run: "edit 500",
        },
        {
            trigger: ".modal .modal-footer .btn-primary",
            content: "Save",
            run: "click",
        },
        {
            trigger: `body:not(:has(.modal)) ${VIEW} .o_ems_support_left:contains('14,500')`,
            content: "The total is read again",
        },
        {
            trigger: `${card("2019-HED")}:contains('1,500') .o_ems_project_now .btn`,
            content: "and so is the card, whose button opens it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_money_tiles",
            content: "The project",
        },
        {
            trigger: ".o_breadcrumb .o_back_button",
            content: "Back",
            run: "click",
        },
        {
            trigger: line("2019-VET"),
            content: "The closed project opens too",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_project_tag:contains('Closed')",
            content: "It is the closed one",
        },
        {
            trigger: ".o_breadcrumb .o_back_button",
            content: "Back",
            run: "click",
        },
        {
            trigger: `${VIEW} .o_ems_app_admit`,
            content: "A new project",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Its form",
        },
        {
            trigger: ".o_breadcrumb .o_back_button",
            content: "Not now",
            run: "click",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list, with its totals, is one click away",
            run: "click",
        },
        {
            trigger: ".o_list_view tfoot:contains('14,500')",
            content: "The same total",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_pivot",
            content: "And the comparison by call",
            run: "click",
        },
        {
            trigger: ".o_pivot_view .o_pivot",
            content: "It renders",
        },
    ],
});

// The Head of Studies: the projects and what comes now, with no amount anywhere.
registry.category("web_tour.tours").add("ems_erasmus_project_board_no_money", {
    test: true,
    steps: () => [
        {
            trigger: `${card("2019-HED")} .o_ems_project_now[data-turn='waiting']`,
            content: "The project, and what the team has to do",
        },
        {
            trigger: `${VIEW}:not(:has(.o_ems_support_left)):not(:has(.o_ems_project_figures)):not(:has(.o_ems_app_admit)):not(:contains('€'))`,
            content: "No amount, nor a button to create one",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('2019-HED')",
            content: "It opens too",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_pivot",
            content: "The comparison by call",
            run: "click",
        },
        {
            trigger: ".o_pivot_view .o_pivot",
            content: "It renders",
        },
    ],
});

// The Director reads the amounts, with nothing to add.
registry.category("web_tour.tours").add("ems_erasmus_project_board_director", {
    test: true,
    steps: () => [
        {
            trigger: `${VIEW} .o_ems_support_left:contains('13,000'):not(:has(.o_ems_support_add))`,
            content: "The support left, only to read",
        },
        {
            trigger: `${VIEW}:not(:has(.o_ems_app_admit)) .o_kanban_record:contains('2019-HED')`,
            content: "Open a project",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_money_tiles",
            content: "Its form",
        },
    ],
});
