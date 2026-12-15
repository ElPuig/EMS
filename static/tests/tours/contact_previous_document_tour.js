/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1005: the secretary types the DNI of a student who had a NIE; on saving, the NIE moves to
// "Previous DNI/NIE" by itself, and the student is still found by it from the search bar's main
// Student option, in the Students list.
registry.category("web_tour.tours").add("ems_contact_previous_document", {
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='document_id'] input",
            run: "edit 98765401C",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
        },
        {
            content: "The NIE was kept as the previous document",
            trigger: ".o_form_view .o_field_widget[name='previous_document_id'] input:value(X9876501W)",
        },
        {
            trigger: "body",
            run: "goToUrl /odoo/action-ems.action_student_kanban?view_type=list",
        },
        {
            trigger: ".o_list_view .o_searchview_input",
            run: "edit X9876501W",
        },
        {
            content: "The Student option, first in the list, also searches the previous document",
            trigger: ".o_searchview_autocomplete .o_menu_item:first-child",
            run: "click",
        },
        {
            content: "The student shows up, with the current DNI as a column",
            trigger: ".o_list_view .o_data_row:only-child td[name='document_id']:contains('98765401C')",
        },
    ],
});

// Issue #1005: the tutor sees the previous document of their tutorand, read only.
registry.category("web_tour.tours").add("ems_contact_previous_document_read_only", {
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='previous_document_id'].o_readonly_modifier:contains('X9876501W')",
        },
    ],
});
