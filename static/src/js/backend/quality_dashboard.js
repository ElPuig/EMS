/** @odoo-module **/

import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Component, onWillStart, useState } from "@odoo/owl";

// Quality > Records > Dashboard (issue #889): the state of the quality records at a glance. The server
// counts (ems.quality.issue.get_dashboard); every figure opens the cards of just those records,
// with the records' own filters, so they can be taken off there one by one.

// The colours of the labels in the records list and form (views/quality/issue/list.xml).
const TYPE_COLORS = { risk: "warning", nc: "danger", om: "success", obs: "info", change: "info" };
const STATE_COLORS = { new: "primary", analysed: "secondary", in_progress: "info", review: "warning" };
// The records' filter for each state (views/quality/issue/search.xml).
const STATE_FILTERS = { new: "to_analyse", analysed: "analysed", in_progress: "in_progress", review: "review", closed: "closed" };

export class QualityDashboard extends Component {
    static template = "ems.QualityDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.keepLast = new KeepLast();
        this.typeColors = TYPE_COLORS;
        this.stateColors = STATE_COLORS;
        this.state = useState({
            data: null,
            // Coming back from the records hands the filters back as props.state.
            filters: { myProcesses: true, originId: 0, rating: "", ...this.props.state?.filters },
        });
        useSetupAction({ getLocalState: () => ({ filters: { ...this.state.filters } }) });
        onWillStart(() => this.load());
    }

    async load() {
        const { myProcesses, originId, rating } = this.state.filters;
        this.state.data = await this.keepLast.add(
            this.orm.call("ems.quality.issue", "get_dashboard", [], {
                my_processes: myProcesses,
                origin_id: originId || false,
                rating: rating || false,
            })
        );
    }

    setFilter(name, value) {
        // A select's value is always text.
        this.state.filters[name] = name === "originId" ? Number(value) : value;
        return this.load();
    }

    get isEmpty() {
        return this.state.data.types.every((card) => !card.open && !card.closed);
    }

    // The processes come with the longest bar first.
    share(count) {
        return (100 * count) / this.state.data.processes[0].open;
    }

    // The records' cards on what was clicked, plus the dashboard's own filters.
    async openRecords({ type, state = "open", rating, late, process } = {}) {
        const { myProcesses, originId } = this.state.filters;
        const band = rating || this.state.filters.rating;
        const context = { [`search_default_${STATE_FILTERS[state] || "open"}`]: 1 };
        if (myProcesses) {
            context.search_default_my_processes = 1;
        }
        if (originId) {
            context.search_default_origin_id = originId;
        }
        if (band) {
            context[`search_default_rating_${band}`] = 1;
        }
        if (type) {
            context[`search_default_${type}`] = 1;
        }
        if (late) {
            context.search_default_late = 1;
        }
        if (process) {
            context[process.id ? "search_default_process_id" : "search_default_no_process"] = process.id || 1;
        }
        // Of a single type, no columns: there would be a single one.
        if (!type) {
            context.search_default_group_by_type = 1;
        }
        // Loaded and not named: the action's own context (its default filters) would win over this one.
        const action = await this.action.loadAction("ems.action_quality_issue");
        return this.action.doAction({ ...action, context: { ...user.context, ...context } }, { viewType: "kanban" });
    }
}

registry.category("actions").add("ems.quality_dashboard", QualityDashboard);
