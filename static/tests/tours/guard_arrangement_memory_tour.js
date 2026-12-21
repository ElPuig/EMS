/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #991: the guard duty board's "Changes of the day" tab. Seed data:
// TestGuardArrangementMemoryTour (today, a swap in effect between two lessons of one group).
registry.category("web_tour.tours").add("ems_guard_arrangement_memory", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
        {
            trigger: ".o_guard_board_view_tabs .nav-item:nth-child(3) .o_guard_board_changes_count:contains('3')",
            content: "The third tab counts the day's changes",
        },
        {
            trigger: ".o_guard_board_content:not(:has(.o_guard_memory))",
            content: "which are not under the other tabs",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-item:nth-child(3) .nav-link",
            run: "click",
        },
        {
            trigger: ".o_guard_memory .o_guard_memory_group_name:contains('TGAMT')",
            content: "The group the arrangement touched is in the memory of changes",
        },
        {
            trigger: ".o_guard_memory_group .o_guard_memory_before.o_guard_memory_absent",
            content: "The hour the absent teacher left is marked on the original timetable",
        },
        {
            trigger: ".o_guard_memory_group .o_guard_memory_after.o_guard_memory_moved",
            content: "and the lessons that moved are on the new one",
        },
        {
            trigger: ".o_guard_memory_arrows path:nth-of-type(2)",
            content: "with one arrow per lesson that moves: both ways in a swap",
        },
        {
            trigger: ".o_guard_memory_group .o_guard_memory_after.o_guard_memory_guard",
            content: "Issue #1033: a guard teacher assigned to the group is a card of the new timetable",
        },
        {
            trigger: ".o_guard_memory_group .o_guard_memory_after.o_guard_memory_skipped:contains('Leaves at 11:00')",
            content: "and leaving earlier takes the place of the lessons the group does not have",
        },
    ],
});
