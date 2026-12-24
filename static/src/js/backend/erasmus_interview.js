/** @odoo-module **/

import { Component, onWillUnmount, onWillUpdateProps, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { serverNow, syncServerClock } from "@ems/js/backend/server_clock";

// Issue #1065 - the interview on one screen (computer and tablet): large score buttons, each one
// saved on the server as it is tapped, the question and level descriptors of the criterion in use,
// and a review before submitting. A native radio field only saves with the whole form and says
// nothing about it, hence the widget. See docs/en/developers/erasmus/erasmus.md.

const MODEL = "ems.erasmus.interview";
const GENERAL = ["motivation", "maturity", "difficulties", "money_management"];
const ENGLISH = ["comprehension", "fluency", "accuracy"];
const CRITERIA = [...GENERAL, ...ENGLISH];
const RETRY_MS = 3000;
const TIMER_SECONDS = 15 * 60;

// Issue #970: every interview asks the same questions, read aloud as written, so the scores can
// be compared. The English conversation's are asked in English, so they are not translated.
const QUESTIONS = {
    motivation: _t("Why do you want to do your work placement abroad? What do you want to learn there that you would not learn here?"),
    maturity: _t("Imagine you share accommodation and there are problems living together: your flatmate is sloppy, does not help... How would you handle it?"),
    difficulties: _t("Imagine that at the company you do not do the tasks you had in mind, or you do repetitive ones and you do not feel comfortable. How would you handle it?"),
    money_management: _t("How will you organise the trip, the accommodation and the money for the month? What budget do you think you will need?"),
};
const ENGLISH_QUESTIONS = [
    "Tell us about yourself and what you are studying.",
    "What tasks would you like to do in a company in your field?",
    "How would you tell your supervisor, in an appropriate way, about a problem or a situation that worries you?",
];

// The scores tapped and not yet on the server, per interview, in memory only (never in the
// browser's storage). It outlives the screen, so a save goes on retrying after leaving it. One
// write at a time, always with the latest value of each criterion: the last tap wins.
const SAVERS = new Map();

class ScoreSaver {
    constructor(orm, resId) {
        this.orm = orm;
        this.resId = resId;
        this.local = {};
        this.pending = {};
        this.running = false;
        this.status = "";
        this.error = "";
        this.listeners = new Set();
    }

    get dirty() {
        return this.running || Object.keys(this.pending).length > 0;
    }

    notify(status) {
        this.status = status;
        for (const listener of this.listeners) {
            listener();
        }
    }

    set(name, value) {
        this.local[name] = value;
        this.pending[name] = value;
        this.run();
    }

    async run() {
        if (this.running) {
            return;
        }
        this.running = true;
        this.error = "";
        while (Object.keys(this.pending).length) {
            const values = this.pending;
            this.pending = {};
            if (this.status !== "offline") {
                this.notify("saving");
            }
            try {
                await this.orm.write(MODEL, [this.resId], values);
            } catch (error) {
                if (error instanceof ConnectionLostError) {
                    this.pending = { ...values, ...this.pending };
                    this.notify("offline");
                    await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
                } else {
                    // Refused by the server: the screen goes back to what it keeps.
                    for (const name in values) {
                        if (!(name in this.pending)) {
                            delete this.local[name];
                        }
                    }
                    this.error = error.data?.message || error.message;
                }
            }
        }
        this.running = false;
        this.notify(this.error ? "refused" : "saved");
    }

    /** True once everything is on the server; false as soon as something cannot be saved. */
    settled() {
        return new Promise((resolve) => {
            const check = () => {
                if (!this.dirty || this.status === "offline") {
                    this.listeners.delete(check);
                    resolve(!this.dirty && this.status !== "refused");
                }
            };
            this.listeners.add(check);
            check();
        });
    }
}

window.addEventListener("beforeunload", (ev) => {
    if ([...SAVERS.values()].some((saver) => saver.dirty)) {
        ev.preventDefault();
        ev.returnValue = "";
    }
});

export class EmsErasmusInterviewReview extends Component {
    static template = "ems.ErasmusInterviewReview";
    static components = { Dialog };
    static props = { close: Function, title: String, parts: Array, total: String, warning: String, confirm: Function };

    async submit() {
        await this.props.confirm();
        this.props.close();
    }
}

export class EmsErasmusInterviewScoring extends Component {
    static template = "ems.ErasmusInterviewScoring";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.state = useState({ current: null, tick: 0, seconds: TIMER_SECONDS, running: false });
        this.refresh = () => this.state.tick++;
        this.attach(this.props.record.resId);
        onWillUpdateProps((props) => {
            if (props.record.resId !== this.saver.resId) {
                this.saver.listeners.delete(this.refresh);
                this.attach(props.record.resId);
                this.pause();
                Object.assign(this.state, { current: null, seconds: TIMER_SECONDS });
            }
        });
        onWillUnmount(() => {
            this.saver.listeners.delete(this.refresh);
            this.pause();
        });
        useSetupAction({ beforeLeave: () => this.beforeLeave() });
    }

    attach(resId) {
        let saver = SAVERS.get(resId);
        if (!saver?.dirty) {
            // Freshly loaded from the server: nothing of ours to put on top.
            saver = new ScoreSaver(this.env.services.orm.silent, resId);
            SAVERS.set(resId, saver);
        }
        this.saver = saver;
        saver.listeners.add(this.refresh);
    }

    async beforeLeave() {
        if (!this.saver.dirty || (await this.saver.settled())) {
            return true;
        }
        return new Promise((resolve) => {
            this.dialog.add(ConfirmationDialog, {
                title: _t("A score is not saved yet"),
                body: _t("EMS keeps trying while this window stays open. Leave this interview anyway?"),
                confirmLabel: _t("Leave"),
                confirm: () => resolve(true),
                cancel: () => resolve(false),
            }, { onClose: () => resolve(false) });
        });
    }

    get data() {
        return this.props.record.data;
    }

    get editable() {
        return this.data.state === "draft";
    }

    score(name) {
        return (name in this.saver.local ? this.saver.local[name] : this.data[name]) || false;
    }

    get current() {
        return this.state.current || CRITERIA.find((name) => !this.score(name)) || CRITERIA[0];
    }

    label(name) {
        return this.props.record.fields[name].string;
    }

    get options() {
        return this.props.record.fields.motivation.selection;
    }

    /** The level descriptors are the field's help, one line per level. */
    get levels() {
        return (this.props.record.fields[this.current].help || "").split(/\s+(?=[135]:)/);
    }

    get question() {
        return QUESTIONS[this.current];
    }

    get englishQuestions() {
        return ENGLISH_QUESTIONS;
    }

    sum(names) {
        return names.reduce((total, name) => total + Number(this.score(name) || 0), 0);
    }

    get parts() {
        // A part with nothing scored shows a dash, never a 0.
        const part = (key, names, title) => ({
            key,
            title: title(names.some((name) => this.score(name)) ? this.sum(names) : "-"),
            criteria: names.map((name) => ({ name, label: this.label(name), score: this.score(name) })),
        });
        return [
            part("general", GENERAL, (sum) => _t("General part: %s of 20", sum)),
            part("english", ENGLISH, (sum) => _t("English part: %s of 15", sum)),
        ];
    }

    get total() {
        return _t("%s of 35", this.sum(CRITERIA));
    }

    get left() {
        const count = CRITERIA.filter((name) => !this.score(name)).length;
        if (!count) {
            return _t("All scored");
        }
        return count === 1 ? _t("1 criterion left") : _t("%s criteria left", count);
    }

    get saveText() {
        return {
            saving: _t("Saving..."),
            saved: _t("Saved"),
            offline: _t("Not saved: no connection, trying again"),
            refused: _t("Not saved: %s", this.saver.error),
        }[this.saver.status] || "";
    }

    get context() {
        return [this.data.modality_name, this.data.interview_place].filter(Boolean).join(" · ");
    }

    pick(name, value) {
        this.state.current = name;
        if (this.editable && this.score(name) !== value) {
            this.saver.set(name, value);
            this.refresh();
        }
    }

    // The timer only informs: nothing is stored and it never submits or blocks.
    start() {
        this.state.running = true;
        let last = performance.now();
        this.timer = setInterval(() => {
            const now = performance.now();
            this.state.seconds = Math.max(0, this.state.seconds - (now - last) / 1000);
            last = now;
        }, 500);
    }

    pause() {
        clearInterval(this.timer);
        this.state.running = false;
    }

    get clock() {
        const seconds = Math.ceil(this.state.seconds);
        return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
    }

    get timerNotice() {
        if (!this.state.seconds) {
            return _t("Time is up");
        }
        return this.state.seconds <= 120 ? _t("Two minutes or less left") : "";
    }

    async review() {
        if (!(await this.saver.settled())) {
            this.notification.add(_t("A score is not saved: it cannot be submitted yet."), { type: "danger" });
            return;
        }
        // The notes, by the form's own save.
        if (!(await this.props.record.save())) {
            return;
        }
        await syncServerClock(this.orm);
        const missing = CRITERIA.filter((name) => !this.score(name)).map((name) => this.label(name));
        let warning = "";
        if (missing.length) {
            warning = _t("Score every criterion first: %s", missing.join(", "));
        } else if (!this.data.interview_date) {
            warning = _t("Set the interview date first: an interview is submitted once it has taken place.");
        } else if (this.data.interview_date > serverNow()) {
            warning = _t("The interview has not started yet: it can be submitted from then on.");
        }
        this.dialog.add(EmsErasmusInterviewReview, {
            title: this.data.partner_id[1],
            parts: this.parts,
            total: this.total,
            warning,
            confirm: () => this.submit(),
        });
    }

    async submit() {
        const resId = this.props.record.resId;
        if (this.data.evaluator_id[0] !== user.userId) {
            await this.orm.call(MODEL, "action_submit", [[resId]]);
            await this.props.record.load();
            return;
        }
        const action = await this.orm.call(MODEL, "action_submit_next", [[resId]]);
        await this.action.doAction(action, action.res_id
            ? { stackPosition: "replaceCurrentAction" } : { clearBreadcrumbs: true });
    }
}

registry.category("view_widgets").add("ems_erasmus_interview_scoring", {
    component: EmsErasmusInterviewScoring,
});
