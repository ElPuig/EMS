/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #832: the job position's employee type is shown and can be typed, so the position is then
// offered on the staff forms. Logged in as a secretary (HR officer, not an administrator), who
// therefore does not see the security group.
registry.category("web_tour.tours").add("ems_job_position", {
    test: true,
    url: "/odoo/action-ems.action_job_tree",
    steps: () => [
        {
            trigger: ".o_list_view th[data-name='employee_type']",
            content: "Employee type column in the list",
        },
        {
            trigger: ".o_list_button_add",
            content: "New job position",
            run: "click",
        },
        {
            trigger: ".o_form_view .oe_title .o_field_widget[name='name'] textarea",
            content: "Name it",
            run: "edit Tour position 832",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='employee_type'].o_required_modifier select",
            content: "The employee type is required",
            run: "selectByLabel Administrative and Services Personnel",
        },
        {
            trigger: ".o_form_view:not(:has([name='group_id']))",
            content: "No security group for who is not an administrator",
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

// The administrator does see and set the security group.
registry.category("web_tour.tours").add("ems_job_position_group", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='group_id'] input",
            content: "Security group shown to the administrator",
        },
    ],
});

// A position created from the dropdown of a department takes the type that dropdown offers.
registry.category("web_tour.tours").add("ems_job_position_from_dropdown", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='job_id'] input",
            run: "edit Dropdown position 832",
        },
        {
            trigger: ".o-autocomplete--dropdown-item.o_m2o_dropdown_option_create_edit a",
            content: "Create and edit",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='employee_type'] select:value(\"asp\")",
            content: "The type comes prefilled",
        },
        {
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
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
