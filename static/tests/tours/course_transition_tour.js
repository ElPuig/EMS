/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Preview only. The apply is deliberately never clicked: it deletes the operational
 * records of the outgoing course and cannot be undone, so it is covered by
 * TransactionCase tests instead (tests/test_course_transition.py), which roll back.
 */
registry.category("web_tour.tours").add("course_transition_preview_tour", {
    url: "/odoo/action-ems.action_course_transition_wizard",
    steps: () => [
        {
            content: "The wizard opens on its scope selection",
            trigger: ".modal .o_form_view div[name='study_ids']",
            run: () => {},
        },
        {
            content: "Run the dry run",
            trigger: ".modal footer button[name='action_preview']",
            run: "click",
        },
        {
            content: "The preview reports what the apply would do",
            trigger: ".modal div[name='delete_count']",
            run: () => {},
        },
        {
            content: "And it lists the students one by one",
            trigger: ".modal div[name='line_ids'] .o_list_view",
            run: () => {},
        },
        {
            content: "Take a study out of the scope: the preview is not about it any more",
            trigger: ".modal div[name='study_ids'] .o_tag .o_delete",
            run: "click",
        },
        {
            content: "So it has to be prepared again",
            trigger: ".modal .o_form_view:not(:has(div[name='delete_count'])) div[name='study_ids']",
            run: () => {},
        },
        {
            content: "Leave without applying",
            trigger: ".modal footer button[special='cancel']",
            run: "click",
        },
    ],
});

/**
 * Issue #1100: with a transition under way, "Set up the next course" opens it instead of the wizard,
 * and its screen reads the progress by itself until it ends (the test ends it after the first reads).
 */
registry.category("web_tour.tours").add("course_transition_progress_tour", {
    url: "/odoo/action-ems.action_course_transitions",
    steps: () => [
        {
            content: "The list shows the transition under way",
            trigger: ".o_list_view .o_data_row:first td[name='state']",
            run: "click",
        },
        {
            content: "Its form shows the step it is at, with its progress",
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='preparing']",
        },
        {
            content: "And nothing else: no wizard to launch another",
            trigger: ".o_form_view .alert-info:visible",
        },
        {
            content: "It is read again on its own, and ends",
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='done']",
        },
        {
            content: "With its result and without the progress bar",
            trigger: ".o_form_view .alert-success:visible",
        },
    ],
});
