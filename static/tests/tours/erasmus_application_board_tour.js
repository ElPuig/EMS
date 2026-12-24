/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS } from "@ems/../tests/tours/erasmus_call_form_helpers";

// Issue #1065 - a call's applications, as the Mobility technician: the tabs, one application and the
// next with the form's pager, the full list, and the button that admits the ready ones.
registry.category("web_tour.tours").add("ems_erasmus_application_board", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view .oe_stat_button[name='action_view_applications']",
            run: "click",
        },
        {
            trigger: ".o_ems_app_tabs button.active[data-tab='review']:contains('2')",
            content: "It opens on the ones to review",
        },
        {
            trigger: ".o_ems_erasmus_applications:not(:has(.o_kanban_record:contains('Board Gamma'))) .o_kanban_record:contains('Board Alpha'):contains('1 document to review')",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_pager_limit:contains('2')",
            content: "The pager walks the tab",
        },
        {
            trigger: ".o_pager_next",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_last_breadcrumb_item:contains('Board Beta'), .o_form_view .o_field_widget[name='partner_id']:contains('Board Beta')",
        },
        {
            trigger: ".o_back_button, .breadcrumb-item:not(.active):contains('Applications') a",
            run: "click",
        },
        {
            trigger: ".o_ems_app_tabs button[data-tab='all']:contains('3')",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_applications .o_kanban_record:contains('Board Gamma'):contains('Ready to admit')",
        },
        {
            trigger: ".o_ems_app_tabs button[data-tab='ready']:contains('1')",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_applications:not(:has(.o_kanban_record:contains('Board Alpha'))) .o_kanban_record:contains('Board Gamma')",
        },
        {
            trigger: ".o_ems_app_admit:contains('Admit the ready one')",
            run: "click",
        },
        {
            trigger: ".modal:contains('will be admitted') .modal-footer .btn-secondary",
            content: "It asks first, and cancelling admits nobody",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_app_tabs button[data-tab='ready']:contains('1')",
        },
        {
            trigger: ".o_ems_app_admit:contains('Admit the ready one')",
            run: "click",
        },
        {
            trigger: ".modal:contains('will be admitted') .modal-footer .btn-primary:contains('Admit')",
            run: "click",
        },
        {
            trigger: ".o_ems_app_header:not(:has(.o_ems_app_admit)) button[data-tab='ready']:contains('0')",
        },
    ],
});
