/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #597 - the top bar marks where one is. Menus by their xmlid, never by their label.
const section = (xmlid) => `.o_menu_sections button.o_ems_section_active[data-menu-xmlid='${xmlid}']`;
const entry = (xmlid) => `.o-dropdown--menu a.o_ems_current[data-menu-xmlid='${xmlid}']`;

registry.category("web_tour.tours").add("ems_navbar_current", {
    steps: () => [
        {
            trigger: section("ems.menu_students_root"),
            content: "The section of the first screen is marked",
            run: "click",
        },
        {
            trigger: entry("ems.menu_students"),
            content: "And its entry",
            run: "click",
        },
        {
            trigger: ".o_menu_sections button[data-menu-xmlid='ems.menu_spaces']",
            content: "Open another section",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu a[data-menu-xmlid='ems.menu_space_list']",
            content: "And its screen",
            run: "click",
        },
        {
            trigger: `.o_menu_sections:not(:has([data-menu-xmlid='ems.menu_students_root'].o_ems_section_active)) button.o_ems_section_active[data-menu-xmlid='ems.menu_spaces']`,
            content: "The mark has moved",
            run: "click",
        },
        {
            trigger: entry("ems.menu_space_list"),
            content: "With its entry",
        },
    ],
});
