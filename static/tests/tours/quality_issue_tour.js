/** @odoo-module **/

import { registry } from "@web/core/registry";

// Quality records (issue #889). Structural selectors and text the tests themselves typed, so the
// tours do not depend on the session's language (CLAUDE.md, "Tour tests and language").

// A teacher proposes an improvement from Meetings > My proposals: list, then the short form.
registry.category("web_tour.tours").add("ems_quality_proposal", {
    url: "/odoo/action-ems.action_quality_issue_proposal",
    steps: () => [
        {
            trigger: ".o_list_view, .o_view_nocontent",
            content: "My proposals",
        },
        {
            trigger: ".o_list_button_add, .o-kanban-button-new, .o_control_panel_main_buttons button.btn-primary",
            content: "Propose something",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='proposal_type'] input[type='radio']:first",
            content: "An improvement: the first of the types offered",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='description'] textarea",
            content: "Say what could work better",
            run: "edit The tour's proposal: publish the syllabuses in one place",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        {
            // Issued by sequence on create: empty here would mean the code helper did not run.
            trigger: ".o_form_view .o_field_widget[name='code'] span:not(:empty)",
            content: "The code has been issued",
        },
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='new']",
            content: "New: quality has not analysed it yet",
        },
    ],
});

// Quality coordination analyses a teacher's proposal in Quality > Records: it plans an action,
// which makes it Analysed, and writes an evolution entry, which then sets its state.
registry.category("web_tour.tours").add("ems_quality_records", {
    url: "/odoo/action-ems.action_quality_issue",
    steps: () => [
        {
            // In the list's header with no row selected: importing has nothing to do with a selection.
            trigger: ".o_list_view .o_ems_quality_import",
            content: "Import records",
            run: "click",
        },
        {
            trigger: ".modal button[name='action_download_template']",
            content: "The import starts by offering the template",
        },
        {
            trigger: ".modal .modal-footer button.btn-secondary[special='cancel'], .modal .btn-close",
            content: "Close it",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td.o_data_cell:contains('Tour proposal to analyse')",
            content: "Open the proposal waiting to be analysed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids'] .o_field_x2many_list_row_add a",
            content: "Plan an action",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view .o_field_widget[name='name'] input",
            content: "What will be done",
            run: "edit Tour action: one page for every syllabus",
        },
        {
            trigger: ".modal .o_form_button_save",
            content: "Keep the action",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids'] .o_data_row:contains('Tour action')",
            content: "The action is in the plan",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the record",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='analysed']",
            content: "Analysed: it has actions and no evolution yet",
        },
        {
            trigger: ".o_notebook_headers a[name='evolution']",
            content: "Its evolution",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='followup_ids'] .o_field_x2many_list_row_add a",
            content: "Add an entry",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='followup_ids'] .o_data_row .o_field_widget[name='description'] textarea",
            content: "What happened",
            run: "edit The tour's entry: page drafted",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='in_progress']",
            content: "In progress: the state of its latest entry",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// Quality coordination imports records from the EMS template, already filled and uploaded by the
// test (a file input cannot be scripted here): it checks the file, then imports it.
registry.category("web_tour.tours").add("ems_quality_issue_import", {
    steps: () => [
        {
            trigger: ".modal-footer button[name='action_check']",
            content: "Check the file",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='summary'] span:not(:empty)",
            content: "What it would create",
        },
        {
            trigger: ".modal-footer button[name='action_import']",
            content: "Import",
            run: "click",
        },
        {
            trigger: ".modal:last .modal-footer .btn-primary",
            content: "Yes, create the records",
            run: "click",
        },
        {
            trigger: ".modal:not(:has(button[name='action_import'])) .o_field_widget[name='summary'] span:not(:empty)",
            content: "The summary of the import",
        },
    ],
});
