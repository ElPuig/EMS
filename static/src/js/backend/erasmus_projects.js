/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { EmsErasmusBoardHeader } from "@ems/js/backend/erasmus_board_header";

// Issue #1065 - "Projects": the native kanban (its cards, search and views) under a title, "New project" and
// the organisational support left of every project (ems.erasmus.project.ems_support_left), which no card
// says and a kanban has no place for. It is read again with the cards, so an expense just added counts.
export class EmsErasmusProjectsModel extends kanbanView.Model {
    async load(params = {}) {
        const [support] = await Promise.all([
            this.orm.call("ems.erasmus.project", "ems_support_left", []),
            super.load(params),
        ]);
        this.emsSupport = support;
        // "Finished", the group's name on every Erasmus+ card screen, is about a mobility or a call.
        const closed = this.root.groups?.find((group) => group.value === "finished");
        if (closed) {
            closed.displayName = _t("Closed projects");
        }
    }
}

export class EmsErasmusProjectsHeader extends EmsErasmusBoardHeader {
    static props = { canCreate: Boolean, create: Function };

    setup() {
        this.tabs = [];
    }

    get title() {
        return _t("Projects");
    }

    get buttonLabel() {
        return this.props.canCreate && _t("New project");
    }

    run() {
        return this.props.create();
    }
}

export class EmsErasmusProjectsController extends KanbanController {
    static template = "ems.ErasmusProjectsView";
    static components = { ...KanbanController.components, EmsErasmusProjectsHeader };

    // Under way and closed tell themselves apart (cards and lines): the first needs no heading. Any other
    // grouping keeps its own.
    get className() {
        const byState = this.model.root.groupBy?.[0] === "card_group";
        return `${super.className} ${byState ? "o_ems_projects_by_state" : ""}`;
    }

    async emsAddExpense() {
        const action = await this.model.orm.call("ems.erasmus.project", "action_add_support_expense", [[]]);
        return this.actionService.doAction(action, { onClose: () => this.model.load() });
    }
}

registry.category("views").add("ems_erasmus_projects", {
    ...kanbanView,
    Controller: EmsErasmusProjectsController,
    Model: EmsErasmusProjectsModel,
});
