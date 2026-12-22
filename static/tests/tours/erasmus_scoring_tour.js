/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #684 - Erasmus+ scoring and interviews. Every tour runs against records seeded by
// tests/test_erasmus_scoring_tour.py and uses structural selectors (field names, values), so the
// logged-in user's language does not matter.

const GENERAL = ["motivation", "maturity", "difficulties", "money_management"];
const RUBRIC = [...GENERAL, "comprehension", "fluency", "accuracy"];

// A plain teacher scores the interview assigned to them from Erasmus+ > My evaluations.
registry.category("web_tour.tours").add("ems_erasmus_my_evaluation", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Erasmus Test Student')",
            content: "The assigned interview is listed",
            run: "click",
        },
        // Issue #970: the same questions in every interview, the descriptors only in the "?".
        ...GENERAL.map((name) => ({
            trigger: `.o_form_view .o_inner_group div[name='${name}_question'] strong`,
            content: `The question of ${name} is shown above its options`,
        })),
        {
            trigger: ".o_form_view .o_inner_group div[name='english_questions'] li:nth-child(3)",
            content: "The three English questions are shown once, above the English part",
            run() {
                if (document.querySelector(".o_form_view .o_ems_erasmus_rubric")) {
                    throw new Error("The rubric descriptors are still written under the criteria");
                }
                const options = document.querySelectorAll(".o_form_view .o_field_widget[name='motivation'] input");
                if (options.length !== 4) {
                    throw new Error(`Motivation offers ${options.length} options instead of 4`);
                }
            },
        },
        ...RUBRIC.map((name) => ({
            trigger: `.o_form_view .o_field_widget[name='${name}'] input[data-value='3']`,
            content: `Score ${name}`,
            run: "click",
        })),
        {
            trigger: ".o_form_view .o_field_widget[name='english_score']:contains('9')",
            content: "The English part adds up",
        },
        ...clickAction("action_submit", "Submit the interview"),
        {
            trigger: ".o_form_view .o_statusbar_status button[data-value='submitted'].o_arrow_button_current",
            content: "The interview is submitted",
        },
    ],
});

// The Erasmus team records the manual criteria on the Scoring tab, then opens the interviews.
registry.category("web_tour.tours").add("ems_erasmus_scoring", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_application",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The admitted application is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_notebook a[name='scoring']",
            content: "Open the scoring tab",
            run: "click",
        },
        {
            // Issue #945: no average in EMS, so the certificate's is offered, empty (not "0.00").
            trigger: ".o_form_view .o_field_widget[name='grade_average_certificate'] input",
            content: "The certificate average is empty while not entered",
            run() {
                if (this.anchor.value !== "") {
                    throw new Error(`The certificate average shows "${this.anchor.value}" instead of nothing`);
                }
            },
        },
        {
            // Issue #968: the record average is pending, so it is empty too (not "0.00").
            // An empty field has no size, so the step anchors on the tab's average group.
            trigger: ".o_form_view .o_inner_group:has(.o_field_widget[name='grade_average_certificate'])",
            content: "The pending record average is empty",
            run() {
                const text = this.anchor.querySelector(".o_field_widget[name='grade_average']").textContent.trim();
                if (text !== "") {
                    throw new Error(`The pending record average shows "${text}"`);
                }
            },
        },
        {
            trigger: ".o_form_view .o_field_widget[name='grade_average_certificate'] input",
            content: "Enter the certificate average",
            run: "edit 7.5",
        },
        {
            // Issue #982: what EMS records say, worked out at closing, next to the team's correction.
            trigger: ".o_form_view .o_field_widget[name='first_mobility_ems'] span:not(:empty)",
            content: "First mobility worked out from EMS records",
            run() {
                const correction = document.querySelector(".o_form_view .o_field_widget[name='first_mobility'] select");
                if (correction.value !== "false") {
                    throw new Error(`The team's correction is already set: ${correction.value}`);
                }
            },
        },
        {
            // Selection values are JSON-encoded in the <select>, hence the quotes.
            trigger: ".o_form_view .o_field_widget[name='language_level'] select",
            content: "B2 certificate",
            run: 'select "b2"',
        },
        {
            trigger: ".o_form_view .o_field_widget[name='fewer_opportunities_check'] select",
            content: "Fewer opportunities not accredited",
            run: 'select "no"',
        },
        {
            trigger: ".o_form_view .o_field_widget[name='first_mobility'] select",
            content: "First mobility",
            run: 'select "yes"',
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
            trigger: ".o_form_view .o_notebook a[name='interview']",
            content: "Open the interview tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='interview_ids'] .o_data_row td[name='evaluator_id']",
            content: "The assigned evaluator is listed",
        },
        {
            // Issue #968: an interview still to score shows no parts (not 0 and 0).
            trigger: ".o_form_view .o_field_widget[name='interview_ids'] .o_data_row td[name='english_score']",
            content: "The parts of an interview still to score are empty",
            run() {
                const row = this.anchor.closest(".o_data_row");
                for (const name of ["general_score", "english_score"]) {
                    const text = row.querySelector(`td[name='${name}']`).textContent.trim();
                    if (text !== "") {
                        throw new Error(`${name} shows "${text}" before the evaluator submits`);
                    }
                }
            },
        },
    ],
});

// The ranking of a closed call and the team's list of interviews open.
registry.category("web_tour.tours").add("ems_erasmus_ranking", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_ranking",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The admitted application is in the ranking",
        },
        {
            trigger: ".o_list_view .o_data_row td[name='score_total']",
            content: "Its total is shown",
        },
    ],
});

// The Erasmus team's list of every interview, and one of them.
registry.category("web_tour.tours").add("ems_erasmus_ranking_interviews", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_interview",
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td[name='partner_id']:contains('Erasmus Test Student')",
            content: "The interview is listed",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='motivation']",
            content: "Its rubric is shown",
        },
    ],
});

// Issue #945: the Erasmus team recomputes the record average of a closed call from its Actions.
registry.category("web_tour.tours").add("ems_erasmus_recompute_average", {
    test: true,
    steps: () => [
        ...clickAction("action_recompute_grade_average", "Recompute the record average"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Mark the form as it is before the reload",
            run() {
                document.querySelector(".o_form_view").dataset.emsBefore = "1";
            },
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view:not([data-ems-before]) details.o_ems_call_history > summary",
            content: "The form has reloaded: its history",
            run: "click",
        },
        {
            trigger: ".o-mail-Message-body li:contains('Erasmus Test Student')",
            content: "The history lists the average that changed",
        },
    ],
});

// A students' call's applications show each student's study and shift, and can be grouped by them.
registry.category("web_tour.tours").add("ems_erasmus_application_study_shift", {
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
            trigger: ".o_list_view thead th[data-name='study_id'] ~ th[data-name='shift']",
            content: "The Study and Shift columns are shown",
        },
        {
            trigger: ".o_list_view .o_data_row:has(td[name='study_id']:contains('Test TERA Study')) td[name='shift']:not(:empty)",
            content: "The student's study and shift come from their main group",
        },
        {
            trigger: ".o_searchview_dropdown_toggler",
            content: "Open the search options",
            run: "click",
        },
        {
            trigger: ".o_group_by_menu .o-dropdown-item:contains('Study')",
            content: "Group by study",
            run: "click",
        },
        {
            trigger: ".o_searchview_facet:contains('Study')",
            content: "Grouped by study",
        },
    ],
});

// The Erasmus team schedules the interviews from the call: the applicants are a list in the
// order the slots follow, with a handle to drag them (2026-12-10).
registry.category("web_tour.tours").add("ems_erasmus_schedule_interviews", {
    test: true,
    steps: () => [
        ...clickAction("action_schedule_interviews", "Open the interview schedule"),
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row:has(.o_row_handle) td[name='application_id']:contains('Erasmus Test Student')",
            content: "The admitted applicant is in the list, with a handle to reorder it",
        },
        {
            trigger: ".modal .o_field_widget[name='place'] input",
            content: "Place",
            run: "edit Room 12",
        },
        {
            // Same day and month, so the date reads the same in every language's format.
            trigger: ".modal .o_field_widget[name='date_start'] input",
            content: "First interview",
            run: "edit 12/12/2099 10:00",
        },
        {
            trigger: ".modal .o_field_widget[name='duration'] input",
            content: "Minutes per interview",
            run: "edit 15",
        },
        {
            trigger: ".modal .o_field_widget[name='send_call'] input",
            content: "No interview call in this test",
            run: "click",
        },
        {
            trigger: ".modal footer button[name='action_confirm']",
            content: "Schedule",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog closes",
        },
    ],
});

// Issue #969: scheduling warns when a slot ends after the call's interview/evaluation deadline
// (the fixture moved it to yesterday), without stopping it.
registry.category("web_tour.tours").add("ems_erasmus_schedule_deadline_warning", {
    test: true,
    steps: () => [
        ...clickAction("action_schedule_interviews", "Schedule the interviews"),
        {
            trigger: ".modal .o_field_widget[name='date_start'] input",
            content: "Set the first interview",
            run: "edit 01/15/2030 10:00:00",
        },
        {
            trigger: ".modal .o_field_widget[name='duration'] input",
            content: "Leave the date field so the warning is computed",
            run: "click",
        },
        {
            trigger: ".modal .alert-warning .o_field_widget[name='deadline_warning']:contains('Erasmus Test Student')",
            content: "The applicant whose slot ends after the deadline is named",
        },
        {
            trigger: ".modal .modal-footer button[name='action_confirm']",
            content: "Scheduling is still offered: a warning, not a block",
        },
        {
            trigger: ".modal .modal-footer button.btn-secondary",
            content: "Close the dialog",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The dialog is closed",
        },
    ],
});
