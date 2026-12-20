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
