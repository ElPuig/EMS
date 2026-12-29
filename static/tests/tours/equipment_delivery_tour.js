/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction, loneAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const scan = (code) => [
    { trigger: ".o_ems_equipment_scan input", content: `Type ${code}`, run: `edit ${code}` },
    { trigger: ".o_ems_equipment_scan .o_ems_scan_read", content: "Read it", run: "click" },
];

const newDocument = (number) => [
    { trigger: ".o_list_button_add", run: "click" },
    { trigger: ".o_field_widget[name='number'] input", run: `edit ${number}` },
    { trigger: ".o_form_button_save", run: "click" },
    { trigger: ".o_form_view .o_form_saved" },
    ...clickAction("action_add_serials"),
    { trigger: ".modal .o_field_widget[name='serials'] textarea", run: "edit TDTOUR01 TDTOUR02" },
    { trigger: ".modal button[name='action_confirm']", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_data_row:contains('TDTOUR02'):contains('Missing')" },
];

// A manager writes down a delivery note, calls the roll of the boxes, corrects a typing mistake of the
// document, registers what arrived and prepares the documents of one laptop for a claim.
registry.category("web_tour.tours").add("ems_equipment_delivery", {
    test: true,
    url: "/odoo/action-ems.action_equipment_delivery",
    steps: () => [
        ...newDocument("TOUR-1"),
        ...scan("STDTOUR01"),
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TDTOUR01')" },
        { trigger: ".o_data_row:contains('TDTOUR01'):contains('Received')" },
        ...scan("TDTOUR0X"),
        { trigger: ".o_data_row:contains('TDTOUR0X') button[name='action_pair']", run: "click" },
        { trigger: ".modal .btn-primary", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_data_row:contains('TDTOUR0X'):contains('Received')" },
        ...clickAction("action_confirm"),
        { trigger: ".modal .btn-primary", run: "click" },
        { trigger: ".o_statusbar_status button.o_arrow_button_current:contains('Complete')" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_inventory']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_list']", run: "click" },
        { trigger: ".o_list_view .o_data_row td:contains('TDTOUR01')", run: "click" },
        { trigger: ".o_form_view .nav-link[name='deliveries']", run: "click" },
        { trigger: ".o_field_widget[name='delivery_line_ids'] .o_data_row:contains('TOUR-1')" },
        ...clickAction("action_claim_documents"),
        { trigger: ".modal .alert-warning:contains('TDTOUR01')", content: "The document has no file yet" },
        { trigger: ".modal .btn-close", run: "click" },
        { trigger: "body:not(:has(.modal))" },
    ],
});

// The secretariat writes down documents, but does not register equipment.
registry.category("web_tour.tours").add("ems_equipment_delivery_secretary", {
    test: true,
    url: "/odoo/action-ems.action_equipment_delivery",
    steps: () => [
        ...newDocument("TOUR-2"),
        loneAction("action_add_serials", "Registering is not offered"),
    ],
});
