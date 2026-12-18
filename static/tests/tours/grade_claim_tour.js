/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #879: the student claims a grade from the portal. Structural selectors only.
registry.category("web_tour.tours").add("ems_grade_claim_portal", {
    test: true,
    url: "/my/calificaciones",
    steps: () => [
        {
            trigger: ".o_ems_portal_current_round .o_ems_grade_claim_form select[name='item']:has(option)",
            content: "The graded outcome can be claimed",
        },
        {
            trigger: ".o_ems_grade_claim_form textarea[name='reason']",
            content: "Explain what does not match",
            run: "edit My second project is missing from RA1",
        },
        {
            trigger: ".o_ems_grade_claim_form button[type='submit']",
            content: "Send the claim",
            run: "click",
        },
        {
            trigger: ".o_ems_portal_grade_claims .alert-success",
            content: "Sent to the teacher",
        },
        {
            trigger: ".o_ems_portal_current_round .o_ems_grade_claims_table tbody tr .badge.text-bg-info",
            content: "Listed as pending",
        },
    ],
});

// Issue #879: the teacher answers it from Grades > Grade claims (list, then form).
registry.category("web_tour.tours").add("ems_grade_claim_answer", {
    test: true,
    url: "/odoo/action-ems.action_grade_claim",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
            content: "Open the pending claim",
            run: "click",
        },
        ...clickAction("action_accept", "Accept it"),
        {
            trigger: ".modal .o_field_widget[name='new_score'] input",
            content: "The corrected grade",
            run: "edit 6",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='accepted'].o_arrow_button_current",
            content: "The claim is accepted",
        },
    ],
});

// Issue #1041: the tutor does not change the grade: asks the teacher to review it again, with a message.
registry.category("web_tour.tours").add("ems_grade_claim_tutor_review", {
    test: true,
    url: "/odoo/action-ems.action_grade_claim",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
            content: "Open the claim waiting for the tutor",
            run: "click",
        },
        ...clickAction("action_request_review", "Ask the teacher to review it again"),
        {
            trigger: ".modal .o_field_widget[name='message'] textarea",
            content: "The message for the teacher",
            run: "edit Please check it again, I think the student is right",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='teacher_return'].o_arrow_button_current",
            content: "Back with the teacher",
        },
    ],
});

// Issue #1041: the Head of Studies, third instance, sets the grade after talking to the teacher.
registry.category("web_tour.tours").add("ems_grade_claim_head_decides", {
    test: true,
    url: "/odoo/action-ems.action_grade_claim",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
            content: "Open the claim waiting for the Head of Studies",
            run: "click",
        },
        ...clickAction("action_accept", "Accept it"),
        {
            trigger: ".modal .o_field_widget[name='new_score'] input",
            content: "Any grade",
            run: "edit 8",
        },
        {
            trigger: ".modal .o_field_widget[name='head_talked'] input",
            content: "They talked to the teacher",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='head_talk_note'] textarea",
            content: "What was agreed",
            run: "edit Agreed with the teacher",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='accepted'].o_arrow_button_current",
            content: "The claim is accepted",
        },
    ],
});

// Issue #1041: the Head of Studies defers the claim of a teacher on sick leave to the next evaluation.
registry.category("web_tour.tours").add("ems_grade_claim_defer", {
    test: true,
    url: "/odoo/action-ems.action_grade_claim",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
            content: "Open the claim of the teacher on sick leave",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning",
            content: "The form says the teacher is on sick leave",
        },
        ...clickAction("action_defer", "Defer it"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='deferred'].o_arrow_button_current",
            content: "The claim waits for the next evaluation",
        },
    ],
});

// Issue #1038: the Head of Studies finds the claims waiting for someone on sick leave with a filter, and
// the form of one waiting for the tutor says the Head of Studies answers in their place.
registry.category("web_tour.tours").add("ems_grade_claim_waiting_on_leave", {
    test: true,
    url: "/odoo/action-ems.action_grade_claim",
    steps: () => [
        {
            trigger: ".o_searchview_dropdown_toggler",
            content: "Open the filters",
            run: "click",
        },
        {
            trigger: ".o_filter_menu .dropdown-item:contains('Waiting for someone on sick leave')",
            content: "Only the claims waiting for someone on sick leave",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Claim Student')",
            content: "The claim waiting for the tutor on sick leave is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning:contains('tutor is on sick leave')",
            content: "The form says the Head of Studies answers for the tutor",
        },
    ],
});
