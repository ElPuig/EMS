/** @odoo-module **/

import { useEffect } from "@odoo/owl";
import { router } from "@web/core/browser/router";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

// Issues #1002 and #597 - Odoo does not mark where the user is in the top bar. This marks the current
// section of every app and the current entry of its dropdown (navbar_current.xml), and tells the
// Erasmus+ app apart, whose bar is the programme's blue (erasmus_navbar.scss). Only classes are added:
// the marks show where a style sheet draws them (erasmus_navbar.scss, or the one set in the settings).
const ERASMUS_APP = "ems.menu_erasmus";
const BAR_CLASS = "o_ems_erasmus_bar";
const SECTION_CLASS = "o_ems_section_active";
const CURRENT_CLASS = "o_ems_current";

function opens(menu, action) {
    return Boolean(menu.actionID) && [menu.actionID, menu.actionPath].includes(action);
}

// The menu of the tree under `menu` that matches, itself included, or undefined.
function findMenu(menu, matches) {
    if (matches(menu)) {
        return menu;
    }
    for (const child of menu.childrenTree) {
        const found = findMenu(child, matches);
        if (found) {
            return found;
        }
    }
}

patch(NavBar.prototype, {
    setup() {
        // After every render (another app, or sections moved to "More"), and before Odoo's own effect,
        // which measures what fits: the mark next to the app's name takes room.
        useEffect(() => this.emsMarkCurrent());
        super.setup();
        // An object, never reassigned: the dropdown's template works on a copy of the component's
        // values taken at its last render.
        this.emsCurrent = { section: false, entry: false };
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.emsMarkCurrent());
    },

    // The entry chosen is kept for the screens that do not name it: a menu on a server action opens
    // a screen with another id.
    onNavBarDropdownItemSelection(menu) {
        if (menu) {
            this.emsCurrent.entry = menu.id;
            this.emsCurrent.section = this.currentAppSections.find((section) =>
                findMenu(section, (child) => child.id === menu.id)
            )?.id;
        }
        super.onNavBarDropdownItemSelection(menu);
    },

    emsIsCurrent(menu) {
        return menu.id === this.emsCurrent.entry;
    },

    emsMarkCurrent() {
        const header = this.root.el;
        if (!header) {
            return;
        }
        header.classList.toggle(BAR_CLASS, this.currentApp?.xmlid === ERASMUS_APP);
        this.emsCurrent.section = this.emsCurrentSection();
        this.emsCurrent.entry = this.emsCurrentEntry();
        for (const el of header.querySelectorAll(".o_menu_sections [data-section]")) {
            const entry = el.closest("button") || el;
            entry.classList.toggle(SECTION_CLASS, Number(el.dataset.section) === this.emsCurrent.section);
        }
        // On a narrow screen the current section may be inside the "+" menu.
        header.querySelector(".o_menu_sections_more button")?.classList.toggle(
            SECTION_CLASS,
            this.currentAppSectionsExtra.some((section) => section.id === this.emsCurrent.section)
        );
    },

    // The section whose menu opens the current screen. A record opened from it has no menu of its
    // own: the section stays, and after reloading the page it is the one of the first screen.
    emsCurrentSection() {
        const find = (action) =>
            action &&
            this.currentAppSections.find((section) => findMenu(section, (menu) => opens(menu, action)))?.id;
        const current = this.actionService.currentController?.action;
        // A menu on a server action (Quality) opens a screen with another id, which names its section.
        const named = current?.context?.ems_erasmus_section;
        const kept = this.currentAppSections.find((section) => section.id === this.emsCurrent.section)?.id;
        return (
            find(current?.id) ||
            (named && this.currentAppSections.find((section) => section.xmlid === named)?.id) ||
            kept ||
            find(router.current.actionStack?.[0]?.action) ||
            false
        );
    },

    // The same for the entry of the section's dropdown.
    emsCurrentEntry() {
        const section = this.currentAppSections.find((item) => item.id === this.emsCurrent.section);
        if (!section) {
            return false;
        }
        const find = (action) => action && findMenu(section, (menu) => opens(menu, action))?.id;
        return (
            find(this.actionService.currentController?.action?.id) ||
            findMenu(section, (menu) => menu.id === this.emsCurrent.entry)?.id ||
            find(router.current.actionStack?.[0]?.action) ||
            false
        );
    },
});
