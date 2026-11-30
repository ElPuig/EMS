/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { formatPercentage } from "@web/views/fields/formatters";
import { ListRenderer } from "@web/views/list/list_renderer";

// The students' table of an evaluation board minute (issue #880): its footer, besides the sums of
// the outcomes passed and evaluated, names the row ("Total") and shows the group's pass rate under
// the comments. The rate is the minute's own computed field (board_outcomes_passed_rate), not
// recomputed here.
export class BoardStudentsListRenderer extends ListRenderer {
    static template = "ems.BoardStudentsListRenderer";
    static props = [...ListRenderer.props, "passedRate?"];

    get aggregates() {
        const aggregates = super.aggregates;
        if (!("evaluated_count" in aggregates)) {
            return aggregates;
        }
        return {
            ...aggregates,
            student_id: { value: _t("Total"), className: "o_ems_board_total_label" },
            comments: {
                value: _t("%(rate)s passed", { rate: formatPercentage(this.props.passedRate || 0) }),
                className: "o_ems_board_total_rate",
            },
        };
    }
}

export class BoardStudentsField extends X2ManyField {
    static components = { ...X2ManyField.components, ListRenderer: BoardStudentsListRenderer };

    get rendererProps() {
        const props = super.rendererProps;
        if (this.props.viewMode === "list") {
            props.passedRate = this.props.record.data.board_outcomes_passed_rate;
        }
        return props;
    }
}

registry.category("fields").add("ems_board_students", {
    ...x2ManyField,
    component: BoardStudentsField,
});
