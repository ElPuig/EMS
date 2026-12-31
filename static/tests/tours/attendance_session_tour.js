/** @odoo-module **/

import { registry } from "@web/core/registry";
import { studentLinkSteps } from "./grade_matrix_helpers";

// The session dropdown once it offers the seeded slot: right after a mode or date change the
// dropdown is already there with the previous list, so a step waits for the option itself.
function slotOption(timeRange = "") {
    const range = timeRange ? `:contains('${timeRange}')` : "";
    return `.ems-av-session-wrap select:has(option:contains('Attendance Session Guard Tour')${range})`;
}

// Picks the seeded "Attendance Session Guard Tour" slot in the session dropdown, optionally the
// one for a given time range when the fixtures seed more than one.
function selectSlot(timeRange = "") {
    const select = document.querySelector(".ems-av-session-wrap select");
    const option = [...select.options].find(
        (o) => o.textContent.includes("Attendance Session Guard Tour") && o.textContent.includes(timeRange)
    );
    select.value = option.value;
    select.dispatchEvent(new Event("change"));
}

// Issue #1042: the position shown before a student's name; "" when removed from the roll-call.
function orderStep(name, order) {
    const number = order ? `.ems-av-order:contains(/^${order}$/)` : ".ems-av-order:empty";
    return {
        trigger: `.ems-av-line:has(.ems-av-name:contains('${name}')):has(${number})`,
        content: order ? `${name} is number ${order}` : `${name} has no number`,
    };
}

// Fills the gaps left by attendance_passlist_tour.js/attendance_status_tour.js (which
// already cover: starting a session from a planned slot, marking a status, adding notes) and
// strike_tour.js (strike issuing + History's strike_count column). Never driven in a real
// browser before this pass: same-day continuation (double period) auto-copy + its banner,
// sorting the roll-call table, and deleting a session. Fixtures are seeded in Python (see
// tests/test_attendance_session_tour.py) - same reasoning as the other passlist tours for why
// a full curriculum isn't built via the UI here.
//
// Status buttons only expose their *translated* name via the title attribute (no stable
// data-status-id in the DOM) - same gotcha attendance_passlist_tour.js already documents.
// Clicking by column position (nth-child) instead of by label text keeps this tour correct
// regardless of the logged-in session's UI language. Column 3 is "Minor Delay" (by
// `sequence`, right after "Attended" in column 2) - deliberately not column 2, since that's
// the default every freshly auto-populated line already has, so clicking it wouldn't prove a
// real change.
let lineLoads = 0;
registry.category("web_tour.tours").add("ems_attendance_session_continuation", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Switch to Manual mode so the seeded slots aren't hidden by the current-slot filter",
            run: "select manual",
        },
        {
            trigger: slotOption("08:00 - 09:00"),
            content: "Select the first period's planned slot (08:00 - 09:00)",
            run: () => selectSlot("08:00 - 09:00"),
        },
        {
            trigger: ".ems-av-planned-card",
            content: "The 'not started yet' card renders for the first period",
        },
        {
            trigger: ".ems-av-start-btn",
            content: "Start the first period's session",
            run(helpers) {
                const { rpcBus } = odoo.loader.modules.get("@web/core/network/rpc");
                rpcBus.addEventListener("RPC:REQUEST", ({ detail }) => {
                    const { model, method } = detail.data.params;
                    if (model === "ems.attendance_session_line" && method === "search_read") {
                        lineLoads++;
                    }
                });
                return helpers.click();
            },
        },
        {
            // Issue #1042: a second load, with the list already on screen, undid whatever was marked meanwhile.
            trigger: ".ems-av-name:contains('Zoe Aguilar')",
            content: "Both seeded students are loaded, only once",
            run() {
                if (lineLoads !== 1) {
                    throw new Error(`The students were loaded ${lineLoads} times`);
                }
            },
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn",
            content: "Mark Zoe Aguilar's 2nd status option (Minor Delay)",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn--active[style*='--ems-status-color: #']",
            content: "Minor Delay is now the active status for Zoe Aguilar",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-status-btn--locked:disabled",
            content: "Justified can't be picked by hand: only the tutor justifies (issue #587)",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-justified-icon",
            content: "Ana Bosch's absence is justified (issue #811)",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(2) .ems-av-status-btn:not(:disabled)",
            content: "A justified student can still be marked as attending: the Attended button is enabled",
            run: "click",
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "The warning asks for confirmation (the tutor will be told)",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(2) .ems-av-status-btn--active",
            content: "Ana Bosch now attends",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(4) .ems-av-status-btn:not(:disabled)",
            content: "Switching needs no undo: Severe Delay can be picked directly",
            run: "click",
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm the second change",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(4) .ems-av-status-btn--active",
            content: "Ana Bosch is now marked with a severe delay",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(5) .ems-av-status-btn:disabled",
            content: "The ordinary absence stays locked",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-td-status:nth-child(6) .ems-av-status-btn:not(:disabled)",
            content: "Justified is offered again: picking it goes back, with no confirmation",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Ana Bosch')) .ems-av-justified-icon.fa-shield",
            content: "Ana Bosch's absence is justified again",
        },
        {
            trigger: ".ems-av-sort-wrap select",
            content: "Sort by first name ascending",
            run: "select name:asc",
        },
        {
            trigger: ".ems-av-table tbody tr:first-child .ems-av-name:contains('Ana Bosch')",
            content: "Ana Bosch (first name comes before Zoe alphabetically) now sorts first",
        },
        orderStep("Ana Bosch", 1),
        orderStep("Zoe Aguilar", 2),
        {
            trigger: ".ems-av-sort-wrap select",
            content: "Sort by last name ascending",
            run: "select lastname:asc",
        },
        {
            trigger: ".ems-av-table tbody tr:first-child .ems-av-name:contains('Zoe Aguilar')",
            content: "Zoe Aguilar (last name Aguilar comes before Bosch) now sorts first - proves the sort actually re-ran",
        },
        orderStep("Zoe Aguilar", 1),
        orderStep("Ana Bosch", 2),
        {
            trigger: slotOption("09:00 - 10:00"),
            content: "Select the second, back-to-back period's planned slot (09:00 - 10:00)",
            run: () => selectSlot("09:00 - 10:00"),
        },
        {
            trigger: ".ems-av-start-btn",
            content: "Start the second period's session",
            run: "click",
        },
        {
            trigger: ".ems-av-continuation-banner",
            content: "The continuation banner is shown, since this is the same subject's next period today",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(2) .ems-av-status-btn--active",
            content: "Zoe Aguilar's Minor Delay status from period 1 was carried forward as Attended (1st status column, active again)",
        },
        {
            trigger: ".ems-av-continuation-close",
            content: "Dismiss the continuation banner",
            run: "click",
        },
        {
            trigger: ".ems-av-delete-btn",
            content: "Delete this (second period) session",
            run: "click",
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm the deletion",
            run: "click",
        },
        {
            trigger: ".ems-av-root",
            content: "Back on the roll-call view - auto-selection falls back to the first period's still-existing session",
        },
        {
            trigger: slotOption("09:00 - 10:00"),
            content: "Re-select the second period to confirm it's back to being an un-started planned slot",
            run: () => selectSlot("09:00 - 10:00"),
        },
        {
            trigger: ".ems-av-planned-hint",
            content: "The second period is back to being an un-started planned slot",
        },
    ],
});

// Guard mode: cover another teacher's not-yet-started slot (the colleague never logs in -
// only their hr.employee/schedule need to exist), mark its student through
// write_guard_session_line (a different RPC than the plain orm.write a normal session uses),
// and confirm the Delete session button - only meaningful for the slot's own teacher - isn't
// offered here.
registry.category("web_tour.tours").add("ems_attendance_session_guard", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Switch to Guard mode",
            run: "select guard",
        },
        {
            trigger: slotOption(),
            content: "Select the other teacher's not-yet-started slot",
            run: () => selectSlot(),
        },
        {
            trigger: ".ems-av-start-btn",
            content: "Start the guard-covered session",
            run: "click",
        },
        {
            trigger: ".ems-av-name:contains('Zoe Aguilar')",
            content: "The other teacher's student is loaded",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn",
            content: "Mark the student's 2nd status option (Minor Delay) while covering (goes through write_guard_session_line)",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn--active",
            content: "Minor Delay is now the active status, confirming the guard write actually persisted",
        },
        {
            trigger: ".ems-av-table",
            content: "No delete button is offered while covering someone else's session",
            run: function () {
                if (document.querySelector(".ems-av-delete-btn")) {
                    throw new Error("Delete session button should not be present in Guard mode");
                }
            },
        },
        // Issue #1042: a guard teacher, who doesn't teach this student, can open their form too.
        ...studentLinkSteps(".ems-av-name", "", ".ems-av-line .ems-av-name:contains('Zoe Aguilar')", "Zoe Aguilar"),
    ],
});

// Issue #856: a guard teacher sent to a class by the guard schedule finds it in the default
// (current session) mode, no switch to Guard mode needed. Marking a student still goes through the
// guard write (the class is a colleague's), and the Delete session button is not offered.
registry.category("web_tour.tours").add("ems_attendance_session_guard_cover", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded, in the default mode" },
        {
            trigger: slotOption(),
            content: "The class the guard was sent to is offered without switching to Guard mode",
            run: () => selectSlot(),
        },
        { trigger: ".ems-av-start-btn", content: "Start the covered session", run: "click" },
        { trigger: ".ems-av-name:contains('Zoe Aguilar')", content: "The colleague's student is loaded" },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn",
            content: "Mark the student's 2nd status option while covering",
            run: "click",
        },
        {
            trigger: ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-td-status:nth-child(3) .ems-av-status-btn--active",
            content: "The guard write persisted",
        },
        {
            trigger: ".ems-av-table",
            content: "No delete button is offered for a colleague's session",
            run: function () {
                if (document.querySelector(".ems-av-delete-btn")) {
                    throw new Error("Delete session button should not be present for a covered class");
                }
            },
        },
    ],
});

// Issue #661: a class an internal arrangement brought forward is offered now, in the default (current
// session) mode, and says its usual time. The other classes of the day are not on at this hour.
registry.category("web_tour.tours").add("ems_attendance_session_moved", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded, in the default mode" },
        {
            trigger: slotOption("09:30 - 10:30 (moved from 12:00 - 13:00)"),
            content: "The moved class is offered at its new time",
            run: () => selectSlot("moved from"),
        },
        { trigger: ".ems-av-start-btn", content: "Start its roll-call", run: "click" },
        { trigger: ".ems-av-name:contains('Zoe Aguilar')", content: "Its students are loaded" },
        {
            trigger: slotOption("09:30 - 10:30 (moved from 12:00 - 13:00)"),
            content: "The session keeps the new time, and the usual one",
        },
    ],
});

registry.category("web_tour.tours").add("ems_attendance_session_moved_form", {
    test: true,
    steps: () => [
        { trigger: ".o_form_view .o_field_widget[name='time_range']:contains('09:30 - 10:30')", content: "The session's form says when it was held" },
    ],
});

// Issue #537: removing a student from the roll-call (e.g. not sitting an exam) and restoring it.
// Structural selectors only (row/button classes), never the translated button titles.
const anaRow = ".ems-av-line:has(.ems-av-name:contains('Ana Bosch'))";
registry.category("web_tour.tours").add("ems_attendance_session_remove_line", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Switch to Manual mode so the seeded slot isn't hidden by the current-slot filter",
            run: "select manual",
        },
        {
            trigger: slotOption("08:00 - 09:00"),
            content: "Select the first period's planned slot (08:00 - 09:00)",
            run: () => selectSlot("08:00 - 09:00"),
        },
        { trigger: ".ems-av-start-btn", content: "Start the session", run: "click" },
        {
            trigger: ".ems-av-table",
            content: "The session's students are loaded",
        },
        {
            trigger: ".ems-av-sort-wrap select",
            content: "Sort by first name, so Ana Bosch goes first",
            run: "select name:asc",
        },
        orderStep("Ana Bosch", 1),
        orderStep("Zoe Aguilar", 2),
        {
            trigger: `${anaRow} .ems-av-remove-btn`,
            content: "Remove Ana Bosch from the roll-call",
            run: "click",
        },
        { trigger: ".modal-footer .btn-primary", content: "Confirm the removal", run: "click" },
        {
            trigger: `.ems-av-line--removed:has(.ems-av-name:contains('Ana Bosch')) .ems-av-status-btn:disabled`,
            content: "Ana Bosch's row is greyed out and her status buttons are locked",
        },
        orderStep("Ana Bosch", ""),
        orderStep("Zoe Aguilar", 1),
        {
            trigger: `${anaRow} .ems-av-restore-btn`,
            content: "Restore her",
            run: "click",
        },
        orderStep("Zoe Aguilar", 2),
        {
            trigger: `${anaRow}:not(.ems-av-line--removed) .ems-av-remove-btn`,
            content: "She's back on the roll-call: remove her again for good",
            run: "click",
        },
        { trigger: ".modal-footer .btn-primary", content: "Confirm the removal", run: "click" },
        {
            trigger: ".ems-av-line--removed .ems-av-name:contains('Ana Bosch')",
            content: "Ana Bosch is removed again",
        },
    ],
});

// The History form lists removed students too, greyed out, as "Not required to attend" instead of
// a status (issue #713: they count neither as attended nor as absent).
const removedRow = ".o_field_one2many .o_data_row.text-muted:contains('Ana Bosch')";
const keptRow = ".o_field_one2many .o_data_row:not(.text-muted):contains('Zoe Aguilar')";
registry.category("web_tour.tours").add("ems_attendance_session_removed_line_form", {
    test: true,
    steps: () => [
        {
            trigger: `${removedRow} td[name='roll_call_label']:contains('Not required to attend')`,
            content: "The removed student is listed, muted, as not required to attend",
        },
        {
            trigger: `${removedRow}:not(:has(.o_field_radio))`,
            content: "...with no status shown",
        },
        {
            trigger: `${removedRow} td.text-strikethrough[name='student_id']`,
            content: "...with their name struck through",
        },
        {
            // Alphabetically Ana Bosch would go first: after Zoe Aguilar proves removed students go last.
            trigger: ".o_field_one2many .o_data_row:contains('Zoe Aguilar') ~ .o_data_row:contains('Ana Bosch')",
            content: "...and last",
        },
        {
            trigger: `${keptRow} .o_field_radio`,
            content: "The student still on the roll-call shows their status",
        },
        {
            trigger: `${keptRow} td[name='roll_call_label']:not(:contains('Not required to attend'))`,
            content: "...and no label",
        },
    ],
});

// An admin with no teaching employee sees every slot and can start one on its teacher's behalf.
registry.category("web_tour.tours").add("ems_attendance_session_admin_start", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Switch to Manual mode so the seeded slot isn't hidden by the current-slot filter",
            run: "select manual",
        },
        {
            trigger: slotOption("08:00 - 09:00"),
            content: "Select the colleague's first period (08:00 - 09:00)",
            run: () => selectSlot("08:00 - 09:00"),
        },
        { trigger: ".ems-av-start-btn", content: "Start the session", run: "click" },
        {
            trigger: ".ems-av-name:contains('Zoe Aguilar')",
            content: "The session started and its students are loaded",
        },
    ],
});

// Hovering (or tapping, on touch screens) a student's photo shows it enlarged in a popover.
// The popover lives in the webclient's overlay container, outside the roll-call table, so the
// triggers below look it up from the document root rather than inside the row.
const zoeAvatar = ".ems-av-line:has(.ems-av-name:contains('Zoe Aguilar')) .ems-av-avatar";
const zoomedPhoto = ".ems-avatar-zoom-popover img.ems-avatar-zoom-img[src$='/image_512']";
const noZoomedPhoto = "body:not(:has(.ems-avatar-zoom-popover))";
registry.category("web_tour.tours").add("ems_attendance_session_avatar_zoom", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Switch to Manual mode so the seeded slot isn't hidden by the current-slot filter",
            run: "select manual",
        },
        {
            trigger: slotOption("08:00 - 09:00"),
            content: "Select the first period's planned slot (08:00 - 09:00)",
            run: () => selectSlot("08:00 - 09:00"),
        },
        { trigger: ".ems-av-start-btn", content: "Start the session", run: "click" },
        {
            trigger: zoeAvatar,
            content: "Hover Zoe Aguilar's photo",
            run: function () {
                this.anchor.dispatchEvent(new MouseEvent("mouseenter"));
            },
        },
        { trigger: zoomedPhoto, content: "Her photo is shown enlarged, at a higher resolution" },
        {
            trigger: ".ems-avatar-zoom-popover .ems-avatar-zoom-name:contains('Zoe Aguilar')",
            content: "Her name is repeated under it, since the enlarged photo covers the one in the row",
        },
        {
            trigger: zoeAvatar,
            content: "Move the mouse away from the photo",
            run: function () {
                this.anchor.dispatchEvent(new MouseEvent("mouseleave"));
            },
        },
        { trigger: noZoomedPhoto, content: "The enlarged photo is gone" },
        { trigger: zoeAvatar, content: "Tap the photo (touch screens have no hover)", run: "click" },
        { trigger: zoomedPhoto, content: "Tapping also shows the enlarged photo" },
        { trigger: zoeAvatar, content: "Tap it again", run: "click" },
        { trigger: noZoomedPhoto, content: "A second tap closes it" },
    ],
});
