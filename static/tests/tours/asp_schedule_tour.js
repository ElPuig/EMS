/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #899: the staff's winter and summer working schedules. Blocks are set through their time
// inputs' own change event, which is all OWL listens to.
const setTime = (value) => ({ anchor }) => {
    anchor.value = value;
    anchor.dispatchEvent(new Event("change"));
};
const MONDAY = ".o_asp_schedule_grid .o_schedule_grid_day_column[data-day='0']";
const showSeason = (season, content) => ({
    trigger: `.o_asp_season_toggle button[data-season='${season}']`,
    content,
    run: "click",
});

registry.category("web_tour.tours").add("ems_asp_schedule_secretary", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='asp_schedule']",
            content: "Open the staff member's Schedule tab",
            run: "click",
        },
        { trigger: ".o_asp_no_schedule", content: "They have no schedule of their own yet" },
        {
            trigger: ".o_asp_schedule_grid .o_schedule_grid_toolbar button:contains('Edit')",
            content: "Enter edit mode",
            run: "click",
        },
        { trigger: `${MONDAY} .o_schedule_grid_add_card`, content: "Add a winter block", run: "click" },
        { trigger: `${MONDAY} .o_asp_hour_to`, content: "Set its end", run: setTime("15:00") },
        showSeason("summer", "Switch to summer"),
        { trigger: `${MONDAY}:not(:has(.o_schedule_grid_card))`, content: "Summer is still empty" },
        { trigger: ".o_asp_copy_winter", content: "Copy winter to summer", run: "click" },
        { trigger: `${MONDAY} .o_asp_hour_to`, content: "Shorten the summer day", run: setTime("14:00") },
        {
            trigger: ".o_asp_schedule_grid .o_schedule_grid_toolbar button:contains('Save')",
            content: "Save both seasons",
            run: "click",
        },
        {
            trigger: ".o_asp_season_toggle button[data-season='summer']:contains('(6 h)')",
            content: "Summer hours saved",
        },
        { trigger: ".o_schedule_grid_entry:contains('08:00-14:00')", content: "The summer block is shown" },
        showSeason("winter", "Back to winter"),
        { trigger: ".o_schedule_grid_entry:contains('08:00-15:00')", content: "The winter block is shown" },
    ],
});

registry.category("web_tour.tours").add("ems_asp_schedule_profile", {
    test: true,
    steps: () => [
        { trigger: ".o_user_menu button", content: "Open the user menu", run: "click" },
        { trigger: ".dropdown-item:contains('My Profile')", content: "Open My Profile", run: "click" },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='asp_schedule']",
            content: "Open the Schedule tab",
            run: "click",
        },
        { trigger: ".o_schedule_grid_entry:contains('08:00-15:00')", content: "Their winter hours" },
        {
            trigger: ".o_asp_schedule_grid .o_schedule_grid_toolbar:not(:has(button:contains('Edit'))):not(:has(button:contains('PDF')))",
            content: "Read only",
        },
        showSeason("summer", "Look at the summer"),
        { trigger: ".o_schedule_grid_entry:contains('08:00-14:00')", content: "Their summer hours" },
    ],
});

registry.category("web_tour.tours").add("ems_summer_period", {
    test: true,
    steps: () => [
        { trigger: ".o_list_button_add", content: "New summer period", run: "click" },
        {
            trigger: ".o_selected_row .o_field_widget[name='date_from'] input",
            content: "First day",
            run: "edit 06/23/2031",
        },
        {
            trigger: ".o_selected_row .o_field_widget[name='date_to'] input",
            content: "Last day",
            run: "edit 09/05/2031",
        },
        { trigger: ".o_list_button_save", content: "Save", run: "click" },
        {
            trigger: ".o_list_view:not(:has(.o_selected_row)) .o_data_row:contains('09/05/2031')",
            content: "The period is saved",
        },
    ],
});

// One list for every schedule template: the Secretary's opens on the staff's ones only.
registry.category("web_tour.tours").add("ems_schedule_frameworks_secretary", {
    test: true,
    steps: () => [
        {
            trigger: ".o_searchview_facet",
            content: "A filter is already applied",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('ASP Tour Teacher Framework'))) .o_data_row:contains('ASP Tour Staff Template')",
            content: "The staff's template is listed, the teachers' framework is not",
        },
        {
            trigger: ".o_data_row:contains('ASP Tour Staff Template') .o_data_cell[name='name']",
            content: "Open the template",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Its form opens, editable",
        },
        { trigger: ".o_form_button_create", content: "New template", run: "click" },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input:not([readonly])",
            content: "A new template can be filled in (the form isn't locked)",
            run: "edit ASP Tour New Template",
        },
        {
            trigger: ".o_field_widget[name='winter_attendance_ids'] .o_data_row:nth-child(5):contains('15:30')",
            content: "The Winter tab holds the standard week",
        },
        { trigger: ".o_notebook .nav-link[name='summer_hours']", content: "Summer tab", run: "click" },
        {
            trigger: ".o_field_widget[name='summer_attendance_ids'] .o_data_row:nth-child(5):contains('15:30')",
            content: "The Summer tab holds the same standard week",
        },
        {
            trigger: ".o_field_widget[name='summer_attendance_ids'] .o_data_row:first-child .o_data_cell[name='hour_to']",
            content: "Edit the first summer line",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='summer_attendance_ids'] .o_selected_row .o_field_widget[name='hour_to'] input",
            content: "It ends at 14:00",
            run: "edit 14:00",
        },
        { trigger: ".o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved" },
    ],
});

// A framework created as a teachers' one (prefilled with the company's 60 one-hour periods) and
// switched to the staff takes the staff's standard week instead: 8:00-15:30, Monday to Friday.
const LINES = ".o_field_widget[name='attendance_ids']";
const WINTER_LINES = ".o_field_widget[name='winter_attendance_ids']";
registry.category("web_tour.tours").add("ems_asp_new_framework_switch", {
    test: true,
    steps: () => [
        { trigger: ".o_list_button_add", content: "New framework", run: "click" },
        {
            trigger: `${LINES} .o_data_row:nth-child(6)`,
            content: "It starts with the teachers' periods",
        },
        {
            trigger: ".o_field_widget[name='name'] input",
            content: "Name it",
            run: "edit ASP Tour Switched Template",
        },
        {
            trigger: ".o_field_widget[name='schedule_audience'] input[data-value='staff']",
            content: "Applies to: administration and services staff",
            run: "click",
        },
        {
            trigger: `${WINTER_LINES}:not(:has(.o_data_row:nth-child(6))) .o_data_row:nth-child(5):contains('15:30')`,
            content: "Only the staff's five days remain, 8:00-15:30, in the Winter tab",
        },
        { trigger: ".o_form_button_save", content: "Save", run: "click" },
        { trigger: ".o_form_view .o_form_saved", content: "Saved" },
    ],
});

// A template loaded on a staff member's Schedule tab brings both its seasons.
registry.category("web_tour.tours").add("ems_asp_schedule_load_template", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='asp_schedule']",
            content: "Open the staff member's Schedule tab",
            run: "click",
        },
        {
            trigger: ".o_asp_schedule_grid .o_schedule_grid_toolbar button:contains('New')",
            content: "New schedule",
            run: "click",
        },
        {
            trigger: ".o_schedule_grid_select_new",
            content: "Pick a template with winter and summer hours",
            run: "selectByLabel ASP Tour Two Seasons Template",
        },
        { trigger: ".o_schedule_grid_new_panel button.btn-primary:not([disabled])", content: "Load", run: "click" },
        showSeason("summer", "Look at the summer"),
        { trigger: `${MONDAY} .o_schedule_grid_card`, content: "The summer hours are loaded too" },
        {
            trigger: ".o_asp_schedule_grid .o_schedule_grid_toolbar button:contains('Save')",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_asp_season_toggle button[data-season='summer']:contains('(30 h)')",
            content: "Summer saved with the template's 30 hours",
        },
    ],
});
