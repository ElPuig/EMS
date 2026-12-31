/** @odoo-module **/

import { registry } from "@web/core/registry";

const row = (text) => `.o_list_view .o_data_row:contains('${text}')`;
const nameInput = (field) => `.o_form_view .o_field_widget[name='${field}']:visible input`;

const correct = (word, firstname, lastname) => [
    {
        trigger: `${row(word)} td[name='complete_name']`,
        run: "click",
    },
    {
        content: "The only word on file is in the last name",
        trigger: `${nameInput("lastname")}:value('${word}')`,
    },
    {
        trigger: nameInput("firstname"),
        run: `edit ${firstname}`,
    },
    {
        trigger: nameInput("lastname"),
        run: lastname ? `edit ${lastname}` : "clear",
    },
    {
        trigger: ".o_form_button_save",
        run: "click",
    },
    {
        trigger: ".o_form_view .o_form_saved",
    },
    {
        content: "Back to the list, still filtered",
        trigger: ".o_breadcrumb .o_back_button, .breadcrumb-item.o_back_button",
        run: "click",
    },
    {
        content: "The corrected contact is no longer listed",
        trigger: `.o_list_view:not(:has(.o_data_row:contains('${firstname}')))`,
    },
];

// Issue #892: the secretary lists the family contacts without a first name (Families > filter
// "Only last name") and corrects them on their form: one with both names, another whose only
// word was the first name.
registry.category("web_tour.tours").add("ems_contact_family_only_last_name", {
    steps: () => [
        {
            content: "Without the filter, a contact with both names is listed",
            trigger: row("0000 Tour Complete"),
        },
        {
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            trigger: ".o_filter_menu .o_menu_item:contains('Only last name')",
            run: "click",
        },
        {
            trigger: ".o_searchview_facet:contains('Only last name')",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('0000 Tour Complete')))",
        },
        ...correct("0000tourfirst", "Maria Mar", "Tour Real Surname"),
        ...correct("0000toursecond", "Tourword", ""),
    ],
});
