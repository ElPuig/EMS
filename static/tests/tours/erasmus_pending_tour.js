/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1001 - "Pendent". Classes and the fixtures' own texts, never the screen's labels. Records
// seeded by tests/test_erasmus_pending_tour.py, run at desktop and phone width.

// A teacher (the least-privileged role that has the screen): their one task is "Ara toca";
// postponed it waits in "En espera", brought back it is "Ara toca" again, and "Continua" opens it.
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
            trigger: ".o_ems_erasmus_pending .o_ems_ep_now_title:contains('Tour teacher task')",
            content: "One's task is Ara toca",
        },
        {
            trigger: ".o_ems_ep_hero .o_ems_ep_more_actions",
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
            trigger: ".o_ems_ep_now_title:contains('Tour teacher task')",
            content: "Ara toca again",
        },
        {
            trigger: ".o_ems_ep_waiting:not(:has(.o_ems_ep_row:contains('Tour teacher task')))",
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
