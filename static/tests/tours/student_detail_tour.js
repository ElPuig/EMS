/** @odoo-module **/

import { registry } from "@web/core/registry";
import { searchStudent, studentCell, studentRow } from "@ems/../tests/tours/student_list_helpers";

const openTheList = [
    { trigger: ".o_kanban_view", content: "The Students kanban opens" },
    { trigger: ".o_switch_view.o_list", content: "Switch to the list", run: "click" },
];

// Issue #544: the student's own tutor sees the type of the support needs, and no payment data.
registry.category("web_tour.tours").add("ems_student_detail_tutor", {
    url: "/odoo/action-ems.action_student_kanban",
    steps: () => [
        ...openTheList,
        ...searchStudent("Detalltest"),
        {
            trigger: `${studentRow("Ambdues Detalltest")} .o_data_cell[name='special_needs']:contains('NEE-A')`,
            content: "The list shows the type for their own student",
        },
        { trigger: studentCell("Ambdues Detalltest"), content: "Open a student", run: "click" },
        {
            trigger: ".o_form_view:has(.o_field_widget[name='special_needs']):not(:has(.o_ems_benefit_status))",
            content: "The form says nothing about the benefits",
        },
        {
            trigger: ".o_form_view:not(:has(.o_ems_special_needs)) .o_field_widget[name='special_needs'] select",
            content: "The type is editable, with no Yes/No next to it",
            run: "selectByLabel NEE-B",
        },
        { trigger: ".o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved without an access error" },
        { trigger: ".o_notebook .nav-link[name='secretary']", content: "Open the Secretary tab", run: "click" },
        {
            trigger: ".o_notebook .tab-pane.active:has(.o_field_widget[name='ems_authorization_ids']):not(:has(.o_field_widget[name='benefit_ids']))",
            content: "The tab has the authorizations, and neither benefits nor bank accounts",
        },
    ],
});

// Any other teacher: no benefits, and whether there are support needs but not which.
registry.category("web_tour.tours").add("ems_student_detail_teacher", {
    url: "/odoo/action-ems.action_student_kanban",
    steps: () => [
        ...openTheList,
        { trigger: ".o_searchview_facet .o_facet_remove", content: "Not only their own students", run: "click" },
        ...searchStudent("Detalltest"),
        {
            trigger: ".o_list_view:not(:has(th[data-name='special_needs'], th[data-name='stored_special_needs'], " +
                "th[data-name='has_special_needs']))",
            content: "The list says nothing about support needs",
        },
        { trigger: studentCell("Ambdues Detalltest"), content: "Open a student with both", run: "click" },
        {
            trigger: ".o_form_view .badge.o_ems_special_needs:contains('Yes')",
            content: "There are support needs",
        },
        {
            trigger: ".o_form_view:not(:has(.o_ems_benefit_status, .o_field_widget[name='special_needs']))",
            content: "Neither their type nor the benefits",
        },
        { trigger: ".o_notebook .nav-link[name='secretary']", content: "Open the Secretary tab", run: "click" },
        {
            trigger: ".o_notebook .tab-pane.active:not(:has(.o_field_widget[name='benefit_ids']))",
            content: "No benefits there either",
        },
    ],
});

// Opened by URL on a student with no support needs.
registry.category("web_tour.tours").add("ems_student_detail_teacher_none", {
    steps: () => [
        { trigger: ".o_form_view .badge.o_ems_special_needs:contains('No')", content: "No support needs" },
    ],
});
