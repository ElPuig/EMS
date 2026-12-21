/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1037: the portal header shows the daily entries in the open and groups the rest by topic,
// with only what applies to the user and the selected child (res.partner._ems_portal_menu).
// Structural selectors (hrefs, data-ems-menu, classes); the only text matched is the fixture's own
// child names, so the tours do not depend on the account's language. A student's own account (a
// minor: Paperwork down to a single link, no selector) is covered by the view-only tour.
const NAVBAR = ".ems-custom-navbar";
const SELECTOR = ".ems-portal-student-selector";
const USER_MENU = "#top_menu li.o_no_autohide_item";

// A family with a minor child (selected first) and an adult child who shares with it.
registry.category("web_tour.tours").add("ems_portal_menu_family", {
    test: true,
    url: "/my/home",
    steps: () => [
        {
            trigger: `${NAVBAR} > li > a[href='/my/asistencia']`,
            content: "The daily entries are in the open",
        },
        {
            trigger: `${NAVBAR}:not(:has(a[href='/my/account']))`,
            content: "Profile is no longer in the menu",
        },
        {
            trigger: `${NAVBAR} [data-ems-menu='paperwork']`,
            content: "Open the Paperwork group",
            run: "click",
        },
        {
            trigger: `${NAVBAR} .dropdown-menu.show a[href='/my/documentacion']`,
            content: "Documentation is inside the group",
            run: "click",
        },
        {
            trigger: "#documentation_content",
            content: "The documentation page rendered",
        },
        {
            trigger: `${NAVBAR} [data-ems-menu='paperwork'].active`,
            content: "The group of the page shown is marked",
        },
        {
            trigger: `${SELECTOR} .dropdown-toggle:contains('Menu Tour Minor')`,
            content: "Open the child selector",
            run: "click",
        },
        {
            trigger: `${SELECTOR} .dropdown-menu.show button:contains('Menu Tour Grown Child')`,
            content: "Switch to the adult child",
            run: "click",
        },
        {
            trigger: `${SELECTOR} .dropdown-toggle:contains('Menu Tour Grown Child')`,
            content: "The adult child is selected",
        },
        {
            trigger: `${NAVBAR}:not(:has([data-ems-menu])):has(> li > a[href='/my/convalidaciones'])`,
            content: "Only consulting him: Paperwork is down to Convalidations, shown as a plain link",
        },
        {
            trigger: `${USER_MENU} > a`,
            content: "Open the user menu",
            run: "click",
        },
        {
            trigger: `${USER_MENU} .dropdown-menu.show a[href='/my/account']`,
            content: "Profile is in the user menu",
            run: "click",
        },
        {
            trigger: ".o_portal_details .fa-lock",
            content: "The profile page rendered",
        },
    ],
});

// The same family on a phone: the menu folds into the ☰ dropdown; selector and user menu stay.
registry.category("web_tour.tours").add("ems_portal_menu_mobile", {
    test: true,
    url: "/my/home",
    steps: () => [
        {
            trigger: `body:not(:has(${NAVBAR}:visible))`,
            content: "The desktop menu is hidden",
        },
        {
            trigger: `${SELECTOR} .dropdown-toggle`,
            content: "The child selector stays at hand",
        },
        {
            trigger: ".ems-portal-menu-mobile > a",
            content: "Open the ☰ menu",
            run: "click",
        },
        {
            trigger: ".ems-portal-menu-mobile .dropdown-menu.show .dropdown-header",
            content: "The groups are headings",
        },
        {
            trigger: ".ems-portal-menu-mobile .dropdown-menu.show a[href='/my/documentacion']",
            content: "Open Documentation from it",
            run: "click",
        },
        {
            trigger: "#documentation_content",
            content: "The documentation page rendered",
        },
    ],
});
