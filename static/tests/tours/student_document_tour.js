/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "./actions_dropdown_helpers";

// Both tours run against a document/student seeded by the Python test (never a real
// production record). Split into two registered tours, run sequentially from Python
// (see test_student_document_tour.py) rather than navigating mid-tour, matching the
// established pattern in withdrawal_tour.js.

// The actual review workflow lives under Academic Management > Student Documents —
// the only place Approve/Reject/Reset actually live (the per-student "Documentation"
// tab, covered by the second tour below, is read-only).
registry.category("web_tour.tours").add("ems_student_document_review", {
    test: true,
    url: "/odoo/action-ems.action_student_document",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Student documents list loaded",
        },
        {
            trigger: ".o_searchview_input",
            content: "Search for the seeded pending document's student",
            run: "edit Tour Doc Student",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('DNI / NIE') .fa-check",
            content: "Approve the DNI document from the list",
            run: "click",
        },
        {
            // The list defaults to the "Pending" filter (action context
            // search_default_pending) — once approved, the row simply drops out of it.
            trigger: ".o_list_view:not(:has(.o_data_row:contains('DNI / NIE')))",
            content: "Approved document no longer shown under the default Pending filter",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('Medical card')",
            content: "Open the seeded pending medical card",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_pdf_viewer iframe.o_pdfview_iframe",
            content: "The PDF scan is shown in the form, no download needed",
        },
        {
            // Issue #338: the reviewer checks the number against the scan and corrects it.
            trigger: ".o_form_view .o_field_widget[name='doc_number'] input",
            content: "Correct the number the family typed",
            run: "edit CORR 7654321098",
        },
        ...clickAction("action_approve", "Approve it from the form's Actions dropdown"),
        {
            trigger: ".o_form_view .o_form_statusbar button[name='action_reset_to_pending']",
            content: "Approved: only Reset to pending is left",
        },
        {
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li.breadcrumb-item:first-child a",
            content: "Back to the list",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('Passport')",
            content: "Open the seeded pending Passport document",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_image img",
            content: "The photo of the passport is shown in the form",
        },
        {
            // action_reject() has no confirmation step of its own — a single click
            // immediately flips the status, so the reason must be filled in first
            // (the object-type button auto-saves the dirty field before calling it).
            trigger: ".o_form_view .o_field_widget[name='rejection_reason'] input",
            content: "Fill in a rejection reason",
            run: "edit Tour: illegible scan",
        },
        ...clickAction("action_reject", "Reject it from the form's Actions dropdown"),
        {
            // The only action left, so a plain header button rather than the dropdown.
            trigger: ".o_form_view .o_form_statusbar button[name='action_reset_to_pending']",
            content: "Reset-to-pending button now visible — confirms the status left 'pending'",
        },
    ],
});

// Read-only embed on the student's own form: confirm it renders the document (now
// rejected by the tour above) without crashing.
registry.category("web_tour.tours").add("ems_student_document_embed_view", {
    test: true,
    url: "/odoo/action-ems.action_student_kanban",
    steps: () => [
        {
            trigger: ".o_control_panel",
            content: "Educational Community loaded",
        },
        {
            trigger: ".o_switch_view.o_list",
            content: "Switch to list view",
            run: "click",
        },
        {
            trigger: ".o_searchview_input",
            content: "Search for the seeded student",
            run: "edit 0000 Tour Doc Student",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            trigger: ".o_list_view .o_data_row .o_data_cell:contains('Tour Doc Student')",
            content: "Open the seeded student",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='secretary']",
            content: "Open the Secretary tab, home of the documentation section",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Rejected')",
            content: "Documentation tab renders the rejected document without crashing",
        },
    ],
});

// Issue #717: the secretary's office adds a document the family sent by email from the student's
// own Documentation section. An IBAN needs no file upload, which a tour can't drive.
registry.category("web_tour.tours").add("ems_student_document_secretary_upload", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='secretary']",
            content: "Open the Secretary tab, home of the documentation section",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_field_x2many_list_row_add a",
            content: "Add a document",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='doc_type'] select",
            content: "Pick the IBAN type",
            run: "selectByLabel IBAN",
        },
        {
            trigger: ".modal .o_field_widget[name='doc_value'] input",
            content: "Fill in the IBAN",
            run: "edit ES9121000418450200051332",
        },
        {
            trigger: ".modal .o_field_widget[name='doc_value2'] input",
            content: "Fill in the account holder",
            run: "edit Tour Holder",
        },
        {
            trigger: ".modal .o_form_button_save",
            content: "Save the document",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "Dialog closed",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save the student",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Student saved",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Bank account (IBAN)'):contains('Approved')",
            content: "The document is approved on save, without going through review",
        },
    ],
});
