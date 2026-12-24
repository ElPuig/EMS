/** @odoo-module **/

import { Component } from "@odoo/owl";

// Issue #1065 - the title, the one button and the pill tabs above a call's lines (applications and
// ranking). Odoo has no tabs with counts over a view. Subclasses give `title`, `tabs`,
// `buttonLabel` (false: no button), `select(key)` and `run()`.
export class EmsErasmusBoardHeader extends Component {
    static template = "ems.ErasmusBoardHeader";
}

// One of the folded lines of a screen ("Mobilities", "Configuration"): its title, what there is in it and,
// unfolded, its rows (the slot). The screen keeps which ones are open, to find them so when coming back.
export class EmsErasmusBoardFold extends Component {
    static template = "ems.ErasmusBoardFold";
    static props = { section: Object, open: Boolean, toggle: Function, slots: Object };
}

/** Whether a row's turn (steps.py, `_ems_step_turn`) is the reader's. */
export function isMyTurn(turn) {
    return ["mine", "late"].includes(turn);
}
