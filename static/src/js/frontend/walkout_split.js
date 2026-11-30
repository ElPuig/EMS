/** @odoo-module **/

import { rpc } from "@web/core/network/rpc";
import publicWidget from "@web/legacy/js/public/public_widget";

/**
 * Issue #839: the new student walkout proposal's form (/my/vagues/nova). Once the walkout day is
 * chosen, a slider lets the delegate choose how long the group votes, from the least to the most
 * hours it may last; the rest of the time (up to the last moment that keeps the notice) is for
 * joining, as the bar above it shows. The server gives the positions and the one it starts at, and
 * keeps the choice within them again when the proposal is sent. Every word shown is in the QWeb
 * template, so it is translated there.
 */
publicWidget.registry.EmsWalkoutSplit = publicWidget.Widget.extend({
    selector: ".o_ems_portal_walkout_new",
    events: {
        "change #walkout_date": "_onDayChange",
        "input .o_ems_walkout_slider": "_onSlide",
    },

    start() {
        // Coming back to the page, the browser may keep the day already chosen.
        this._onDayChange();
        return this._super(...arguments);
    },

    async _onDayChange() {
        const day = this.el.querySelector("#walkout_date").value;
        this.split = null;
        this._show(".o_ems_walkout_split", false);
        this._show(".o_ems_walkout_split_error", false);
        this.el.querySelector("input[name='vote_until']").value = "";
        if (!day) {
            return;
        }
        const split = await rpc("/my/vagues/nova/calendari", { walkout_date: day });
        // Another day chosen meanwhile: its own answer is on the way.
        if (day !== this.el.querySelector("#walkout_date").value) {
            return;
        }
        if (split.error) {
            this.el.querySelector(".o_ems_walkout_split_error").textContent = split.error;
            this._show(".o_ems_walkout_split_error", true);
        } else if (split.positions) {
            this.split = split;
            const slider = this.el.querySelector(".o_ems_walkout_slider");
            slider.min = split.positions[0].hours;
            slider.max = split.positions[split.positions.length - 1].hours;
            this._text(".o_ems_walkout_split_start", split.vote_start);
            this._text(".o_ems_walkout_split_join_until", split.join_until);
            this._select(split.positions[split.default]);
            this._show(".o_ems_walkout_split", true);
        }
    },

    /** The slider stops at the nearest position the vote may end at. */
    _onSlide(ev) {
        if (!this.split) {
            return;
        }
        const hours = Number(ev.target.value);
        const distance = (position) => Math.abs(position.hours - hours);
        this._select(this.split.positions.reduce(
            (nearest, position) => distance(position) < distance(nearest) ? position : nearest));
    },

    _select(position) {
        this.el.querySelector(".o_ems_walkout_slider").value = position.hours;
        this.el.querySelector("input[name='vote_until']").value = position.value;
        this._text(".o_ems_walkout_split_vote_until", position.label);
        this._text(".o_ems_walkout_split_vote_hours", position.hours);
        this._text(".o_ems_walkout_split_join_hours", position.join_hours);
        const vote = 100 * position.hours / this.split.total;
        this.el.querySelector(".o_ems_walkout_split_vote").style.width = `${vote}%`;
        this.el.querySelector(".o_ems_walkout_split_join").style.width = `${100 - vote}%`;
    },

    _text(selector, text) {
        this.el.querySelector(selector).textContent = text;
    },

    _show(selector, visible) {
        this.el.querySelector(selector).classList.toggle("d-none", !visible);
    },
});
