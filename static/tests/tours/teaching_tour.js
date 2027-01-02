/** @odoo-module **/

import { registry } from "@web/core/registry";

// ems.teaching's own CRUD screen is secondary — the model is normally kept in sync from
// the schedule (_sync_from_schedule(), see the dev doc) rather than hand-edited, which only the
// administrator may do (issue #891). This tour only confirms that the list and the (three
// Many2one selectors) form actually render for them without crashing, which a clean upgrade and
// passing TransactionCase tests don't prove.
registry.category("web_tour.tours").add("ems_teaching_form_renders", {
    test: true,
    url: "/odoo/action-ems.action_teaching_tree",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Teaching list view loaded",
        },
        {
            trigger: ".o_list_button_add",
            content: "Click New",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='teacher_id']",
            content: "teacher_id selector rendered",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='subject_id']",
            content: "subject_id selector rendered",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='group_id']",
            content: "group_id selector rendered",
        },
        {
            trigger: ".o_form_view .o_form_button_cancel, .o_breadcrumb a",
            content: "Discard the empty form",
            run: "click",
        },
        {
            trigger: ".o_list_view",
            content: "Back in list",
        },
    ],
});

// Head of Studies, Deputy Head of Studies and Director: the same screen, read only (issue #891).
registry.category("web_tour.tours").add("ems_teaching_read_only", {
    test: true,
    url: "/odoo/action-ems.action_teaching_tree",
    steps: () => [
        {
            trigger: ".o_data_row:contains('0000 Test Teaching Tour Teacher')",
            content: "Teaching list view loaded",
        },
        {
            trigger: ".o_control_panel:not(:has(.o_list_button_add))",
            content: "No New button in the list",
        },
        {
            trigger: ".o_data_row:contains('0000 Test Teaching Tour Teacher') .o_list_record_selector input",
            content: "Select the row",
            run: "click",
        },
        {
            trigger: ".o_cp_action_menus .dropdown-toggle:contains('Actions')",
            content: "Open the Actions menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu:contains('Export'):not(:contains('Archive')):not(:contains('Delete'))",
            content: "Neither Archive nor Delete",
        },
        {
            trigger: ".o_data_row:contains('0000 Test Teaching Tour Teacher') .o_data_cell[name='teacher_id']",
            content: "Open the row",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_readonly .o_field_widget[name='teacher_id']:contains('0000 Test Teaching Tour Teacher')",
            content: "The form is read only",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_button_create)):not(:has(.o_field_widget input))",
            content: "No New button and nothing to type in",
        },
    ],
});
