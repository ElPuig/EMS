/** @odoo-module **/

import { Component, onWillStart, onWillUpdateProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";

// Issue #1065 - the evaluator's own interviews or plan ratings: a title, the progress of each call, one
// button for the next one and a line each. Odoo's kanban has no progress per group nor one card per
// group, so ems_score_board draws it; opening a line is the view's own (breadcrumb and pager).
export class EmsErasmusScoreList extends Component {
    static template = "ems.ErasmusScoreList";
    static props = { resModel: String, domain: Array, open: Function, help: { optional: true } };

    setup() {
        this.orm = useService("orm");
        onWillStart(() => this.load(this.props));
        onWillUpdateProps((props) => this.load(props));
    }

    async load(props) {
        this.board = await this.orm.call(props.resModel, "ems_score_board", [props.domain]);
    }

    open(id) {
        this.props.open(id, this.board.ids);
    }
}

export class EmsErasmusScoreController extends KanbanController {
    static template = "ems.ErasmusScoreView";
    static components = { ...KanbanController.components, EmsErasmusScoreList };

    openScore(resId, activeIds) {
        this.props.selectRecord(resId, { activeIds });
    }
}

registry.category("views").add("ems_erasmus_scores", { ...kanbanView, Controller: EmsErasmusScoreController });
