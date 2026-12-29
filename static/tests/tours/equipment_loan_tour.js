/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const scan = (code) => [
    { trigger: ".modal .o_ems_equipment_scan input", content: `Read ${code}`, run: `edit ${code}` },
    { trigger: ".modal .o_ems_scan_read", run: "click" },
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
        { trigger: ".o_field_widget[name='equipment_id'] input", run: "edit TLTOUR01" },
        { trigger: ".ui-autocomplete a:contains('TLTOUR01')", run: "click" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
        ...clickAction("action_ask_custody"),
        { trigger: ".o_field_widget[name='custody_state']:contains('Pending')" },
        ...clickAction("action_ansible_file"),
        { trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row:contains('TLTOUR01'):contains('Missing: WiFi IP address')" },
        { trigger: ".modal .alert-warning:contains('left out')" },
        { trigger: ".modal-footer button:contains('Close')", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        ...clickAction("action_prepare"),
        { trigger: ".alert:contains('cannot be delivered until the custody is accepted')" },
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
        ...scan("TLTOUR01"),
        { trigger: ".modal .alert-success:contains('Loantour Student')" },
        { trigger: ".modal .o_data_row:contains('TLTOUR01')" },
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
        { trigger: ".nav-link[name='custody']", run: "click" },
        { trigger: ".o_field_widget[name='custody_text_shown']:contains('TLTOUR02')" },
        ...clickAction("action_accept_custody"),
        { trigger: ".o_field_widget[name='custody_state']:contains('Accepted')" },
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
        ...clickAction("action_password_applied"),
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
