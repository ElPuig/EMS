/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

const ROW = ".o_list_view .o_data_row:contains('WLT')";

// Issue #800 (test_student_walkout_tour.py): two calls of the same group, on different walkout days.
// The group's tutor aborts the one being voted, with a reason, after reading which reasons are
// lawful; the Head of Studies validates the closed one (issue #844: nothing is justified, the students
// who join are already off the roll-calls of the day).
registry.category("web_tour.tours").add("ems_student_walkout_abort", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: `${ROW} .o_field_badge:contains('Voting')`,
            content: "Open the call being voted",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-info:contains('tutor watches over the proposal')",
            content: "The form says the tutor watches over the proposal",
        },
        ...clickAction("action_open_reject_wizard", "Abort it"),
        {
            trigger: ".modal .alert-warning:contains('LODE')",
            content: "The wizard explains which reasons are lawful",
        },
        {
            trigger: ".modal .o_field_widget[name='reason_id'] input",
            content: "Pick a reason",
            run: "edit Other reasons",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Other reasons')",
            content: "Other reasons",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='details'] textarea",
            content: "Other reasons need details",
            run: "edit A dockers' strike",
        },
        {
            trigger: ".modal button[name='action_reject']:visible",
            content: "Abort the proposal",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='rejection_details']:contains('dockers')",
            content: "The proposal is aborted, with its reason",
        },
        {
            trigger: ".o_breadcrumb .breadcrumb-item:first-child a",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: `${ROW} .o_field_badge:contains('Closed')`,
            content: "The closed call is listed too",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='group_yes_count']:contains('2')",
            content: "The form shows the anonymous group vote, with nothing left for the tutor to do",
        },
    ],
});

// Issue #839: while joining lasts, the tutor marks by hand the joining of a student who cannot do it
// on the portal, and removes it.
const OFFLINE = ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('WLT Offline')";
const confirm = (content) => ({ trigger: ".modal .btn-primary:contains('Ok')", content, run: "click" });

registry.category("web_tour.tours").add("ems_student_walkout_join_by_hand", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: `${ROW} .o_field_badge:contains('Joining')`,
            content: "Open the call being joined",
            run: "click",
        },
        {
            trigger: `${OFFLINE} button[name='action_mark_join']`,
            content: "The student without portal access has asked to join",
            run: "click",
        },
        confirm("Confirm"),
        {
            trigger: `${OFFLINE} button[name='action_unmark_join']`,
            content: "Marked: it can be removed",
            run: "click",
        },
        confirm("Remove it"),
        {
            trigger: `${OFFLINE} button[name='action_mark_join']`,
            content: "Back to not having answered: mark it again",
            run: "click",
        },
        confirm("Confirm"),
        {
            trigger: `${OFFLINE}:not(:has(button[name='action_mark_join'])) button[name='action_unmark_join']`,
            content: "The student joins, marked by hand",
        },
    ],
});

// Issue #839, on the portal: the delegate chooses the day, shortens the group vote with the slider
// (which leaves more time for joining) and sends the proposal.
registry.category("web_tour.tours").add("ems_student_walkout_portal_split", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_portal_walkout_new #walkout_date_picker",
            content: "Open the calendar",
            run: "click",
        },
        {
            // A disabled element is never a trigger: the days off are looked up from an allowed one.
            trigger: ".o_datetime_picker .o_date_item_cell:not([disabled])",
            content: "Weekends cannot be picked, nor do they look clickable; the days that can, do",
            run() {
                const open = document.querySelectorAll(".o_datetime_picker .o_date_item_cell:not([disabled])");
                const off = document.querySelector(".o_datetime_picker .o_date_item_cell[disabled]");
                const cursor = (cell) => getComputedStyle(cell).cursor;
                if (!off || cursor(off) !== "default" || cursor(open[0]) !== "pointer") {
                    throw new Error(`Cursors: ${off && cursor(off)} on a day off, ${cursor(open[0])} on a day`);
                }
                // The seventh possible day, far enough for the longest vote, or the last one when the
                // school calendar leaves fewer (the days before the winter holidays).
                open[Math.min(6, open.length - 1)].click();
            },
        },
        {
            trigger: ".o_ems_walkout_split:not(.d-none) .o_ems_walkout_slider",
            content: "The slider appears, at the longest vote: drag it to the shortest",
            run() {
                const text = (name) => document.querySelector(`.o_ems_walkout_split_${name}`).textContent;
                const before = [text("vote_until"), Number(text("join_hours"))];
                if (this.anchor.value !== text("vote_hours")) {
                    throw new Error("By default, the longest vote this far ahead");
                }
                // To the very beginning of the bar: it stops at the shortest vote.
                this.anchor.value = 0;
                this.anchor.dispatchEvent(new Event("input", { bubbles: true }));
                if (text("vote_until") === before[0] || text("vote_hours") !== "1" || this.anchor.value !== "1"
                        || Number(text("join_hours")) <= before[1]) {
                    throw new Error("A shorter vote leaves more time for joining");
                }
                // The bar is to scale: the border is where the thumb is.
                const style = (name) => document.querySelector(`.o_ems_walkout_split_${name}`).style;
                const width = parseFloat(style("vote").width);
                if (Math.abs(width - 100 / Number(this.anchor.max)) > 0.01) {
                    throw new Error(`The yellow part (${width}%) should end at the thumb`);
                }
                // The stripes go from there to the mark at the vote's limit, 24 hours.
                const mark = parseFloat(style("max").left);
                if (Math.abs(mark - 24 * width) > 0.01 || Math.abs(width + parseFloat(style("stretch").width) - mark) > 0.01) {
                    throw new Error(`Stripes from ${width}% by ${style("stretch").width} to a mark at ${mark}%`);
                }
            },
        },
        {
            trigger: ".o_ems_walkout_step[data-step='-1']:disabled ~ .o_ems_walkout_step[data-step='1']",
            content: "Nothing less than the shortest; one position more",
            run: "click",
        },
        {
            trigger: ".o_ems_walkout_split_vote_hours:contains('2')",
            content: "Two hours",
        },
        {
            trigger: ".o_ems_walkout_step[data-step='-1']",
            content: "And back",
            run: "click",
        },
        {
            trigger: ".o_ems_walkout_split_limit_vote:not(.d-none):contains('24') ~ .o_ems_walkout_split_limit_join.d-none:not(:visible)",
            content: "It says what limits the vote: its own most this far ahead",
        },
        {
            trigger: ".o_ems_walkout_split_minute:contains('Head of Studies'):contains('48')",
            content: "It says when the minute goes, and with what notice",
        },
        {
            trigger: "#notes",
            content: "The reason",
            run: "edit Union call",
        },
        {
            trigger: "#union_call",
            content: "The supporting document",
            run() {
                const files = new DataTransfer();
                files.items.add(new File(["%PDF-1.4 test"], "call.pdf", { type: "application/pdf" }));
                this.anchor.files = files.files;
            },
        },
        {
            trigger: "button.o_ems_walkout_open",
            content: "Propose the vote",
            run: "click",
        },
        {
            trigger: ".o_ems_walkout_opened",
            content: "The proposal is sent",
        },
    ],
});

// Issue #840: the tutor marks by hand the ratification of a minor whose family cannot use the portal.
registry.category("web_tour.tours").add("ems_student_walkout_ratify_by_hand", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: `${ROW} .o_field_badge:contains('Closed')`,
            content: "Open the closed call",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('WLT Classmate') button[name='action_ratify_manually']",
            content: "The minor's family has not answered: ratify it by hand",
            run: "click",
        },
        {
            trigger: ".modal .btn-primary:contains('Ok')",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('WLT Classmate'):contains('Agrees'):not(:has(button[name='action_ratify_manually']))",
            content: "Agrees, with nothing left to do",
        },
    ],
});

registry.category("web_tour.tours").add("ems_student_walkout_validate", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: `${ROW} .o_field_badge:contains('Closed')`,
            content: "Open the closed call, waiting to be validated",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('WLT Delegate')",
            content: "The form shows every student of the group",
        },
        ...clickAction("action_validate", "Validate"),
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current:contains('Validated')",
            content: "The call is validated, with no justification to open",
        },
        {
            trigger: ".o_breadcrumb .breadcrumb-item:first-child a",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: `${ROW} .o_field_badge:contains('Validated')`,
            content: "The call is validated",
        },
    ],
});

// Issue #1039 (test_student_walkout_tour.py): a call nobody joined is validated like any other, from
// its form, and several calls are validated at once from the list's Actions menu: the ones that do
// not apply (a call still being voted) are named in a warning, not skipped in silence.
const NOBODY_ROW = `${ROW}:has(.o_field_badge:contains('Closed')):has(td[name='joining_count']:contains('0'))`;

registry.category("web_tour.tours").add("ems_student_walkout_validate_nobody", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: `${NOBODY_ROW} .o_field_badge:contains('Closed')`,
            content: "Open the closed call nobody joined",
            run: "click",
        },
        ...clickAction("action_validate", "Validate"),
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current:contains('Validated')",
            content: "It is validated, as any other call",
        },
    ],
});

registry.category("web_tour.tours").add("ems_student_walkout_validate_selected", {
    test: true,
    url: "/odoo/action-ems.action_student_walkout",
    steps: () => [
        {
            trigger: ".o_list_view thead .o_list_record_selector input",
            content: "Select every call of the list",
            run: "click",
        },
        { trigger: ".o_cp_action_menus button:has(.fa-cog)", content: "Open the list's action menu", run: "click" },
        { trigger: ".o-dropdown--menu .dropdown-item:contains('Validate')", content: "Validate them", run: "click" },
        {
            trigger: ".o_notification:contains('2 of 3 walkout(s) validated')",
            content: "The two closed calls are validated and the call still being voted is reported",
        },
    ],
});

// Settings > Student Walkout Settings > Levels and courses, as a settings administrator who is not
// an academic administrator (test_student_walkout_tour.py): the list is editable and saves.
registry.category("web_tour.tours").add("ems_student_walkout_levels", {
    test: true,
    url: "/odoo/action-ems.action_level_walkout_settings",
    steps: () => [
        {
            trigger: ".modal .o_data_row:contains('WLT') td[name='walkout_course_from']",
            content: "The tour's level, with its first course",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row:contains('WLT') .o_field_widget[name='walkout_course_from'] input",
            content: "From the 2nd course",
            run: "edit 2",
        },
        {
            trigger: ".modal button[name='action_save']",
            content: "Save",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog closes",
        },
    ],
});

// Issue #828: Settings > Student Walkout Settings, the calendar boxes, as a settings administrator
// (test_student_walkout_tour.py): the kind of hours hides the other two controls when they do not
// apply, and the example follows every control. Discarded, not saved (see settings_tour.js).
const walkoutBlock = ".app_settings_block[data-key='ems']";
registry.category("web_tour.tours").add("ems_student_walkout_calendar", {
    test: true,
    url: "/odoo/action-base_setup.action_general_configuration",
    steps: () => [
        {
            trigger: ".settings_tab a.tab[data-key='ems']",
            content: "Switch to the EMS Management tab",
            run: "click",
        },
        {
            trigger: `${walkoutBlock} .o_ems_walkout_calendar_example:contains('Each phase starts when its email reaches the group')`,
            content: "The example of today's count: real hours, from the email",
        },
        {
            trigger: `${walkoutBlock} .o_field_widget[name='walkout_count_from'] select`,
            content: "Count from the proposal",
            run: "selectByLabel From the moment of the proposal",
        },
        {
            trigger: `${walkoutBlock} .o_ems_walkout_calendar_example:contains('the emails leave at once')`,
            content: "The example follows",
        },
        {
            trigger: `${walkoutBlock} .o_field_widget[name='walkout_count_days_off'] input`,
            content: "Count the days without class",
            run: "click",
        },
        {
            trigger: `${walkoutBlock} .o_ems_walkout_calendar_example:contains('every day')`,
            content: "The example follows",
        },
        {
            trigger: `${walkoutBlock} .o_field_widget[name='walkout_hours_kind'] select`,
            content: "School hours",
            run: "selectByLabel School hours",
        },
        {
            trigger: `${walkoutBlock}:not(:has(.o_field_widget[name='walkout_count_from'])):not(:has(.o_field_widget[name='walkout_count_days_off'])) .o_ems_walkout_calendar_example:contains('class hours')`,
            content: "The start and the days without class do not apply; the example counts class hours",
        },
        {
            trigger: ".o_form_button_cancel",
            content: "Discard, to leave the form clean",
            run: "click",
        },
        {
            trigger: `${walkoutBlock} .o_field_widget[name='walkout_count_from'] select`,
            content: "Discarded: real hours again",
        },
    ],
});

// Issue #844, on the portal (test_student_walkout_tour.py): a student says they join; the form closes on
// their answer, a pop-up says it is saved, and the answer can still be changed while joining lasts.
registry.category("web_tour.tours").add("ems_student_walkout_portal_join", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_walkout_join input#joins_yes",
            content: "Yes, I join it",
            run: "click",
        },
        {
            trigger: ".o_ems_walkout_join button.o_ems_walkout_join_send",
            content: "Send",
            run: "click",
        },
        {
            trigger: ".modal.show.o_ems_walkout_saved_modal:contains('join the walkout')",
            content: "A pop-up says the answer is saved and what comes next",
        },
        {
            trigger: ".modal.show.o_ems_walkout_saved_modal .modal-footer button",
            content: "Close it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal.show)) .o_ems_walkout_join_answer:contains('Yes')",
            content: "The form is closed on the answer",
        },
        {
            trigger: ".o_ems_walkout_join_change",
            content: "Change the answer",
            run: "click",
        },
        {
            trigger: ".o_ems_walkout_join form.show input#joins_no",
            content: "The form opens again",
        },
    ],
});

// Issue #844: the family of a minor ratifies on the portal; a pop-up says that is all it has to do.
registry.category("web_tour.tours").add("ems_student_walkout_portal_ratify", {
    test: true,
    url: "/my/vagues",
    steps: () => [
        {
            trigger: ".o_ems_walkout_ratify button.o_ems_walkout_ratify_yes",
            content: "I ratify it",
            run: "click",
        },
        {
            trigger: ".modal.show.o_ems_walkout_saved_modal:contains('nothing else')",
            content: "A pop-up says there is nothing else to do",
        },
        {
            trigger: ".modal.show.o_ems_walkout_saved_modal .modal-footer button",
            content: "Close it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal.show)) .o_ems_walkout_ratify_answer:contains('Agrees')",
            content: "The answer is shown, the buttons are folded away",
        },
        {
            // Issue #1037: the header groups this page under Attendance, next to the schedule.
            trigger: ".ems-custom-navbar [data-ems-menu='attendance'].active",
            content: "Open the Attendance group, marked on this page",
            run: "click",
        },
        {
            trigger: ".ems-custom-navbar .dropdown-menu.show:has(a[href='/my/vagues'].active) a[href='/my/asistencia']",
            content: "It holds the walkouts and the schedule; open the schedule",
            run: "click",
        },
        {
            trigger: ".o_ems_portal_schedule",
            content: "The schedule page rendered",
        },
    ],
});
