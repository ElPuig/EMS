/** @odoo-module **/

import { registry } from "@web/core/registry";

const ROW = ".o_data_row:contains('Test account (#826)')";

// The Secretary may only read Odoo's chart of accounts: no view offers New, Edit or Delete (issue #826).
registry.category("web_tour.tours").add("ems_chart_of_accounts_read_only", {
    test: true,
    url: "/odoo/action-account.action_account_form",
    steps: () => [
        {
            trigger: ROW,
            content: "The list is loaded",
        },
        {
            trigger: ".o_control_panel:not(:has(.o_list_button_add))",
            content: "No New button in the list",
        },
        {
            trigger: `${ROW} .o_list_record_selector input`,
            content: "Select the account",
            run: "click",
        },
        {
            trigger: ".o_control_panel:has(.o_list_selection_box):not(:has(.o_cp_action_menus .dropdown-toggle:contains('Actions')))",
            content: "No Actions menu: neither Duplicate, Delete nor Merge",
        },
        {
            trigger: `${ROW} .o_data_cell[name='name']`,
            content: "Open the account: the list is not editable",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_readonly .o_field_widget[name='name']:contains('Test account (#826)')",
            content: "The form is read only",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_button_create)):not(:has(.o_field_widget input:enabled))",
            content: "No New button and nothing to type in",
        },
        {
            trigger: ".o_breadcrumb .o_back_button, .breadcrumb-item a",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: ".o_switch_view.o_kanban",
            content: "Open the kanban",
            run: "click",
        },
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test account (#826)')",
            content: "The kanban is loaded",
        },
        {
            trigger: ".o_control_panel:not(:has(.o-kanban-button-new))",
            content: "No New button in the kanban",
        },
    ],
});
