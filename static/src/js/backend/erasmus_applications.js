/** @odoo-module **/

import { onWillStart, onWillUpdateProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { EmsErasmusBoardHeader } from "@ems/js/backend/erasmus_board_header";

// Issue #1065 - the tabs with their counts and the one button of a call's applications. Odoo has no
// tabs with counts over a view, so they sit above its own kanban and only toggle the search view's
// filters (tab_*): the records, the pager of the form and the breadcrumb stay native.
const TABS = ["review", "waiting", "ready"];

export class EmsErasmusApplicationsHeader extends EmsErasmusBoardHeader {
    static props = { callId: Number };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        onWillStart(() => this.load());
        onWillUpdateProps(() => this.load());
    }

    async load() {
        this.board = await this.orm.call("ems.erasmus.application", "ems_review_board", [this.props.callId]);
    }

    get title() {
        return _t("Applications");
    }

    get buttonLabel() {
        return this.board.can_admit && this.board.ready.length ? this.admitLabel : false;
    }

    run() {
        return this.admit();
    }

    item(tab) {
        return Object.values(this.env.searchModel.searchItems).find((item) => item.name === `tab_${tab}`);
    }

    isActive(tab) {
        return this.env.searchModel.query.some((part) => part.searchItemId === this.item(tab)?.id);
    }

    get tabs() {
        const waiting = this.board.audience === "staff" ? _t("Waiting for the teacher") : _t("Waiting for the student");
        const labels = { review: _t("To review"), waiting, ready: this.board.ready_label };
        const tabs = TABS.map((key) => ({
            key,
            label: labels[key],
            count: this.board[key].length,
            active: this.isActive(key),
        }));
        const none = !tabs.some((tab) => tab.active);
        return [...tabs, { key: "all", label: this.board.all_label, count: this.board.total, active: none }];
    }

    get admitLabel() {
        const count = this.board.ready.length;
        return count === 1 ? _t("Admit the ready one") : _t("Admit the %s ready ones", count);
    }

    select(key) {
        const searchModel = this.env.searchModel;
        const toggled = TABS.filter((tab) => this.isActive(tab) !== (tab === key)).map((tab) => this.item(tab).id);
        // One reload, however many filters change.
        searchModel.blockNotification = true;
        toggled.slice(0, -1).forEach((id) => searchModel.toggleSearchItem(id));
        searchModel.blockNotification = false;
        if (toggled.length) {
            searchModel.toggleSearchItem(toggled.at(-1));
        }
    }

    admit() {
        const count = this.board.ready.length;
        this.dialog.add(ConfirmationDialog, {
            title: this.admitLabel,
            body: count === 1
                ? _t("The application that is ready will be admitted. Continue?")
                : _t("The %s applications that are ready will be admitted. Continue?", count),
            confirmLabel: _t("Admit"),
            confirm: async () => {
                const result = await this.orm.call("ems.erasmus.application", "ems_admit_ready", [this.props.callId]);
                await this.action.doAction(result);
            },
            cancel: () => {},
        });
    }
}

export class EmsErasmusApplicationsController extends KanbanController {
    static template = "ems.ErasmusApplicationsView";
    static components = { ...KanbanController.components, EmsErasmusApplicationsHeader };

    get emsCallId() {
        return this.props.context.default_call_id;
    }
}

registry.category("views").add("ems_erasmus_applications", {
    ...kanbanView,
    Controller: EmsErasmusApplicationsController,
});
