/** @odoo-module **/

import { registry } from "@web/core/registry";

// A manager uploads INDIC's list, says which column is the serial number, and silences a warning.
registry.category("web_tour.tours").add("ems_equipment_external", {
    test: true,
    url: "/odoo/action-ems.action_equipment_warning",
    steps: () => [
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_inventory']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_import']", run: "click" },
        {
            trigger: ".modal .o_field_widget[name='file'] input[type='file']:not(:visible), .modal .o_field_widget[name='file'] input[type='file']",
            content: "Upload the file",
            run() {
                const files = new DataTransfer();
                files.items.add(new File(["Identificador;Codi SACE;Estat;Subcategoria\nSTTX0AAA1;900000000771;Actiu;Portàtil\n" +
                    "STTX0AAA2;900000000772;Actiu;Portàtil\nSTTX0AAA4;900000000774;Actiu;Tour monitor\n"],
                    "indic.csv", { type: "text/csv" }));
                const input = document.querySelector(".modal .o_field_widget[name='file'] input[type='file']");
                input.files = files.files;
                input.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        { trigger: ".modal .o_data_row:contains('Codi SACE') td[name='target']:contains('SACE code')", content: "Guessed by its title" },
        { trigger: ".modal .o_data_row:contains('Identificador') td[name='target']", run: "click" },
        { trigger: ".modal .o_data_row:contains('Identificador') td[name='target'] select", run: "selectByLabel Serial number" },
        { trigger: ".modal button[name='action_confirm']", run: "click" },
        { trigger: ".modal .o_field_widget[name='read_count']:contains('3')" },
        { trigger: ".modal button[name='action_open_warnings']", run: "click" },
        { trigger: ".o_list_view:not(:has(.o_data_row:contains('TTX0AAA4')))", content: "EMS does not keep monitors" },
        { trigger: ".o_data_row:contains('TTX0AAA2') button[name='action_ignore']", run: "click" },
        { trigger: ".o_list_view:not(:has(.o_data_row:contains('TTX0AAA2')))" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_settings']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='ems.menu_equipment_external_type']", run: "click" },
        { trigger: ".o_data_row:contains('Tour monitor') .o_field_widget[name='followed'] input:not(:checked)", run: "click" },
        { trigger: ".o_data_row:contains('Tour monitor') .o_field_widget[name='followed'] input:checked" },
    ],
});

// The secretariat sees the warnings and what INDIC and GLPI say, and changes nothing.
registry.category("web_tour.tours").add("ems_equipment_external_secretary", {
    test: true,
    url: "/odoo/action-ems.action_equipment_warning",
    steps: () => [
        { trigger: ".o_data_row:contains('TTX0AAA3'):not(:has(button[name='action_ignore'])):not(:has(button[name='action_open']))" },
        { trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_equipment_section_inventory']", run: "click" },
        { trigger: ".o-dropdown--menu:not(:has([data-menu-xmlid='ems.menu_equipment_import'])) .dropdown-item[data-menu-xmlid='ems.menu_equipment_external']", run: "click" },
        { trigger: ".o_data_row:contains('TTX0AAA3') td:contains('INDIC')" },
    ],
});
