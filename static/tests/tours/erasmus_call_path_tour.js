/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, ALL_STEPS, HISTORY } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #1000 - the call's path, as the Mobility technician: the call list shows its next step, the
// form says what comes now with one button, and clicking it marks the step done. Keys and states,
// never texts. Records seeded by tests/test_erasmus_call_path_tour.py.

// Issue #1045 - the committee's minute, prepared from the step's own button and opened. Also run on a
// phone, from the published call's form.
const prepareTheMinute = [
    openFold(ALL_STEPS, "Every step"),
    {
        trigger: ".o_form_view .o_ems_call_path details[data-block='open'][open] [data-step='committee'][data-state='now']",
        content: "The committee's minute, reminded of while the call waits for its closing date",
    },
    {
        trigger: ".o_form_view .o_ems_call_next_step button[name='action_prepare_committee_minute']",
        content: "One button: prepare it",
        run: "click",
    },
    {
        trigger: ".o_form_view .o_field_widget[name='reply_deadline'] input, .o_form_view .o_field_widget[name='reply_deadline'] span",
        content: "The minute, held by email, with its deadline to answer",
    },
];

registry.category("web_tour.tours").add("ems_erasmus_call_committee_phone", {
    test: true,
    steps: () => prepareTheMinute,
});

registry.category("web_tour.tours").add("ems_erasmus_call_path", {
    test: true,
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Tour path call') .o_ems_ep_segments",
            content: "Its card has the path as a bar (issue #1056)",
        },
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list, the second view (issue #1056)",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour path call') td[name='step_label']",
            content: "The list has the next step of each call",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='name']:contains('Tour path call')",
            content: "Open the call",
            run: "click",
        },
        openFold(ALL_STEPS, "Every step"),
        {
            trigger: ".o_form_view .o_ems_call_path details[data-block='prepare'][open] [data-step='publish'][data-state='now']",
            content: "Publishing is the current step, in the open block",
        },
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='publish'] a[href*='process-and-deadlines.html#step-publish']",
            content: "Each step links its section of the manual",
        },
        {
            trigger: ".o_form_view .o_ems_call_config[open] .o_field_widget[name='name'] input",
            content: "A draft's configuration is open (issue #1065)",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_statusbar button[name='action_publish'], .o_form_statusbar .o_ems_actions_toggle)) .o_ems_call_head",
            content: "No second Publish in the header (issue #1047)",
        },
        {
            trigger: ".o_form_view .o_ems_call_next_step button[name='action_publish']",
            content: "One button: the step's own",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_call_path details[data-block='prepare']:not([open]) [data-step='publish'][data-state='done']",
            content: "Done, and its block folded",
        },
        ...prepareTheMinute,
        {
            trigger: ".o_control_panel .breadcrumb-item a:contains('Tour path call'), .o_control_panel .o_back_button:contains('Tour path call')",
            content: "Back to the call",
            run: "click",
        },
        openFold(ALL_STEPS, "Every step"),
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='committee'] a[href*='action_minute']",
            content: "The step links the minute",
        },
        {
            trigger: ".o_form_view .o_ems_call_next_step button[name='action_open_committee_minute']",
            content: "And its button opens it: never a second minute",
        },
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='applications'][data-state='blocked']",
            content: "The call itself waits for its closing date, orange",
        },
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='announce'][data-state='optional']",
            content: "The notice is an optional step, never the current one",
        },
        {
            trigger: ".o_form_view .o_ems_call_path .o_ems_steps_legend",
            content: "The colours' legend",
        },
        // Issue #1045: the rules corrected with a reason...
        ...clickAction("action_replace_rules", "Replace the rules of the published call"),
        {
            trigger: ".o_dialog .o_field_widget[name='reason'] textarea",
            content: "Why",
            run: "edit Tour reason",
        },
        {
            trigger: ".o_dialog .o_field_widget[name='description'] .odoo-editor-editable:contains('Tour first text')",
            content: "The information it had, to correct",
            run: "editor Tour second text",
        },
        {
            trigger: ".o_dialog .modal-footer button[name='action_replace']",
            content: "Replace",
            run: "click",
        },
        openFold(HISTORY, "The history"),
        {
            trigger: "body:not(:has(.o_dialog)) .o-mail-Message:contains('Tour reason') .o-mail-AttachmentCard, body:not(:has(.o_dialog)) .o-mail-Message:contains('Tour reason') .o-mail-AttachmentList",
            content: "The reason, with what it replaces, in the call's history",
        },
        // ... and the applicants' emails.
        ...clickAction("action_copy_applicant_emails", "Copy the applicants' emails"),
        {
            trigger: ".o_dialog .o_field_widget[name='emails']:contains('committee1@example.com')",
            content: "The address of whoever applied",
        },
        {
            trigger: ".o_dialog .modal-body .o_clipboard_button",
            content: "And Odoo's copy button (the test browser has no clipboard to write to)",
        },
        {
            trigger: ".o_dialog .modal-footer .btn-secondary[special='cancel'], .o_dialog .modal-footer button.btn-secondary:not(.o_clipboard_button)",
            content: "Close",
            run: "click",
        },
        {
            trigger: "body:not(:has(.o_dialog)) .o_form_view",
            content: "Closed",
        },
    ],
});
