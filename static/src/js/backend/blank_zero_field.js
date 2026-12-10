/** @odoo-module **/

import { registry } from "@web/core/registry";
import { FloatField, floatField } from "@web/views/fields/float/float_field";
import { IntegerField, integerField } from "@web/views/fields/integer/integer_field";

// A number whose 0 means "nothing here": no limit, no data, not known, not entered (issues #778,
// #945). The cell or input stays empty, and in an input the view's placeholder says what that
// means. Odoo's integer and float widgets always print the 0 and have no option for it; hiding the
// value with `invisible` would also hide the input of an editable list's row, or of a form. The
// stored value is untouched (an empty input is 0).
const blankZero = (Base) =>
    class extends Base {
        get formattedValue() {
            return this.value === 0 ? "" : super.formattedValue;
        }
    };

export const EmsBlankZeroField = blankZero(IntegerField);
export const EmsBlankZeroFloatField = blankZero(FloatField);

registry.category("fields").add("ems_blank_zero", { ...integerField, component: EmsBlankZeroField });
registry.category("fields").add("ems_blank_zero_float", { ...floatField, component: EmsBlankZeroFloatField });
