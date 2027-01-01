/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { IntegerField, integerField } from "@web/views/fields/integer/integer_field";

// The grade a subject is convalidated with; "PQ" while its work placement is still to be graded (issue
// #1079), since no final grade exists yet.
export class ConvalidationGradeField extends IntegerField {
    get formattedValue() {
        return this.props.record.data.grade_type === "em_pending" ? _t("PQ") : super.formattedValue;
    }
}

registry.category("fields").add("ems_convalidation_grade", { ...integerField, component: ConvalidationGradeField });
