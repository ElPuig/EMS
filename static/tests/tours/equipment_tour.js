/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const scan = (code) => [
    { trigger: ".o_ems_equipment_scan input", content: `Type ${code}`, run: `edit ${code}` },
    { trigger: ".o_ems_equipment_scan .o_ems_scan_read", content: "Read it", run: "click" },
];

// A manager counts a room, registers what nobody had, looks for a laptop by its label and retires it.
registry.category("web_tour.tours").add("ems_equipment", {
    test: true,
    url: "/odoo/action-ems.action_equipment_count",
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_field_widget[name='space_id'] input", run: "edit 000 Tour Equipment Room" },
        { trigger: ".ui-autocomplete a:contains('000 Tour Equipment Room')", run: "click" },
        ...scan("STQTOUR01"),
        { trigger: ".o_ems_equipment_scan .alert-success:contains('TQTOUR01')", content: "The S of the label is not part of the serial number" },
        { trigger: ".o_field_widget[name='line_ids'] .o_data_row td:contains('TQTOUR01')" },
        ...scan("SPWTOUR03"),
        { trigger: ".o_ems_equipment_scan .alert-warning:contains('PWTOUR03')" },
        { trigger: ".nav-link[name='pending']", run: "click" },
        { trigger: ".o_field_widget[name='pending_ids'] .o_data_row td:contains('TQTOUR02')", content: "The other one has not been read" },
        { trigger: ".nav-link[name='read']", run: "click" },
        { trigger: ".o_data_row:contains('PWTOUR03') button[name='action_register']", run: "click" },
        { trigger: ".o_field_widget[name='brand'] input", run: "edit Tour brand" },
        { trigger: ".o_field_widget[name='serial'] input:value('PWTOUR03')" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_view .o_form_saved" },
        { trigger: ".breadcrumb-item a:contains('000 Tour Equipment Room'), .o_back_button a", run: "click" },
        { trigger: ".o_data_row:contains('PWTOUR03') td:contains('Right place')" },
        { trigger: "header button:contains('Finish the count'), .o_statusbar_buttons button:contains('Finish the count')", run: "click" },
        { trigger: ".modal button.btn-primary", run: "click" },
        { trigger: ".o_data_row:contains('TQTOUR02') td:contains('Missing')" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_inventory']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_scan']", run: "click" },
        ...scan("TQTOUR01"),
        { trigger: ".o_form_view .o_field_widget[name='serial'] input:value('TQTOUR01')", content: "Its form opens" },
        ...clickAction("action_retire"),
        { trigger: ".modal .o_field_widget[name='reason'] select", run: "selectByLabel Lost" },
        { trigger: ".modal button[name='action_confirm']", run: "click" },
        { trigger: ".o_form_view:not(.modal) .ribbon:contains('Retired')" },
        { trigger: ".o_form_view .o_form_saved" },
    ],
});

// The secretariat reads everything and changes nothing.
registry.category("web_tour.tours").add("ems_equipment_secretary", {
    test: true,
    url: "/odoo/action-ems.action_equipment",
    steps: () => [
        { trigger: ".o_list_view .o_data_row td:contains('TQTOUR01')", run: "click" },
        {
            trigger: ".o_form_view .o_form_readonly .o_field_widget[name='serial']:contains('TQTOUR01')",
            run() {
                if (document.querySelector(".o_form_button_create, .o_statusbar_buttons button[name='action_retire']")) {
                    throw new Error("The secretariat must not be offered to change the equipment");
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("ems_equipment_configuration", {
    test: true,
    url: "/odoo/action-ems.action_equipment_category",
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_selected_row .o_field_widget[name='name'] input", run: "edit Tour keys" },
        { trigger: ".o_list_button_save", run: "click" },
        { trigger: ".o_data_row td:contains('Tour keys')" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_settings']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_vpn_range']", run: "click" },
        { trigger: ".o_breadcrumb:contains('VPN ranges')" },
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_selected_row .o_field_widget[name='audience'] select", run: "selectByLabel Teachers" },
        { trigger: ".o_selected_row .o_field_widget[name='ip_from'] input", run: "edit 203.0.113.1" },
        { trigger: ".o_selected_row .o_field_widget[name='ip_to'] input", run: "edit 203.0.113.9" },
        { trigger: ".o_list_button_save", run: "click" },
        { trigger: ".o_data_row td:contains('203.0.113.9')" },
        { trigger: ".o_list_view:not(:has(.o_selected_row))" },
    ],
});
