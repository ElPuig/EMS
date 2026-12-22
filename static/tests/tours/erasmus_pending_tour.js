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

// The Erasmus+ team (the mobility technician, its least-privileged role): a team's task another
// member holds is "Per fer", once; "En espera" only lists another role's; five rows and "Mostra'n
// més"; "Activitat recent" folded at the bottom.
registry.category("web_tour.tours").add("ems_erasmus_pending_team", {
    steps: () => [
        {
            trigger: ".o_ems_ep_waiting > summary",
            content: "Unfold it",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_todo > summary",
            content: "Unfold it",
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
        {
            trigger: ".o_ems_ep_recent summary",
            content: "Unfold the recent activity",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_recent[open] .o_ems_ep_recent_what:contains('Tour bases checked')",
            content: "One readable line",
        },
    ],
});

// Issue #1054: on a computer the page scrolls, so the last row of a long queue can be reached. Reading
// the page's own scroll and not scrollIntoView(), which also moves a box the user cannot scroll.
registry.category("web_tour.tours").add("ems_erasmus_pending_scroll", {
    steps: () => [
        {
            trigger: ".o_ems_ep_todo > summary",
            content: "Unfold it",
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
            trigger: ".o_form_view .o_field_widget[name='motivation']",
            content: "Its form, to score it",
        },
    ],
});

// Another member's scores wait, under that person's name: never the rest of the team's to do.
registry.category("web_tour.tours").add("ems_erasmus_pending_scores_team", {
    steps: () => [
        {
            trigger: ".o_ems_ep_waiting > summary",
            content: "Unfold it",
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

// Issue #1056: the team's panel. One row per process, only the first with a button; the groups in one row
// that unfolds and stays so on the next visit.
registry.category("web_tour.tours").add("ems_erasmus_inici", {
    steps: () => [
        {
            trigger: ".o_ems_erasmus_pending:has(.o_ems_ep_continue)",
            content: "One main button, the first row's",
            run() {
                const buttons = this.anchor.querySelectorAll(".o_ems_ep_continue");
                const first = this.anchor.querySelector(".o_ems_ep_process");
                if (buttons.length !== 1 || !first.contains(buttons[0])) {
                    throw new Error(`${buttons.length} main buttons`);
                }
            },
        },
        {
            trigger: ".o_ems_ep_process:contains('Inici tour call') .o_ems_ep_blocks li[data-block]",
            content: "The call's row has its blocks",
        },
        {
            trigger: ".o_ems_erasmus_pending:not(:has(.o_ems_ep_children)) .o_ems_ep_unfold[aria-expanded='false']",
            content: "The groups are folded; unfold them",
            run: "click",
        },
        {
            trigger: ".o_ems_ep_children .o_ems_ep_process:contains('Test SMX2 morning')",
            content: "Each group has its row",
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
            trigger: "body:not([data-before-reload]) .o_ems_ep_children .o_ems_ep_process:contains('Test SMX2 morning')",
            content: "Still unfolded",
        },
        {
            trigger: ".o_ems_ep_continue",
            content: "Carry on",
            run: "click",
        },
        {
            trigger: ".o_form_view",
            content: "opens its form",
        },
    ],
});

// Issue #1056: a call, a project and a mobility from their cards; the finished ones are folded.
const openCard = (name) => [
    {
        trigger: `.o_ems_erasmus_cards .o_kanban_record:contains('${name}') .o_ems_bar span`,
        content: "The card has its path as a bar",
    },
    {
        trigger: `.o_ems_erasmus_cards .o_kanban_record:contains('${name}')`,
        content: "The whole card opens it",
        run: "click",
    },
    {
        trigger: ".o_form_view .o_ems_path_banner, .o_form_view .o_ems_call_path",
        content: "The form, with the whole path",
    },
];

for (const kind of ["call", "project", "mobility"]) {
    registry.category("web_tour.tours").add(`ems_erasmus_cards_${kind}`, {
        steps: () => [
            // The projects' own filter leaves out the closed ones with nothing left.
            ...(kind === "project" ? [] : [{
                trigger: ".o_ems_erasmus_cards .o_kanban_group.o_column_folded:contains('Finished')",
                content: "The finished ones are folded at the end",
            }]),
            ...openCard(kind === "mobility" ? "Test SMX2 morning" : `Cards tour ${kind}`),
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
            trigger: ".o_ems_ep_now:contains('Erasmus Test Student') .o_ems_ep_continue",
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
