/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, CONFIG, APPLICATIONS, STAFF_SCORING } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { inputFiles } from "@web/../tests/utils";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #686 - the Erasmus+ staff call. Every tour runs against records seeded by
// tests/test_erasmus_staff_tour.py and uses structural selectors (field names, values, CSS
// classes), so the logged-in user's language does not matter.

// The 2026-11-04 review: a teacher applies to the staff call in the backend (never the portal):
// Staff calls, Apply (the application opens where it is written, in three steps, issues #802 and
// #1065), the identity document, Submit, and My applications.
// The tour's user writes in English (tests/test_erasmus_staff_tour.py), for the date fields.
const STAFF_CALL = "Test Erasmus Staff Call";

// Issue #810: a list whose last column (the "Hand in"/"PDF" buttons) spilled over its right edge.
function listFits(field) {
    return {
        trigger: `.o_form_view .o_field_widget[name='${field}'] .o_list_renderer`,
        content: "The whole list fits, its buttons included",
        run() {
            const renderer = document.querySelector(`.o_form_view .o_field_widget[name='${field}'] .o_list_renderer`);
            if (renderer.scrollWidth > renderer.clientWidth + 1) {
                throw new Error(`The ${field} list is wider than the form: ${renderer.scrollWidth} > ${renderer.clientWidth}`);
            }
        },
    };
}

// Issue #1065: the application in three steps, a page of its own.
const FORM = ".o_form_view.o_ems_staff_application_form";

/** What comes before the screen in the breadcrumb. */
function breadcrumbSteps(expected, content) {
    return {
        trigger: ".o_form_view:not(.o_ems_staff_application_form)",
        content,
        run() {
            const steps = [...document.querySelectorAll(".o_control_panel .o_breadcrumb .breadcrumb-item")];
            if (steps.length !== expected) {
                throw new Error(`${expected} steps expected in the breadcrumb: ${steps.map((step) => step.textContent)}`);
            }
        },
    };
}

/** Issue #1047: the deadline to apply shows its hour, not only its day. */
function closesWithItsHour(trigger) {
    return {
        trigger,
        content: "Until what time one can apply",
        run() {
            if (!/\d{1,2}:\d{2}/.test(this.anchor.textContent)) {
                throw new Error(`The closing date has no hour: ${this.anchor.textContent}`);
            }
        },
    };
}

registry.category("web_tour.tours").add("ems_erasmus_staff_backend_apply", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_staff_calls",
    steps: () => [
        closesWithItsHour(`.o_kanban_view .o_kanban_record:contains('${STAFF_CALL}') [name='date_close']`),
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${STAFF_CALL}')`,
            content: "The open staff call is listed",
            run: "click",
        },
        closesWithItsHour(".o_form_view .o_ems_path_now .o_field_widget[name='staff_now_text']"),
        {
            // Issue #1065: what one can apply for, and one button, in view and not in "Actions".
            trigger: ".o_form_view:has(.o_ems_staff_kinds .o_ems_staff_card + .o_ems_staff_card + .o_ems_staff_card):not(:has(.o_ems_actions_toggle)) .o_ems_path_now button[name='action_staff_apply']:only-of-type",
            content: "Apply",
            run: "click",
        },
        // Issues #802 and #1065: it opens where it is written, a page in three steps.
        {
            // Issue #810: every field shows its line and an example of what to write.
            trigger: `${FORM} .o_ems_rail_now[data-block='plan']`,
            content: "The first step is the plan",
        },
        {
            trigger: `${FORM}:has(.o_ems_staff_guide_plan):not(:has(.o_field_widget[name='declared_language_level'])) .o_field_widget[name='proposal_a'] textarea[placeholder*='Exemplo']`,
            content: "The empty form shows where and what to write, with nothing of the other steps",
        },
        {
            trigger: `${FORM} .o_field_widget[name='proposal_a'] textarea`,
            content: "Proposal A, in your own words",
            run: "edit Job shadowing at the Tour host school, in April",
        },
        {
            trigger: `${FORM} .o_field_widget[name='proposal_b'] textarea`,
            content: "Proposal B, the backup",
            run: "edit An English course in Malta, in July",
        },
        {
            trigger: `${FORM} button[name='action_go_about']:contains('Continue')`,
            content: "On to the second step",
            run: "click",
        },
        {
            trigger: `${FORM}:has(.o_ems_rail_now[data-block='about']):has(.o_ems_staff_guide_about) .o_field_widget[name='declared_never_staff_mobility'] input`,
            content: "No Erasmus+ mobility at the centre yet",
            run: "click",
        },
        {
            trigger: `${FORM} .o_field_widget[name='declared_centre_start_date'] input`,
            content: "At the centre since September 2015",
            run: "edit 09/17/2015",
        },
        {
            trigger: `${FORM} button[name='action_save']`,
            content: "Save and exit half way",
            run: "click",
        },
        breadcrumbSteps(2, "Staff calls and the call, not the form it was written in"),
        openFold("o_ems_fold_sent", "What they have written so far"),
        {
            trigger: ".o_form_view:not(.o_ems_staff_application_form) .o_field_widget[name='proposal_a']:contains('Tour host school')",
            content: "The answers are on the application",
        },
        openFold("o_ems_fold_documents", "Open the documents"),
        {
            // Issue #810: only what the applicant handed in and what is left to do, nothing of the
            // team's review before submitting.
            trigger: ".o_form_view .o_field_widget[name='document_ids'] table:has(th[data-name='current_attachment_ids']):has(td[name='todo_state']):not(:has(th[data-name='attachment_ids'])):not(:has(th[data-name='review_state'])):not(:has(th[data-name='review_comment']))",
            content: "The applicant's columns only",
        },
        listFits("document_ids"),
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Identity document') button[name='action_staff_upload']",
            content: "Hand in the identity document",
            run: "click",
        },
        {
            trigger: ".modal .o_form_view p.text-muted",
            content: "The dialog says which files it expects",
        },
        {
            trigger: ".modal .o_field_widget[name='attachment_ids']",
            content: "Attach the file",
            run: async () => {
                const file = new File(["%PDF-1.4 tour"], "id.pdf", { type: "application/pdf" });
                await inputFiles(".modal .o_field_widget[name='attachment_ids'] .o_input_file", [file]);
            },
        },
        {
            trigger: ".modal .o_field_widget[name='attachment_ids'] .o_attachment",
            content: "File attached",
        },
        {
            trigger: ".modal-footer button[name='action_confirm']",
            content: "Hand it in",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_staff_follow_form .o_field_widget[name='staff_documents_text']:contains('Nothing left')",
            content: "Nothing left to hand in",
        },
        openFold("o_ems_fold_documents", "The documents again"),
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='document_ids'] .o_data_row:contains('Identity document') .o_attachment",
            content: "The document has its file",
        },
        // Issue #786: while the application can be changed, filling in the form is the one action
        // (a plain button), and the form's last step submits it.
        {
            trigger: ".o_ems_staff_follow_form:not(:has(.o_form_statusbar)) .o_ems_path_now button[name='action_staff_edit'].o_ems_path_primary:only-child",
            content: "Continuing the form is the one action, in view",
            run: "click",
        },
        {
            trigger: `${FORM}:has(.o_field_widget[name='proposal_a'] textarea:value(Tour host school)) button[name='action_go_about']:contains('Continue')`,
            content: "It comes back as it was",
            run: "click",
        },
        {
            trigger: `${FORM} button[name='action_go_review']`,
            content: "On to the last step",
            run: "click",
        },
        {
            trigger: `${FORM}:has(.o_ems_rail_now[data-block='review']):not(:has(.o_ems_staff_missing)):not(:has(textarea)) .o_field_widget[name='proposal_b']:contains('Malta')`,
            content: "Everything to read before submitting, and nothing missing",
        },
        {
            // P03: both buttons, sending is the highlighted one.
            trigger: `${FORM}:has(button[name='action_save'].o_ems_staff_outlined) button[name='action_save_submit'].o_ems_staff_primary`,
            content: "Submit it",
            run: "click",
        },
        {
            trigger: ".modal:has(.modal-body:contains('Submit the application?')) .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_follow_form .o_ems_rail_past[data-block='application'] + .o_ems_rail_now[data-block='review']",
            content: "The application is submitted: the path goes on to its review",
        },
        breadcrumbSteps(2, "Back to the application, once in the breadcrumb"),
        {
            // P05, P08: once sent and still changeable, the same dialog says what it does now.
            trigger: ".o_ems_staff_follow_form .o_ems_path_now button[name='action_staff_edit']:contains('Modify the application')",
            content: "Modify the application, once submitted",
        },
        {
            trigger: ".o_form_view",
            content: "Go to My applications",
            run() {
                window.location.href = "/odoo/action-ems.action_erasmus_my_applications";
            },
        },
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${STAFF_CALL}')`,
            content: "It is listed under My applications",
        },
    ],
});

// A selected teacher who accepted the place sends their activity proposal from My mobilities.
registry.category("web_tour.tours").add("ems_erasmus_staff_backend_mobility", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_mobilities",
    steps: () => [
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${STAFF_CALL}')`,
            content: "The mobility is listed",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_follow_form:not(:has(.o_ems_actions_toggle)):has(.o_ems_rail_now[data-block='choosing']) .o_ems_staff_line button[name='action_staff_renounce']",
            content: "Issue #1065: the path on top, no Actions menu, and the place can be renounced",
        },
        {
            trigger: ".o_form_view .o_ems_fold_documents > summary",
            content: "Unfold the documents",
            run: "click",
        },
        {
            // Issue #810: only what the teacher hands in, in words; no empty columns of the team.
            trigger: ".o_form_view .o_field_widget[name='staff_record_summary']:contains('You have handed in 0 of')",
            content: "The record says what the teacher has handed in",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] table:has(td[name='todo_state']):not(:has(th[data-name='review_comment'])):not(:has(th[data-name='prepared_attachment_ids']))",
            content: "No empty team columns",
        },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_staff_propose'].o_ems_path_primary:only-child",
            content: "Send the activity proposal, the one thing to do now",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='proposal_activity'] select:has(option:checked:contains('E.g.'))",
            content: "The activity has an example too (issue #810), greyed like the others",
            run() {
                const select = document.querySelector(".modal .o_field_widget[name='proposal_activity'] select");
                const input = document.querySelector(".modal .o_field_widget[name='proposal_host'] input");
                const example = getComputedStyle(select).color;
                const placeholder = getComputedStyle(input, "::placeholder").color;
                if (example !== placeholder) {
                    throw new Error(`The activity's example is ${example}, not the examples' ${placeholder}`);
                }
            },
        },
        {
            trigger: ".modal .o_field_highlight .o_field_widget[name='proposal_host'] input[placeholder]",
            content: "The empty proposal shows where and what to write (issue #810)",
        },
        {
            // Selection values are JSON-encoded in the <select>, hence the quotes.
            trigger: ".modal .o_field_widget[name='proposal_activity'] select",
            content: "A structured course",
            run: 'select "course"',
        },
        {
            trigger: ".modal .o_field_widget[name='proposal_host'] input",
            content: "The course provider",
            run: "edit Tour Course Provider",
        },
        {
            trigger: ".modal .o_field_widget[name='proposal_date_start'] input",
            content: "From",
            run: "edit 07/05/2027",
        },
        {
            trigger: ".modal .o_field_widget[name='proposal_date_end'] input",
            content: "To",
            run: "edit 07/09/2027",
        },
        {
            trigger: ".modal .o_field_widget[name='leave_declaration'] input",
            content: "The responsible declaration",
            run: "click",
        },
        {
            trigger: ".modal-footer button[name='action_confirm']",
            content: "Send the proposal",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view:not(:has(button[name='action_staff_propose'])) .o_ems_fold_activity > summary:contains('Tour Course Provider')",
            content: "The proposal waits for the Direction",
            run() {
                window.location.href = "/odoo/action-ems.action_erasmus_my_applications";
            },
        },
        {
            trigger: `.o_kanban_view .o_kanban_record:contains('${STAFF_CALL}')`,
            content: "Open the application",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_follow_form .o_ems_path_now button[name='action_staff_open_mobility']",
            content: "Its mobility, in view",
        },
        openFold("o_ems_fold_result", "Its results"),
        {
            trigger: ".o_form_view .o_field_widget[name='resolution_line_ids'] .o_data_row button[name='action_staff_download']",
            content: "Each list can be downloaded",
        },
        listFits("resolution_line_ids"),
    ],
});

// Issue #1065: the place is accepted from the blue block, after the same question as ever.
registry.category("web_tour.tours").add("ems_erasmus_staff_backend_offer", {
    test: true,
    steps: () => [
        {
            trigger: ".o_ems_staff_follow_form:not(:has(.o_ems_actions_toggle)):has(.o_ems_rail_now[data-block='place']) .o_ems_path_now button[name='action_staff_renounce_offer']",
            content: "Renouncing is in view too, and asks in its dialog",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='reason']",
            content: "Its reason, optional",
        },
        {
            trigger: ".modal .modal-header .btn-close",
            content: "Not renouncing",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_ems_path_now button[name='action_staff_accept_offer'].o_ems_path_primary",
            content: "Accept the place",
            run: "click",
        },
        {
            trigger: ".modal:has(.modal-body:contains('Accept the place offered?')) .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_ems_staff_follow_form:has(.o_ems_rail_now[data-block='mobility']) .o_ems_path_now button[name='action_staff_open_mobility']",
            content: "On to the mobility",
        },
    ],
});

// Issue #810: the teacher reads their grant in their mobility: due, paid and still to receive.
registry.category("web_tour.tours").add("ems_erasmus_staff_grant", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_fold_grant > summary:contains('1,000.00')",
            content: "The grant, folded, with what the teacher receives",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_inner_group .o_field_widget[name='grant_net']:contains('1,000.00')",
            content: "What the teacher is due",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='grant_to_receive']:contains('1,000.00')",
            content: "Nothing paid yet: all of it still to receive",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='payment_ids'])):not(:has(.o_field_widget[name='provision_ids']))",
            content: "Neither the payments nor the invoices' shares",
        },
    ],
});

// Issue #810: a staff call's resolution, as the Erasmus team prepares it: no modality column (the
// staff have none since #772), and the score header is not cut.
registry.category("web_tour.tours").add("ems_erasmus_staff_resolution", {
    test: true,
    steps: () => [
        openFold("o_ems_fold_selected", "The selected"),
        {
            trigger: ".o_form_view .o_field_widget[name='selected_line_ids'] table:has(th[data-name='score_total']):not(:has(th[data-name='modality_id'])) .o_data_row",
            content: "The staff resolution lists ranks, people and scores, without modalities",
        },
        listFits("selected_line_ids"),
    ],
});

// A panel member (a plain teacher) rates a mobility plan from Erasmus+ > My plan ratings.
const PLAN_FORM = ".o_ems_plan_rating_form";
const answer = (name, points, content) => ({
    trigger: `${PLAN_FORM} .o_field_widget[name='${name}'] .o_radio_item:has(input[data-value='${points}']) label`,
    content,
    run: "click",
});

registry.category("web_tour.tours").add("ems_erasmus_my_plan_rating", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_plan_ratings",
    steps: () => [
        {
            trigger: ".o_ems_erasmus_scores .o_ems_scores_line:contains('Erasmus Staff 1')",
            content: "The plan to rate is listed",
            run: "click",
        },
        {
            // Issue #810: each text at full width under its title, not squeezed into a label column.
            trigger: ".o_form_view div[name='plan']:not(.o_inner_group) .o_field_widget[name='plan_proposal_b']:contains('Test proposal B')",
            content: "The mobility plan is on screen",
        },
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='score_summary']:contains('Three answers left')`,
            content: "Nothing answered yet, which is not a 0",
        },
        answer("concreteness", "1", "Concreteness: 1"),
        answer("relevance", "0.5", "Relevance to the job: 0.5"),
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='score_summary']:contains('1.5 of 2.5 points. 1 answer left.')`,
            content: "The points add up before saving, and one answer is left",
        },
        answer("activity_kind", "0.5", "Activity of proposal A: a job shadowing, 0.5"),
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='score_summary']:contains('2 of 2.5 points')`,
            content: "The rating adds up",
        },
        {
            trigger: `${PLAN_FORM}:not(:has(button[name='action_submit'])) button[name='action_submit_next']`,
            content: "One button: submit the rating and go to the next plan",
            run: "click",
        },
        {
            trigger: `${PLAN_FORM} h1:contains('Erasmus Staff 2')`,
            content: "The next plan opens",
        },
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='header_line']:contains('1 of 2 done')`,
            content: "One of the two is done",
        },
        {
            trigger: ".o_control_panel .o_breadcrumb:contains('Plans to rate'):not(:contains('Erasmus Staff 1'))",
            content: "The way back is the list, not the plan just rated",
        },
        {
            trigger: ".o_control_panel .o_pager_value:contains('2')",
            content: "The pager follows",
        },
        answer("concreteness", "0.5", "Concreteness: 0.5"),
        answer("relevance", "0.5", "Relevance: 0.5"),
        answer("activity_kind", "0", "A course: 0"),
        {
            trigger: `${PLAN_FORM} button[name='action_submit_next']`,
            content: "Submit the last one",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_scores:contains('All done')",
            content: "None left: the list says so",
        },
        {
            trigger: ".o_ems_erasmus_scores .o_ems_scores_line:contains('Erasmus Staff 1')",
            content: "Open a submitted one",
            run: "click",
        },
        {
            trigger: `${PLAN_FORM}:not(:has(button[name='action_submit_next'])) .o_field_widget[name='score_summary']:contains('Submitted.')`,
            content: "It is submitted and has no button to submit",
        },
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='concreteness'] input[data-value='1']:disabled`,
            content: "Its answers cannot change unless it is reopened",
        },
    ],
});

// The Erasmus team records the staff criteria and a merit on the application's Scoring tab.
registry.category("web_tour.tours").add("ems_erasmus_staff_scoring", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_application",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Staff 1')",
            content: "The admitted staff application is listed",
            run: "click",
        },
        openFold(STAFF_SCORING, "Open the staff scoring tab"),
        {
            // Selection values are JSON-encoded in the <select>, hence the quotes.
            trigger: ".o_form_view .o_field_widget[name='first_mobility'] select",
            content: "Not their first mobility, although EMS says it is",
            run: 'select "no"',
        },
        {
            trigger: ".o_form_view details.o_ems_fold_staff_scoring .o_field_widget[name='language_level'] select",
            content: "C1 certificate",
            run: 'select "c1"',
        },
        {
            trigger: ".o_form_view .o_field_widget[name='seniority'] select",
            content: "Seniority: 2 to 5 years",
            run: 'select "y2"',
        },
        {
            trigger: ".o_form_view .o_field_widget[name='merit_ids'] .o_field_x2many_list_row_add a",
            content: "Add a merit",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='merit_ids'] .o_data_row .o_field_widget[name='kind'] select",
            content: "A project coordination",
            run: 'select "project_coordination"',
        },
        {
            trigger: ".o_form_view .o_field_widget[name='merit_ids'] .o_data_row .o_field_widget[name='name'] input",
            content: "Its title",
            run: "edit Tour project",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='merits_checked'] input",
            content: "Every merit is recorded",
            run: "click",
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
    ],
});

// The Erasmus team opens the staff call: its panel, sends the plans to the panel and opens the
// ranking.
registry.category("web_tour.tours").add("ems_erasmus_staff_call", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Staff Call')",
            content: "The staff call is listed",
            run: "click",
        },
        openFold(CONFIG, "The configuration"),
        {
            trigger: ".o_form_view .o_notebook a[name='panel']",
            content: "Open the panel tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='panel_ids'] .o_data_row",
            content: "The panel is listed",
        },
        ...clickAction("action_send_to_panel", "Send the plans to the panel"),
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view button[name='action_view_ranking']",
            content: "Open the ranking",
            run: "click",
        },
        {
            trigger: ".o_switch_view.o_list",
            content: "The full list",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='score_plan']",
            content: "The staff ranking lists the staff criteria",
        },
    ],
});

// The team's Plan ratings screen opens, list and form.
registry.category("web_tour.tours").add("ems_erasmus_plan_ratings", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_plan_rating",
    steps: () => [
        {
            trigger: ".o_list_view .o_group_header:contains('Erasmus Staff 1')",
            content: "One row per applicant",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Staff 1')",
            content: "The ratings are listed",
            run: "click",
        },
        {
            trigger: `${PLAN_FORM}:not(:has(button[name='action_submit_next'])) button[name='action_submit']`,
            content: "Somebody else's rating: the team submits it, without going on to the next one",
        },
        openFold("o_ems_fold_record", "The rating's details"),
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='panel_member_id']`,
            content: "Who rates it",
        },
        {
            trigger: `${PLAN_FORM} .o_field_widget[name='abstention_reason'] textarea`,
            content: "The team records an abstention",
            run: "edit Relative of the applicant",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: `${PLAN_FORM}:not(:has(button[name='action_submit'])) .o_field_widget[name='score_summary']:contains('Abstention')`,
            content: "It says so and has nothing to submit",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// A staff call's applications leave out the students' Study and Shift columns.
registry.category("web_tour.tours").add("ems_erasmus_staff_application_columns", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view .oe_stat_button[name='action_view_applications']",
            content: "Open the call's applications",
            run: "click",
        },
        {
            trigger: ".o_ems_erasmus_applications",
            content: "The calm view opens first: go to the full list",
        },
        {
            trigger: ".o_cp_switch_buttons button.o_list",
            run: "click",
        },
        {
            trigger: ".o_list_view thead:has(th[data-name='project_id']):not(:has(th[data-name='study_id'], th[data-name='shift']))",
            content: "No Study or Shift column in a staff call",
        },
    ],
});
