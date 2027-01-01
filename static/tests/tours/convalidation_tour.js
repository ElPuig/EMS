/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";
import { openEvaluation } from "@ems/../tests/tours/grade_matrix_helpers";

// Issues #276 and #529 - subject convalidations. Every tour runs against records seeded by
// tests/test_convalidation_tour.py and uses structural selectors (button names, CSS classes),
// so the logged-in user's language does not matter.

// Issue #657: the list puts the oldest request on top, so the test's own requests (course
// 2094-95) can fall past the first page wherever the database already holds others. Each tour
// looks them up by the registry number's course part; Enter searches the first field of the
// search view, the registration number, whatever the user's language.
const searchTestCourse = [
    {
        trigger: ".o_searchview_input",
        content: "Look for the test course's requests",
        run: "edit CONV-2094-95",
    },
    { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
];

// The Head of Studies reviews a request from Academic management > Convalidations: grants the
// subject, grades it and sends the resolution proposal to the Director.
registry.category("web_tour.tours").add("ems_convalidation_resolve", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The pending request is listed under the default filters",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='pending'].o_arrow_button_current",
            content: "The request opens as pending",
        },
        {
            // Issue #576: the student's IDALU, with a button to copy it into Esfera.
            trigger: ".o_form_view .o_field_widget[name='student_idalu']:contains('TEST') .o_clipboard_button",
            content: "The student's IDALU is shown, ready to copy",
        },
        {
            // Issue #657: and their identity document, the same way.
            trigger: ".o_form_view .o_field_widget[name='student_document_id']:contains('00000657T') .o_clipboard_button",
            content: "The student's document ID is shown, ready to copy",
        },
        {
            // Issue #657: the academic history, for whoever decides the subjects.
            trigger: ".o_form_view .o_notebook .nav-link[name='academic_history']",
            content: "Open the student's academic history",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='student_history_line_ids'] .o_data_row td[name='study_name']:contains('Previous Study (Convalidation)')",
            content: "What the student studied before is listed",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='subjects']",
            content: "Back to the subjects",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row button[name='action_open_grant']",
            content: "Convalidate the requested subject",
            run: "click",
        },
        {
            // Issue #580: convalidating asks for the grade, 5 by default.
            trigger: ".modal .o_field_widget[name='grade'] input:value(5)",
            content: "The dialog proposes the default 5",
        },
        {
            // Selection values are JSON-encoded in the <select>, hence the quotes.
            trigger: ".modal .o_field_widget[name='mode'] select",
            content: "Convalidate it without a grade...",
            run: 'select "without_grade"',
        },
        {
            trigger: ".modal .o_form_view:not(:has(.o_field_widget[name='grade']))",
            content: "...which hides the grade",
        },
        {
            // Issue #738: or with a fixed 5, which needs no grade either.
            trigger: ".modal .o_field_widget[name='mode'] select",
            content: "...or with a fixed 5...",
            run: 'select "fixed_five"',
        },
        {
            trigger: ".modal .o_form_view:not(:has(.o_field_widget[name='grade']))",
            content: "...which hides the grade too",
        },
        {
            trigger: ".modal .o_field_widget[name='mode'] select",
            content: "...or rather with the grade the previous studies hold",
            run: 'select "grade"',
        },
        {
            trigger: ".modal .o_field_widget[name='grade'] input",
            content: "Replace the default 5",
            run: "edit 8",
        },
        {
            trigger: ".modal footer button[name='action_grant']",
            content: "Convalidate",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='line_ids'] .o_data_row td[name='grade']:contains('8')",
            content: "The subject is convalidated with an 8",
        },
        ...clickAction("action_propose", "Send the proposal to the Director"),
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='direction'].o_arrow_button_current",
            content: "The request is now the Director's",
        },
        {
            trigger: ".o_notebook .nav-link[name='documents']",
            content: "Open the supporting documents page",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='attachment_ids'] .o_attachment",
            content: "The uploaded certificate is listed",
        },
    ],
});

// The Head of Studies files a request with the Ministry, and records its refusal once it answers:
// a refused subject needs its reason.
registry.category("web_tour.tours").add("ems_convalidation_ministry", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "Open the pending request",
            run: "click",
        },
        ...clickAction("action_send_to_ministry", "It has been filed with the Ministry"),
        {
            trigger: ".modal footer button.btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='ministry']",
            content: "The request waits for the Ministry",
        },
        {
            // Issue #657: on the Resolution tab, with the rest of the circuit's outcome.
            trigger: ".o_form_view .o_notebook .nav-link[name='resolution']",
            content: "Open the resolution tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='ministry_resolution']",
            content: "The Ministry's resolution can be attached",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='subjects']",
            content: "Back to the subjects",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row button[name='action_open_reject']",
            content: "The Ministry refused the subject",
            run: "click",
        },
        {
            // Issue #580: refusing asks for the reason, the most usual one preselected.
            trigger: ".modal .o_field_widget[name='reason_id'] input:not(:value(''))",
            content: "A reason comes preselected",
        },
        {
            trigger: ".modal .o_field_widget[name='details'] textarea",
            content: "Add the details",
            run: "edit Refused by the Ministry",
        },
        {
            trigger: ".modal footer button[name='action_reject']",
            content: "Reject",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='line_ids'] .o_data_row td[name='rejection_reason']:contains('Refused by the Ministry')",
            content: "The subject is refused with its reason",
        },
        ...clickAction("action_ministry_resolved", "Record the Ministry's resolution"),
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='in_progress']",
            content: "Straight to the secretariat, without the Director",
        },
    ],
});

// The Head of Studies asks the applicant for documents (issues #577 and #1080), drops one of them, and
// the request waits for the other until it arrives - here on paper.
registry.category("web_tour.tours").add("ems_convalidation_request_info", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "Open the pending request",
            run: "click",
        },
        ...clickAction("action_request_info", "Ask for documents"),
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td[name='reason_id']:contains('Usual tour document')",
            content: "The most usual document comes preselected",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td[name='details']",
            content: "Add its details",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_selected_row [name='details'] textarea",
            content: "Say what exactly is needed",
            run: "edit With the hours of each module",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_field_x2many_list_row_add a",
            content: "Add another document",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_selected_row [name='reason_id'] input",
            content: "Look it up",
            run: "edit Other tour document",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu .dropdown-item:contains('Other tour document')",
            content: "Pick it",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_selected_row [name='requires_verification'] input:checked",
            content: "The secretariat verifies this one, as the catalog says",
        },
        {
            trigger: ".modal footer button[name='action_send']",
            content: "Send it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='verification'].o_arrow_button_current",
            content: "The request waits for the secretariat",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='documents']",
            content: "Open what was asked for",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Other tour document') button[name='action_discard']",
            content: "The second document is no longer needed",
            run: "click",
        },
        {
            trigger: ".modal footer button.btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='documentation'].o_arrow_button_current",
            content: "Only the applicant's document is left",
        },
        ...clickAction("action_documentation_received", "It arrived on paper"),
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='pending'].o_arrow_button_current",
            content: "The request is back under review",
        },
    ],
});

// Issue #1080: the secretariat finds the request under its default filter, scans one original and says
// why the other one could not be verified.
registry.category("web_tour.tours").add("ems_convalidation_verify", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The request is listed for the secretariat",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='verification'].o_arrow_button_current",
            content: "It waits for the originals",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='documents']",
            content: "Open the supporting documents",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='attachment_ids'] .o_attachment",
            content: "The applicant's own files are listed apart",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Usual tour document') button[name='action_open_verification'].btn-primary",
            content: "The first original is right",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='attachment_ids'] input[type='file']:not(:visible)",
            content: "Upload its scan",
            run() {
                const transfer = new DataTransfer();
                transfer.items.add(new File(["%PDF-1.4 tour"], "scan.pdf", { type: "application/pdf" }));
                this.anchor.files = transfer.files;
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        {
            trigger: ".modal .o_field_widget[name='attachment_ids'] .o_attachment:contains('scan')",
            content: "It is uploaded",
        },
        {
            trigger: ".modal footer button[name='action_confirm']",
            content: "Save it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:has(td[name='state'] .text-bg-success) td[name='attachment_ids'] .o_ems_attachment:contains('scan.pdf')",
            content: "Verified, with its scan",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Other tour document') button[name='action_open_verification'].btn-primary",
            content: "The second one is not",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='result'] input[data-value='not_verified']",
            content: "It could not be verified",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='notes'] textarea",
            content: "Say why",
            run: "edit It is a photocopy",
        },
        {
            trigger: ".modal footer button[name='action_confirm']",
            content: "Save it, without any file",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row td[name='state'] .text-bg-danger",
            content: "It reads as not verified",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='pending'].o_arrow_button_current",
            content: "Nothing pending: the request is back under review",
        },
    ],
});

// ...and the Head of Studies is told, without being offered the secretariat's buttons.
registry.category("web_tour.tours").add("ems_convalidation_unverified", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_convalidation_unverified:contains('Other tour document'):contains('It is a photocopy')",
            content: "The document that could not be verified, and why",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='documents']",
            content: "Open the supporting documents",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids']:not(:has(button[name='action_open_verification']))",
            content: "Only the secretariat verifies",
        },
    ],
});

// The applicant sees which originals to take to the secretariat.
registry.category("web_tour.tours").add("ems_portal_convalidation_originals", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_convalidation_info_request:has(.o_ems_convalidation_asked_document:nth-child(2)) .o_ems_convalidation_take_original",
            content: "Both documents are listed, to be taken to the secretariat",
        },
    ],
});

// The Director turns the proposal into the official resolution.
registry.category("web_tour.tours").add("ems_convalidation_director_resolves", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The proposal is listed for the Director",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='direction'].o_arrow_button_current",
            content: "It is waiting for the Director",
        },
        {
            // Issue #657: the Director can still add comments before resolving...
            trigger: ".o_form_view .o_notebook .nav-link[name='resolution']",
            content: "Open the resolution tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='resolution_notes'] textarea",
            content: "Write a comment for the student",
            run: "edit Bring the original certificate",
        },
        ...clickAction("action_resolve", "Resolve it"),
        {
            trigger: ".modal footer button.btn-primary",
            content: "Confirm issuing the resolution",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='in_progress'].o_arrow_button_current",
            content: "The request goes on to the secretariat",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='resolution']",
            content: "Back on the resolution tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='resolution_pdf_link'] a[href^='/web/content/'][target='_blank']",
            content: "with the resolution PDF",
        },
        {
            // ...which the PDF prints, so they no longer change.
            trigger: ".o_form_view .o_field_widget[name='resolution_notes'].o_readonly_modifier:contains('Bring the original certificate'):not(:has(textarea))",
            content: "The resolution comments are frozen",
        },
    ],
});

// The Director sends the proposal back to the Head of Studies, saying why.
registry.category("web_tour.tours").add("ems_convalidation_director_returns", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "Open the proposal",
            run: "click",
        },
        ...clickAction("action_return", "Return it to the Head of Studies"),
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Say why",
            run: "edit Check the hours",
        },
        {
            trigger: ".modal footer button[name='action_return']",
            content: "Return it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='pending'].o_arrow_button_current",
            content: "The request is back under review",
        },
        {
            trigger: ".o_form_view .alert-warning .o_field_widget[name='return_reason']:contains('Check the hours')",
            content: "showing the Director's reason",
        },
    ],
});

// Issue #720: the staff cancel a request from its form saying why, and the reason stays on it.
registry.category("web_tour.tours").add("ems_convalidation_cancel", {
    test: true,
    steps: () => [
        ...clickAction("action_cancel", "Cancel the request"),
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "Say why",
            run: "edit Filed twice by mistake",
        },
        {
            trigger: ".modal footer button[name='action_cancel']",
            content: "Cancel it",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-secondary .o_field_widget[name='cancel_reason']:contains('Filed twice by mistake')",
            content: "The form shows why it was cancelled",
        },
    ],
});

// The secretariat registers the resolution in Esfera and completes the request.
registry.category("web_tour.tours").add("ems_convalidation_complete", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The resolved request is listed for the secretariat too",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='in_progress'].o_arrow_button_current",
            content: "It is waiting for the secretariat",
        },
        {
            // Issue #657: the secretariat, who keeps the academic history, sees it too.
            trigger: ".o_form_view .o_notebook .nav-link[name='academic_history']",
            content: "Open the student's academic history",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='student_history_line_ids'] .o_data_row td[name='study_name']:contains('Previous Study (Convalidation)')",
            content: "What the student studied before is listed",
        },
        ...clickAction("action_complete", "Complete it"),
        {
            trigger: ".modal footer button.btn-primary",
            content: "Confirm publishing the grades",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='completed'].o_arrow_button_current",
            content: "The request is completed",
        },
    ],
});

// The student form's stat button opens the student's requests.
registry.category("web_tour.tours").add("ems_convalidation_student_button", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .oe_stat_button[name='action_view_convalidations']",
            content: "Open the student's convalidations",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The student's request is listed",
        },
    ],
});

// A convalidated subject reads CV in the teacher's grade matrix...
registry.category("web_tour.tours").add("ems_convalidation_grade_matrix", {
    test: true,
    steps: () => [
        {
            trigger: ".o_grade_matrix tbody tr td.o_grade_matrix_final:contains('CV')",
            content: "The convalidated student's final grade reads CV",
        },
    ],
});

// ...and in the tutor's per-student view.
registry.category("web_tour.tours").add("ems_convalidation_grade_tutor_matrix", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        {
            trigger: ".o_grade_tutor tbody tr td.o_grade_matrix_final:contains('CV')",
            content: "The convalidated subject's final grade reads CV",
        },
    ],
});

// Convalidated without a grade (issue #580), both views read CV alone, as a passed subject.
const gradelessCvStep = (table) => ({
    trigger: `${table} tbody tr td.o_grade_matrix_final.o_grade_cell_pass:text(CV)`,
    content: "The subject convalidated without a grade reads CV alone, passed",
});

registry.category("web_tour.tours").add("ems_convalidation_grade_matrix_without_grade", {
    test: true,
    steps: () => [gradelessCvStep(".o_grade_matrix")],
});

registry.category("web_tour.tours").add("ems_convalidation_grade_tutor_matrix_without_grade", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        openEvaluation(),
        gradelessCvStep(".o_grade_tutor"),
    ],
});

// Issue #1079: only a subject with a work placement can leave it pending, and that asks for the grade
// of every learning outcome. The pencil at the end of the row opens the dialog again.
const EM_SUBJECT = ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('Test Subject One')";
const GRANT_MODE = ".modal .o_field_widget[name='mode'] select";
registry.category("web_tour.tours").add("ems_convalidation_em_pending", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='line_ids'] .o_data_row:contains('Test Subject Two') button[name='action_open_grant']",
            content: "Convalidate the subject without a work placement",
            run: "click",
        },
        {
            trigger: `${GRANT_MODE}:not(:has(option[value='"em_pending"']))`,
            content: "Leaving the placement pending is not offered",
        },
        { trigger: ".modal footer button.o_form_button_cancel, .modal footer button[special='cancel']", content: "Leave it", run: "click" },
        {
            trigger: `body:not(:has(.modal)) ${EM_SUBJECT} button[name='action_open_grant']`,
            content: "Convalidate the subject with one",
            run: "click",
        },
        { trigger: GRANT_MODE, content: "Leave the placement pending", run: 'select "em_pending"' },
        {
            trigger: ".modal .o_field_widget[name='outcome_line_ids'] .o_data_row:contains('RA1') td[name='grade']",
            content: "The learning outcomes are listed",
            run: "click",
        },
        { trigger: ".modal .o_field_widget[name='outcome_line_ids'] td[name='grade'] select", content: "Grade it", run: 'select "8"' },
        { trigger: ".modal .o_field_widget[name='centre_grade']:contains('8')", content: "The centre grade follows" },
        { trigger: ".modal footer button[name='action_grant']", content: "Convalidate", run: "click" },
        {
            trigger: `body:not(:has(.modal)) ${EM_SUBJECT}:has(td[name='centre_grade']:contains('8')) td[name='grade']:contains('PQ')`,
            content: "Its grade is pending qualification",
        },
        {
            trigger: `body:not(:has(.modal)) ${EM_SUBJECT} td[name='outcomes_summary']:contains('RA1:'):contains('8')`,
            content: "The grade of each outcome is on the request",
        },
        { trigger: `${EM_SUBJECT} button[name='action_open_grant'].fa-pencil, ${EM_SUBJECT} button[name='action_open_grant']:has(.fa-pencil)`, content: "Edit it", run: "click" },
        { trigger: ".modal .o_field_widget[name='centre_grade']:contains('8')", content: "The dialog starts from what was entered" },
        { trigger: ".modal footer button[name='action_grant']", content: "Keep it", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_form_view .o_form_saved", content: "Saved" },
    ],
});

// Until its placement is graded, the subject reads "PQ CV" in both grade views; graded and failed, it
// is no longer a passed one.
const emPendingStep = (table) => ({
    trigger: `${table} tbody tr td.o_grade_matrix_final:not(.o_grade_cell_pass):contains('PQ CV')`,
    content: "The final grade waits for the work placement",
});

// The learning outcomes read what the resolution says, and cannot be changed there.
const convalidatedOutcomeStep = (table) => ({
    trigger: `${table} tbody tr td.o_grade_cell_locked.o_grade_cell_pass:contains('8')`,
    content: "The convalidated outcome shows its grade",
});

registry.category("web_tour.tours").add("ems_convalidation_grade_matrix_em_pending", {
    test: true,
    steps: () => [emPendingStep(".o_grade_matrix"), convalidatedOutcomeStep(".o_grade_matrix")],
});

registry.category("web_tour.tours").add("ems_convalidation_grade_tutor_matrix_em_pending", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [openEvaluation(), emPendingStep(".o_grade_tutor"), convalidatedOutcomeStep(".o_grade_tutor")],
});

registry.category("web_tour.tours").add("ems_convalidation_grade_matrix_em_failed", {
    test: true,
    steps: () => [{
        trigger: ".o_grade_matrix tbody tr td.o_grade_matrix_final.o_grade_cell_fail:contains('4 CV')",
        content: "Failed because of the placement",
    }],
});

// The student's tutor grades it from the usual work placement screen.
registry.category("web_tour.tours").add("ems_convalidation_grade_placement", {
    test: true,
    url: "/odoo/action-ems.action_em_grading_wizard",
    steps: () => [
        { trigger: ".o_form_view .o_field_widget[name='group_id'] input", content: "Look for the group", run: "edit TCVL2TCV" },
        { trigger: ".o-autocomplete--dropdown-item:contains('TCVL2TCV')", content: "Pick it", run: "click" },
        {
            trigger: ".o_em_matrix tbody tr:contains('Convalidation') input[data-column='0']",
            content: "Grade the student's placement",
            run: "edit 7",
        },
        { trigger: ".o_form_statusbar button[name='action_apply']", content: "Apply changes", run: "click" },
        // The 7 just typed is already in the cell: only the notice tells it was applied. The grade is
        // then read again into the module's column, and the single cell is left empty.
        { trigger: ".o_notification:contains('graded')", content: "Applied" },
        { trigger: ".o_form_view .o_form_saved .o_em_matrix tbody tr input[data-column='1']:value(7)", content: "And read again" },
    ],
});

// Whether the documents are required, and that only the guidance for these grounds is shown.
function assertGuidance(basis, origin, required) {
    const input = document.querySelector(".o_ems_convalidation_new input[name='documents']");
    if (input.required !== required) {
        throw new Error(`Supporting documents should${required ? "" : " not"} be required`);
    }
    const shown = [...document.querySelectorAll(".o_ems_convalidation_new .o_ems_convalidation_guidance:not(.d-none)")];
    if (shown.length !== 1 || shown[0].dataset.basis !== basis || shown[0].dataset.origin !== origin) {
        throw new Error(`Only the guidance for ${basis}/${origin} should be shown`);
    }
}

// A portal student files a request.
registry.category("web_tour.tours").add("ems_portal_convalidation_submit", {
    test: true,
    url: "/my/convalidaciones",
    steps: () => [
        {
            // Tour triggers only match visible nodes, so the folded state is read off the toggle.
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_toggle.collapsed",
            content: "The new-request form starts folded; unfold it",
            run: "click",
        },
        {
            trigger: ".o_ems_convalidation_new #convalidation_new_body.show input[name='subject_ids']:first",
            content: "Mark the first subject",
            run: "click",
        },
        // Issue #644: they won't attend it until the resolution.
        {
            trigger: ".o_ems_convalidation_new select.o_ems_convalidation_attendance:first",
            content: "Choose not to attend it meanwhile",
            run: "select not_attend",
        },
        // Issue #579: where prior studies were passed decides whether documents are mandatory.
        {
            trigger: ".o_ems_convalidation_new select[name='basis']",
            content: "Prior studies",
            run: "selectByIndex 0",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_guidance[data-origin='']:not(.d-none)",
            content: "Until they say where, the guidance asks for it",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_origin:not(.d-none) select[name='prior_studies_origin']",
            content: "Prior studies ask where they were passed: at this centre",
            run: "selectByIndex 1",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_documents_optional:not(.d-none)",
            content: "Studies passed here need no documents",
            run: () => assertGuidance("prior_studies", "centre", false),
        },
        {
            trigger: ".o_ems_convalidation_new select[name='prior_studies_origin']",
            content: "At another centre",
            run: "selectByIndex 2",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_documents_required:not(.d-none)",
            content: "Studies passed elsewhere need their documents",
            run: () => assertGuidance("prior_studies", "elsewhere", true),
        },
        {
            trigger: ".o_ems_convalidation_new select[name='basis']",
            content: "Pick a professional certificate as the grounds",
            run: "selectByIndex 1",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_documents_required:not(.d-none)",
            content: "No question about where, and documents are required",
            run: () => {
                if (!document.querySelector(".o_ems_convalidation_new .o_ems_convalidation_origin").classList.contains("d-none")) {
                    throw new Error("Where the studies were passed is only asked for prior studies");
                }
                assertGuidance("certificate", undefined, true);
            },
        },
        {
            trigger: ".o_ems_convalidation_new input[name='documents']",
            content: "Attach a certificate",
            run() {
                const transfer = new DataTransfer();
                transfer.items.add(new File(["%PDF-1.4 tour"], "certificate.pdf", { type: "application/pdf" }));
                this.anchor.files = transfer.files;
            },
        },
        {
            trigger: ".o_ems_convalidation_new textarea[name='student_notes']",
            content: "Add a comment",
            run: "edit Passed in another cycle",
        },
        {
            trigger: ".o_ems_convalidation_new .o_ems_convalidation_attendance_notice input[name='attendance_notice_accepted']",
            content: "Accept the attendance notice",
            run: "click",
        },
        {
            trigger: ".o_ems_convalidation_new button[type='submit']",
            content: "Submit the request",
            run: "click",
            expectUnloadPage: true,
        },
        {
            trigger: ".o_ems_convalidation_submitted",
            content: "The confirmation is shown",
        },
        {
            trigger: ".o_ems_convalidation_request form[action^='/my/convalidaciones/cancel/']",
            content: "The new request is listed and can still be cancelled",
        },
        {
            // Issue #719: no resolution column until the secretariat registers it.
            trigger: ".o_ems_convalidation_request .o_ems_convalidation_pending_resolution",
            content: "Only the subjects are listed, with a note on when the resolution shows up",
            run() {
                const headers = this.anchor.closest(".o_ems_convalidation_request").querySelectorAll("thead th");
                if (headers.length !== 1) {
                    throw new Error(`Only the subject column expected before the resolution, got ${headers.length}`);
                }
            },
        },
        {
            trigger: ".o_ems_convalidation_reply textarea[name='message']",
            content: "Answer the request with more documentation",
            run: "edit Here is the certificate",
        },
        {
            trigger: ".o_ems_convalidation_reply input[name='documents']",
            content: "Attach it",
            run() {
                const transfer = new DataTransfer();
                transfer.items.add(new File(["%PDF-1.4 reply"], "reply.pdf", { type: "application/pdf" }));
                this.anchor.files = transfer.files;
            },
        },
        {
            trigger: ".o_ems_convalidation_reply button[type='submit']",
            content: "Send the answer",
            run: "click",
            expectUnloadPage: true,
        },
        {
            trigger: ".o_ems_convalidation_replied",
            content: "The answer is confirmed",
        },
    ],
});

// A teacher finds a subject convalidated during the running course in the academic history:
// the course's record is open already, marked as the current one.
// Opened straight from its URL: the history list starts grouped by course (the list itself is
// covered by year_record_tour.js).
registry.category("web_tour.tours").add("ems_convalidation_history_current_course", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .ribbon",
            content: "It is marked as the current course",
        },
        {
            trigger: ".o_form_view .alert-info",
            content: "and explains the rest of the subjects come when the course closes",
        },
        {
            trigger: ".o_form_view .o_data_row td[name='convalidation_number']:contains('CONV-')",
            content: "The convalidated subject carries its registration number",
        },
    ],
});

// Issue #610: the list opens on what waits for whoever is looking - for the secretariat, the
// resolved request, not the one the Head of Studies is still reviewing. Removing the default
// filter shows them all. Asserts on what the fixtures are called, never on the filter's label.
registry.category("web_tour.tours").add("ems_convalidation_default_filter", {
    test: true,
    url: "/odoo/action-ems.action_convalidation",
    steps: () => [
        {
            trigger: ".o_searchview .o_searchview_facet",
            content: "A filter is on by default",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Convalidation Student')",
            content: "The request waiting for the secretariat is listed",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row td[name='student_id']:contains('Still Under Review Student')))",
            content: "The one still under review is not",
        },
        {
            trigger: ".o_searchview .o_searchview_facet .o_facet_remove",
            content: "Remove the default filter",
            run: "click",
        },
        ...searchTestCourse,
        {
            trigger: ".o_list_view .o_data_row td[name='student_id']:contains('Still Under Review Student')",
            content: "Every request is there",
        },
        {
            // Issue #657: first come, first served - the oldest request on top.
            trigger: ".o_list_view .o_data_row:nth-child(1) td[name='student_id']:contains('Convalidation Student')",
            content: "The oldest request comes first",
        },
        {
            trigger: ".o_searchview .o_searchview_facet .o_facet_remove",
            content: "Clear the search",
            run: "click",
        },
        {
            // Issue #657: the identity document finds the student's requests from Student (the
            // search view's second field, hence its position in the suggestions).
            trigger: ".o_searchview_input",
            content: "Type the student's identity document",
            run: "edit 00000657T",
        },
        {
            trigger: ".o_searchview_autocomplete .o_menu_item:nth-child(2)",
            content: "Search it under Student",
            run: "click",
        },
        {
            trigger: ".o_list_view:has(.o_data_row td[name='student_id']:contains('Convalidation Student')):not(:has(.o_data_row td[name='student_id']:contains('Still Under Review Student')))",
            content: "Only that student's request is listed",
        },
    ],
});
