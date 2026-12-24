/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useSetupAction } from "@web/search/action_hook";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";

// The "Sort by" of the quality records' cards (issue #889): Odoo's kanban has no control to sort with.
// The order is the model's own, as when sorting a list by a header, so the native code does the rest: it
// is kept on filtering and on coming back from a record. The server sorts type, state and rating by
// what they mean (ems.quality.issue._order_field_to_sql).

const NEWEST = [{ name: "entry_date", asc: false }, { name: "id", asc: false }];
// The first one is the records' own order.
const ORDERS = [
    { key: "newest", label: _t("Newest first"), orderBy: NEWEST },
    { key: "oldest", label: _t("Oldest first"), orderBy: [{ name: "entry_date", asc: true }, { name: "id", asc: true }] },
    { key: "type", label: _t("Type"), orderBy: [{ name: "type", asc: true }, ...NEWEST] },
    { key: "rating", label: _t("Highest rating first"), orderBy: [{ name: "rating", asc: false }, ...NEWEST] },
    { key: "state", label: _t("State"), orderBy: [{ name: "state", asc: true }, ...NEWEST] },
    { key: "code", label: _t("Code"), orderBy: [{ name: "code", asc: true }] },
];

export class QualityIssueKanbanController extends KanbanController {
    static template = "ems.QualityIssueKanban";

    setup() {
        super.setup();
        // As the list does: a favourite saved from here keeps the order.
        useSetupAction({ getOrderBy: () => this.model.root.orderBy });
    }

    get orders() {
        return ORDERS;
    }

    // Empty when a favourite sorts by something else.
    get currentOrder() {
        const term = this.model.root.orderBy.find(({ name }) => name !== "__count");
        if (!term) {
            return ORDERS[0].key;
        }
        const matches = ({ orderBy }) => orderBy[0].name === term.name && orderBy[0].asc === (term.asc !== false);
        return ORDERS.find(matches)?.key || "";
    }

    sortBy(key) {
        const { orderBy } = ORDERS.find((order) => order.key === key);
        return this.model.root.load({ offset: 0, orderBy });
    }
}

registry.category("views").add("ems_quality_issue_kanban", {
    ...kanbanView,
    Controller: QualityIssueKanbanController,
});
