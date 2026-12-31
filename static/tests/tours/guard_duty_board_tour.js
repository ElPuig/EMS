/** @odoo-module **/

import { registry } from "@web/core/registry";
import { serverNow } from "@ems/js/backend/server_clock";

// Issue #647: the current-time line is shown, across the whole table, at the height of "now" inside
// the row holding it - measured against the row's own "HH:MM-HH:MM" label and box, so a change in
// how rows are sized cannot turn this into a false pass.
function checkNowLine() {
    const line = document.querySelector(".o_guard_board_now_line");
    if (!line || getComputedStyle(line).display === "none") {
        throw new Error("The current-time line is not shown");
    }
    const wrap = line.parentElement;
    const table = wrap.querySelector(".o_guard_board_timeline");
    const now = serverNow();
    const hour = now.hour + now.minute / 60;
    const toHour = (text) => {
        const [hours, minutes] = text.split(":").map(Number);
        return hours + minutes / 60;
    };
    const row = [...table.tBodies[0].rows].find((tr) => {
        const [from, to] = tr.querySelector(".o_guard_board_time").textContent.trim().split("-").map(toHour);
        return hour >= from && hour < to;
    });
    if (!row) {
        throw new Error(`No row of the table holds the current time (${now.toFormat("HH:mm")})`);
    }
    const [from, to] = row.querySelector(".o_guard_board_time").textContent.trim().split("-").map(toHour);
    const rowBox = row.getBoundingClientRect();
    const lineBox = line.getBoundingClientRect();
    const expected = rowBox.top + rowBox.height * (hour - from) / (to - from);
    // Within a couple of pixels: the minute can turn between the board placing it and this check.
    if (Math.abs(lineBox.top + lineBox.height / 2 - expected) > 3) {
        throw new Error(`The current-time line is at ${lineBox.top}px, expected about ${expected}px`);
    }
    const tableBox = table.getBoundingClientRect();
    if (Math.abs(lineBox.left - tableBox.left) > 1 || Math.abs(lineBox.width - tableBox.width) > 1) {
        throw new Error("The current-time line does not span the whole table");
    }
    if (getComputedStyle(line).pointerEvents !== "none") {
        throw new Error("The current-time line must let clicks through to the cells under it");
    }
}

// Opens the centre-wide guard duty board (Employee Attendances > Guard duty schedule),
// confirms it defaults to today's own weekday tab and the shift matching the current time (not
// always Monday/Morning), then switches over to the Monday/Morning fixture data deliberately to
// exercise weekday tabs and the morning/afternoon shift dropdown, confirms a seeded teaching
// slot (group/teacher/room) and a seeded guard-duty slot both render on Monday morning, and a
// DIFFERENT teacher shows up once the shift dropdown is switched to afternoon (proving the
// dropdown actually re-fetches, not just keeps showing whatever was already loaded), exercises
// the level filter (issue #390), the absence information on both the timetable and "Guard duty
// table" tabs (with the week navigation clearing it once the absence's own week is left), then
// exercises the per-day "Download PDF" button. The clock is moved to 09:30 of a school day
// (shift_ems_clock), so the red current-time line (issue #647) is checked on both tabs of the day
// the board opens on, and gone once another week is shown. Seed data comes from
// TestGuardDutyBoardTour.test_guard_duty_board_tour (tests/test_guard_duty_board_tour.py).
registry.category("web_tour.tours").add("ems_guard_duty_board", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
        {
            trigger: ".o_guard_board_title",
            content: "Guard duty board loaded",
        },
        {
            // Regression check for a real request (2026-09-01, developer feedback: "cuando entro
            // en la sección... por defecto tendría que estar viendo el que toca") - mirrors
            // getDefaultDayAndShift() in guard_duty_board.js exactly, computed independently here
            // against the server's clock in the company's timezone (serverNow(), as the board
            // itself does: the test moves that clock, see shift_ems_clock) - never the browser's
            // own clock or timezone, which is UTC on CI - not a fixed expectation: the board must
            // match, not just happen to default to Monday.
            trigger: ".o_guard_board_tabs .nav-link.active",
            content: "The board defaults to today's own weekday tab, not always Monday",
            run: () => {
                const now = serverNow();
                const expectedIndex = now.weekday <= 5 ? now.weekday - 1 : 0;
                const dayLabels = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
                const activeLink = document.querySelector(".o_guard_board_tabs .nav-link.active");
                // The tab holds two spans now - the weekday name and the day of the month it
                // stands for in the shown week - so read the name, not the whole textContent.
                const activeLabel = activeLink && activeLink.querySelector("span").textContent.trim();
                if (activeLabel !== dayLabels[expectedIndex]) {
                    throw new Error(`Expected the default active day to be '${dayLabels[expectedIndex]}' (today), got '${activeLabel}'`);
                }
            },
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "The board defaults to the shift matching the current time (afternoon from 15:00)",
            run: () => {
                const now = serverNow();
                const expectedShift = now.hour >= 15 ? "afternoon" : "morning";
                const select = document.querySelector(".o_guard_board_shift_select");
                if (select.value !== expectedShift) {
                    throw new Error(`Expected the default shift to be '${expectedShift}' (current hour ${now.hour}), got '${select.value}'`);
                }
            },
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link.active:contains('Absences table')",
            content: "The board opens on the absences table, the one used day to day",
        },
        {
            trigger: ".o_guard_board_duty_table .o_guard_board_time",
            content: "Today, at 09:30, a red line marks the current time across the absences table",
            run: checkNowLine,
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Guard duty schedule')",
            content: "Switch to the timetable for the steps below",
            run: "click",
        },
        {
            trigger: ".o_guard_board_table:not(.o_guard_board_duty_table) .o_guard_board_time",
            content: "...and across the timetable",
            run: checkNowLine,
        },
        {
            // The rest of this tour exercises fixed Monday/Morning fixture data (seeded by
            // TestGuardDutyBoardTour), regardless of which day/shift the smart default above
            // actually landed on today.
            trigger: ".o_guard_board_tabs .nav-link:contains('Monday')",
            content: "Switch to Monday to exercise the seeded fixture data",
            run: "click",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Switch to Morning",
            run: "selectByLabel Morning",
        },
        {
            trigger: ".o_guard_board_tabs .nav-link.active:contains('Monday')",
            content: "Monday/Morning is now active",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "The seeded teacher shows up in their group's column, Monday morning",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Space')",
            content: "The seeded room shows up in the same cell",
        },
        {
            trigger: ".o_guard_board_guard_badge:contains('Tour Guard Board Guard')",
            content: "The seeded guard-duty teacher shows up in the Guard duty column, not a group cell",
        },
        {
            // 'is_wc' (2026-09-11, developer request): a 'Guard (WC)' duty gets a "(WC)" suffix
            // next to the teacher's own name, right in the guard badge - a plain 'Guard' duty
            // must NOT get it, even though both are on duty in the exact same period.
            trigger: ".o_guard_board_guard_badge:contains('Tour Guard Board WC Guard') .o_guard_board_guard_wc_tag",
            content: "The WC guard's own badge carries the '(WC)' tag",
        },
        {
            trigger: ".o_guard_board_guard_badge:contains('Tour Guard Board Guard'):not(:has(.o_guard_board_guard_wc_tag))",
            content: "The plain guard's badge does NOT carry the '(WC)' tag",
        },
        {
            // 'is_break' (2026-09-11, developer request): a guard whose own period is break time
            // for some level, with no real class in it, gets its row visually marked - the
            // "Break" text label (translates to "Patio"/"Pati" in es_ES/ca_ES - this tour's own
            // teacher runs in en_US, see create_role_user()'s own 'lang', so it stays "Break"
            // here) plus the row's own left-border accent, both under "All levels" (no level
            // filter needed any more, see get_guard_duty_board_lines' own docstring).
            trigger: ".o_guard_board_guard_badge:contains('Tour Guard Board Patio Guard')",
            content: "The patio guard shows up in the Guard duty column",
        },
        {
            trigger: ".o_guard_board_table td.o_guard_board_cell_break:has(.o_guard_board_guard_badge:contains('Tour Guard Board Patio Guard'))",
            content: "That guard's own block is marked as a break/'Patio' block",
        },
        {
            trigger: ".o_guard_board_table td.o_guard_board_cell_break .o_guard_board_break_label:contains('Break')",
            content: "The block carries the (translatable) 'Break' text label",
        },
        {
            trigger: ".o_guard_board_table:not(:has(td:contains('Tour Guard Board Afternoon Teacher')))",
            content: "The afternoon-only teacher is NOT shown while morning is selected",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Switch the shift dropdown to Afternoon",
            run: "selectByLabel Afternoon",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Afternoon Teacher')",
            content: "Switching to Afternoon re-fetches and shows the afternoon-only teacher",
        },
        {
            trigger: ".o_guard_board_table:not(:has(td:contains('Tour Guard Board Teacher')))",
            content: "The morning teaching cell is gone now that Afternoon is selected",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Switch back to Morning",
            run: "selectByLabel Morning",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "Back on Morning, the seeded teaching slot renders again",
        },
        {
            // Regression check for a real bug (2026-08-31): an earlier table-layout:auto + min/
            // max-width CSS approach left the scroll container's measured scrollWidth short of
            // the table's true rendered width, so dragging the scrollbar all the way right never
            // actually revealed the last column. table-layout:fixed + an explicit <colgroup> (see
            // guard_duty_board.css) fixed it - confirmed here by scrolling to the reported max and
            // checking the last header cell is then fully inside the wrapper's visible bounds.
            trigger: ".o_guard_board_table_wrap",
            content: "Scrolling the board all the way right reveals the last (Guard duty) column",
            run: () => {
                const wrap = document.querySelector(".o_guard_board_table_wrap");
                wrap.scrollLeft = wrap.scrollWidth;
                const lastHeader = wrap.querySelector("thead th:last-child").getBoundingClientRect();
                const wrapBounds = wrap.getBoundingClientRect();
                if (lastHeader.right > wrapBounds.right + 1) {
                    throw new Error(`Guard duty column not fully visible after scrolling to the end: header right=${lastHeader.right}, wrap right=${wrapBounds.right}`);
                }
            },
        },
        {
            // Regression check for a real bug (2026-08-31): the page's root had no explicit
            // height, so a table taller than the viewport simply got clipped by Odoo's own
            // action container with no scrollbar at all (neither axis). Giving .o_guard_board
            // height:100%/flex-column, with only .o_guard_board_content scrolling vertically
            // (see guard_duty_board.css), fixed it - confirmed here the same way as the
            // horizontal check above.
            trigger: ".o_guard_board_content",
            content: "Scrolling the page down reaches the bottom of a tall table",
            run: () => {
                const content = document.querySelector(".o_guard_board_content");
                content.scrollTop = content.scrollHeight;
                const maxPossible = content.scrollHeight - content.clientHeight;
                if (maxPossible > 0 && Math.abs(content.scrollTop - maxPossible) > 1) {
                    throw new Error(`Vertical scroll did not reach the end: scrollTop=${content.scrollTop}, max=${maxPossible}`);
                }
            },
        },
        {
            trigger: ".o_guard_board_tabs .nav-link:contains('Tuesday')",
            content: "Switch to the Tuesday tab",
            run: "click",
        },
        {
            trigger: ".o_guard_board_tabs .nav-link.active:contains('Tuesday')",
            content: "Tuesday tab is now active",
        },
        {
            trigger: ".o_guard_board_tabs .nav-link:contains('Monday')",
            content: "Switch back to Monday",
            run: "click",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "Back on Monday, the seeded teaching slot renders again",
        },
        {
            // Level filter (issue #390): a checkbox dropdown, not a native multi-<select> (see
            // guard_duty_board.js's own reasoning) - opening it and checking the seeded level
            // narrows the board down to that level's own group/teacher, and back to "All levels"
            // once unchecked. TestGuardDutyBoardTour seeds a SECOND level (group2/level2_teacher)
            // specifically so this can assert real exclusion, not just that the dropdown opens.
            // 'data-bs-auto-close="outside"' (guard_duty_board.xml) keeps the dropdown open across
            // several checkbox clicks in a row, so it never needs re-opening between them.
            trigger: ".o_guard_board_area_toggle",
            content: "Open the area filter dropdown",
            run: "click",
        },
        {
            trigger: ".o_guard_board_area_item:contains('Tour Guard Board Area 1') input[type='checkbox']",
            content: "Check the seeded area (area 1) to narrow the board down to it",
            run: "click",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "Area 1's own teacher still shows once area 1 is checked",
        },
        {
            trigger: ".o_guard_board_table:not(:has(td:contains('Tour Guard Board Level 2 Teacher')))",
            content: "Area 2's teacher is NOT shown while only area 1 is checked",
        },
        {
            trigger: ".o_guard_board_area_item:contains('Tour Guard Board Area 1') input[type='checkbox']",
            content: "Uncheck area 1 to go back to 'All areas'",
            run: "click",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Level 2 Teacher')",
            content: "Back on 'All areas', area 2's teacher shows again too",
        },
        {
            // The board now stands for a real week, not just a weekday: absences happen on
            // dates. The date input must agree with whichever weekday tab is active.
            trigger: ".o_guard_board_date_input",
            content: "The date input matches the active weekday tab",
            run: () => {
                const value = document.querySelector(".o_guard_board_date_input").value;
                const picked = new Date(value + "T00:00:00");
                if (picked.getDay() !== 1) {
                    throw new Error(`Expected the Monday tab's date to be a Monday, got ${value}`);
                }
            },
        },
        {
            trigger: ".o_guard_board_table .o_guard_board_absent:contains('Tour Guard Board Teacher')",
            content: "The teacher with an approved absence is marked in their own cell",
        },
        {
            trigger: ".o_guard_board_guard_badge:contains('Tour Guard Board Guard'):not(.o_guard_board_absent)",
            content: "The guard on duty, who is not away, is not marked",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Absences table')",
            content: "Switch to the absences table",
            run: "click",
        },
        {
            trigger: ".o_guard_board_duty_table",
            content: "The table renders",
        },
        {
            // Regression check for a real complaint (developer feedback, 2026-09-08: "queda
            // demasiado disperso en la pantalla"): the table sizes to its own fixed <col> widths
            // instead of Bootstrap's `.table { width: 100% }`, and is centred when there is room
            // to spare (one absences column per area since issue #637, so a centre with many
            // areas can legitimately fill the page).
            trigger: ".o_guard_board_duty_table",
            content: "The absences table keeps its own width and stays centred",
            run: () => {
                const table = document.querySelector(".o_guard_board_duty_table");
                const wrap = table.closest(".o_guard_board_table_wrap");
                const tableBox = table.getBoundingClientRect();
                const wrapBox = wrap.getBoundingClientRect();
                const left = tableBox.left - wrapBox.left;
                const right = wrapBox.right - tableBox.right;
                if (tableBox.width < wrapBox.width && Math.abs(left - right) > 2) {
                    throw new Error(`The table is not centred: ${left}px on the left, ${right}px on the right`);
                }
                // Each absence stays on one line (developer feedback, 2026-09-08). Measured
                // against its own line-height rather than a hardcoded pixel height, so a theme
                // or font change cannot quietly turn this into a false pass.
                for (const row of document.querySelectorAll(".o_guard_board_absence_row")) {
                    const lineHeight = parseFloat(getComputedStyle(row).lineHeight) || 16;
                    const lines = Math.round((row.getBoundingClientRect().height - 4) / lineHeight);
                    if (lines > 1) {
                        throw new Error(`An absence row wrapped onto ${lines} lines: "${row.textContent.trim()}"`);
                    }
                }
            },
        },
        {
            trigger: ".o_guard_board_absence_cell .o_guard_board_absent:contains('Tour Guard Board Teacher')",
            content: "The absent teacher heads their own row in the Absences column",
        },
        {
            trigger: ".o_guard_board_absence_class:contains('Tour Guard Board Space')",
            content: "The row says which class has to be covered, room included",
        },
        {
            trigger: ".o_guard_board_duty_table .o_guard_board_guard_badge:contains('Tour Guard Board Guard')",
            content: "The same row lists who is on guard duty to cover it",
        },
        {
            // Moving off this week must clear the absence: it belongs to one date, not to every
            // Monday - the surest proof the board is really re-fetching per date.
            trigger: ".o_guard_board_toolbar .o_guard_board_week_nav button:last-child",
            content: "Move to next week",
            run: "click",
        },
        {
            trigger: ".o_guard_board_duty_table:not(:has(.o_guard_board_absent:contains('Tour Guard Board Teacher')))",
            content: "Next week the fixture teacher is no longer marked absent",
        },
        {
            trigger: ".o_guard_board_table_wrap:has(.o_guard_board_now_line[style*='display: none'])",
            content: "...and no current-time line is drawn on a day that is not today",
        },
        {
            trigger: ".o_guard_board_week_nav button:first-child",
            content: "Back to the week the absence is in",
            run: "click",
        },
        {
            trigger: ".o_guard_board_absence_cell .o_guard_board_absent:contains('Tour Guard Board Teacher')",
            content: "The absence is back",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Guard duty schedule')",
            content: "Back to the timetable tab",
            run: "click",
        },
        {
            trigger: ".o_guard_board_toolbar button:contains('PDF')",
            content: "Download this day's PDF",
            run: "click",
        },
        {
            trigger: "body:not(:has(.o_error_dialog))",
            content: "No client-side error after printing",
        },
    ],
});

// Issue #678: the week arrows across the days the clocks change, with the browser in the centre's
// timezone (see TestGuardDutyBoardTour.test_week_arrows_across_clock_changes). The 25th of October
// 2026 has 25 hours: a week added in milliseconds landed on Sunday, and Monday and Tuesday both
// showed as the 25th. The 28th of March 2027 has 23 hours, the same going back a week.
function assertWeek(...expected) {
    const days = [...document.querySelectorAll(".o_guard_board_tabs .o_guard_board_tab_date")].map((node) => Number(node.textContent.trim()));
    if (days.join(",") !== expected.join(",")) {
        throw new Error(`Expected the week ${expected.join(",")}, got ${days.join(",")}`);
    }
}

registry.category("web_tour.tours").add("ems_guard_duty_board_clock_change", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board?date=2026-10-19",
    steps: () => [
        {
            trigger: ".o_guard_board_tabs li:first-child .o_guard_board_tab_date:contains('19')",
            content: "The week of Monday 19 October 2026",
            run: () => assertWeek(19, 20, 21, 22, 23),
        },
        {
            trigger: ".o_guard_board_week_nav button:last-child",
            content: "Next week, across the clocks going back",
            run: "click",
        },
        {
            trigger: ".o_guard_board_tabs li:first-child .o_guard_board_tab_date:contains('26')",
            content: "Monday 26 to Friday 30, each day once",
            run: () => {
                assertWeek(26, 27, 28, 29, 30);
                const value = document.querySelector(".o_guard_board_date_input").value;
                if (value !== "2026-10-26") {
                    throw new Error(`Expected Monday 2026-10-26 on the board, got ${value}`);
                }
            },
        },
        {
            trigger: ".o_guard_board_date_input",
            content: "Pick Monday 29 March 2027",
            run: () => {
                const input = document.querySelector(".o_guard_board_date_input");
                input.value = "2027-03-29";
                input.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        {
            trigger: ".o_guard_board_tabs li:first-child .o_guard_board_tab_date:contains('29')",
            content: "The week of Monday 29 March 2027",
            run: () => assertWeek(29, 30, 31, 1, 2),
        },
        {
            trigger: ".o_guard_board_week_nav button:first-child",
            content: "Previous week, across the clocks going forward",
            run: "click",
        },
        {
            trigger: ".o_guard_board_tabs li:first-child .o_guard_board_tab_date:contains('22')",
            content: "Monday 22 to Friday 26 March, each day once",
            run: () => assertWeek(22, 23, 24, 25, 26),
        },
    ],
});

// A slow answer never replaces a newer one (issue #1030): the afternoon's request leaves 1.5 s late,
// after the morning's has been answered, and the board stays on the morning it says it shows. Same
// fixture as the tour above.
registry.category("web_tour.tours").add("ems_guard_duty_board_late_answer", {
    test: true,
    url: "/odoo/action-ems.action_guard_duty_board",
    steps: () => [
        {
            trigger: ".o_guard_board_tabs .nav-link:contains('Monday')",
            content: "Open Monday",
            run: "click",
        },
        {
            trigger: ".o_guard_board_view_tabs .nav-link:contains('Guard duty schedule')",
            content: "Switch to the timetable",
            run: "click",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "Monday morning is shown: from here, the afternoon's request is held back",
            run: () => {
                const send = XMLHttpRequest.prototype.send;
                XMLHttpRequest.prototype.send = function (body) {
                    if (typeof body === "string" && body.includes("get_guard_duty_board_data") && body.includes('"afternoon"')) {
                        XMLHttpRequest.prototype.send = send;
                        this.addEventListener("loadend", () =>
                            setTimeout(() => document.body.classList.add("ems_late_answer_arrived"), 200));
                        setTimeout(() => send.call(this, body), 1500);
                        return;
                    }
                    send.call(this, body);
                };
            },
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "Afternoon...",
            run: "selectByLabel Afternoon",
        },
        {
            trigger: ".o_guard_board_shift_select",
            content: "...and back to the morning before it answers",
            run: "selectByLabel Morning",
        },
        {
            trigger: "body.ems_late_answer_arrived",
            content: "The afternoon's answer has arrived",
        },
        {
            trigger: ".o_guard_board_table td:contains('Tour Guard Board Teacher')",
            content: "The morning is still what the board shows",
            run: () => {
                if (document.body.textContent.includes("Tour Guard Board Afternoon Teacher")) {
                    throw new Error("The afternoon's late answer replaced the morning");
                }
            },
        },
    ],
});
