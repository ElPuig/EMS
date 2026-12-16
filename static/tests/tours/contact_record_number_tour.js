/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1004: the secretary types a student's record number (número d'expedient) on the form,
// then finds the student by it from the search bar's main Student option (the one Enter picks,
// which also searches the IDALU and the DNI), in the Students list, which shows it as a column.
registry.category("web_tour.tours").add("ems_contact_record_number", {
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='record_number'] input",
            run: "edit 54321",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
        },
        {
            trigger: "body",
            run: "goToUrl /odoo/action-ems.action_student_kanban?view_type=list",
        },
        {
            trigger: ".o_list_view .o_searchview_input",
            run: "edit 54321",
        },
        {
            content: "The Student option, first in the list, also searches the record number",
            trigger: ".o_searchview_autocomplete .o_menu_item:first-child:contains('Student')",
            run: "click",
        },
        {
            content: "The student shows up, with the number as a column and no thousands separator",
            trigger: ".o_list_view .o_data_row:only-child td[name='record_number']:contains('54321')",
        },
    ],
});

// Issue #1004: a teacher sees the record number field, read only, even on a student who has no
// number yet.
registry.category("web_tour.tours").add("ems_contact_record_number_read_only", {
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='record_number'].o_readonly_modifier:visible",
        },
    ],
});
