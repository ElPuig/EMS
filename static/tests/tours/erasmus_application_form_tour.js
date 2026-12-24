/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS, ANSWERS, CONDUCT, HISTORY } from "@ems/../tests/tours/erasmus_call_form_helpers";

const CV = ".o_form_view .o_ems_application_documents .o_data_row:contains('Europass CV')";
const NOW = ".o_form_view .o_ems_call_next_step";

// Issue #1065 - an application's form, as the Mobility technician: valid from the document's line,
// the blue block follows, admit from it, the folded blocks, the next one of the tab and "Return it".
registry.category("web_tour.tours").add("ems_erasmus_application_form", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view .oe_stat_button[name='action_view_applications']",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_applications .o_kanban_record:contains('Form Alpha')",
            run: "click",
        },
        {
            trigger: `${NOW}:contains('Review 1 document')`,
            content: "What comes now",
        },
        {
            trigger: `${NOW}:contains('When it is valid')`,
            content: "The singular",
        },
        {
            trigger: ".o_form_view .o_ems_application_documents .o_data_row:has(td[name='check_state']:contains('Optional')):not(:has(.o_ems_doc_return_quiet))",
            content: "Nothing to return on an optional document with nothing handed in",
        },
        {
            trigger: `${CV} button.o_ems_doc_valid`,
            content: "Valid, from the line",
            run: "click",
        },
        {
            trigger: `${NOW}:contains('Ready to admit') button[name='action_admit']`,
            content: "Still on the application, now ready",
            run: "click",
        },
        {
            trigger: `${NOW}:contains('Admitted'):not(:has(button[name='action_admit']))`,
        },
        openFold(ANSWERS, "The application's details"),
        {
            trigger: ".o_form_view details.o_ems_fold_answers .o_field_widget[name='call_id']",
        },
        openFold(CONDUCT, "Conduct"),
        {
            trigger: ".o_form_view details.o_ems_fold_conduct .o_field_widget[name='course_strike_count']",
        },
        openFold(HISTORY, "History"),
        {
            trigger: ".o_form_view .o-mail-Chatter",
        },
        {
            trigger: ".o_pager_next",
            content: "The next one of the tab",
            run: "click",
        },
        {
            trigger: `${NOW}:contains('Review 1 document')`,
        },
        {
            trigger: `${CV} button.o_ems_doc_return`,
            content: "Return it",
            run: "click",
        },
        {
            trigger: `${NOW}:contains('Waiting for the applicant'):not(:has(button:visible))`,
        },
        {
            trigger: `${CV} td[name='review_comment']`,
            content: "Today's reason step: the comment",
        },
    ],
});
