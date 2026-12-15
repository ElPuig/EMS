/** @odoo-module **/

import { registry } from "@web/core/registry";
import { noActions } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #988: the Providers screen (Educational Community > Providers), run by the secretary on a
// provider company with one contact person (see test_contact_tour.py). The "Companies" filter is
// on by default in every view mode, so the contact person only shows once it is removed; the
// company's form offers the VAT number and no "Create Google account" action.
const COMPANY = "0000 Tour Provider SL";
const PERSON = "0000 Tour Provider Zeta";

registry.category("web_tour.tours").add("ems_contact_provider", {
    test: true,
    url: "/odoo/action-ems.action_provider_kanban",
    steps: () => [
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${COMPANY}')`,
            content: "The kanban shows the provider company",
        },
        {
            trigger: ".o_searchview .o_searchview_facet:contains('Companies')",
            content: "The Companies filter is on by default",
        },
        {
            trigger: `.o_kanban_view:not(:has(.o_kanban_record:contains('${PERSON}')))`,
            content: "Its contact person is filtered out",
        },
        {
            trigger: ".o_switch_view.o_list",
            content: "Switch to the list view",
            run: "click",
        },
        {
            trigger: `.o_list_view .o_data_row:contains('${COMPANY}')`,
            content: "The list shows the provider company",
        },
        {
            trigger: `.o_list_view:not(:has(.o_data_row:contains('${PERSON}')))`,
            content: "The list keeps the contact person out too",
        },
        {
            trigger: ".o_searchview .o_searchview_facet:contains('Companies') .o_facet_remove",
            content: "Remove the Companies filter",
            run: "click",
        },
        {
            trigger: `.o_list_view .o_data_row:contains('${PERSON}')`,
            content: "Without it the contact person shows",
        },
        {
            trigger: `.o_list_view .o_data_row:not(:contains('Zeta')) .o_data_cell:contains('${COMPANY}')`,
            content: "Open the provider company",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='vat'] input",
            content: "The company form offers the VAT number",
            run: "edit B12345678",
        },
        noActions("No action applies to a provider: no Actions dropdown"),
        {
            trigger: ".o_form_view:has(.o_form_sheet):not(:has(button[name='action_create_google_account']))",
            content: "No lone \"Create Google account\" button either",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the company",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "The VAT number is saved",
        },
    ],
});
