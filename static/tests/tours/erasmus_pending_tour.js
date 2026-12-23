/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issues #1001 and #1056 - "Inici". Classes and the fixtures' own texts, never the screen's labels. Records
// seeded by tests/test_erasmus_pending_tour.py, run at desktop and phone width.

// A teacher (the least-privileged role that has the screen): their one task is the first thing;
// postponed it waits in "En espera", brought back it is the first again, and "Continua" opens it.
registry.category("web_tour.tours").add("ems_erasmus_pending_teacher", {
    steps: () => [
        {
            trigger: ".o_ems_erasmus_pending .o_ems_ep_wrap",
            content: "As wide with one task as with many (issue #1047)",
            run() {
                const page = getComputedStyle(this.anchor.parentElement);
                const room = this.anchor.parentElement.clientWidth - parseFloat(page.paddingLeft) - parseFloat(page.paddingRight);
                if (this.anchor.offsetWidth < Math.min(900, Math.floor(room))) {
                    throw new Error(`The page shrinks to its content: ${this.anchor.offsetWidth} of ${room}`);
                }
            },
        },
        {
            trigger: ".o_ems_ep_now .o_ems_ep_process_title:contains('Tour teacher task')",
            content: "One's task is the first thing",
        },
        {
            trigger: ".o_ems_ep_now .o_ems_ep_dots",
            content: "More actions",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_postpone",
            content: "Postpone",
            run: "click",
        },
        {
            trigger: ".modal textarea#o_ems_ep_reason",
            content: "Say why",
            run: "edit The host answers on Friday",
        },
        {
            trigger: ".modal .o_ems_ep_postpone_confirm",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_waiting .o_ems_ep_row:contains('Tour teacher task') .o_ems_ep_dots",
            content: "It waits, postponed; bring it back",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_recover",
            content: "Bring back",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_now .o_ems_ep_process_title:contains('Tour teacher task')",
            content: "The first thing again",
        },
        {
            trigger: ".o_ems_erasmus_pending:not(:has(.o_ems_ep_waiting .o_ems_ep_row:contains('Tour teacher task')))",
            content: "No longer waiting",
        },
        {
            trigger: ".o_ems_ep_continue",
            content: "Continua opens its record",
            run: "click",
        },
        {
            trigger: ".o_breadcrumb:contains('Tour pending staff call')",
            content: "The call's form, the one of My participation",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='panel_ids']))",
            content: "Not the team's form",
        },
    ],
});

// The Erasmus+ team (the mobility technician, its least-privileged role): the tasks no card shows are
// folded in one line; a team's task another member holds is to do, once; "Waiting for others" only lists
// another role's; five rows and "See more".
registry.category("web_tour.tours").add("ems_erasmus_pending_team", {
    steps: () => [
        {
            trigger: ".o_ems_ep_others > summary .o_ems_fold_summary",
            content: "The line says how many there are; unfold it",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_row:contains('Tour team step')",
            content: "The team's task the coordinator holds is to do",
        },
        {
            trigger: ".o_ems_ep_waiting .o_ems_ep_row:contains('Tour secretary task')",
            content: "Another role's task waits",
        },
        {
            trigger: ".o_ems_ep_waiting:not(:has(.o_ems_ep_row:contains('Tour team step')))",
            content: "The team's task does not wait",
        },
        {
            trigger: ".o_ems_ep_todo:not(:has(.o_ems_ep_row:contains('Tour own task 7')))",
            content: "Five rows first",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_toggle",
            content: "Show more",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_row:contains('Tour own task 7')",
            content: "The whole queue",
        },
    ],
});

// Issue #1054: on a computer the page scrolls, so the last row of a long queue can be reached. Reading
// the page's own scroll and not scrollIntoView(), which also moves a box the user cannot scroll.
registry.category("web_tour.tours").add("ems_erasmus_pending_scroll", {
    steps: () => [
        {
            trigger: ".o_ems_ep_others > summary",
            content: "Unfold the other tasks",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_toggle",
            content: "Show the whole queue",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_row:contains('Tour long task 30')",
            content: "Scroll down to the last row",
            run() {
                const page = this.anchor.closest(".o_content");
                if (page.scrollHeight <= page.clientHeight) {
                    throw new Error("The queue is too short to try the scroll");
                }
                const { overflowY, scrollbarWidth } = getComputedStyle(page);
                if (!["auto", "scroll"].includes(overflowY) || scrollbarWidth === "none") {
                    throw new Error(`The page does not scroll: overflow ${overflowY}, scrollbar ${scrollbarWidth}`);
                }
                page.scrollTop += this.anchor.getBoundingClientRect().bottom - window.innerHeight + 20;
                const row = this.anchor.getBoundingClientRect();
                if (row.top < 0 || row.bottom > window.innerHeight) {
                    throw new Error(`The last row is out of the window: ${row.top} to ${row.bottom} of ${window.innerHeight}`);
                }
            },
        },
    ],
});

// Issue #1054: an evaluator's interviews are one row, which opens the list with exactly those.
registry.category("web_tour.tours").add("ems_erasmus_pending_scores", {
    steps: () => [
        {
            trigger: ".o_ems_ep_now .o_ems_ep_process_title:contains('3')",
            content: "One row with the three interviews left",
        },
        {
            trigger: ".o_ems_erasmus_pending:not(:has(.o_ems_ep_todo))",
            content: "No row per interview",
        },
        {
            trigger: ".o_ems_ep_continue",
            content: "Continua opens them",
            run: "click",
        },
        {
            trigger: ".o_list_view:has(.o_data_row:nth-child(3)):not(:has(.o_data_row:nth-child(4)))",
            content: "The three of them",
        },
        {
            trigger: ".o_data_row:contains('Tour interviewed 1') .o_data_cell:first",
            content: "Open one",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_interview_scoring .o_ems_criterion[data-criterion='motivation']",
            content: "Its screen, to score it",
        },
    ],
});

// Another member's scores wait, under that person's name: never the rest of the team's to do.
registry.category("web_tour.tours").add("ems_erasmus_pending_scores_team", {
    steps: () => [
        {
            trigger: ".o_ems_ep_others > summary",
            content: "Unfold the other tasks",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_waiting .o_ems_ep_row:contains('Tour Coordinator'):contains('2')",
            content: "The coordinator's interviews wait in one row",
        },
        {
            trigger: ".o_ems_erasmus_pending:not(:has(.o_ems_ep_todo .o_ems_ep_row:contains('Tour interviewed')))",
            content: "None is the technician's to do",
        },
        {
            trigger: ".o_ems_ep_waiting .o_ems_ep_row:contains('Tour Coordinator') .o_ems_ep_row_title",
            content: "Open them",
            run: "click",
        },
        {
            trigger: ".o_list_view:has(.o_data_row:nth-child(2)):not(:has(.o_data_row:nth-child(3)))",
            content: "The two of them",
        },
    ],
});

// Issues #1056 and #1065: the team's Inici. A card per call, students first, with one button each, filled
// only on the reader's; the group mobilities folded in one line, which stays unfolded on the next visit.
registry.category("web_tour.tours").add("ems_erasmus_inici", {
    steps: () => [
        {
            trigger: ".o_ems_ep_calls .o_ems_ep_call[data-kind='staff']",
            content: "Students first, then staff; one button per card, filled on one's own turn only",
            run() {
                const cards = [...this.anchor.parentElement.querySelectorAll(".o_ems_ep_call")];
                const kinds = cards.map((card) => card.dataset.kind).join();
                if (kinds !== "student,staff") {
                    throw new Error(`Cards: ${kinds}`);
                }
                for (const card of cards) {
                    const mine = ["mine", "late"].includes(card.dataset.turn);
                    const filled = card.querySelectorAll(".o_ems_ep_primary").length;
                    const outlined = card.querySelectorAll(".o_ems_ep_secondary").length;
                    if (filled !== (mine ? 1 : 0) || outlined !== (mine ? 0 : 1)) {
                        throw new Error(`${card.dataset.kind}, turn ${card.dataset.turn}: ${filled} filled, ${outlined} outlined`);
                    }
                }
                if (!["mine", "late"].includes(cards[0].dataset.turn) || cards[1].dataset.turn !== "waiting") {
                    throw new Error(`The draft call is the reader's turn, the open one waits: ${cards.map((card) => card.textContent)}`);
                }
                const [first, second] = cards.map((card) => card.getBoundingClientRect());
                if (window.innerWidth > 767 && first.top !== second.top) {
                    throw new Error("Two per row");
                }
            },
        },
        {
            trigger: ".o_ems_ep_call[data-kind='student'] .o_ems_ep_segments li[data-block]",
            content: "The card has its path as a bar",
        },
        {
            trigger: ".o_ems_ep_groups:not([open]) > summary .o_ems_fold_summary:contains('1')",
            content: "The groups are folded in one line; unfold them",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_groups[open] .o_ems_ep_process:contains('Test SMX2 morning') .o_ems_ep_open_row",
            content: "Each group has its row, with an outlined button",
        },
        {
            trigger: ".o_main_navbar",
            content: "Come back to the page",
            run() {
                document.body.dataset.beforeReload = "1";
                window.location.reload();
            },
        },
        {
            trigger: "body:not([data-before-reload]) .o_ems_ep_groups[open] .o_ems_ep_process:contains('Test SMX2 morning')",
            content: "Still unfolded",
        },
        {
            trigger: ".o_ems_ep_call[data-kind='student'] .o_ems_ep_continue",
            content: "Carry on",
            run: "click",
        },
        {
            trigger: ".o_form_view",
            content: "opens its form",
        },
    ],
});

// Issue #1065: with no call under way, Inici says so and leads to the calls.
registry.category("web_tour.tours").add("ems_erasmus_inici_empty", {
    steps: () => [
        {
            trigger: ".o_ems_erasmus_pending:not(:has(.o_ems_ep_call)) .o_ems_ep_nocall .o_ems_ep_to_calls",
            content: "No call under way; to the calls",
            run: "click",
        },
        {
            trigger: ".o_kanban_view.o_ems_erasmus_cards, .o_ems_erasmus_cards .o_kanban_renderer",
            content: "The calls",
        },
    ],
});

// Issue #1056: a call, a project and a mobility from their cards; the finished ones are folded.
const openCard = (name, bar = ".o_ems_bar span") => [
    {
        trigger: `.o_ems_erasmus_cards .o_kanban_record:contains('${name}') ${bar}`,
        content: "The card says where it is",
    },
    {
        trigger: `.o_ems_erasmus_cards .o_kanban_record:contains('${name}')`,
        content: "The whole card opens it",
        run: "click",
    },
    {
        trigger: ".o_form_view .o_ems_path_banner, .o_form_view .o_ems_call_next_step",
        content: "The form, with the whole path",
    },
];

for (const kind of ["call", "project", "mobility"]) {
    registry.category("web_tour.tours").add(`ems_erasmus_cards_${kind}`, {
        steps: () => [
            // The projects' own filter leaves out the closed ones with nothing left.
            ...(kind !== "mobility" ? [] : [{
                trigger: ".o_ems_erasmus_cards .o_kanban_group.o_column_folded:contains('Finished')",
                content: "The finished ones are folded at the end",
            }]),
            // Issue #1065: a call of an earlier course is one line under the course's cards.
            ...(kind !== "call" ? [] : [{
                trigger: ".o_ems_erasmus_calls .o_ems_call_line:contains('Call finished')",
                content: "The earlier course, as a line",
            }]),
            ...(kind === "call" ? openCard("Cards tour call", ".o_ems_ep_segments li")
                // Issue #1065: a project's card says what comes now instead of its bar.
                : kind === "project" ? openCard("Cards tour project", ".o_ems_project_now .o_ems_card_title")
                : openCard("Test SMX2 morning")),
        ],
    });
}

// Issue #1056: with nothing to show, the cards still say what the screen is for.
registry.category("web_tour.tours").add("ems_erasmus_cards_empty", {
    steps: () => [
        {
            trigger: ".o_ems_erasmus_cards .o_view_nocontent .o_view_nocontent_smiling_face",
            content: "The screen's help, inside the window",
            run() {
                const help = this.anchor.getBoundingClientRect();
                if (!help.height || help.top < 0 || help.bottom > window.innerHeight) {
                    throw new Error(`The help is at ${help.top}-${help.bottom} of ${window.innerHeight}`);
                }
            },
        },
    ],
});

// Issue #1065: what a row names, the form "Continua" opens offers, whatever the path's order says.
registry.category("web_tour.tours").add("ems_erasmus_pending_step", {
    steps: () => [
        {
            trigger: ".o_ems_ep_others > summary",
            content: "Unfold the other tasks",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo .o_ems_ep_row:contains('Validate the EU Survey') .o_ems_ep_row_title",
            content: "The EU Survey to validate, its task's row",
            run: "click",
        },
        {
            trigger: ".o_ems_path_now button[name='action_eu_survey_validate']",
            content: "The card has its button, though the path has something before it",
            run: "click",
        },
        {
            trigger: ".o_ems_path_now:not(:has(button[name='action_eu_survey_validate']))",
            content: "Validated: back to the path's own step",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});
