/** @odoo-module **/

import { Component } from "@odoo/owl";

// Issue #1065 - the title, the one button and the pill tabs above a call's lines (applications and
// ranking). Odoo has no tabs with counts over a view. Subclasses give `title`, `tabs`,
// `buttonLabel` (false: no button), `select(key)` and `run()`.
export class EmsErasmusBoardHeader extends Component {
    static template = "ems.ErasmusBoardHeader";
}
