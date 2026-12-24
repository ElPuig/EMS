/** @odoo-module **/

import { ConnectionLostError } from "@web/core/network/rpc";
import { ORM } from "@web/core/orm_service";
import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS, SCORING } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Issue #684 - Erasmus+ scoring and interviews. Every tour runs against records seeded by
// tests/test_erasmus_scoring_tour.py and uses structural selectors (field names, values), so the
// logged-in user's language does not matter.

const RUBRIC = ["motivation", "maturity", "difficulties", "money_management", "comprehension", "fluency", "accuracy"];

const INTERVIEW = ".o_form_view .o_ems_interview_scoring";
const score = (name, value) => `${INTERVIEW} .o_ems_criterion[data-criterion='${name}'] .o_ems_score[data-score='${value}']`;
const tap = (name, value) => ({ trigger: score(name, value), content: `Score ${name} ${value}`, run: "click" });
const chosen = (name, value) => ({ trigger: `${score(name, value)}.o_ems_score_on`, content: `${name} is ${value}` });
const SAVED = { trigger: `${INTERVIEW} .o_ems_save_saved`, content: "Saved" };
const openStudent = (student) => ({
    trigger: `.o_ems_erasmus_scores .o_ems_scores_line:contains('${student}')`,
    content: "Open the interview",
    run: "click",
});

// A plain teacher scores the interview assigned to them from Erasmus+ > My evaluations: the whole
// rubric, a review, and the next student (issues #684, #970 and #1065).
registry.category("web_tour.tours").add("ems_erasmus_my_evaluation", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => [
        openStudent("Erasmus Test Student"),
        {
            trigger: ".o_form_view details.o_ems_call_history:not([open])",
            content: "The history is folded, and its chatter with it",
            run() {
                const chatter = document.querySelector(".o_form_view .o-mail-ChatterContainer");
                if (!chatter || getComputedStyle(chatter).display !== "none") {
                    throw new Error("The chatter shows with the history folded");
                }
                if (document.querySelector(".o_form_view .o_statusbar_status")) {
                    throw new Error("A status bar is still shown");
                }
            },
        },
        { trigger: `${INTERVIEW} .o_ems_interview_state` },
        {
            trigger: `${INTERVIEW} .o_ems_interview_help .o_ems_interview_question`,
            content: "The question of the first criterion, its descriptors, and nothing looks like a 0",
            run() {
                const help = document.querySelector(".o_ems_interview_help");
                if (help.querySelectorAll(".o_ems_interview_levels li").length !== 3) {
                    throw new Error("The three level descriptors are not listed");
                }
                if (document.querySelector(".o_ems_score_on")) {
                    throw new Error("A criterion not scored shows a score");
                }
                if (document.querySelectorAll(".o_ems_criterion small").length !== 7) {
                    throw new Error("The seven criteria are not marked as not scored");
                }
                for (const button of document.querySelectorAll(".o_ems_score")) {
                    if (button.getBoundingClientRect().height < 44) {
                        throw new Error("A score button is under 44 px");
                    }
                }
            },
        },
        {
            trigger: `${INTERVIEW} .o_ems_criterion[data-criterion='comprehension'] .o_ems_criterion_name`,
            content: "An English criterion",
            run: "click",
        },
        {
            trigger: ".o_ems_interview_help ol.o_ems_interview_question li:nth-child(3)",
            content: "The three English questions",
        },
        // Incomplete: the review says what is missing and cannot submit.
        tap("motivation", 3),
        SAVED,
        { trigger: `${INTERVIEW} .o_ems_interview_submit`, run: "click" },
        { trigger: ".modal .o_ems_review_warning" },
        { trigger: ".modal .o_ems_review_submit:disabled", content: "Incomplete cannot be submitted" },
        { trigger: ".modal .o_ems_review_back", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        ...RUBRIC.map((name) => tap(name, 3)),
        {
            trigger: `${INTERVIEW} [data-part='english'] h2:contains('9')`,
            content: "The English part adds up",
        },
        { trigger: `${INTERVIEW} .o_ems_interview_overall strong:contains('21')` },
        SAVED,
        { trigger: `${INTERVIEW} .o_ems_interview_submit`, run: "click" },
        { trigger: ".modal .o_ems_review_total:contains('21')", content: "The review shows the total" },
        { trigger: ".modal .o_ems_review_submit:enabled", content: "Submit", run: "click" },
        {
            trigger: `${INTERVIEW} h1:contains('Erasmus Next Student')`,
            content: "The next student opens",
        },
    ],
});

// Issue #1065: 3 then 5 quickly ends as 5; a save with the connection cut is announced, kept on
// screen and retried.
registry.category("web_tour.tours").add("ems_erasmus_interview_saving", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => {
        let original;
        return [
            openStudent("Erasmus Test Student"),
            {
                trigger: score("motivation", 3),
                content: "3 then 5 at once",
                run() {
                    this.anchor.click();
                    document.querySelector(score("motivation", 5)).click();
                },
            },
            chosen("motivation", 5),
            SAVED,
            {
                trigger: score("maturity", 1),
                content: "Cut the connection",
                run() {
                    original = ORM.prototype.write;
                    ORM.prototype.write = () => Promise.reject(new ConnectionLostError("/web/dataset/call_kw"));
                    this.anchor.click();
                },
            },
            { trigger: `${INTERVIEW} .o_ems_save_offline`, content: "It says it is not saved" },
            chosen("maturity", 1),
            { trigger: `${INTERVIEW} .o_ems_interview_submit`, run: "click" },
            {
                trigger: ".o_notification:has(.bg-danger), .o_notification.border-danger",
                content: "Submitting is refused while a score is unsaved",
            },
            tap("maturity", 3),
            {
                trigger: `${INTERVIEW} .o_ems_save_offline`,
                content: "The connection is back",
                run() {
                    ORM.prototype.write = original;
                },
            },
            SAVED,
            chosen("maturity", 3),
            // Leaving and coming back.
            { trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li.o_back_button a", run: "click" },
            openStudent("Erasmus Test Student"),
            chosen("motivation", 5),
            chosen("maturity", 3),
        ];
    },
});

const BACK = { trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li.o_back_button a", content: "Leave", run: "click" };
const CLOCK = `${INTERVIEW} .o_ems_interview_clock`;

// Issue #1065: the 15 minutes only inform. The page's clock is moved forward instead of waiting.
registry.category("web_tour.tours").add("ems_erasmus_interview_timer", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => {
        const now = performance.now.bind(performance);
        let ahead = 0;
        let paused;
        const forward = (minutes) => () => {
            ahead += minutes * 60000;
        };
        return [
            openStudent("Erasmus Test Student"),
            {
                trigger: `${CLOCK}:contains('15:00')`,
                content: "Fifteen minutes, stopped",
                run() {
                    performance.now = () => now() + ahead;
                },
            },
            { trigger: `${INTERVIEW} .o_ems_timer_start`, content: "Start", run: "click" },
            { trigger: `${INTERVIEW}:has(.o_ems_timer_pause) .o_ems_interview_clock:contains('14:5')`, run: forward(5) },
            {
                trigger: `${CLOCK}:contains('09:5')`,
                content: "Ten minutes left: no notice yet",
                run() {
                    if (document.querySelector(".o_ems_timer_notice").textContent.trim()) {
                        throw new Error("The timer warns with ten minutes left");
                    }
                },
            },
            { trigger: `${INTERVIEW} .o_ems_timer_pause`, content: "Pause", run: "click" },
            {
                trigger: `${INTERVIEW}:has(.o_ems_timer_start) .o_ems_interview_clock`,
                content: "Paused, the time that goes by does not count",
                async run() {
                    paused = this.anchor.textContent;
                    ahead += 60000;
                    await new Promise((resolve) => setTimeout(resolve, 1200));
                    if (this.anchor.textContent !== paused) {
                        throw new Error(`The paused timer went from ${paused} to ${this.anchor.textContent}`);
                    }
                },
            },
            { trigger: `${INTERVIEW} .o_ems_timer_start`, content: "Go on", run: "click" },
            { trigger: `${CLOCK}:contains('09:')`, content: "From where it was", run: forward(8) },
            { trigger: `${INTERVIEW} .o_ems_timer_notice:contains('Two minutes or less left')`, run: forward(3) },
            { trigger: `${INTERVIEW} .o_ems_timer_notice:contains('Time is up')` },
            { trigger: `${CLOCK}:contains('00:00')`, content: "It stops at zero" },
            tap("motivation", 3),
            { ...SAVED, content: "With no time left it can still be scored" },
            {
                trigger: `${INTERVIEW} .o_ems_interview_submit`,
                content: "And nothing was submitted",
                run() {
                    delete performance.now;
                },
            },
            BACK,
            { trigger: ".o_ems_erasmus_scores .o_ems_scores_line" },
        ];
    },
});

// Issue #1065: leaving with a score that could not be saved asks first; left anyway, EMS goes on trying.
registry.category("web_tour.tours").add("ems_erasmus_interview_leaving", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => {
        const original = ORM.prototype.write;
        return [
            openStudent("Erasmus Test Student"),
            {
                trigger: score("motivation", 3),
                content: "Cut the connection and score",
                run() {
                    ORM.prototype.write = () => Promise.reject(new ConnectionLostError("/web/dataset/call_kw"));
                    this.anchor.click();
                },
            },
            { trigger: `${INTERVIEW} .o_ems_save_offline` },
            BACK,
            { trigger: ".modal .modal-title:contains('A score is not saved yet')", content: "It warns" },
            { trigger: ".modal .modal-footer .btn-secondary", content: "Stay", run: "click" },
            { trigger: "body:not(:has(.modal))" },
            chosen("motivation", 3),
            BACK,
            { trigger: ".modal .modal-footer .btn-primary:contains('Leave')", content: "Leave anyway", run: "click" },
            {
                trigger: ".o_ems_erasmus_scores .o_ems_scores_line",
                content: "Out, and the connection is back",
                run() {
                    ORM.prototype.write = original;
                },
            },
            openStudent("Erasmus Test Student"),
            SAVED,
            chosen("motivation", 3),
        ];
    },
});

// Issue #1065: a submitted interview is read only until its evaluator reopens it, changes a score and
// submits it again.
registry.category("web_tour.tours").add("ems_erasmus_interview_reopen", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_my_interviews",
    steps: () => [
        openStudent("Erasmus Test Student"),
        {
            trigger: `${INTERVIEW}:not(:has(.o_ems_interview_submit)):not(:has(.o_ems_score:enabled)) .o_ems_interview_state.o_ems_turn_done`,
            content: "Submitted: nothing can be tapped nor submitted",
        },
        ...clickAction("action_reopen", "Reopen it"),
        {
            trigger: `${INTERVIEW}:has(.o_ems_interview_submit) .o_ems_interview_state.o_ems_turn_waiting`,
            content: "It can be scored again, with the scores it had",
        },
        chosen("motivation", 3),
        tap("motivation", 5),
        SAVED,
        { trigger: `${INTERVIEW} .o_ems_interview_submit`, run: "click" },
        { trigger: ".modal .o_ems_review_total:contains('23')" },
        { trigger: ".modal .o_ems_review_submit:enabled", content: "Submit again", run: "click" },
        { trigger: ".o_ems_erasmus_scores .o_ems_scores_all_done", content: "Nothing left: back on the list" },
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
        openFold(SCORING, "Open the scoring tab"),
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
        openFold("o_ems_fold_interview", "Open the interview block"),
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
            trigger: ".o_form_view .o_ems_interview_scoring .o_ems_criterion[data-criterion='motivation']",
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
