/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { deserializeDate, deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { Component, onWillStart, useState } from "@odoo/owl";
import { isMyTurn } from "./erasmus_board_header";
import { serverNow, syncServerClock } from "./server_clock";

// Issues #1056 and #1065 - "Inici" ("Pendent" until #1056, #1001), the first entry of Erasmus+. The
// Erasmus+ team reads a large card per call under way, each with its own button, and below, folded in one
// line each, the group mobilities and the other tasks. Whoever is not in the team reads the most urgent of
// their tasks and then "Per fer" and "En espera", five each and "Mostra'n més". It keeps nothing but
// whether the groups were unfolded: the server computes it all when the screen opens
// (ems.erasmus.pending.get_pending, see models/erasmus/pending.py), and this only paints it and calls its
// actions.

const VISIBLE_ROWS = 5;
const GROUPS_OPEN_KEY = "ems.erasmus_inici.groups_open";
const ICONS = { group: "fa-users", task: "fa-file-text-o" };

// Postpone a task (the prototype's "Ajorna"): until a later day, saying why.
class ErasmusPostponeDialog extends Component {
    static template = "ems.ErasmusPostponeDialog";
    static components = { Dialog };
    static props = { item: Object, onConfirm: Function, close: Function };

    setup() {
        this.state = useState({ until: serverNow().plus({ days: 1 }).toISODate(), reason: "", error: "" });
        this.minDate = this.state.until;
    }

    async confirm() {
        if (!this.state.reason.trim()) {
            this.state.error = _t("Say why it is postponed.");
            return;
        }
        await this.props.onConfirm(this.state.until, this.state.reason);
        this.props.close();
    }
}

// A group mobility's row, and the first thing of whoever is not in the team (issue #1056).
class ErasmusProcessRow extends Component {
    static template = "ems.ErasmusProcessRow";
    static components = { Dropdown, DropdownItem };
    static props = {
        row: Object,
        first: { type: Boolean, optional: true },
        open: Function,
        postpone: Function,
        recover: Function,
    };

    get icon() {
        return ICONS[this.props.row.kind] || ICONS.task;
    }

    // "Continue" when it is the reader's turn; "Open" when it is somebody else's.
    get isMine() {
        return isMyTurn(this.props.row.turn);
    }

    get dateText() {
        const { date, late, turn } = this.props.row;
        if (!date) {
            return "";
        }
        const day = formatDate(deserializeDate(date));
        return late || turn === "late" ? _t("It was due on %s", day) : _t("Until %s", day);
    }

    // The bar in words, for a screen reader: colours alone say nothing.
    blockTitle(block) {
        return {
            past: _t("Done"),
            mine: _t("Your turn"),
            late: _t("Late: your turn"),
            waiting: _t("Waiting for somebody else"),
            next: _t("Not started yet"),
            skip: _t("Not applicable"),
        }[block.state];
    }
}

// A call under way (issue #1065): how many applied, where it is and what comes now.
class ErasmusCallCard extends ErasmusProcessRow {
    static template = "ems.ErasmusCallCard";

    // The block of the path the call is at; none once every step is done.
    get position() {
        return this.props.row.blocks.findIndex((block) => isMyTurn(block.state) || block.state === "waiting");
    }

    get phase() {
        return this.position < 0 ? _t("Done") : this.props.row.blocks[this.position].label;
    }

    get step() {
        const total = this.props.row.blocks.length;
        return _t("Step %(step)s of %(total)s", { step: this.position < 0 ? total : this.position + 1, total });
    }
}

export class ErasmusPending extends Component {
    static template = "ems.ErasmusPending";
    static components = { Dropdown, DropdownItem, ErasmusProcessRow, ErasmusCallCard };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.state = useState({
            data: null,
            expanded: { todo: false, waiting: false },
            groupsOpen: browser.localStorage.getItem(GROUPS_OPEN_KEY) === "1",
        });
        onWillStart(async () => {
            await syncServerClock(this.orm);
            await this.load();
        });
    }

    async load() {
        this.state.data = await this.orm.call("ems.erasmus.pending", "get_pending", []);
    }

    // Everything that is the reader's, the folded tasks included. The team's cards say it themselves:
    // only when there is nothing.
    get summary() {
        const { total } = this.state.data;
        if (!total) {
            return _t("All up to date. Nothing is your turn now.");
        }
        return total === 1
            ? _t("One thing is your turn.")
            : _t("%s things are your turn. Start with this one.", total);
    }

    // What the folded line of the groups says: how many there are and how many need the reader.
    get groupsSummary() {
        const { groups } = this.state.data;
        const mine = groups.filter((row) => isMyTurn(row.turn)).length;
        const late = groups.filter((row) => row.late).length;
        const parts = [_t("%s under way.", groups.length)];
        if (!mine) {
            parts.push(_t("None needs anything from you."));
        } else {
            parts.push(mine === 1 ? _t("1 needs something from you.") : _t("%s need something from you.", mine));
        }
        if (late) {
            parts.push(late === 1 ? _t("1 is late.") : _t("%s are late.", late));
        }
        return parts.join(" ");
    }

    // The documents to review together are work to do too, a row per type of document.
    get pendingCount() {
        return this.state.data.todo.length + this.state.data.joint_review.length;
    }

    get othersSummary() {
        const pending = this.pendingCount;
        if (pending) {
            return pending === 1 ? _t("1 pending") : _t("%s pending", pending);
        }
        const waiting = this.state.data.waiting.length;
        return waiting ? _t("Nothing pending. %s waiting for others.", waiting) : _t("Nothing pending");
    }

    get hasOthers() {
        const { todo, waiting, upcoming, joint_review } = this.state.data;
        return Boolean(todo.length || waiting.length || upcoming.length || joint_review.length);
    }

    onToggleGroups(ev) {
        this.state.groupsOpen = ev.target.open;
        browser.localStorage.setItem(GROUPS_OPEN_KEY, ev.target.open ? "1" : "0");
    }

    openCalls() {
        return this.action.doAction("ems.action_erasmus_call");
    }

    rows(group) {
        const items = this.state.data[group];
        return this.state.expanded[group] ? items : items.slice(0, VISIBLE_ROWS);
    }

    hasMore(group) {
        return this.state.data[group].length > VISIBLE_ROWS;
    }

    toggle(group) {
        this.state.expanded[group] = !this.state.expanded[group];
    }

    formatDay(value) {
        return value ? formatDate(deserializeDate(value)) : "";
    }

    formatMoment(value) {
        return value ? formatDateTime(deserializeDateTime(value)) : "";
    }

    open(item) {
        if (item.res_ids?.length > 1) {
            // The scores a row groups (issue #1054) or the mobilities at one step (#1056), under their
            // call: the row's count changes.
            return this.openList(item.subtitle, item.res_model, item.res_ids);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: item.res_model,
            res_id: item.res_id,
            views: [[item.view_id || false, "form"]],
            // The step the row names, which the path's card then shows (issue #1065).
            context: item.step_key ? { ems_step_key: item.step_key } : {},
        });
    }

    openList(name, model, ids) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            domain: [["id", "in", ids]],
            views: [[false, "list"], [false, "form"]],
        });
    }

    postpone(item) {
        this.dialog.add(ErasmusPostponeDialog, {
            item,
            onConfirm: async (until, reason) => {
                await this.orm.call("mail.activity", "action_ems_postpone", [item.activity_ids, until, reason]);
                await this.load();
            },
        });
    }

    async recover(item) {
        await this.orm.call("mail.activity", "action_ems_recover", [item.activity_ids]);
        await this.load();
    }

    review(group) {
        return this.openList(group.name, "ems.erasmus.mobility", group.mobility_ids);
    }

    remind(group) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remind the batch"),
            body: _t("Email every participant who still has to hand in \"%s\"?", group.name),
            confirmLabel: _t("Send"),
            confirm: async () => {
                const count = await this.orm.call("ems.erasmus.pending", "action_remind_documents", [group.name]);
                this.notification.add(_t("Reminder sent to %s participant(s).", count), { type: "success" });
            },
            cancel: () => {},
        });
    }
}

registry.category("actions").add("ems.erasmus_pending", ErasmusPending);
