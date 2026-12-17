/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #463: the phone button of the roll-call. A teacher marks one student's phone as stored,
// another's as not stored, and sees the third student's button disabled (their family signed
// the declaration of not bringing a phone). The selectors are the contract of the screen:
// .ems-av-phone-btn (one per line, with a --stored / --not_stored modifier once marked and the
// disabled attribute when there is nothing to store), .ems-av-phone-option--<state> (the two
// floating buttons it opens) and .ems-av-phone-summary ("Phones: N of M handled").
const line = (name) => `.ems-av-line:has(.ems-av-name:contains('${name}'))`;

registry.category("web_tour.tours").add("ems_student_phone_check", {
    test: true,
    url: "/odoo/action-ems.action_attendance_passlist",
    steps: () => [
        { trigger: ".ems-av-root", content: "Roll-call view loaded" },
        {
            trigger: ".ems-av-mode-wrap select",
            content: "Manual mode, so the seeded schedule is offered",
            run: "select manual",
        },
        {
            trigger: ".ems-av-session-wrap select:has(option:contains('Phone Tour'))",
            content: "Select the seeded schedule",
            run: function () {
                const select = document.querySelector(".ems-av-session-wrap select");
                const option = [...select.options].find((o) => o.textContent.includes("Phone Tour"));
                select.value = option.value;
                select.dispatchEvent(new Event("change"));
            },
        },
        {
            trigger: ".ems-av-phone-summary:contains('0 of 2')",
            content: "Two phones to handle, none done: the authorized student is not counted",
        },
        {
            trigger: `${line("Phone Tour Authorized")} .ems-av-phone-btn[disabled]`,
            content: "The authorized student's button is disabled",
        },
        { trigger: `${line("Phone Tour Stored")} .ems-av-phone-btn`, content: "Open the options", run: "click" },
        {
            trigger: ".ems-av-phone-option--stored",
            content: "Mark the phone as stored",
            run: "click",
        },
        {
            trigger: `${line("Phone Tour Stored")} .ems-av-phone-btn--stored`,
            content: "The button turns green",
        },
        { trigger: `${line("Phone Tour Missing")} .ems-av-phone-btn`, content: "Open the options", run: "click" },
        {
            trigger: ".ems-av-phone-option--not_stored",
            content: "Mark the phone as not stored",
            run: "click",
        },
        {
            trigger: `${line("Phone Tour Missing")} .ems-av-phone-btn--not_stored`,
            content: "The button turns amber",
        },
        {
            trigger: ".ems-av-phone-summary:contains('2 of 2')",
            content: "Both handled",
        },
    ],
});
