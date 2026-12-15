/** @odoo-module **/

import { registry } from "@web/core/registry";

// A Department Chief who is away themselves can still open their own absent lesson on the guard
// duty board's absences table to send a guard (issue #952). Seed data comes from
// TestAbsenceCoverageTour.test_own_absence_coverage_tour (tests/test_absence_coverage_tour.py).
registry.category("web_tour.tours").add("ems_own_absence_coverage", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
        {
            trigger: ".o_guard_board_week_nav button:last-child",
            content: "Move to next week",
            run: "click",
        },
        {
            trigger: ".o_guard_board_tabs .nav-link:contains('Monday')",
            content: "Open Monday",
            run: "click",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Morning shift",
            run: "selectByLabel Morning",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Absences table')",
            content: "Switch to the absences table",
            run: "click",
        },
        {
            trigger: "td:has(.o_guard_board_block_time:contains('09:00-10:00')) .o_guard_board_absence_manageable:contains('Tour Absent Teacher')",
            content: "Their own lesson can be opened to send a guard",
            run: "click",
        },
        {
            trigger: ".o_guard_cover_guard_select",
            content: "The guard on duty is offered",
            run: "selectByLabel Tour Cover Guard",
        },
        {
            trigger: ".o_guard_cover_message",
            content: "Write what the students have to do",
            run: "edit Exercises on page 12",
        },
        {
            trigger: ".o_guard_cover_assign:enabled",
            content: "Send the guard",
            run: "click",
        },
        {
            trigger: "td:has(.o_guard_board_block_time:contains('09:00-10:00')) .o_guard_board_absence_struck.o_guard_board_cover_0:contains('Tour Cover Guard')",
            content: "The row shows its guard",
        },
    ],
});
