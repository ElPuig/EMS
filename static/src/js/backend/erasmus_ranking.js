/** @odoo-module **/

import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { EmsErasmusBoardHeader } from "@ems/js/backend/erasmus_board_header";

// Issue #1065 - a call's ranking: one modality at a time, never two mixed. The tabs are the call's
// modalities, so no search filter of the arch can name them: the model adds the chosen one to
// whatever the search asks for.
export class EmsErasmusRankingModel extends kanbanView.Model {
    async load(params = {}) {
        if (params.domain) {
            this.emsDomain = params.domain;
        }
        if (!this.emsBoard) {
            this.emsCallId = (params.context || this.config.context).default_call_id;
            this.emsBoard = await this.orm.call("ems.erasmus.application", "ems_ranking_board", [this.emsCallId]);
            this.emsModality = this.emsBoard.tabs[0]?.id || false;
        }
        const domain = this.emsModality
            ? Domain.and([this.emsDomain, [["modality_id", "=", this.emsModality]]]).toList()
            : this.emsDomain;
        return super.load({ ...params, domain });
    }
}

export class EmsErasmusRankingHeader extends EmsErasmusBoardHeader {
    static props = { model: Object, active: [Number, Boolean] };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.busy = false;
    }

    get title() {
        return _t("Ranking");
    }

    get tabs() {
        return this.props.model.emsBoard.tabs.map((tab) => ({
            key: tab.id,
            label: tab.name,
            count: tab.count,
            active: tab.id === this.props.active,
        }));
    }

    get buttonLabel() {
        return this.props.model.emsBoard.can_prepare && _t("Prepare the provisional resolution");
    }

    async select(key) {
        this.props.model.emsModality = key;
        await this.props.model.load({ offset: 0 });
    }

    // The call's own next step (same method and checks as its button): it never publishes.
    async run() {
        if (this.busy) {
            return;
        }
        this.busy = true;
        try {
            const result = await this.orm.call("ems.erasmus.call", "action_ems_open_provisional", [
                [this.props.model.emsCallId],
            ]);
            await this.action.doAction(result);
        } finally {
            this.busy = false;
        }
    }
}

export class EmsErasmusRankingController extends KanbanController {
    static template = "ems.ErasmusRankingView";
    static components = { ...KanbanController.components, EmsErasmusRankingHeader };
}

registry.category("views").add("ems_erasmus_ranking", {
    ...kanbanView,
    Controller: EmsErasmusRankingController,
    Model: EmsErasmusRankingModel,
});
