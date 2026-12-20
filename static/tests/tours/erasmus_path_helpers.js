/** @odoo-module **/

// Shared by every tour reading a mobility's form (issue #1002) or a project's (#1017): its tabs live in the
// folded "Record" block under the path, and a <details> that is closed renders nothing, so a tour
// opens it first. It sets `open` instead of clicking the summary, which would close it again if it
// were already open. `pathBlock` replaces the phase status bar the form no longer has.

export function openRecord() {
    return {
        trigger: ".o_form_view .o_ems_path_record > summary",
        content: "Open the mobility's record",
        run() {
            this.anchor.closest("details").open = true;
        },
    };
}

export function pathBlock(block, state, content) {
    return {
        trigger: `.o_form_view .o_ems_rail li[data-block='${block}'].o_ems_rail_${state}`,
        content,
    };
}

/**
 * Quality > Indicators, from its menu: the screen is a server action, and since the build 18.0.20261219
 * Odoo asks for confirmation when one is opened by its address (issue #1047).
 */
export function openIndicators() {
    return [
        {
            trigger: ".o_menu_sections button[data-menu-xmlid='ems.menu_erasmus_section_quality']",
            content: "The quality menu",
            run: "click",
        },
        {
            trigger: ".dropdown-item[data-menu-xmlid='ems.menu_erasmus_quality_panel']",
            content: "Its indicators",
            run: "click",
        },
    ];
}
