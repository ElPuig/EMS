/** @odoo-module **/

import { registry } from "@web/core/registry";

// The classwork an absent teacher leaves for their students (issue #598). Seed data comes from
// TestAbsenceCoverageTour.test_absence_classwork_tour and test_absence_classwork_announced_tour.

// The teacher's own request: asked about the empty classwork, never stopped by it.
registry.category("web_tour.tours").add("ems_absence_classwork_request", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] input[type='radio']",
            content: "Pick an absence type",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_full_day'] input",
            content: "The whole day",
            run: "click",
        },
        {
            trigger: ".o_ems_classwork_table tbody tr:contains('TABTG'):contains('3 (Mon 08:00, 09:00, 10:00)')",
            content: "The groups left without a teacher are listed under the text for all of them",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_responsible_declaration'] input",
            content: "Accept the responsible declaration",
            run: "click",
        },
        {
            trigger: ".o_ems_absence_submit:not([disabled])",
            content: "Send it without classwork",
            run: "click",
        },
        {
            trigger: ".modal:contains('There are groups without classwork'):contains('TABTG') .modal-footer .btn-primary:focus:contains('Fill in the classwork')",
            content: "The warning takes the place of the ordinary confirmation. Enter goes back to the form",
            run: "press Enter",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_absence_submit:not([disabled])",
            content: "Nothing was filed. Send it again",
            run: "click",
        },
        {
            trigger: ".modal:contains('There are groups without classwork') .modal-footer .btn-primary:focus",
            content: "Escape does not send it either",
            run: "press Escape",
        },
        {
            trigger: "body:not(:has(.modal)):has(.o_form_view .o_form_dirty) .o_ems_absence_submit:not([disabled])",
            content: "Still not filed. Send it once more",
            run: "click",
        },
        {
            trigger: ".modal:contains('There are groups without classwork') .modal-footer .btn-secondary:contains('Send without classwork')",
            content: "And go on with it empty",
            run: "click",
        },
        {
            trigger: ".o_form_view:has(.o_form_saved) .o_ems_classwork_empty:contains('TABTG')",
            content: "Filed at once; the form still says which groups have none",
        },
        {
            trigger: ".o_ems_classwork_toggle",
            content: "Fold the groups",
            run: "click",
        },
        {
            trigger: ".o_ems_classwork_groups:not(:has(table)) .o_ems_classwork_toggle",
            content: "And unfold them again",
            run: "click",
        },
        {
            trigger: ".o_ems_classwork_table tbody tr:contains('TABTG') textarea",
            content: "Add the text of the group afterwards",
            run: "edit Exercises 3 to 6 <b>page 40</b>",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save, with no further question",
            run: "click",
        },
        {
            trigger: ".o_form_view:has(.o_form_saved):not(:has(.o_ems_classwork_empty))",
            content: "Saved, and the notice is gone",
        },
    ],
});

// The guard on duty, a plain teacher, reads it from the absences table.
registry.category("web_tour.tours").add("ems_absence_classwork_board", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
        {
            trigger: ".o_guard_board_week_nav button:last-child",
            content: "Move to next week",
            run: "click",
        },
        {
            trigger: ".o_guard_board_tabs .nav-link:contains('Monday')",
            content: "Open Monday",
            run: "click",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Morning shift",
            run: "selectByLabel Morning",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Absences table')",
            content: "Switch to the absences table",
            run: "click",
        },
        {
            trigger: ".o_guard_board_absence_row:contains('Tour Absent Teacher') .o_guard_board_classwork",
            content: "The row says that there is classwork",
            run: "click",
        },
        {
            trigger: ".o_guard_board_classwork_popover:contains('Exercises 3 to 6 <b>page 40</b>'):not(:has(b))",
            content: "It is read there, as the plain text it is",
        },
    ],
});

// A Department Chief announcing the absence on the teacher's behalf.
registry.category("web_tour.tours").add("ems_absence_classwork_announced", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_classwork_table tbody tr:contains('TABTG')",
            content: "The groups are listed",
        },
        {
            trigger: ".o_field_widget[name='note'] textarea",
            content: "A note of their own",
            run: "edit They called this morning",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save it without classwork",
            run: "click",
        },
        {
            trigger: ".modal:contains('There are groups without classwork'):contains('TABTG'):has(.btn-primary:focus) .modal-header .btn-close",
            content: "Asked. Closing the question does not save it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_field_widget[name='classwork'] textarea",
            content: "Fill it in",
            run: "edit Exercises on page 12",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save: nothing to ask now",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});
