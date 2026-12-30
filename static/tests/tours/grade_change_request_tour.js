/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #1051: from the evaluation screen, read only for them, the teacher or the tutor asks for a
// grade to be changed.
registry.category("web_tour.tours").add("ems_grade_change_request_file", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        {
            trigger: ".o_data_row td[name='group_id']",
            content: "Open the group's evaluation",
            run: "click",
        },
        {
            trigger: ".o_grade_evaluation:has(.o_grade_tutor_matrix, .o_grade_tutor_table, .o_grade_tutor_navbtn) .o_ems_actions_toggle",
            content: "The bar's Actions",
            run: "click",
        },
        {
            trigger: ".o_ems_actions_menu [name='request_grade_change']",
            content: "Ask for a grade change",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='student_id'] input:value('Claim Student')",
            content: "For the student on screen",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row:first td[name='new_grade']",
            content: "The new grade of RA1",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_selected_row [name='new_grade'] select",
            content: "A 6",
            run: "selectByLabel 6",
        },
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Why",
            run: "edit The second project was left out",
        },
        {
            trigger: ".modal button[name='action_send']",
            content: "Send it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_notification",
            content: "Sent to the Head of Studies",
        },
    ],
});

const openRequest = () => ({
    trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
    content: "Open the pending request",
    run: "click",
});

registry.category("web_tour.tours").add("ems_grade_change_request_accept", {
    test: true,
    url: "/odoo/action-ems.action_grade_change_request",
    steps: () => [
        openRequest(),
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row td[name='new_score']:contains('6')",
            content: "What is asked",
        },
        ...clickAction("action_accept", "Accept it"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='accepted'].o_arrow_button_current",
            content: "Accepted",
        },
    ],
});

registry.category("web_tour.tours").add("ems_grade_change_request_deny", {
    test: true,
    url: "/odoo/action-ems.action_grade_change_request",
    steps: () => [
        openRequest(),
        ...clickAction("action_deny", "Deny it"),
        {
            trigger: ".modal .o_field_widget[name='note'] textarea",
            content: "Why not",
            run: "edit The project was late",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='denied'].o_arrow_button_current",
            content: "Denied",
        },
    ],
});
