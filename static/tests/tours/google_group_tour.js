/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #708, logged in as the secretariat (who manages employees without being an administrator):
// the catalog of Google groups, a department's groups and what an employee's form shows. Google is
// simulated by the test.
registry.category("web_tour.tours").add("ems_google_group", {
    test: true,
    url: "/odoo/action-ems.action_google_group_tree",
    steps: () => [
        {
            trigger: ".o_list_view .o_list_button_add",
            content: "Add a Google group",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            run: "edit Tour Group 708",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='email'] input",
            run: "edit ems-test-tour708@example.com",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        ...clickAction("action_check_in_google", "Check the group in Google"),
        {
            trigger: ".o_form_view .o_field_widget[name='google_state_message']",
            content: "The form says why it was not checked",
        },
        {
            trigger: ".o_cp_action_menus button",
            content: "Open the record's menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu:contains('Delete'):not(:contains('Duplicate'))",
            content: "A group cannot be duplicated: its address would be missing",
        },
        {
            trigger: ".o_cp_action_menus button",
            content: "Close the menu",
            run: "click",
        },
        {
            trigger: ".o_breadcrumb a",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row .o_data_cell:contains('Tour Group 708')",
            content: "The group is listed",
        },
    ],
});

registry.category("web_tour.tours").add("ems_google_group_department", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='google_group_ids'] input",
            content: "Pick the department's Google groups",
            run: "edit Tour Catalog 708",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Tour Catalog 708')",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='google_group_ids'] .o_tag:contains('Tour Catalog 708')",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

registry.category("web_tour.tours").add("ems_google_group_employee", {
    test: true,
    steps: () => [
        ...clickAction("action_sync_google_groups", "Sync the employee's Google groups"),
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='hr_settings']",
            content: "Open the Human Resources tab",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='google_ws_group_ids'] .o_tag:contains('Tour Catalog 708')",
            content: "The employee is shown as a member of their department's group",
        },
    ],
});
