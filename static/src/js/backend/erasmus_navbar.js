/** @odoo-module **/

import { useEffect } from "@odoo/owl";
import { router } from "@web/core/browser/router";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

// Issue #1002 - inside the Erasmus+ app the top bar is the programme's blue, with the section the
// user is in marked, as in the V13 prototype (erasmus_navbar.scss). Odoo has no colour per app nor
// marks the current section, so the bar only gets two classes here, on the same menus. Without them
// it is Odoo's own bar, as in every other app.
const ERASMUS_APP = "ems.menu_erasmus";
const BAR_CLASS = "o_ems_erasmus_bar";
const SECTION_CLASS = "o_ems_section_active";

function opens(menu, action) {
    return (
        (Boolean(menu.actionID) && [menu.actionID, menu.actionPath].includes(action)) ||
        menu.childrenTree.some((child) => opens(child, action))
    );
}

patch(NavBar.prototype, {
    setup() {
        // After every render (another app, or sections moved to "More"), and before Odoo's own effect,
        // which measures what fits: the mark next to the app's name takes room.
        useEffect(() => this.emsMarkErasmus());
        super.setup();
        this.emsSectionId = false;
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.emsMarkErasmus());
    },

    emsMarkErasmus() {
        const header = this.root.el;
        if (!header) {
            return;
        }
        const isErasmus = this.currentApp?.xmlid === ERASMUS_APP;
        header.classList.toggle(BAR_CLASS, isErasmus);
        this.emsSectionId = isErasmus && this.emsCurrentSection();
        for (const el of header.querySelectorAll(".o_menu_sections [data-section]")) {
            const entry = el.closest("button") || el;
            entry.classList.toggle(SECTION_CLASS, Number(el.dataset.section) === this.emsSectionId);
        }
    },

    // The section whose menu opens the current screen. A record opened from it has no menu of its
    // own: the section stays, and after reloading the page it is the one of the first screen.
    emsCurrentSection() {
        const find = (action) =>
            action && this.currentAppSections.find((section) => opens(section, action))?.id;
        const current = this.actionService.currentController?.action;
        // A menu on a server action (Quality) opens a screen with another id, which names its section.
        const named = current?.context?.ems_erasmus_section;
        return (
            find(current?.id) ||
            (named && this.currentAppSections.find((section) => section.xmlid === named)?.id) ||
            this.emsSectionId ||
            find(router.current.actionStack?.[0]?.action) ||
            false
        );
    },
});
