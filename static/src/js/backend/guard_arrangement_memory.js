/** @odoo-module **/

import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

// Issue #991: the guard duty board's memory of the day's changes (see
// ems.arrangement_diagram._day_memory): for every group an internal arrangement touched, its
// timetable as it was (left) and as it is now (right), one arrow per lesson that moves, one colour
// per teacher - the same picture the teachers receive by email. Read only: the arrangements are
// decided and withdrawn from the rows above. Drawn at a fixed size so the arrows can be plain
// SVG curves between the two columns of cards.
const ROW_HEIGHT = 58;
const CARD_HEIGHT = 50;
const CARD_WIDTH = 190;
const GAP = 100;

export class GuardArrangementMemory extends Component {
    static template = "ems.GuardArrangementMemory";
    static props = { memory: Object };

    get labels() {
        return {
            title: _t("Changes of the day"),
            original: _t("ORIGINAL TIMETABLE"),
            current: _t("NEW TIMETABLE"),
        };
    }

    get summary() {
        const { moves, manual, hours } = this.props.memory.summary;
        const parts = [];
        if (moves) {
            parts.push(_t("Lessons moved or swapped: %(moves)s", { moves }));
            parts.push(_t("Normal class kept instead of a guard teacher: %(hours)s h", { hours }));
        }
        if (manual) {
            parts.push(_t("Arrangements agreed by hand: %(manual)s", { manual }));
        }
        return parts.join(" · ");
    }

    get cardWidth() {
        return CARD_WIDTH;
    }

    get width() {
        return 2 * CARD_WIDTH + GAP;
    }

    height(group) {
        return group.rows.length * ROW_HEIGHT;
    }

    cardTop(index) {
        return index * ROW_HEIGHT;
    }

    cardStyle(cell, column, index) {
        const left = column === 0 ? 0 : CARD_WIDTH + GAP;
        const border = cell.colour ? `border-color:${cell.colour};` : "";
        return `top:${this.cardTop(index)}px;left:${left}px;width:${CARD_WIDTH}px;height:${CARD_HEIGHT}px;${border}`;
    }

    arrowPath(arrow) {
        const y1 = arrow.from * ROW_HEIGHT + CARD_HEIGHT / 2;
        const y2 = arrow.to * ROW_HEIGHT + CARD_HEIGHT / 2;
        const x1 = CARD_WIDTH;
        const x2 = CARD_WIDTH + GAP;
        return `M${x1} ${y1} C${x1 + GAP / 2} ${y1},${x2 - GAP / 2} ${y2},${x2 - 4} ${y2}`;
    }

    arrowHead(arrow) {
        const y = arrow.to * ROW_HEIGHT + CARD_HEIGHT / 2;
        const x = CARD_WIDTH + GAP;
        return `${x},${y} ${x - 10},${y - 6} ${x - 10},${y + 6}`;
    }
}
