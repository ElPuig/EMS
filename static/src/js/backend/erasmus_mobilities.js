/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { EmsErasmusBoardFold, EmsErasmusBoardHeader, isMyTurn } from "@ems/js/backend/erasmus_board_header";

// Issue #1065 - "Mobilities", one screen: the students by month, the staff and the groups, each folded
// in one line. A kanban cannot do it: its groups come from one field of one model, and here they are a
// month, an audience and another model. So the kanban view keeps what is native (the search, the
// switch to the list, the form with its pager) and the server gives the lines
// (ems.erasmus.mobility.ems_board), read again with every search.
export class EmsErasmusMobilitiesModel extends kanbanView.Model {
    async load(params = {}) {
        const domain = params.domain || this.config.domain || [];
        const [board] = await Promise.all([
            this.orm.call("ems.erasmus.mobility", "ems_board", [domain]),
            super.load(params),
        ]);
        this.emsBoard = board;
    }
}

export class EmsErasmusMobilitiesHeader extends EmsErasmusBoardHeader {
    static props = { board: Object };

    setup() {
        this.action = useService("action");
        this.tabs = [];
    }

    get title() {
        return _t("Mobilities");
    }

    get buttonLabel() {
        return this.props.board.can_create_group && _t("New group");
    }

    run() {
        return this.action.doAction("ems.action_erasmus_group_new");
    }
}

export class EmsErasmusMobilitiesBoard extends Component {
    static template = "ems.ErasmusMobilitiesBoard";
    static components = { EmsErasmusBoardFold };
    static props = { board: Object, open: Object, openMobility: Function, seeFinished: Function };

    setup() {
        this.action = useService("action");
    }

    // The first line with something to do, or the first one, until the reader folds or unfolds it.
    isOpen(section) {
        const { board, open } = this.props;
        const first = board.sections.find((line) => line.mine) || board.sections[0];
        return open[section.key] ?? section.key === first.key;
    }

    onToggle(section, open) {
        this.props.open[section.key] = open;
    }

    isMine(row) {
        return isMyTurn(row.turn);
    }

    openRow(section, row) {
        if (row.model === "ems.erasmus.mobility") {
            return this.props.openMobility(row.id, section.rows.map((line) => line.id));
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: row.model,
            res_id: row.id,
            views: [[false, "form"]],
        });
    }

    get finishedText() {
        const { finished } = this.props.board;
        return finished === 1 ? _t("1 mobility") : _t("%s mobilities", finished);
    }

    seeGroups() {
        return this.action.doAction("ems.action_erasmus_group_mobility");
    }
}

export class EmsErasmusMobilitiesController extends KanbanController {
    static template = "ems.ErasmusMobilitiesView";
    static components = { ...KanbanController.components, EmsErasmusMobilitiesHeader, EmsErasmusMobilitiesBoard };

    setup() {
        super.setup();
        this.actionService = useService("action");
        // What was unfolded, as it was when coming back from a mobility.
        this.emsOpen = useState({ ...this.props.state?.emsOpen });
        useSetupAction({ getLocalState: () => ({ emsOpen: { ...this.emsOpen } }) });
    }

    emsOpenMobility(id, activeIds) {
        return this.props.selectRecord(id, { activeIds });
    }

    // The closed ones of the search, in the native list.
    emsSeeFinished() {
        return this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Finished mobilities"),
            res_model: "ems.erasmus.mobility",
            domain: Domain.and([this.model.config.domain, [["card_group", "=", "finished"]]]).toList(),
            views: [[false, "list"], [false, "form"]],
            context: { ems_mobility_short_name: true },
        });
    }
}

registry.category("views").add("ems_erasmus_mobilities", {
    ...kanbanView,
    Controller: EmsErasmusMobilitiesController,
    Model: EmsErasmusMobilitiesModel,
    // The lines are already grouped.
    searchMenuTypes: ["filter", "favorite"],
});
