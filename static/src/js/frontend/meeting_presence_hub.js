/** @odoo-module **/

import { Component, onWillDestroy, useRef, useState } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useTagReader } from "@ems/js/frontend/tag_reader";

// How long the meetings of whoever passed their tag stay on screen when nobody picks one.
const RESULT_MS = 30000;
// How long the question of when the kiosk opens waits for an answer (it starts again with every
// change of the minutes).
const ASK_MS = 60000;
const MINUTES_PER_DAY = 24 * 60;

/**
 * The meetings page (issue #526), mounted by the public component service on /ems/meetings: the
 * fixed address the computers with a reader keep open. Passing a tag lists the meetings its owner
 * can open today, or goes straight to the only one. Picking a meeting whose kiosk is not open yet
 * asks when it should open (issue #1058): right now, or some minutes before the start. Then the
 * page goes to the kiosk (which leads back here), with the person already marked present if they
 * are convened. Nobody answering clears the page. Tags are read like on the kiosk (see
 * useTagReader), and every word comes from props.labels, already translated by the server.
 */
export class MeetingPresenceHub extends Component {
    static template = "ems.MeetingPresenceHub";
    static props = {
        labels: Object,
        showCodeBox: Boolean,
    };

    setup() {
        this.input = useRef("barcodeInput");
        // status: '' waiting for a tag, 'ok', 'none' (nothing to open today), 'unknown', 'forbidden'
        // or 'error'. asking: the meeting whose opening is being asked, with the minutes typed.
        this.state = useState({ status: "", employeeName: "", meetings: [], asking: null, minutes: 0 });
        // The tag the meetings were listed for: the server checks it again when one is picked.
        this.barcode = "";
        this.resetTimeout = null;
        onWillDestroy(() => clearTimeout(this.resetTimeout));
        useTagReader((code) => this.scan(code));
    }

    get labels() {
        return this.props.labels;
    }

    /** The code box (outside production only): typing there and pressing Enter reads a tag. */
    onSubmit(ev) {
        ev.preventDefault();
        const code = this.input.el.value.trim();
        this.input.el.value = "";
        if (code) {
            this.scan(code);
        }
    }

    reset() {
        clearTimeout(this.resetTimeout);
        this.barcode = "";
        Object.assign(this.state, { status: "", employeeName: "", meetings: [], asking: null, minutes: 0 });
    }

    resetLater(ms) {
        clearTimeout(this.resetTimeout);
        this.resetTimeout = setTimeout(() => this.reset(), ms);
    }

    async scan(barcode) {
        let result;
        try {
            result = await rpc("/ems/meetings/scan", { barcode });
        } catch {
            result = { status: "error" };
        }
        this.barcode = barcode;
        Object.assign(this.state, {
            status: result.status,
            employeeName: result.employee_name || "",
            meetings: result.meetings || [],
            asking: null,
        });
        this.resetLater(RESULT_MS);
        if (this.state.meetings.length === 1) {
            this.choose(this.state.meetings[0]);
        }
    }

    /** A meeting already open goes straight to its kiosk; one not open yet asks when to open it. */
    choose(meeting) {
        if (meeting.status === "open") {
            this.start(meeting);
            return;
        }
        Object.assign(this.state, { asking: meeting, minutes: meeting.lead_minutes });
        this.resetLater(ASK_MS);
    }

    cancel() {
        if (this.state.meetings.length > 1) {
            this.state.asking = null;
            this.resetLater(RESULT_MS);
        } else {
            this.reset();
        }
    }

    onMinutesInput() {
        this.resetLater(ASK_MS);
    }

    get askText() {
        return this.labels.ask.replace("%(time)s", this.state.asking.start);
    }

    get minutesValid() {
        const minutes = this.state.minutes;
        return Number.isInteger(minutes) && minutes >= 1 && minutes <= this.state.asking.max_lead_minutes;
    }

    /** When the kiosk will open with the minutes typed, worked out from the server's own figures. */
    get preview() {
        const meeting = this.state.asking;
        if (!this.minutesValid) {
            return this.labels.invalid_minutes.replace("%(max)s", meeting.max_lead_minutes);
        }
        if (this.state.minutes >= meeting.minutes_to_start) {
            return this.labels.opens_now;
        }
        const minute = (meeting.start_minute - this.state.minutes + MINUTES_PER_DAY) % MINUTES_PER_DAY;
        const time = `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;
        return this.labels.opens_at.replace("%(time)s", time);
    }

    startNow() {
        this.start(this.state.asking, "now");
    }

    confirmLead(ev) {
        ev.preventDefault();
        if (this.minutesValid) {
            this.start(this.state.asking, "lead", this.state.minutes);
        }
    }

    async start(meeting, mode, minutes) {
        let result;
        try {
            result = await rpc("/ems/meetings/start", {
                barcode: this.barcode,
                presence_id: meeting.id,
                mode: mode || null,
                minutes: minutes ?? null,
            });
        } catch {
            result = { status: "error" };
        }
        if (result.status === "ok") {
            clearTimeout(this.resetTimeout);
            window.location.assign(result.url);
            return;
        }
        // A refused number of minutes only comes from a page that skipped its own check.
        const status = result.status === "invalid_minutes" ? "error" : result.status;
        Object.assign(this.state, { status, asking: null, meetings: [] });
        this.resetLater(RESULT_MS);
    }
}

registry.category("public_components").add("ems.meeting_presence_hub", MeetingPresenceHub);
