/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1002 - the top bar inside Erasmus+. Menus by their xmlid, never by their label. Run by
// tests/test_erasmus_pending_tour.py as a teacher, the least privileged role with the app.

const bar = ".o_navbar.o_ems_erasmus_bar .o_main_navbar";
const BLUE = "rgb(0, 51, 153)";

// The institute's style sheet (issue #597, on by default) goes after Erasmus+'s own and hands the
// accent colour back to it only while Erasmus+ is what is on screen.
const accent = () => getComputedStyle(document.body).getPropertyValue("--o-brand-primary").trim().toLowerCase();

function checkBlue(content) {
    return {
        trigger: bar,
        content,
        run() {
            const color = getComputedStyle(this.anchor).backgroundColor;
            if (color !== BLUE) {
                throw new Error(`The bar is ${color}`);
            }
        },
    };
}

registry.category("web_tour.tours").add("ems_erasmus_navbar", {
    steps: () => [
        checkBlue("Blue inside Erasmus+"),
        {
            trigger: `${bar} .o_ems_section_active[data-menu-xmlid='ems.menu_erasmus_pending']`,
            content: "The section one is in is marked",
            run() {
                if (accent() !== "#003399") {
                    throw new Error(`The accent colour inside Erasmus+ is ${accent()}`);
                }
            },
        },
        {
            trigger: `${bar} button[data-menu-xmlid='ems.menu_erasmus_section_mine']`,
            content: "Open another section",
            run: "click",
        },
        {
            trigger: ".dropdown-item[data-menu-xmlid='ems.menu_erasmus_my_applications']",
            content: "And one of its screens",
            run: "click",
        },
        {
            trigger: `${bar}:not(:has([data-menu-xmlid='ems.menu_erasmus_pending'].o_ems_section_active)) button.o_ems_section_active[data-menu-xmlid='ems.menu_erasmus_section_mine']`,
            content: "Now this one is, and only this one",
        },
        {
            trigger: ".o_navbar_apps_menu button",
            content: "Go to another app",
            run: "click",
        },
        {
            trigger: ".o_app[data-menu-xmlid='ems.menu_community']",
            content: "The educational community",
            run: "click",
        },
        {
            trigger: "body:not(:has([class*='o_ems_erasmus_'])) .o_navbar:not(.o_ems_erasmus_bar) .o_menu_brand[data-menu-xmlid='ems.menu_community']",
            content: "Without Erasmus+'s blue",
            run() {
                if (accent() === "#003399") {
                    throw new Error("The institute's accent colour did not come back");
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_navbar_phone", {
    steps: () => [checkBlue("Blue on a phone too")],
});

// The mark next to the app's name takes room: the sections that no longer fit go to Odoo's "More".
registry.category("web_tour.tours").add("ems_erasmus_navbar_narrow", {
    steps: () => [
        {
            trigger: `${bar}:has(.o_menu_sections_more) .o_menu_systray`,
            content: "No section lies under the icons",
            run() {
                const left = this.anchor.getBoundingClientRect().left;
                for (const el of document.querySelectorAll(".o_menu_sections > *")) {
                    const { right } = el.getBoundingClientRect();
                    if (right > left) {
                        throw new Error(`${el.textContent} ends at ${right}, the icons start at ${left}`);
                    }
                }
            },
        },
    ],
});
