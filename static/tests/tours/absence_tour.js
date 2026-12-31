/** @odoo-module **/

import { registry } from "@web/core/registry";
import { checkActions, clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Staff absences render on Odoo's own Time Off screens, extended by views/time_off/leave.xml.
// Neither ./upgrade.sh nor the TransactionCase tests open a browser, so this is what actually
// proves the inherited list and form still render with the EMS fields on them - and that
// Direction, whose check is the last step, is not offered it before the Head has acted.
registry.category("web_tour.tours").add("ems_absence_request", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_holiday_allocation_id",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "The Time Off list loads with the EMS columns inherited into it",
        },
        {
            trigger: ".o_list_button_add:contains('New absence')",
            content: "The create button says what it creates. A list view's button is a single "
                + "shared template, so this guards a change made globally under a model check",
        },
        {
            // A cell, not the row: clicking the <tr> itself only selects it.
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') td[name='ems_type_short_name']",
            content: "The seeded absence is listed, open it",
            run: "click",
        },
        {
            trigger: ".o_form_view",
            content: "The request form opened",
        },
        {
            // The nine options are shown in full, like the original Google form: several of
            // them are the legal wording the employee declares by choosing them.
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] input[type='radio']",
            content: "The absence type is a radio list, not a dropdown",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] label .fw-bold",
            content: "And the short name - the part before the colon, the one lists and the "
                + "calendar show - is set in bold inside each option",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_full_day']",
            content: "The whole-day flag renders on the inherited form",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_counts_hours']",
            content: "So does the monthly-report flag, visible to the approver",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_head_state']",
            content: "The Head's own column shows on the form",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_direction_state']",
            content: "And Direction's",
        },
        ...checkActions(
            {
                offered: ["action_ems_direction_refuse"],
                notOffered: ["action_ems_direction_done", "action_approve", "action_ems_undo"],
            },
            "Direction goes last: nothing to validate before the Head has acted, nor the "
                + "Head's own actions (this is not Direction's request to acknowledge), and "
                + "nothing to undo yet"
        ),
    ],
});

// The employee's own side: their list and their request show where it stands (the overall
// Status and the status bar) without the Head's and Direction's own columns and badges, which
// only confuse the one question they have.
registry.category("web_tour.tours").add("ems_absence_employee_view", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_my",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='ems_status']",
            content: "The employee's own request is listed with its overall status",
        },
        {
            trigger: ".o_list_view:not(:has(th[data-name='ems_head_state'])):not(:has(th[data-name='ems_direction_state']))",
            content: "Without the Head's and Direction's own columns",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='ems_status']",
            content: "Open it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_statusbar .o_field_widget[name='ems_status']",
            content: "The status bar says where it stands",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='ems_head_state'])):not(:has(.o_field_widget[name='ems_direction_state'])):not(:has(.o_field_widget[name='ems_document_state']))",
            content: "And none of the approvers' own badges",
        },
    ],
});

// The employee whose supporting document was sent back reads why on the request itself, while
// they look for a valid one.
registry.category("web_tour.tours").add("ems_absence_document_returned", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_my",
    steps: () => [
        {
            // Newest first: the sent-back request is four weeks after the employee's other one.
            trigger: ".o_list_view .o_data_row:first-child td[name='ems_type_short_name']",
            content: "Open the request whose document was sent back",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning .o_field_widget[name='ems_document_return_reason']:contains('Tour the stamp is missing')",
            content: "The reason the Head gave is on the request",
        },
    ],
});

// "Vista general" is the centre-wide absence calendar, the only calendar screen left in the
// menu once the employee dashboard was hidden. It is a different view under a different action
// from the request tour above, and an OWL template inheritance error only ever surfaces in a
// browser, never in ./upgrade.sh - which merely checks the XML parses.
registry.category("web_tour.tours").add("ems_absence_dashboard", {
    test: true,
    url: "/odoo/action-hr_holidays.action_hr_holidays_dashboard",
    steps: () => [
        {
            trigger: ".o_calendar_view",
            content: "The absence dashboard loads (its templates compile)",
        },
        {
            trigger: ".btn-time-off:contains('Absence request')",
            content: "The create button says what it creates, instead of a bare 'New'",
        },
        {
            trigger: "body:not(:has(a:contains('New Allocation Request')))",
            content: "And the allocation request card is gone: allocations are a blocking quota "
                + "mechanism every EMS absence type opts out of",
        },
    ],
});

// Removing the justification of an absence is destructive and irreversible, and the people who
// click that "x" are reviewing dozens of requests in a row. This is the whole point of the
// ems_attachment_confirm widget, so it needs a browser to prove it: the dialog appears, and
// cancelling it really does leave the file alone.
//
// The request it runs on is deliberately of a type that does not require a document (ATRI)
// and is already approved: Odoo hides the attachment on both counts, and
// the centre files a justification for any absence and mostly after the fact, so this also
// proves the two conditions really are gone from the inherited form.
registry.category("web_tour.tours").add("ems_absence_justification", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_holiday_allocation_id",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Documented Teacher') td[name='ems_type_short_name']",
            content: "Open the request that carries a supporting document",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='supported_attachment_ids']",
            content: "The justification is on the form of an approved request whose type asks "
                + "for no document at all - neither condition hides it any more",
        },
        {
            trigger: ".o_form_view .o_attachment:contains('justificant')",
            content: "Its justification is attached",
        },
        {
            trigger: ".o_form_view .o_attachment:contains('justificant') .o_attachment_delete",
            content: "Ask to remove it",
            run: "click",
        },
        {
            trigger: ".modal:contains('Remove the supporting document')",
            content: "A confirmation is asked for, instead of the file just disappearing",
        },
        {
            trigger: ".modal-footer button:contains('Cancel')",
            content: "Back out of it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_attachment:contains('justificant')",
            content: "The justification is still there - cancelling really cancels",
        },
        {
            trigger: ".o_form_view .o_attachment:contains('justificant') .o_attachment_delete",
            content: "Ask again, and confirm this time",
            run: "click",
        },
        {
            trigger: ".modal-footer button:contains('Remove')",
            content: "Confirm the removal",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(.o_attachment:contains('justificant')))",
            content: "And now it is gone",
        },
        {
            // Removing an attachment leaves the record dirty; a tour that ends on an unsaved
            // form is a failure, and leaving it unsaved would not prove the removal persisted.
            trigger: ".o_form_button_save",
            content: "Save the request without its justification",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved, so the removal really went through",
        },
    ],
});

// Both ways of refusing are one stray click away from the approval beside them, and the
// employee and their chiefs are told straight away, so both are confirmed first (a refusal by
// mistake is then taken back with Undo, see ems_absence_undo) - and only a browser can prove a
// dialog appears.
registry.category("web_tour.tours").add("ems_absence_refuse_confirm", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_holiday_allocation_id",
    steps: () => [
        {
            // The list's own Refuse button: a bare "x" icon at the end of the row, sitting
            // right next to Approve. This is the one that gets clicked by accident.
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') button[name='action_refuse']",
            content: "Refuse the pending request straight from the list",
            run: "click",
        },
        {
            trigger: ".modal div[name='message'] textarea",
            content: "It asks first, with a box for the reason of the refusal",
        },
        {
            trigger: ".modal-footer button:contains('Cancel')",
            content: "Back out of it",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') .o_field_widget[name='ems_status']:contains('Pending')",
            content: "The request is still pending - cancelling really cancels",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') td[name='ems_type_short_name']",
            content: "Open the same request",
            run: "click",
        },
        ...clickAction("action_refuse", "The form has the same action, and the same dialog"),
        {
            trigger: ".modal:contains('Refuse this absence request')",
            content: "The same dialog, named after the decision",
        },
        {
            trigger: ".modal div[name='message'] textarea",
            content: "Say why, for the employee alone",
            run: "edit Tour the exams are that day",
        },
        {
            trigger: ".modal-footer button:contains('Refuse')",
            content: "Confirm, and the request is refused",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') td[name='ems_status']:contains('Refused')",
            content: "Refused, and back on the list",
        },
    ],
});

// Filing a request has to be a deliberate act: the whole point of ems_submitted is that Odoo's
// own autosave cannot create an absence on its own. This drives the real flow, and checks the
// button stays disabled until the request is actually complete - otherwise it would set the
// flag, fail to save, and then hide itself on a request nobody ever filed.
registry.category("web_tour.tours").add("ems_absence_submit", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_my",
    steps: () => [
        {
            trigger: ".o_list_button_add",
            content: "Start a new request",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='ems_direction_state']))",
            content: "Direction's check is not on a request being written - they cannot have "
                + "verified a justification for something that does not exist yet",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id']:not(:has(input[type='radio']:checked))",
            content: "No absence type is preselected: choosing one is a declaration, not a default",
        },
        {
            // The tooltip is on a wrapper, since a disabled button emits no hover events.
            trigger: "span[data-tooltip*='Choose the type of absence'] .o_ems_absence_submit[disabled]",
            content: "Nothing chosen yet, so there is nothing to send - and it says so",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] input[type='radio']",
            content: "Pick an absence type from the radio list",
            run: "click",
        },
        {
            trigger: ".o_ems_absence_submit[disabled]",
            content: "Still disabled: both times are 00:00, so no hours are being requested",
        },
        {
            // The seeded types are ordered, and ATRI is the last radio option. Picked
            // before the whole-day tick on purpose: changing the type re-proposes that
            // type's own defaults, which would undo it.
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] input[type='radio']:last",
            content: "Switch to the ATRI absence type",
            run: "click",
        },
        {
            trigger: ".o_form_view a[href*='atriportal.gencat.cat/ATRI-ng']",
            content: "Picking ATRI points the employee at the portal the leave is really "
                + "granted on, without waiting for them to find out later",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_full_day'] input",
            content: "Ask for the whole day, which removes the need for times",
            run: "click",
        },
        {
            trigger: "span[data-tooltip*='Accept the responsible declaration'] .o_ems_absence_submit[disabled]",
            content: "Still disabled, and saying why: the declaration is unsigned",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_responsible_declaration'] input",
            content: "Accept the responsible declaration, which every absence needs",
            run: "click",
        },
        {
            trigger: ".o_ems_absence_submit:not([disabled])",
            content: "Now the request can be sent",
            run: "click",
        },
        {
            trigger: ".modal:contains('Send the absence request')",
            content: "The confirmation is asked for before anything is filed",
        },
        {
            trigger: ".modal-footer button:contains('Send request')",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Only now is the request saved",
        },
    ],
});

// The per-employee report, the spreadsheet's "Total per profe" tab. Worth a browser: the health
// hours column only means anything with its per-group total, and a report that still offered a
// "New" button would invite filing an absence from a screen that has no send button on it.
registry.category("web_tour.tours").add("ems_absence_report", {
    test: true,
    url: "/odoo/action-hr_holidays.action_hr_available_holidays_report",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "The per-employee report loads",
        },
        {
            trigger: ".o_list_view th[data-name='ems_health_hours']",
            content: "The health hours column is there - the figure that has to stay under the "
                + "yearly allowance",
        },
        {
            trigger: ".o_control_panel:not(:has(.o_list_button_add))",
            content: "And there is no way to create an absence from a report",
        },
        {
            trigger: ".o_searchview_facet:contains('Current Course')",
            content: "Filtered by the school year, not the calendar year",
        },
    ],
});

// The monthly report, the spreadsheet's "Totals per mes" tab. The two figures it exists for are
// the summed hours and the number of absences behind them, and both come from the grouping, so
// a browser is the only place to check they actually appear.
registry.category("web_tour.tours").add("ems_absence_monthly_report", {
    test: true,
    url: "/odoo/action-ems.action_absence_monthly_report",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "The monthly report loads",
        },
        {
            trigger: ".o_searchview_facet:contains('Month')",
            content: "Grouped by month out of the box",
        },
        {
            trigger: ".o_list_view th[data-name='ems_counted_hours']",
            content: "With the hours that count towards the monthly report",
        },
        {
            trigger: ".o_control_panel:not(:has(.o_list_button_add))",
            content: "And no way to file an absence from a report",
        },
    ],
});

// Direction's side, the last step. It lands on its own "Waiting For Me" - what the Head has
// validated and Direction has not yet - and acts on it from the row or the form, with its own
// buttons beside its own column. The Head's Approve is not on offer: on somebody else's request it
// would decide for the Head instead of recording Direction's review.
registry.category("web_tour.tours").add("ems_absence_direction_review", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_action_approve_department",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Reviewed Teacher')",
            content: "The request the Head validated is waiting for Direction",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('Tour Absent Teacher')))",
            content: "The one the Head has not acknowledged yet is not: the Head goes first",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Reviewed Teacher'):not(:has(button[name='action_approve'])):not(:has(button[name='action_refuse']))",
            content: "And Direction is not offered the Head's buttons on it",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Reviewed Teacher') button[name='action_ems_document_insufficient']",
            content: "The document is not good enough: send it back from the row",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Say why, so the employee knows what to attach instead",
            run: "edit Tour the stamp is missing",
        },
        {
            trigger: ".modal-footer button[name='action_return']",
            content: "Send it back to the employee",
            run: "click",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('Tour Reviewed Teacher')))",
            content: "It leaves Direction's list: it is the employee's turn now",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Validated Teacher') td[name='ems_type_short_name']",
            content: "Open the other one",
            run: "click",
        },
        ...clickAction("action_ems_direction_done", "Direction validates it from the form's Actions"),
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('Tour Validated Teacher')))",
            content: "Back on the list, which it has left: nothing left for Direction",
        },
        {
            trigger: ".o_switch_view.o_kanban",
            content: "The kanban of the same action renders too",
            run: "click",
        },
        {
            trigger: ".o_kanban_view",
            content: "Kanban loaded",
        },
    ],
});

// The Head's side, in two steps: acknowledging a request whose type requires a supporting
// document ("received", not "approved": the document has not been seen), then validating the
// document once the employee has attached it, which hands the request to Direction. None of
// Direction's buttons.
registry.category("web_tour.tours").add("ems_absence_head_approval", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_holiday_allocation_id",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher'):not(:has(button[name='action_ems_direction_done']))",
            content: "Direction's buttons are Direction's alone",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') button[name='action_approve']:has(i.fa-inbox)",
            content: "The Head acknowledges the request from the row",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Absent Teacher') td[name='ems_head_state']:contains('Awaiting documentation')",
            content: "The Head's column says it now waits for the document",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Submitted Teacher') td[name='ems_status']:contains('Pending validation')",
            content: "Another request's document has been attached, and waits for the Head",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Submitted Teacher') td[name='ems_type_short_name']",
            content: "Open it to look at the document",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_attachment:contains('baixa')",
            content: "The document is on the form",
        },
        ...clickAction("action_ems_document_validate", "Validate it from the form's Actions"),
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Submitted Teacher') td[name='ems_status']:contains('Pending Direction')",
            content: "Back on the list, and the request now waits for Direction",
        },
        {
            trigger: ".o_switch_view.o_kanban",
            content: "The kanban of the same action renders too",
            run: "click",
        },
        {
            trigger: ".o_kanban_view",
            content: "Kanban loaded",
        },
    ],
});

// The Head decides on a request they corrected: the dialog asking for a message to the
// requester comes first, and confirming it takes the decision and goes back to the list.
registry.category("web_tour.tours").add("ems_absence_change_message", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_holiday_allocation_id",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Corrected Teacher') td[name='ems_type_short_name']",
            content: "Open the request whose type was corrected",
            run: "click",
        },
        ...clickAction("action_approve", "Validate it from the form's Actions"),
        {
            trigger: ".modal div[name='changes'] li",
            content: "The dialog lists what was changed",
        },
        {
            trigger: ".modal div[name='message'] textarea",
            content: "Write the message for the requester",
            run: "edit Tour file it on the portal",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Confirm the decision",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Corrected Teacher') td[name='ems_status']:contains('Pending ATRI confirmation')",
            content: "Back on the list, with the decision taken: corrected into ATRI, it now "
                + "waits for the employee's confirmation",
        },
    ],
});

// A decision taken by mistake is taken back one step at a time (issue #614): from the form's
// Actions, where the request stays open to be corrected or decided again, and from its row in
// the list. No "url": the test opens its own action, which lists the two fixture requests
// whatever their status.
registry.category("web_tour.tours").add("ems_absence_undo", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Undone Form Teacher') td[name='ems_status']:contains('Pending Direction')",
            content: "Open the request the Head validated by mistake",
            run: "click",
        },
        ...checkActions(
            { offered: ["action_ems_undo"], notOffered: ["action_reset_confirm", "action_approve"] },
            "Undo is offered, Odoo's own Reset is not"
        ),
        ...clickAction("action_ems_undo", "Undo the validation"),
        {
            trigger: ".modal:contains('previous status') .modal-footer button.btn-primary",
            content: "It asks first",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_status'] button.o_arrow_button_current[data-value='pending']",
            content: "Still on the form, and the request is pending again",
        },
        ...checkActions(
            { offered: ["action_approve"], notOffered: ["action_ems_undo"] },
            "It can be decided again, and there is nothing left to undo"
        ),
        {
            trigger: ".o_control_panel .o_breadcrumb .o_back_button",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Undone List Teacher') button[name='action_ems_undo']",
            content: "The other one is undone straight from its row",
            run: "click",
        },
        {
            trigger: ".modal:contains('previous status') .modal-footer button.btn-primary",
            content: "Which asks first too",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Undone List Teacher'):has(button[name='action_approve']):not(:has(button[name='action_ems_undo']))",
            content: "Pending again: the Head's own button is back and Undo is gone",
        },
    ],
});

// A supporting document that is not going to arrive and is not needed after all: the Head
// lets the request go on without it from the form's Actions (issue #634). No "url": the test
// opens its own action, which lists the one fixture request.
registry.category("web_tour.tours").add("ems_absence_waive_document", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Waived Teacher') td[name='ems_status']:contains('Awaiting documentation')",
            content: "Open the request still awaiting its supporting document",
            run: "click",
        },
        ...checkActions(
            { offered: ["action_ems_document_waive"], notOffered: ["action_ems_document_validate"] },
            "The Head can exempt it from its document"
        ),
        ...clickAction("action_ems_document_waive", "Exempt it from its supporting document"),
        {
            trigger: ".modal:contains('waived') .modal-footer button.btn-primary",
            content: "It asks first",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_status'] button.o_arrow_button_current[data-value='pending_direction']",
            content: "The request goes on to Direction",
        },
        ...checkActions(
            { offered: ["action_ems_undo"], notOffered: ["action_ems_document_waive"] },
            "There is nothing left to exempt, and the decision can be undone"
        ),
    ],
});

// Times that cover the whole timetable of the day are a whole-day absence (issue #613): the
// form ticks the box itself and says why. No "url": the test opens a new request already dated
// on a day the fixture teacher has lessons from 09:00 to 11:00.
registry.category("web_tour.tours").add("ems_absence_whole_timetable", {
    test: true,
    steps: () => [
        {
            // ATRI, the last option: it does not start as a whole day, so the times are asked.
            trigger: ".o_form_view .o_field_widget[name='holiday_status_id'] input[type='radio']:last",
            content: "Pick an absence type that asks for times",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='request_hour_from'] input",
            content: "Away from the first lesson...",
            run: "edit 09:00 && press Tab",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='request_hour_to'] input",
            content: "...to the end of the last one",
            run: "edit 11:00 && press Tab",
        },
        {
            trigger: ".modal:contains('whole timetable') .modal-footer button",
            content: "It says the absence is a whole day, and why",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ems_full_day'] input:checked",
            content: "And the box is ticked",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='request_hour_to'] input))",
            content: "The times are no longer asked for",
        },
        {
            trigger: ".o_form_button_cancel",
            content: "Nothing is filed: discard it",
            run: "click",
        },
        {
            // Opened on its own, so discarding leaves the form for the home screen.
            trigger: "body:not(:has(.o_field_widget[name='ems_full_day']))",
            content: "Discarded",
        },
    ],
});

// The employee reads why their request was refused on the request itself. No "url": the test
// opens an action listing the refused fixture request.
registry.category("web_tour.tours").add("ems_absence_refusal_reason", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='ems_status']:contains('Refused')",
            content: "Open the refused request",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-danger:contains('Tour the timetable does not allow it')",
            content: "The reason is shown at the top of the request",
        },
    ],
});

// An ATRI absence the Head has validated waits for the employee to confirm it is requested in
// ATRI (issue #619): they read it on the request and confirm from its Actions, which hands it
// to Direction. No "url":
// the test opens an action listing the fixture request.
registry.category("web_tour.tours").add("ems_absence_atri_requested", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='ems_status']:contains('Pending ATRI confirmation')",
            content: "Open the request waiting for the confirmation",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning a[href*='atriportal.gencat.cat']",
            content: "The request asks for the confirmation, with the way to the portal",
        },
        ...clickAction("action_ems_atri_requested", "Confirm it is requested in ATRI"),
        {
            trigger: ".o_form_view .o_field_widget[name='ems_status'] button.o_arrow_button_current[data-value='pending_direction']",
            content: "It is Direction's now",
        },
        {
            trigger: ".o_form_view:not(:has(.alert-warning a[href*='atriportal.gencat.cat']))",
            content: "And the notice is gone",
        },
    ],
});

// Direction finds the absence is not in ATRI and sends it back from the row, with the reason.
registry.category("web_tour.tours").add("ems_absence_atri_missing", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Teacher') button[name='action_ems_atri_missing']",
            content: "Not in ATRI: send it back from the row",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Say why",
            run: "edit Tour it is not on the portal",
        },
        {
            trigger: ".modal-footer button[name='action_return']",
            content: "Send it back to the employee",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Teacher') td[name='ems_status']:contains('Pending ATRI confirmation')",
            content: "It waits for the employee again",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Teacher'):not(:has(button[name='action_ems_atri_missing'])) button[name='action_ems_direction_done']:has(i.fa-check-circle-o)",
            content: "It is not sent back twice; all Direction can do meanwhile is approve it without the confirmation",
        },
    ],
});

// Direction's own list includes the ATRI absences the employee has not confirmed yet, and it
// approves them there without waiting for that, from the row and from the form (issue #935).
registry.category("web_tour.tours").add("ems_absence_atri_skipped", {
    test: true,
    url: "/odoo/action-hr_holidays.hr_leave_action_action_approve_department",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Row Teacher') td[name='ems_status']:contains('Pending ATRI confirmation')",
            content: "The request nobody has confirmed in ATRI is on Direction's list, marked as such",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Row Teacher'):not(:has(button[name='action_ems_atri_missing'])) button[name='action_ems_direction_done']",
            content: "Approve it from the row",
            run: "click",
        },
        {
            trigger: ".modal:contains('has not confirmed') .modal-footer .btn-primary",
            content: "It says what is being skipped",
            run: "click",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('Tour Atri Row Teacher')))",
            content: "It is approved, so it leaves the list",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Form Teacher') td[name='ems_status']",
            content: "Open the other one",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning:contains('Direction can approve it without that confirmation')",
            content: "The form tells Direction where it stands and what it can do",
        },
        {
            trigger: ".o_form_view:not(:has(.alert-warning a[href*='atriportal.gencat.cat']))",
            content: "Not what the employee is asked to do",
        },
        ...clickAction("action_ems_direction_done", "Approve it from the form's Actions"),
        {
            trigger: ".modal:contains('has not confirmed') .modal-footer .btn-primary",
            content: "Same confirmation",
            run: "click",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row:contains('Tour Atri Form Teacher')))",
            content: "Back on the list, without it",
        },
    ],
});

// Direction finds the documentation of an ATRI absence insufficient: it goes back to the
// employee's ATRI step, never to the supporting document in EMS (issue #627).
registry.category("web_tour.tours").add("ems_absence_atri_document_insufficient", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Docs Teacher') button[name='action_ems_document_insufficient']",
            content: "Documentation insufficient: send it back from the row",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Say why",
            run: "edit Tour the certificate is missing on the portal",
        },
        {
            trigger: ".modal-footer button[name='action_return']",
            content: "Send it back to the employee",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Tour Atri Docs Teacher') td[name='ems_status']:contains('Pending ATRI confirmation')",
            content: "It waits for the employee in ATRI, not for a document in EMS",
        },
    ],
});
