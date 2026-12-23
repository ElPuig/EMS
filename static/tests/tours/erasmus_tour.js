/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, CONFIG, ANSWERS, CONDUCT } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #683 - Erasmus+ calls and applications. Every tour runs against records seeded by
// tests/test_erasmus_tour.py and uses structural selectors (field names, CSS classes), so the
// logged-in user's language does not matter.

// Attaches a PDF to a file field, as choosing it in the browser's dialog does.
const attach = (input, name) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(["%PDF-1.4 tour"], name, { type: "application/pdf" }));
    input.files = transfer.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
};

// A student applies from the portal: opens the call, answers, uploads the required document and
// submits.
registry.category("web_tour.tours").add("ems_portal_erasmus_apply", {
    test: true,
    url: "/my/erasmus",
    steps: () => [
        {
            trigger: ".o_ems_erasmus_call a.o_ems_erasmus_apply",
            content: "The open call offers to apply",
            run: "click",
        },
        {
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_note > summary",
            content: "Issue #1066: the optional note is folded",
            run: "click",
        },
        {
            trigger: "form.o_ems_erasmus_form textarea[name='applicant_notes']",
            content: "Tell the Erasmus team anything else",
            run: "edit Summer",
        },
        {
            trigger: "form.o_ems_erasmus_form.o_ems_ep_js .o_ems_erasmus_submit:disabled",
            content: "Issue #1066: nothing to send yet, the required document is missing",
        },
        {
            // Issue #982: the certificate is only asked for once a level is chosen.
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_language label:has(input[value='none']:checked)",
            content: "No certificate asked for while the level is None",
            run() {
                const documents = document.querySelector(".o_ems_erasmus_language .o_ems_erasmus_language_documents");
                if (getComputedStyle(documents).display !== "none") {
                    throw new Error("The language certificate is offered before choosing a level");
                }
            },
        },
        {
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_language label:has(input[value='b2'])",
            content: "Declare a B2 certificate",
            run: "click",
        },
        {
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_language_documents .o_ems_erasmus_document input[type='file']:not(:visible)",
            content: "Attach the certificate, now asked for",
            run() {
                attach(this.anchor, "b2.pdf");
            },
        },
        {
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_document.o_ems_erasmus_required input[type='file']:not(:visible)",
            content: "Attach the required document",
            run() {
                attach(this.anchor, "cv.pdf");
            },
        },
        {
            trigger: "form.o_ems_erasmus_form .o_ems_erasmus_required .o_ems_ep_chosen:contains('cv.pdf')",
            content: "Its name is shown and it counts, without saving a draft",
            run() {
                if (document.querySelector(".o_ems_ep_done_count").textContent !== "1") {
                    throw new Error("The required document chosen is not counted");
                }
            },
        },
        {
            trigger: "body",
            content: "No sideways scroll, on a phone either",
            run() {
                // The portal's wrapper clips what overflows, so the page's own width says nothing:
                // look at where each element ends.
                const width = document.documentElement.clientWidth;
                const cut = [...document.querySelectorAll(".o_ems_portal_erasmus *")].filter((element) => {
                    const box = element.getBoundingClientRect();
                    return box.width > 1 && box.right > width + 1 && !element.closest(".o_ems_ep_art, .visually-hidden");
                });
                if (cut.length) {
                    throw new Error(`${cut.length} elements run past the ${width}px window, e.g. ${cut[0].outerHTML.slice(0, 200)}`);
                }
            },
        },
        {
            trigger: "form.o_ems_erasmus_form button[name='submit']:enabled",
            content: "Submit the application",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_submitted",
            content: "The application is confirmed as submitted",
        },
        {
            trigger: ".o_ems_erasmus_application.o_ems_erasmus_state_submitted",
            content: "It is listed as submitted",
        },
        {
            trigger: ".o_ems_erasmus_call .o_ems_erasmus_steps .o_ems_erasmus_step_current",
            content: "With the step bar of the application",
        },
    ],
});

// The Erasmus team reviews a submitted application from Erasmus+ > Applications: marks the
// document valid, records the requirements check and saves, then sends the document back to
// correct with a comment, and finally takes it back to valid (issue #978), which asks first.
const CV_ROW = ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Europass CV')";

registry.category("web_tour.tours").add("ems_erasmus_review", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_application",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The submitted application is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row button[name='action_mark_valid']",
            content: "Mark the uploaded document as valid",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row td[name='check_state'] .text-bg-success",
            content: "The document is complete (structural: the badge's colour, whatever the language)",
        },
        openFold(CONDUCT, "The conduct block"),
        {
            trigger: ".o_form_view .o_field_widget[name='course_strike_count']",
            content: "The conduct warnings of this course come from EMS",
        },
        // Issue #859: a Valid button next to the comment was clicked by mistake; since issue #978 it
        // is there again, to take the document back to valid, but it asks first.
        {
            trigger: `${CV_ROW} button[name='action_mark_needs_change']`,
            content: "Send the document back to correct",
            run: "click",
        },
        {
            trigger: `${CV_ROW}:has(td[name='check_state'] .text-bg-warning) td[name='review_comment']`,
            content: "Needs changes: write the comment",
            run: "click",
        },
        {
            trigger: `${CV_ROW}.o_selected_row td.o_ems_review_comment input[placeholder]`,
            content: "The comment has a placeholder",
            run: "edit Upload it in English",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        {
            trigger: `${CV_ROW} button[name='action_mark_valid']`,
            content: "Valid again, by mistake",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer .btn-secondary",
            content: "It asks first: cancel",
            run: "click",
        },
        {
            trigger: `body:not(:has(.modal)) ${CV_ROW} td[name='check_state'] .text-bg-warning`,
            content: "Still needs changes",
        },
        {
            trigger: `${CV_ROW} button[name='action_mark_valid']`,
            content: "Valid again, on purpose",
            run: "click",
        },
        {
            trigger: ".modal .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: `body:not(:has(.modal)) ${CV_ROW} td[name='check_state'] .text-bg-success`,
            content: "The document is valid again",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_calls", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Call')",
            content: "The call is listed",
            run: "click",
        },
        openFold(CONFIG, "The configuration"),
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] .o_data_row",
            content: "Its modalities are shown",
        },
        {
            trigger: ".o_form_view .o_notebook a[name='documents']",
            content: "Open the documents tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row",
            content: "Its documents are shown",
        },
    ],
});

// The Head of Studies reads the applications; the conduct check comes from EMS on its own.
registry.category("web_tour.tours").add("ems_erasmus_head_of_studies_reads", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_application",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The Head of Studies sees the application",
            run: "click",
        },
        openFold(CONDUCT, "The conduct block"),
        {
            trigger: ".o_form_view .o_field_widget[name='course_strike_count']",
            content: "The conduct warnings of this course are shown",
        },
        openFold(ANSWERS, "The application's details"),
        {
            trigger: ".o_form_view .o_field_widget[name='modality_id'] a.o_form_uri",
            content: "Everything is read-only for the Head of Studies",
        },
    ],
});

// The notice of the open call: the team sees how many people get it and sends it.
registry.category("web_tour.tours").add("ems_erasmus_call_announce", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Call')",
            content: "Open the call",
            run: "click",
        },
        ...clickAction("action_announce", "Notify who can apply"),
        {
            trigger: ".modal .o_field_widget[name='recipient_count']:contains('2')",
            content: "The wizard counts who can apply",
        },
        {
            trigger: ".modal .modal-footer button[name='action_send']",
            content: "Send the notice",
            run: "click",
        },
        openFold(CONFIG, "The configuration"),
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='announce_count']:contains('2')",
            content: "The call shows how many people got it",
        },
    ],
});

// Issue #974: the list's "Admit" admits the selected applications that are ready, with no
// requirements to tick by hand, and says how many it admitted.
registry.category("web_tour.tours").add("ems_erasmus_admit_bulk", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row .o_list_record_selector input",
            content: "Select the application",
            run: "click",
        },
        {
            trigger: ".o_cp_action_menus button:has(.fa-cog)",
            content: "Open the list's action menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .dropdown-item:contains('Admit')",
            content: "Admit the selection",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('Applications admitted: 1')",
            content: "EMS says how many it admitted",
        },
    ],
});
