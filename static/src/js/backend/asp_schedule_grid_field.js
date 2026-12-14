/** @odoo-module **/

import { useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { ScheduleGridField } from "./schedule_grid_field";
import { WEEKDAYS } from "./schedule_grid_geometry";

const ATTENDANCE_FIELDS = ["dayofweek", "hour_from", "hour_to", "schedule_season"];

// Issue #899: the Schedule tab of an administration and services employee. Same week grid as the
// teachers', but each block is just its working hours, in one of two seasons (winter, or summer on
// the days inside a summer period), and nothing teaching related is loaded: a staff member reading
// their own schedule on My Profile has no access to it. Saved through
// hr.employee.ems_apply_asp_schedule(), both seasons at once.
export class AspScheduleGridField extends ScheduleGridField {
    static template = "ems.AspScheduleGridField";

    setup() {
        // Before super.setup(): it loads the record's data, which writes here.
        this.season = useState({ value: "winter" });
        this.seasonHours = useState({ winter: 0, summer: 0 });
        super.setup();
    }

    async _loadCatalog() {}

    async _loadRecordData(record = this.props.record) {
        const calendar = record.data.resource_calendar_id;
        const hours = record.data.has_own_schedule && calendar
            ? await this.orm.call("resource.calendar", "get_schedule_season_hours", [[calendar[0]]])
            : {};
        this.seasonHours.winter = hours.winter || 0;
        this.seasonHours.summer = hours.summer || 0;
    }

    get hasOwnSchedule() {
        return !!this.props.record.data.has_own_schedule;
    }

    get seasons() {
        return [
            { value: "winter", label: _t("Winter") },
            { value: "summer", label: _t("Summer") },
        ];
    }

    showSeason(season) {
        this.season.value = season;
    }

    // Until their first save a staff member is on a shared calendar, which isn't their schedule.
    get savedEntries() {
        return this.hasOwnSchedule ? super.entries : [];
    }

    get entries() {
        return this.savedEntries.filter((entry) => entry.data.schedule_season === this.season.value);
    }

    // Every block of a staff schedule is a working day, typed or not (issue #992): the teachers'
    // grid hides a block with no type and no subject as an empty slot, which hid a whole week whose
    // hours the summary above it still counted.
    entryIsBlank() {
        return false;
    }

    // The profile of somebody who can't edit it: they may not be allowed to read the record the
    // PDF is printed from.
    get canPrint() {
        return this.canEdit || !("employee_id" in this.props.record.data);
    }

    // ── Edit mode ────────────────────────────────────────────────────────────

    _normalizeEntry(raw) {
        const data = raw.data || raw;
        return { ...super._normalizeEntry(raw), season: data.schedule_season };
    }

    _cardFromNormalized(normalized) {
        return { ...super._cardFromNormalized(normalized), season: normalized.season };
    }

    // One buffer holds both seasons' cards; only the ones of the season on screen are shown.
    _fillBuffer(entries) {
        this._nextCardId = 1;
        const cards = entries.map((raw) => this._normalizeEntry(raw)).map((normalized) => ({
            dayofweek: normalized.dayofweek,
            card: this._cardFromNormalized(normalized),
        }));
        for (const dayIndex of WEEKDAYS) {
            const day = cards.filter((item) => item.dayofweek === dayIndex).map((item) => item.card);
            this._sortCards(day);
            this.buffer[dayIndex] = day;
        }
    }

    cardsForDay(dayIndex) {
        return this.buffer[dayIndex].filter((card) => card.season === this.season.value);
    }

    addCard(dayIndex) {
        const cards = this.cardsForDay(dayIndex);
        const hourFrom = cards.length ? cards[cards.length - 1].hourTo : 8;
        this.buffer[dayIndex].push({ ...this._blankCard(hourFrom, hourFrom + 1), season: this.season.value });
        this._sortCards(this.buffer[dayIndex]);
        this.dirty.value = true;
    }

    copyWinterToSummer() {
        for (const dayIndex of WEEKDAYS) {
            const winter = this.buffer[dayIndex].filter((card) => card.season === "winter");
            const summer = winter.map((card) => ({ ...card, id: this._nextCardId++, season: "summer" }));
            this.buffer[dayIndex] = [...winter, ...summer];
            this._sortCards(this.buffer[dayIndex]);
        }
        this.dirty.value = true;
    }

    startEdit() {
        this._fillBuffer(this.savedEntries);
        this._pendingSourceFrameworkId = false;
        this.dirty.value = false;
        this.editing.value = true;
    }

    // ── New (staff template or copy from a colleague) ────────────────────────

    get frameworkDomain() {
        return [["is_framework", "=", true], ["is_asp_schedule", "=", true]];
    }

    get colleagueDomain() {
        return [["employee_type", "=", "asp"], ["resource_calendar_id.is_asp_schedule", "=", true]];
    }

    get frameworksLabel() {
        return _t("Staff templates");
    }

    get colleaguesLabel() {
        return _t("Copy from a colleague");
    }

    // Unlike a teacher's framework, a staff template's hours are copied as they are.
    async loadNewSource() {
        if (!this.newPanel.value) {
            return;
        }
        const calendarId = Number(this.newPanel.value.slice(2));
        const isTemplate = this.newPanel.value[0] === "f";
        this.newPanel.open = false;
        this._fillBuffer(await this.orm.searchRead(
            "resource.calendar.attendance", [["calendar_id", "=", calendarId]], ATTENDANCE_FIELDS));
        this._pendingSourceFrameworkId = isTemplate ? calendarId : await this._readSourceFrameworkId(calendarId);
        this.dirty.value = true;
        this.editing.value = true;
    }

    async save() {
        if (!this.dirty.value) {
            this.editing.value = false;
            return;
        }
        const cells = WEEKDAYS.flatMap((dayIndex) => this.buffer[dayIndex].map((card) => ({
            dayofweek: String(dayIndex),
            hour_from: card.hourFrom,
            hour_to: card.hourTo,
            schedule_season: card.season,
        })));
        await this.orm.call("hr.employee", "ems_apply_asp_schedule",
            [[this._employeeIdFor(this.props.record)], cells, this._pendingSourceFrameworkId || false]);
        await this.props.record.load();
        await this._loadRecordData();
        this.editing.value = false;
        this.dirty.value = false;
    }
}

export const aspScheduleGridField = {
    component: AspScheduleGridField,
    supportedTypes: ["one2many"],
};

registry.category("fields").add("asp_schedule_grid", aspScheduleGridField);
