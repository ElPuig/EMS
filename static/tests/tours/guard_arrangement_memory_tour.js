/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #991: the memory of the day's changes under the guard duty board. Seed data:
// TestGuardArrangementMemoryTour (today, a swap in effect between two lessons of one group).
registry.category("web_tour.tours").add("ems_guard_arrangement_memory", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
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
    ],
});
