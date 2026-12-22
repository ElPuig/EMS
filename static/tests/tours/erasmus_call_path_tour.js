/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1000 - the call's path, as the Mobility technician: the call list shows its next step, the
// form says what comes now with one button, and clicking it marks the step done. Keys and states,
// never texts. Records seeded by tests/test_erasmus_call_path_tour.py.

registry.category("web_tour.tours").add("ems_erasmus_call_path", {
    test: true,
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Tour path call') .o_ems_bar",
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
        {
            trigger: ".o_form_view .o_ems_call_path details[data-block='prepare'][open] [data-step='publish'][data-state='now']",
            content: "Publishing is the current step, in the open block",
        },
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='publish'] a[href*='process-and-deadlines.html#step-publish']",
            content: "Each step links its section of the manual",
        },
        {
            trigger: ".o_form_view .o_form_statusbar:not(:has(button[name='action_publish'], .o_ems_actions_toggle))",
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
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='applications'][data-state='blocked']",
            content: "Now the call waits for its closing date, orange",
        },
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='announce'][data-state='optional']",
            content: "The notice is an optional step, never the current one",
        },
        {
            trigger: ".o_form_view .o_ems_call_next_step:not(:has(button.btn-primary))",
            content: "No button while waiting",
        },
        {
            trigger: ".o_form_view .o_ems_call_path .o_ems_steps_legend",
            content: "The colours' legend",
        },
    ],
});
