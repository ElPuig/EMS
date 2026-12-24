/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";
import { openFold } from "@ems/../tests/tours/erasmus_call_form_helpers";

// Issue #1046 - what the screens say when something is left out. Records are seeded by
// tests/test_erasmus_emails_lists.py; the selectors are structural or look for the fixtures' own
// names, so the language doesn't matter.

// The Erasmus team schedules the interviews: an applicant with no email address is named.
registry.category("web_tour.tours").add("ems_erasmus_interview_notice_no_address", {
    test: true,
    steps: () => [
        ...clickAction("action_schedule_interviews", "Open the interview schedule"),
        {
            trigger: ".modal .o_field_widget[name='place'] input",
            content: "Place",
            run: "edit Room 12",
        },
        {
            // Same day and month, so the date reads the same in every language's format.
            trigger: ".modal .o_field_widget[name='date_start'] input",
            content: "First interview",
            run: "edit 12/12/2099 10:00",
        },
        {
            trigger: ".modal .o_field_widget[name='duration'] input",
            content: "Minutes per interview",
            run: "edit 15",
        },
        {
            trigger: ".modal footer button[name='action_confirm']",
            content: "Schedule and send the notices",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('Erasmus Second Student'):not(:contains('Erasmus Test Student'))",
            content: "Only who has no address is named",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog closes",
        },
    ],
});

// The coordinator publishes a list whose applications changed: refused until it is updated.
registry.category("web_tour.tours").add("ems_erasmus_outdated_list", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_publish']",
            content: "Publish the old list",
            run: "click",
        },
        {
            trigger: ".modal:not(:has(.o_error_dialog)) .modal-footer .btn-primary",
            content: "Confirm the publication",
            run: "click",
        },
        {
            trigger: ".o_error_dialog .modal-body:contains('2')",
            content: "The list is out of date: two lines changed",
        },
        {
            trigger: ".o_error_dialog .modal-footer button",
            content: "Close the message",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_rail li[aria-current][data-state='now']",
            content: "Still a draft",
        },
        ...clickAction("action_prepare", "Update the list"),
        openFold("o_ems_fold_selected", "The selected"),
        {
            trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] .o_data_row:first-child td[name='public_id']:contains('****4567*')",
            content: "The second student goes first now",
        },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_publish']",
            content: "Publish the updated list",
            run: "click",
        },
        {
            trigger: ".modal:not(:has(.o_error_dialog)) .modal-footer .btn-primary",
            content: "Confirm the publication",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_rail li[aria-current][data-state='past']",
            content: "Published",
        },
    ],
});

// The Secretary selects every payment, paid ones too: the dialog lists and adds up the rest only.
registry.category("web_tour.tours").add("ems_erasmus_transfer_only_to_pay", {
    test: true,
    steps: () => [
        {
            trigger: ".o_searchview .o_facet_remove",
            content: "See the paid ones too",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:has(.text-bg-success):contains('Erasmus Test Student')",
            content: "One payment is already paid",
        },
        {
            trigger: ".o_list_view thead .o_list_record_selector input",
            content: "Select every payment",
            run: "click",
        },
        {
            trigger: ".o_control_panel button[name='action_register_transfer']",
            content: "Register the transfer",
            run: "click",
        },
        {
            trigger: ".modal:not(:has(.o_data_row:contains('Erasmus Test Student'))) .o_field_widget[name='payment_ids'] .o_data_row:contains('Erasmus Second Student')",
            content: "Only the one still to pay is listed",
        },
        {
            trigger: ".modal .o_field_widget[name='total']:contains('700')",
            content: "and it is the total",
        },
        {
            trigger: ".modal .o_field_widget[name='reference'] input",
            content: "The bank's reference",
            run: "edit TR-TOUR-1",
        },
        {
            trigger: ".modal-footer button[name='action_confirm']",
            content: "Mark it as paid",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_list_view",
            content: "The dialog closes",
        },
    ],
});
