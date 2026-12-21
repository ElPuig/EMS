/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { deserializeDate, deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { Component, onWillStart, useState } from "@odoo/owl";
import { serverNow, syncServerClock } from "./server_clock";

// Issue #1001 - "Pendent", the first entry of Erasmus+ (the V13 prototype's look): the one task to
// do now ("Ara toca"), then "Per fer" and "En espera", five each and "Mostra'n més". It keeps
// nothing: the server computes it all when the screen opens (ems.erasmus.pending.get_pending, see
// models/erasmus/pending.py), and this only paints it and calls its actions.

const VISIBLE_ROWS = 5;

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

export class ErasmusPending extends Component {
    static template = "ems.ErasmusPending";
    static components = { Dropdown, DropdownItem };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.state = useState({ data: null, expanded: { todo: false, waiting: false } });
        onWillStart(async () => {
            await syncServerClock(this.orm);
            await this.load();
        });
    }

    async load() {
        this.state.data = await this.orm.call("ems.erasmus.pending", "get_pending", []);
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
            // Issue #1054: the scores a row groups, under their call: the row's count changes.
            return this.openList(item.subtitle, item.res_model, item.res_ids);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: item.res_model,
            res_id: item.res_id,
            views: [[item.view_id || false, "form"]],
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
