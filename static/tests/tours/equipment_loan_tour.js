/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const scan = (code, scope = ".modal ") => [
    { trigger: `${scope}.o_ems_equipment_scan input`, content: `Read ${code}`, run: `edit ${code}` },
    { trigger: `${scope}.o_ems_scan_read`, run: "click" },
];

// A manager lends a laptop to a student, prepares it, hands it over and gets it back. The student's
// answer on the portal is the test's own (it signs between the two tours).
registry.category("web_tour.tours").add("ems_equipment_loan_assign", {
    test: true,
    url: "/odoo/action-ems.action_equipment_loan",
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_field_widget[name='student_id'] input", run: "edit Loantour Student" },
        { trigger: ".ui-autocomplete a:contains('Loantour Student')", run: "click" },
        // Its label is read before anything is saved: the laptop is written on the form.
        ...scan("TLTOUR99", ""),
        { trigger: ".o_ems_equipment_scan .alert-danger:contains('is not registered')" },
        ...scan("STLTOUR01", ""),
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TLTOUR01')" },
        { trigger: ".o_field_widget[name='equipment_id'] input:value('TLTOUR01')" },
        { trigger: ".o_field_widget[name='student_id'] input:value('Loantour Student')", content: "What was written is kept" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
        { trigger: ".o_form_view:not(:has(.o_ems_equipment_scan))" },
        ...clickAction("action_ask_acceptance"),
        { trigger: ".o_field_widget[name='acceptance_state']:contains('Pending')" },
        ...clickAction("action_ansible_file"),
        { trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row:contains('TLTOUR01'):contains('no corporate email')" },
        { trigger: ".modal .alert-warning:contains('left out')" },
        { trigger: ".modal-footer button:contains('Close')", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        ...clickAction("action_configured"),
        { trigger: ".modal .alert-warning:contains('no Ansible file has been generated')" },
        { trigger: ".modal .o_field_widget[name='equipment_ids'] .o_data_row:contains('TLTOUR01'):contains('Assigned')" },
        { trigger: ".modal-footer button:contains('It is configured')", run: "click" },
        { trigger: ".o_notification:contains('TLTOUR01: Assigned')" },
        { trigger: ".alert:contains('cannot be delivered until the loan is accepted')" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

registry.category("web_tour.tours").add("ems_equipment_loan_handover", {
    test: true,
    url: "/odoo/action-ems.action_equipment_loan",
    steps: () => [
        { trigger: ".o_data_row td:contains('Loantour Student')", run: "click" },
        ...clickAction("action_deliver"),
        { trigger: ".modal .o_field_widget[name='borrower_name']:contains('Loantour Student')" },
        ...scan("TLTOUR02"),
        { trigger: ".modal .alert-danger:contains('This is not the laptop')" },
        ...scan("STLTOUR01"),
        { trigger: ".modal .alert-success" },
        { trigger: ".modal-footer button:contains('Deliver')", run: "click" },
        { trigger: ".o_arrow_button_current:contains('Delivered')" },
        ...clickAction("action_return"),
        ...scan("TLTOUR01"),
        { trigger: ".modal .alert-success" },
        { trigger: ".modal .o_field_widget[name='space_id'] input:value('000 Loan Tour Room')", content: "Where it was before the loan" },
        { trigger: ".modal .o_field_widget[name='damaged'] input", run: "click" },
        { trigger: ".modal-footer button:contains('Register its return')", run: "click" },
        { trigger: ".o_arrow_button_current:contains('Returned')" },
        { trigger: ".o_form_view .o_form_saved" },
        // Its history, on the laptop's own form.
        { trigger: ".o_field_widget[name='equipment_id'] a, .o_field_widget[name='equipment_id'] .o_external_button", run: "click" },
        { trigger: ".o_field_widget[name='loan_ids'] .o_data_row:contains('Loantour Student')" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

registry.category("web_tour.tours").add("ems_equipment_loan_group", {
    test: true,
    url: "/odoo/action-ems.action_equipment_assign",
    steps: () => [
        { trigger: ".modal .o_field_widget[name='group_id'] input", run: "edit LoanTour" },
        { trigger: ".ui-autocomplete a:contains('LoanTour')", run: "click" },
        { trigger: ".modal .o_data_row:contains('Loantour Student')" },
        { trigger: ".modal .alert-info:contains('Students without a laptop: 2')" },
        ...scan("TLTOUR01"),
        { trigger: ".modal .alert-success:contains('Loantour Student')" },
        { trigger: ".modal .o_data_row:contains('Loantour Student'):contains('TLTOUR01')" },
        { trigger: ".modal .alert-info:contains('Students without a laptop: 1')" },
        // What is already chosen is not offered for another student.
        { trigger: ".modal .o_data_row:contains('Zloantour') td[name='equipment_id']", run: "click" },
        { trigger: ".modal .o_data_row:contains('Zloantour') td[name='equipment_id'] input", run: "edit TLTOUR0" },
        { trigger: ".ui-autocomplete a:contains('TLTOUR03')" },
        { trigger: ".ui-autocomplete:not(:has(a:contains('TLTOUR01')))" },
        { trigger: ".ui-autocomplete a:contains('TLTOUR03')", run: "click" },
        { trigger: ".modal .alert-info:contains('Students without a laptop: 0')" },
        { trigger: ".modal .o_data_row:contains('Zloantour') .o_list_record_remove", run: "click" },
        { trigger: ".modal .o_field_widget[name='line_ids']:not(:contains('Zloantour'))" },
        { trigger: ".modal-footer button:contains('Lend')", run: "click" },
        { trigger: ".o_list_view .o_data_row:contains('Loantour Student'):contains('Pending')" },
    ],
});

// A teacher, with no rights over the inventory, answers for their own laptop.
registry.category("web_tour.tours").add("ems_equipment_loan_teacher", {
    test: true,
    url: "/odoo/action-ems.action_equipment_loan",
    steps: () => [
        { trigger: ".o_data_row:contains('TLTOUR02')" },
        {
            trigger: ".o_data_row td[name='borrower_name']",
            async run(helpers) {
                if (document.querySelectorAll(".o_data_row").length !== 1) {
                    throw new Error("A teacher only sees their own laptop");
                }
                await helpers.click();
            },
        },
        { trigger: ".nav-link[name='acceptance']", run: "click" },
        { trigger: ".o_field_widget[name='acceptance_text_shown']:contains('TLTOUR02')" },
        ...clickAction("action_accept_loan"),
        { trigger: ".o_field_widget[name='acceptance_state']:contains('Accepted')" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

// A tutor sees the laptop on the student's own form.
registry.category("web_tour.tours").add("ems_equipment_loan_tutor", {
    test: true,
    steps: () => [
        { trigger: ".o_form_view .o_field_widget[name='ems_equipment_label']:contains('TLTOUR01')" },
    ],
});

// A tutor, who only reads the loan, looks the password up; the manager changes it.
registry.category("web_tour.tours").add("ems_equipment_password_tutor", {
    test: true,
    url: "/odoo/action-ems.action_equipment_loan",
    steps: () => [
        { trigger: ".o_data_row td:contains('Tpw Student')", run: "click" },
        ...clickAction("action_show_password"),
        { trigger: ".o_notification:contains('Password of Tpw Student') .o_notification_content:contains(/^[a-z]{4}-[a-z]{4}-[a-z]{4}-[2-9]{2}/)" },
    ],
});

registry.category("web_tour.tours").add("ems_equipment_password_manager", {
    test: true,
    url: "/odoo/action-ems.action_equipment_loan",
    steps: () => [
        { trigger: ".o_data_row td:contains('Tpw Student')", run: "click" },
        ...clickAction("action_new_password"),
        { trigger: ".modal .btn-primary", run: "click" },
        { trigger: ".o_field_widget[name='password_state']:contains('Not on the laptop yet')" },
        { trigger: ".nav-link[name='password']", run: "click" },
        { trigger: ".o_field_widget[name='password_view_ids'] .o_data_row" },
        ...clickAction("action_configured"),
        { trigger: ".modal-footer button:contains('It is configured')", run: "click" },
        { trigger: ".o_field_widget[name='password_state']:contains('On the laptop')" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

// The student, on the portal.
registry.category("web_tour.tours").add("ems_equipment_password_portal", {
    test: true,
    steps: () => [
        { trigger: ".o_portal_index_card a[href='/my/portatil']", run: "click", expectUnloadPage: true },
        { trigger: ".o_ems_portal_laptop:contains('TPW0AAA1') .o_ems_laptop_show", run: "click", expectUnloadPage: true },
        { trigger: ".o_ems_laptop_password" },
    ],
});
