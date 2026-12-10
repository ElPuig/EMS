/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// The only entry to the grades, for every role (issue #958): one line per evaluation (group and round),
// grouped by the evaluation's number. What opens inside depends on its state and on who opens it
// (see GradeEvaluation).
// The colour of each state, the same as the evaluation's status in the rest of EMS.
const STATE_CLASSES = {
    open: "text-bg-success", board: "text-bg-warning", ready: "text-bg-primary",
    published: "text-bg-info", final: "text-bg-secondary",
};

export class GradeEvaluations extends Component {
    static template = "ems.GradeEvaluations";
    static props = { "*": true };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ rounds: [], collapsed: {}, search: "" });
        onWillStart(async () => {
            const rows = await this.orm.call("ems.grade_subject", "get_evaluations", []);
            const byRound = new Map();
            for (const row of rows) {
                if (!byRound.has(row.round)) {
                    byRound.set(row.round, { round: row.round, label: row.round_label, rows: [] });
                }
                byRound.get(row.round).rows.push(row);
            }
            this.state.rounds = [...byRound.values()];
        });
    }

    get visibleRounds() {
        const needle = this.state.search.trim().toLowerCase();
        return this.state.rounds
            .map((round) => ({ ...round, rows: round.rows.filter((row) => row.group_name.toLowerCase().includes(needle)) }))
            .filter((round) => round.rows.length);
    }

    stateClass(state) {
        return STATE_CLASSES[state];
    }

    toggle(round) {
        this.state.collapsed[round] = !this.state.collapsed[round];
    }

    open(row) {
        return this.action.doAction({
            type: "ir.actions.client",
            tag: "ems.grade_evaluation",
            name: `${row.group_name} · ${row.round_label}`,
            context: { ems_board_group: row.group_id, ems_board_round: row.round },
        });
    }
}

registry.category("actions").add("ems.grade_evaluations", GradeEvaluations);
