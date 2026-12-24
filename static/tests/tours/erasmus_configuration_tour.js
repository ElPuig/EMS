/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1065 - Erasmus+ "Configuration", one screen. Seeded by tests/test_erasmus_configuration.py.
const SECTION = (key) => `.o_ems_erasmus_config details[data-section='${key}']`;

function openConfiguration() {
    return {
        trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_erasmus_section_config']",
        content: "The configuration entry",
        run: "click",
    };
}

function unfold(key) {
    return { trigger: `${SECTION(key)} > summary`, content: `Unfold ${key}`, run: "click" };
}

function back() {
    return { trigger: ".breadcrumb-item a:contains('Configuration')", content: "Back to the screen", run: "click" };
}

function fill(field, value) {
    return { trigger: `.o_form_view .o_field_widget[name='${field}'] input`, content: field, run: `edit ${value}` };
}

const save = [
    { trigger: ".o_form_view .o_form_button_save", content: "Save", run: "click" },
    { trigger: ".o_form_view .o_form_saved", content: "Saved" },
];

registry.category("web_tour.tours").add("ems_erasmus_configuration", {
    test: true,
    steps: () => [
        openConfiguration(),
        {
            trigger: ".o_ems_section_active[data-menu-xmlid='ems.menu_erasmus_section_config']",
            content: "The bar marks Configuration",
        },
        {
            trigger: `${SECTION("hosts")}[open] .o_ems_mob_row:contains('Exemple Training'):contains('Dublin, Ireland')`,
            content: "The host entities, unfolded: open one",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='erasmus_oid']",
            content: "Its short form",
        },
        back(),
        unfold("rates"),
        {
            trigger: `${SECTION("rates")}[open] .o_ems_mob_row:contains('Participants 1 to 100'):contains('350.00')`,
            content: "The last year's rates",
        },
        {
            trigger: `${SECTION("rates")} button:contains('See and change the rates of every year')`,
            content: "All of them, to change them",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_group_header:contains('2025')",
            content: "Their list, by year",
        },
        back(),
        {
            trigger: `${SECTION("rates")}[open]`,
            content: "It comes back as it was left",
        },
        unfold("history"),
        {
            trigger: `${SECTION("history")}[open]:not(:has(.o_ems_config_new)) .o_ems_mob_row:contains('2022-2023')`,
            content: "The earlier courses, which the team only reads",
        },
        {
            trigger: `${SECTION("hosts")} button:contains('New entity')`,
            content: "Add an entity",
            run: "click",
        },
        fill("name", "Tour New Host"),
        ...save,
        back(),
        {
            trigger: `${SECTION("hosts")}:contains('4 host entities') .o_ems_mob_row:contains('Tour New Host')`,
            content: "It is in the list",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_configuration_course", {
    test: true,
    steps: () => [
        openConfiguration(),
        unfold("history"),
        {
            trigger: `${SECTION("history")} button:contains('New course')`,
            content: "Add a course",
            run: "click",
        },
        fill("course_name", "2021-2022"),
        fill("student_applicants", "15"),
        fill("student_target", "300"),
        fill("source", "Tour"),
        ...save,
        back(),
        {
            trigger: `${SECTION("history")}:contains('Since 2021-2022') .o_ems_mob_row:contains('5,0 %')`,
            content: "It counts",
        },
    ],
});
