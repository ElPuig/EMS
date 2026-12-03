/** @odoo-module **/

import { registry } from "@web/core/registry";

// ems.grade_session_state_wizard: bulk state transition (open -> board/final) by level,
// study or group. Its sibling ems.grade_session_wizard already has a shallow smoke test
// (grade_session_tour.js), but neither wizard's widget="radio" mode field had ever actually
// been clicked/switched in a real browser - this tour does that (default 'study' mode ->
// 'level' mode, revealing level_ids and hiding study_ids, then 'group' mode) and drives the whole flow through
// to a real state change, verified against the DB afterward.
registry.category("web_tour.tours").add("ems_grade_session_state_wizard_apply", {
    test: true,
    url: "/odoo/action-ems.action_grade_session_tree",
    steps: () => [
        {
            // The user's own search, which must survive the wizard.
            trigger: ".o_searchview_input",
            content: "Search the tour's group",
            run: "edit TGSSW",
        },
        { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
        { trigger: ".o_searchview_facet:contains('TGSSW')", content: "The search is applied" },
        {
            trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_grades']",
            content: "Open the Grades menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu [data-menu-xmlid='ems.menu_grade_session_state_wizard']",
            content: "Open the wizard from its menu",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='mode'] input[type='radio']:checked",
            content: "Wizard loaded, 'By study' selected by default",
        },
        {
            // Selected by value, not by label: the labels are translated (this centre runs
            // in Catalan, where it reads "Per nivell"), so a :contains() on the English
            // string only passes until the .po files catch up.
            trigger: ".o_form_view .o_field_widget[name='mode'] input[type='radio'][data-value='level']",
            content: "Switch to 'By level' mode",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids']",
            content: "level_ids is now visible",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids'] input",
            content: "Pick the seeded level",
            run: "edit Test Level (Grade Session State Wizard Tour)",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Test Level (Grade Session State Wizard Tour)')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='level_ids'] .o_tag",
            content: "Level tag added",
        },
        {
            trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
            content: "Switch to 'By group' mode (issue #916)",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Pick the seeded group",
            run: "edit TGSSW",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] .o_tag",
            content: "Group tag added",
        },
        {
            // Nothing moves unless asked (issue #917).
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To the board",
            run: "selectByLabel Board",
        },
        {
            trigger: ".modal footer button[name='action_apply_state']",
            // This is a target="new" dialog (action_grade_session_state_wizard) - the
            // <footer> from the form's arch ends up a sibling of .o_form_view inside
            // .modal-content, not nested under it, unlike a directly-navigated action's own
            // page. A ".o_form_view footer ..." selector (which does work for a plain page)
            // silently never matches here - scope through ".modal" instead for any
            // dialog-rendered form's footer buttons.
            content: "Apply",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_searchview_facet:contains('TGSSW')",
            content: "Back where the wizard was opened, with the search kept",
        },
        {
            trigger: ".o_list_view .o_group_header",
            content: "Same screen, grouped as before",
        },
    ],
});

// Publishing, from the menu on a whole group: the claims period is asked here (issue #916). The
// last step also proves the screen is usable again: while the overlay is up, no trigger matches.
registry.category("web_tour.tours").add("ems_grade_session_state_publish", {
    test: true,
    steps: () => [
        {
            // The user's own search, which must survive the wizard.
            trigger: ".o_searchview_input",
            content: "Search the tour's group",
            run: "edit TGSSW",
        },
        { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
        { trigger: ".o_searchview_facet:contains('TGSSW')", content: "The search is applied" },
        {
            trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_grades']",
            content: "Open the Grades menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu [data-menu-xmlid='ems.menu_grade_session_state_wizard']",
            content: "Open the wizard from its menu",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
            content: "By group",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='group_ids'] input",
            content: "Pick the seeded group",
            run: "edit TGSSW",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')",
            content: "Select it from the dropdown",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='target_state'] select",
            content: "To published",
            run: "selectByLabel Published",
        },
        {
            // Publishing asks for its claims period.
            trigger: ".modal .o_field_widget[name='claim_date_from'].o_required_modifier input",
            content: "Claims from",
            run: "edit 01/10/2099",
        },
        {
            trigger: ".modal .o_field_widget[name='claim_date_to'] input",
            content: "Claims until",
            run: "edit 01/15/2099",
        },
        {
            trigger: ".modal footer button[name='action_apply_state']",
            content: "Publish",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_searchview_facet:contains('TGSSW')",
            content: "Published, and back where the wizard was opened",
        },
        {
            trigger: ".o_list_view .o_group_header",
            content: "Same screen, grouped as before",
        },
    ],
});

// Issue #917: provisional grades are forbidden for the whole evaluation, once confirmed; and an
// evaluation nothing has been done in is deleted.
const openForGroup = () => [
    {
        trigger: ".o_menu_sections [data-menu-xmlid='ems.menu_grades']",
        content: "Open the Grades menu",
        run: "click",
    },
    {
        trigger: ".o-dropdown--menu [data-menu-xmlid='ems.menu_grade_session_state_wizard']",
        content: "Open the wizard from its menu",
        run: "click",
    },
    {
        trigger: ".o_field_widget[name='mode'] input[type='radio'][data-value='group']",
        content: "By group",
        run: "click",
    },
    { trigger: ".o_field_widget[name='group_ids'] input", content: "Search the group", run: "edit TGSSW" },
    { trigger: ".o-autocomplete--dropdown-item:contains('TGSSW')", content: "Pick it", run: "click" },
];
const APPLY = ".modal footer button[name='action_apply_state']";
const DONE = "body:not(:has(.modal)):not(:has(.o_blockUI)) .o_list_view";

registry.category("web_tour.tours").add("ems_grade_session_forbid_provisional", {
    test: true,
    steps: () => [
        ...openForGroup(),
        {
            trigger: ".modal .o_field_widget[name='provisional'] select",
            content: "Don't allow provisional grades",
            run: "selectByLabel Don't allow",
        },
        { trigger: ".modal div[name='delete_blockers']", content: "It has grades: it says why it cannot be deleted" },
        { trigger: ".modal div[name='provisional_warning']", content: "Some are given: warned" },
        { trigger: ".modal .o_field_widget[name='confirm_provisional'] input", content: "Confirm", run: "click" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Applied" },
    ],
});

registry.category("web_tour.tours").add("ems_grade_session_delete_unused", {
    test: true,
    steps: () => [
        ...openForGroup(),
        { trigger: ".modal .o_field_widget[name='delete_evaluation'] input", content: "Delete it", run: "click" },
        { trigger: ".modal div[name='delete_warning']", content: "Warned" },
        { trigger: APPLY, content: "Apply", run: "click" },
        { trigger: DONE, content: "Deleted" },
    ],
});
