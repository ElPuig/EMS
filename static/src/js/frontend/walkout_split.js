/** @odoo-module **/

import { deserializeDate, serializeDate } from "@web/core/l10n/dates";
import { rpc } from "@web/core/network/rpc";
import publicWidget from "@web/legacy/js/public/public_widget";

/**
 * Issue #839: the new student walkout proposal's form (/my/vagues/nova). The walkout day is picked
 * on Odoo's date picker, where only the days the proposal can be for are clickable. Once chosen, a
 * bar shows the whole time available (up to the last moment that keeps the notice) to
 * scale, and a slider lying over it moves the border between the group vote and the joining, from the
 * least to the most hours the vote may last; two buttons move it one position, for a finger. Stripes
 * show how far the vote can still reach, up to a mark at its limit, and a line says what sets it. The
 * server gives the positions and the one it starts at, and keeps the choice within them again when
 * the proposal is sent. Every word shown is in the QWeb template, so it is translated there.
 */
publicWidget.registry.EmsWalkoutSplit = publicWidget.Widget.extend({
    selector: ".o_ems_portal_walkout_new",
    events: {
        "input .o_ems_walkout_slider": "_onSlide",
        "click .o_ems_walkout_step": "_onStep",
    },

    start() {
        this._enableDayPicker();
        return this._super(...arguments);
    },

    _enableDayPicker() {
        const input = this.el.querySelector("#walkout_date_picker");
        const days = JSON.parse(input.dataset.days);
        if (!days.length) {
            return;
        }
        const allowed = new Set(days);
        this.call("datetime_picker", "create", {
            target: input,
            pickerProps: {
                type: "date",
                value: false,
                minDate: deserializeDate(days[0]),
                maxDate: deserializeDate(days[days.length - 1]),
                isDateValid: (day) => allowed.has(serializeDate(day)),
            },
            onApply: (value) => {
                this.el.querySelector("#walkout_date").value = value ? serializeDate(value) : "";
                this._onDayChange();
            },
        }).enable();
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
            this.el.querySelector(".o_ems_walkout_slider").max = split.total;
            this._text(".o_ems_walkout_split_start", split.vote_start);
            this._text(".o_ems_walkout_split_join_until", split.join_until);
            this._text(".o_ems_walkout_split_notice", split.notice_hours);
            const longest = split.positions[split.positions.length - 1];
            this._text(".o_ems_walkout_split_max_hours", longest.hours);
            this._text(".o_ems_walkout_split_max_until", longest.label);
            this._text(".o_ems_walkout_split_join_min", split.join_min_hours);
            this._show(".o_ems_walkout_split_limit_vote", split.max_reason === "vote");
            this._show(".o_ems_walkout_split_limit_join", split.max_reason === "join");
            this.el.querySelector(".o_ems_walkout_split_max").style.left = `${this._percent(longest.hours)}%`;
            this._select(split.default);
            this._show(".o_ems_walkout_split", true);
        }
    },

    /** The slider stops at the nearest position the vote may end at. */
    _onSlide(ev) {
        if (!this.split) {
            return;
        }
        const hours = Number(ev.target.value);
        const distances = this.split.positions.map((position) => Math.abs(position.hours - hours));
        this._select(distances.indexOf(Math.min(...distances)));
    },

    _onStep(ev) {
        if (this.split) {
            this._select(this.index + Number(ev.currentTarget.dataset.step));
        }
    },

    _select(index) {
        const last = this.split.positions.length - 1;
        this.index = Math.max(0, Math.min(index, last));
        const position = this.split.positions[this.index];
        for (const button of this.el.querySelectorAll(".o_ems_walkout_step")) {
            button.disabled = this.index === (Number(button.dataset.step) < 0 ? 0 : last);
        }
        this.el.querySelector(".o_ems_walkout_slider").value = position.hours;
        this.el.querySelector("input[name='vote_until']").value = position.value;
        this._text(".o_ems_walkout_split_vote_until", position.label);
        this._text(".o_ems_walkout_split_vote_hours", position.hours);
        this._text(".o_ems_walkout_split_join_hours", position.join_hours);
        const vote = this._percent(position.hours);
        this.el.querySelector(".o_ems_walkout_split_vote").style.width = `${vote}%`;
        this.el.querySelector(".o_ems_walkout_split_join").style.width = `${100 - vote}%`;
        const stretch = this.el.querySelector(".o_ems_walkout_split_stretch");
        stretch.style.left = `${vote}%`;
        stretch.style.width = `${this._percent(this.split.positions[last].hours) - vote}%`;
    },

    /** Where `hours` fall on the bar, which spans the whole time. */
    _percent(hours) {
        return 100 * hours / this.split.total;
    },

    _text(selector, text) {
        for (const element of this.el.querySelectorAll(selector)) {
            element.textContent = text;
        }
    },

    _show(selector, visible) {
        this.el.querySelector(selector).classList.toggle("d-none", !visible);
    },
});
