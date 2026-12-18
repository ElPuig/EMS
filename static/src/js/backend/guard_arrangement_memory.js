/** @odoo-module **/

import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

// Issue #991: the guard duty board's "Changes of the day" tab (see
// ems.arrangement_diagram._day_memory): for every group an internal arrangement touched, its
// timetable as it was (left) and as it is now (right), one arrow per lesson that moves, one colour
// per teacher - the same picture the teachers receive by email. Read only: the arrangements are
// decided and withdrawn from the rows above. The cards take the width there is; the gap between
// the two columns is fixed, so the arrows drawn in it can be plain SVG curves.
const ROW_HEIGHT = 68;
const CARD_HEIGHT = 60;
const GAP = 80;

export class GuardArrangementMemory extends Component {
    static template = "ems.GuardArrangementMemory";
    static props = { memory: Object };

    get labels() {
        return {
            original: _t("ORIGINAL TIMETABLE"),
            current: _t("NEW TIMETABLE"),
        };
    }

    get summary() {
        const { moves, manual, hours, permissions, guards } = this.props.memory.summary;
        const parts = [];
        if (moves) {
            parts.push(_t("Lessons moved or swapped: %(moves)s", { moves }));
            parts.push(_t("Normal class kept instead of a guard teacher: %(hours)s h", { hours }));
        }
        if (manual) {
            parts.push(_t("Arrangements agreed by hand: %(manual)s", { manual }));
        }
        if (permissions) {
            parts.push(_t("Timetable changes told to the families: %(permissions)s", { permissions }));
        }
        if (guards) {
            parts.push(_t("Guards assigned to groups: %(guards)s", { guards }));
        }
        return parts.join(" · ");
    }

    get gap() {
        return GAP;
    }

    height(group) {
        return group.rows.length * ROW_HEIGHT;
    }

    cardTop(index) {
        return index * ROW_HEIGHT;
    }

    cardStyle(cell, column, index) {
        const side = column === 0 ? "left" : "right";
        const border = cell.colour ? `border-color:${cell.colour};` : "";
        return `top:${this.cardTop(index)}px;${side}:0;width:calc(50% - ${GAP / 2}px);height:${CARD_HEIGHT}px;${border}`;
    }

    arrowPath(arrow) {
        const y1 = arrow.from * ROW_HEIGHT + CARD_HEIGHT / 2;
        const y2 = arrow.to * ROW_HEIGHT + CARD_HEIGHT / 2;
        return `M0 ${y1} C${GAP / 2} ${y1},${GAP / 2} ${y2},${GAP - 4} ${y2}`;
    }

    arrowHead(arrow) {
        const y = arrow.to * ROW_HEIGHT + CARD_HEIGHT / 2;
        return `${GAP},${y} ${GAP - 10},${y - 6} ${GAP - 10},${y + 6}`;
    }
}
