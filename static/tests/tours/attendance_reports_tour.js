/** @odoo-module **/

import { registry } from "@web/core/registry";

// The 3 PDF report variants (by group / student / subject) are driven by a single unified wizard
// (ems.attendance_report_wizard) with a 'report_type' radio selector — the form's fields adapt to
// the chosen type. This tour switches through all 3 types on one open form (confirming each renders
// and its onchange-driven fields fill), exercises the shared opt-in Detail statuses / Include
// strikes controls + the inline size warning, and prints once at the end (printing returns a report
// download action, which closes the wizard dialog — so the single print comes last).
function selectMany2one(fieldName, searchText) {
    return [
        {
            trigger: `.o_form_view .o_field_widget[name='${fieldName}'] input`,
            content: `Search '${searchText}' on ${fieldName}`,
            run: `edit ${searchText}`,
        },
        {
            trigger: `.o-autocomplete--dropdown-item:contains('${searchText}')`,
            content: `Select '${searchText}'`,
            run: "click",
        },
    ];
}

// The by-subject picker is a plain <select> of 'subject [- topic]' labels (issue #633).
function selectSubject(label) {
    return {
        trigger: ".o_form_view .o_field_widget[name='subject_label'] select",
        content: `Select subject '${label}'`,
        run: `selectByLabel ${label}`,
    };
}

function pickReportType(label) {
    return {
        trigger: `.o_form_view .o_field_widget[name='report_type'] label:contains('${label}')`,
        content: `Switch report type to '${label}'`,
        run: "click",
    };
}

registry.category("web_tour.tours").add("ems_attendance_report_wizard", {
    test: true,
    url: "/odoo/action-ems.action_attendance_report_wizard",
    steps: () => [
        // --- By group (the default report_type) ---
        { trigger: ".o_form_view .o_field_widget[name='report_type']", content: "Unified report wizard loaded" },
        { trigger: ".o_form_view .o_field_widget[name='group_id']", content: "By-group selector shown by default" },
        ...selectMany2one("group_id", "Attendance Reports Tour Group"),
        {
            trigger: ".o_form_view .o_field_widget[name='tutor_ids'] .o_tag",
            content: "tutor_ids got auto-filled from the picked group",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "from_date got auto-filled by the group's onchange",
        },

        // --- Switch to by student ---
        pickReportType("By student"),
        { trigger: ".o_form_view .o_field_widget[name='student_id']", content: "By-student selector now shown" },
        ...selectMany2one("student_id", "Attendance Reports Tour Student"),
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "from_date got auto-filled by the student's onchange",
        },

        // --- Switch to by subject (the richest variant: prefilled groups + the detail controls) ---
        pickReportType("By subject"),
        { trigger: ".o_form_view .o_field_widget[name='subject_label']", content: "By-subject selector now shown" },
        selectSubject("TART: Attendance Reports Tour Subject - Tour Topic"),
        {
            trigger: ".o_form_view .o_field_widget[name='group_ids'] .o_tag:contains('Attendance Reports Tour Group')",
            content: "group_ids got pre-filled with every group teaching the subject",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "from_date got auto-filled by the subject's onchange",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='detail_status_ids'] .o_tag:contains('Miss')",
            content: "detail_status_ids defaults to absence-category statuses only",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='include_strikes'] input:checked",
            content: "include_strikes defaults to enabled",
        },
        {
            trigger: ".o_form_view:not(:has(div[name='alert-detail-status-warning']))",
            content: "The size warning banner is absent while the selection stays within the default",
        },
        // Adding a status beyond the absence-only default (e.g. 'Attended') must warn inline (not a
        // blocking dialog) that the per-dimension sections can grow large.
        ...selectMany2one("detail_status_ids", "Attended"),
        {
            trigger: ".o_form_view div[name='alert-detail-status-warning']:contains('The report may become very large')",
            content: "Picking a non-default status shows the inline size warning",
        },

        // Print closes the wizard dialog (returns a report download), so it comes last.
        { trigger: "button[name='print']", content: "Print the report", run: "click" },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No client-side error after printing" },
    ],
});

// Self-service 'Attendance reports' screen (pivot/graph on ems.attendance_session_line, no list):
// entered through the 'Reports' menu's ir.actions.server (action_attendance_reports_open, role-
// based default domain) rather than the underlying act_window directly — that's the real entry
// point now. Confirms pivot is the default view, rows drill subject -> student, graph renders, and the unified
// PDF wizard is reachable from the Actions (cog) menu instead of a dedicated menu entry.
registry.category("web_tour.tours").add("ems_attendance_report_analysis", {
    test: true,
    url: "/odoo/action-ems.action_attendance_reports_open",
    steps: () => [
        { trigger: ".o_pivot_view .o_pivot_cell_value", content: "Pivot renders by default with at least one value cell" },
        { trigger: ".o_pivot_flip_button, .o_pivot_expand_button", content: "Pivot toolbar loaded" },
        // Only this tour's subject: the administrator sees the whole centre, whose rows may not all fit
        // (volume_limits.js, issue #1077).
        { trigger: ".o_searchview_input", content: "Filter on the subject", run: "edit Attendance Reports Tour Subject" },
        {
            trigger: ".o_searchview_autocomplete .o_menu_item b:contains(/^Subject$/)",
            content: "Search it as a subject",
            run: "click",
        },
        { trigger: ".o_searchview_facet:contains('Attendance Reports Tour Subject')", content: "Filter on" },
        { trigger: ".o_pivot_expand_button", content: "Expand all: Total -> subject", run: "click" },
        {
            trigger: ".o_pivot tbody th:contains('Attendance Reports Tour Subject - Tour Topic')",
            content: "Subject row appears, with the topic of its schedule block (issue #633)",
        },
        { trigger: ".o_pivot_expand_button", content: "Expand all again: subject -> student", run: "click" },
        {
            trigger: ".o_pivot tbody th:contains('Attendance Reports Tour Student')",
            content: "Nested student row appears under the subject",
        },
        // disable_linking: clicking a value cell opens nothing (it used to open the bare lines in a list).
        { trigger: ".o_pivot_view .o_pivot_cell_value", content: "Click a value cell", run: "click" },
        {
            trigger: ".o_pivot_view:not(:has(.o_list_view))",
            content: "Still on the pivot, no list of lines opened",
        },
        { trigger: ".o_switch_view.o_graph", content: "Switch to graph", run: "click" },
        { trigger: ".o_graph_renderer canvas", content: "Graph renders a chart" },
        { trigger: ".btn:contains('Measures')", content: "Open the Measures dropdown", run: "click" },
        {
            trigger: ".o_menu_item.selected:contains('Absence rate')",
            content: "'Absence rate' is the active (checked) measure by default, not 'Strike count'",
        },
        {
            trigger: ".o_menu_item:contains('Strike count')",
            content: "'Strike count' is offered as an alternative measure — switch to it",
            run: "click",
        },
        { trigger: ".o_graph_renderer canvas", content: "Graph still renders after switching measure" },
        { trigger: ".o_graph_view .o_attendance_report_print", content: "The graph has its own print button too" },
        { trigger: ".o_switch_view.o_pivot", content: "Back to the pivot", run: "click" },
        {
            trigger: ".o_pivot_buttons .o_pivot_download + .o_attendance_report_print",
            content: "Print button right after the download one — click it",
            run: "click",
        },
        { trigger: ".o_form_view .o_field_widget[name='report_type']", content: "The report wizard opened" },
        { trigger: ".modal .btn-close", content: "Close the wizard", run: "click" },
        { trigger: "body:not(:has(.modal))", content: "Wizard closed" },
        { trigger: ".o_cp_action_menus button:has(.fa-cog)", content: "Open the Actions cog menu", run: "click" },
        {
            trigger: ".o_attendance_report_cog_menu",
            content: "The single 'Print attendance report' shortcut is listed — click it",
            run: "click",
        },
        { trigger: ".o_form_view .o_field_widget[name='report_type']", content: "The unified report wizard opened" },
    ],
});

// Issue #500: the by-student variant for a non-admin user, on a student who also has sessions of
// another teacher. Picking the student used to raise an AccessError (the date prefill read the other
// teacher's session headers). Run twice: as a plain teacher (own sessions only) and as the
// student's tutor, who doesn't teach them but must still find them and print every subject.
registry.category("web_tour.tours").add("ems_attendance_report_student_scope", {
    test: true,
    url: "/odoo/action-ems.action_attendance_report_wizard",
    steps: () => [
        { trigger: ".o_form_view .o_field_widget[name='report_type']", content: "Unified report wizard loaded" },
        pickReportType("By student"),
        ...selectMany2one("student_id", "Student Scope Tour Student"),
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "from_date got auto-filled by the student's onchange",
        },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No access error after picking the student" },
        { trigger: "button[name='print']", content: "Print the report", run: "click" },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No client-side error after printing" },
    ],
});

// A tutor who teaches none of their tutees' subjects. The 'Reports' screen opens with the removable
// "My subjects" filter on (nothing of theirs to show); removing it brings every subject of their
// tutees, taught by other teachers, in both the pivot and the graph. The by-group and by-subject
// PDFs cover those other teachers' sessions too.
registry.category("web_tour.tours").add("ems_attendance_report_tutor_scope", {
    test: true,
    url: "/odoo/action-ems.action_attendance_reports_open",
    steps: () => [
        { trigger: ".o_searchview_facet:contains('My subjects')", content: "'My subjects' filter on by default" },
        {
            trigger: ".o_searchview_facet:contains('My subjects') .o_facet_remove",
            content: "Remove the 'My subjects' filter",
            run: "click",
        },
        { trigger: ".o_searchview:not(:has(.o_searchview_facet))", content: "No filter left" },
        { trigger: ".o_pivot_view .o_pivot_cell_value", content: "Pivot shows the tutees' lines" },
        { trigger: ".o_pivot_expand_button", content: "Expand all: Total -> subject", run: "click" },
        {
            trigger: ".o_pivot_view:contains('Student Scope Tour Subject 1'):contains('Student Scope Tour Subject 2')",
            content: "Both subjects, taught by other teachers, are listed",
        },
        { trigger: ".o_switch_view.o_graph", content: "Switch to graph", run: "click" },
        { trigger: ".o_graph_renderer canvas", content: "Graph renders a chart" },

        // --- By group PDF: the tutored group, although the tutor teaches nothing in it ---
        { trigger: ".o_attendance_report_print", content: "Open the PDF wizard from the print button", run: "click" },
        { trigger: ".o_form_view .o_field_widget[name='group_id']", content: "By-group selector shown by default" },
        ...selectMany2one("group_id", "Student Scope Tour Group"),
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "from_date got auto-filled from the group's sessions",
        },
        { trigger: "button[name='print']", content: "Print the by-group report", run: "click" },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No error after printing by group" },

        // --- By subject PDF (same dialog, which stays open after a download): a subject taught by
        // another teacher in the tutored group ---
        pickReportType("By subject"),
        selectSubject("TARS2: Student Scope Tour Subject 2"),
        {
            trigger: ".o_form_view .o_field_widget[name='group_ids'] .o_tag:contains('Student Scope Tour Group')",
            content: "group_ids got pre-filled with the tutored group",
        },
        { trigger: "button[name='print']", content: "Print the by-subject report", run: "click" },
        { trigger: "body:not(:has(.o_error_dialog))", content: "No client-side error after printing" },
    ],
});

// Issue #1077: with more data than the screen can draw, the levels that don't fit stay folded, an alert
// says so and each row can be unfolded on its own. Run as the student scope's tutor, on 2 subjects x 1
// student (5 rows of 3 values), with the limits lowered instead of creating thousands of roll-calls.
function setVolumeLimits(limits) {
    Object.assign(odoo.loader.modules.get("@ems/views/attendance_report_analysis/volume_limits").VOLUME_LIMITS, limits);
}
const subjectRow = (index) => `tbody th:contains('Student Scope Tour Subject ${index}')`;
const studentRow = "tbody th:contains('Student Scope Tour Student')";

registry.category("web_tour.tours").add("ems_attendance_report_volume", {
    test: true,
    url: "/odoo/action-ems.action_attendance_reports_open",
    steps: () => [
        {
            trigger: ".o_searchview_facet:contains('My subjects') .o_facet_remove",
            content: "Remove the 'My subjects' filter",
            run: "click",
        },
        { trigger: `.o_pivot:has(${studentRow})`, content: "Everything fits: unfolded down to the student" },
        { trigger: "body:not(:has(.o_attendance_report_folded))", content: "No alert" },
        { trigger: ".o_pivot thead .o_pivot_measure_row:contains('Count')", content: "Sort by a measure", run: "click" },
        { trigger: ".o_pivot thead .o_pivot_sort_order_asc, .o_pivot thead .o_pivot_sort_order_desc", content: "Sorted" },
        {
            trigger: ".o_pivot_expand_button",
            content: "Room for 4 rows only: reload",
            run(helpers) {
                setVolumeLimits({ cells: 12 });
                return helpers.click();
            },
        },
        { trigger: ".o_attendance_report_folded", content: "The alert says that some rows are folded" },
        { trigger: `.o_pivot:has(${subjectRow(2)}):not(:has(${studentRow}))`, content: "Folded at the subjects" },
        { trigger: `.o_pivot ${subjectRow(1)}`, content: "Unfold one subject", run: "click" },
        { trigger: `.o_pivot ${studentRow}`, content: "Its student appears" },
        { trigger: `.o_pivot ${subjectRow(2)}`, content: "Unfold the other one, which doesn't fit any more", run: "click" },
        { trigger: `.o_pivot ${subjectRow(2)}.o_pivot_header_cell_closed`, content: "It stays folded" },
        {
            trigger: ".o_pivot_expand_button",
            content: "Too many groups for the server to send: reload",
            run(helpers) {
                setVolumeLimits({ groups: 1 });
                return helpers.click();
            },
        },
        { trigger: `.o_pivot:not(:has(${subjectRow(1)}))`, content: "Only the total is left" },
        { trigger: ".o_attendance_report_folded", content: "Still with the alert" },
        { trigger: ".o_switch_view.o_graph", content: "Switch to graph", run: "click" },
        {
            trigger: ".o_graph_alert:not(:has(.o_graph_load_all_btn))",
            content: "The graph says that it only shows a sample, and doesn't offer to load everything",
        },
        { trigger: ".o_graph_renderer canvas", content: "And draws it" },
        { trigger: ".o_switch_view.o_pivot", content: "Back to the pivot", run: "click" },
        { trigger: ".o_attendance_report_folded", content: "It still says that rows are folded" },
        { trigger: ".o_switch_view.o_graph", content: "To the graph again", run: "click" },
        { trigger: ".o_graph_renderer canvas", content: "Drawn" },
        {
            trigger: ".o_switch_view.o_pivot",
            content: "Room for everything again: back to the pivot",
            run(helpers) {
                setVolumeLimits({ groups: 10000, cells: 30000 });
                return helpers.click();
            },
        },
        { trigger: `.o_pivot ${subjectRow(1)}`, content: "The subjects are back" },
        { trigger: ".o_pivot_expand_button", content: "Expand all", run: "click" },
        { trigger: `.o_pivot ${studentRow}`, content: "And their students" },
        { trigger: "body:not(:has(.o_attendance_report_folded))", content: "No alert" },
    ],
});

// Issue #519: the 'Attendance' button on a student's form opens the same 'Reports' screen, filtered
// on that student. Run as the student's tutor, who teaches none of their subjects: without the
// "My subjects" default filter, both subjects (taught by other teachers) show up.
registry.category("web_tour.tours").add("ems_attendance_report_from_student", {
    test: true,
    steps: () => [
        {
            trigger: "button[name='action_view_attendance_reports']",
            content: "Open the student's attendance from the form's button box",
            run: "click",
        },
        {
            trigger: ".o_searchview_facet:contains('Student Scope Tour Student')",
            content: "Filtered on the student",
        },
        {
            trigger: ".o_searchview:not(:has(.o_searchview_facet:contains('My subjects')))",
            content: "No 'My subjects' filter",
        },
        { trigger: ".o_pivot_view .o_pivot_cell_value", content: "Pivot renders by default" },
        { trigger: ".o_pivot_expand_button", content: "Expand all: Total -> subject", run: "click" },
        {
            trigger: ".o_pivot_view:contains('Student Scope Tour Subject 1'):contains('Student Scope Tour Subject 2')",
            content: "Every subject of the student is listed",
        },
        { trigger: ".o_switch_view.o_graph", content: "Switch to graph", run: "click" },
        { trigger: ".o_graph_renderer canvas", content: "Graph renders a chart" },
        // The print button opens the wizard on the student filtered on (issue #633).
        { trigger: ".o_attendance_report_print", content: "Print from the student's screen", run: "click" },
        {
            trigger: ".o_form_view .o_field_widget[name='report_type'] input[data-value='student']:checked",
            content: "By-student report preselected",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='student_id'] input:value('Student Scope Tour Student')",
            content: "The student filtered on is preselected",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='from_date'] input:not([value=''])",
            content: "Dates filled from the student's sessions",
        },
    ],
});
