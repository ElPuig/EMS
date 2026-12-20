/** @odoo-module **/

import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { registry } from "@web/core/registry";

/**
 * Issue #1002 - an editable list whose rows are ranked against each other: saving one (a student's
 * average) may move the others, and Odoo only refreshes the row saved. The others are read again in
 * one request and refreshed where they are, as Odoo's own multi-edition does (_multiSave), rather
 * than reloading the list: that would reorder it and lose the row being edited next.
 */
export class RankingListController extends ListController {
    async onRecordSaved(record) {
        await super.onRecordSaved(...arguments);
        const others = this.model.root.records.filter((other) => other !== record && other.resId);
        const values = await this.model._loadRecords({
            ...this.model.root.config,
            resIds: others.map((other) => other.resId),
        });
        const byId = new Map(values.map((value) => [value.id, value]));
        for (const other of others) {
            other._applyValues(byId.get(other.resId) || {});
        }
    }
}

registry.category("views").add("ems_ranking_list", { ...listView, Controller: RankingListController });
