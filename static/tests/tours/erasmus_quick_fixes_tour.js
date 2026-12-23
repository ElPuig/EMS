/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #999: a teacher without a DNI/NIE or passport in their employee file is told on their
// application, and in its form, to add it in My Profile before submitting.
registry.category("web_tour.tours").add("ems_erasmus_identity_warning", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .alert-warning:has(button[name='action_staff_open_profile'])",
            content: "The application warns that the identity document is missing",
        },
        {
            trigger: ".o_ems_staff_follow_form .o_ems_path_now button[name='action_staff_edit']",
            content: "Continue the application",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_application_form button[name='action_go_about']:contains('Continue')",
            content: "The form, to its last step",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_application_form button[name='action_go_review']",
            content: "The form, to its last step",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_application_form .alert-warning:has(button[name='action_open_profile'])",
            content: "The form warns too",
        },
        {
            trigger: ".o_ems_staff_application_form button[name='action_save_submit']",
            content: "Trying to submit anyway",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer .btn-primary:contains('Ok')",
            content: "Confirm the submission",
            run: "click",
        },
        {
            trigger: ".o_error_dialog:contains('My Profile') .modal-footer .btn-primary",
            content: "EMS refuses it and says where to add the document",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_staff_application_form .alert-warning button[name='action_open_profile']",
            content: "Open My Profile from the warning",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Private Information')",
            content: "My Profile: its Private Information tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='identification_id'] input:not([readonly])",
            content: "Where the teacher writes their DNI",
        },
    ],
});
