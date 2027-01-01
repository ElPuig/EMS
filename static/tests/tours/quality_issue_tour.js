/** @odoo-module **/

import { registry } from "@web/core/registry";

// Quality records (issue #889). Structural selectors and text the tests themselves typed, so the
// tours do not depend on the session's language (CLAUDE.md, "Tour tests and language").

// A teacher tells how the action they answer for is going, and goes on to its record, which they only read.
registry.category("web_tour.tours").add("ems_quality_record_of_my_action", {
    steps: () => [
        {
            trigger: ".o_form_view .o_form_statusbar button[name='action_add_followup']",
            content: "Add a follow-up",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='description'] textarea",
            content: "What happened",
            run: "edit The tour's follow-up: half done",
        },
        {
            trigger: ".modal .modal-footer .btn-primary",
            content: "Save it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_statusbar_status .o_arrow_button_current[data-value='in_progress']",
            content: "In progress: the state of the entry",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='issue_id'] a",
            content: "Its record",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_quality_issue .o_field_widget[name='description']:not(:has(textarea)):contains('Tour record the teacher answers for')",
            content: "What was detected, read-only",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids'] .o_ems_record_card:not(:has(textarea, input)):contains('Tour action of the teacher')",
            content: "Their action, read-only",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='followup_ids'] .o_data_row:contains('half done')",
            content: "Their entry, in the evolution of the record",
        },
        {
            trigger: "body:not(:has(.o_form_button_create, .o_field_x2many_list_row_add, .o_ems_record_card_add))",
            content: "Nothing to add nor create",
        },
    ],
});

// Quality coordination analyses a new record in Quality > Records: it plans an action,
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
            // It opens by type, each with its processes folded; the new one has no process, so it
            // is among quality coordination's own ("My processes").
            trigger: ".o_list_view .o_group_header.o_group_open",
            content: "Grouped, and its types open",
        },
        {
            trigger: ".o_searchview .o_searchview_facet:nth-of-type(3)",
            content: "My processes, Open and the grouping",
        },
        {
            trigger: ".o_list_view .o_group_header:not(.o_group_open) .o_group_name",
            content: "Open the records with no process",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:has(td[name='state'] .badge) td.o_data_cell:contains('Tour record to analyse')",
            content: "Open the record waiting to be analysed",
            run: "click",
        },
        {
            // Once open, the type is in the band at the top: nothing to click on.
            trigger: ".o_form_view .o_ems_quality_issue:not(:has(.o_field_widget[name='type'] input)) .o_ems_issue_card_head",
            content: "Its type cannot be changed",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='impact'] select:not(:has(option[value='11'])):has(option[value='10'])",
            content: "Its impact, chosen from 1 to 10",
            run: "selectByIndex 7",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='opportunity'] select",
            content: "And the opportunity",
            run: "selectByIndex 10",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='total'] span:contains('70')",
            content: "Its total, worked out at once",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='process_id'] input",
            content: "Its process",
            run: "click",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:first-child a",
            content: "Any of them",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids'] .o_ems_record_card_add[data-slot='improvement']",
            content: "Plan its action",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids']:has(.o_ems_record_card):not(:has(.o_ems_record_card_add))",
            content: "Only one: nothing to add another with",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='action_ids'] .o_ems_record_card_body[data-name='name'] textarea",
            content: "What will be done",
            run: "edit Tour action: one page for every syllabus",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='responsible_role_id'] input",
            content: "Who answers for it",
            run: "click",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:first-child a",
            content: "Any post",
            run: "click",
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
            // The save reloads the record: a line added before it ends would be lost.
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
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
            trigger: ".o_form_view .o_field_widget[name='followup_ids'] .o_data_row .o_field_widget[name='state'] select",
            content: "The state it leaves the record in is chosen",
            run: `select "review"`,
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value='review']",
            content: "In review: the state of its latest entry",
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
