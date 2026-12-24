/** @odoo-module **/

import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";

// Issue #1065 - "Submit and next" loads the next plan in this same form, as the pager does, so the
// breadcrumb stays "Plans to rate / <applicant>". Executed as an ordinary action, each plan would
// add one more step to it.
export class EmsErasmusPlanRatingController extends formView.Controller {
    async beforeExecuteActionButton(clickParams) {
        const saved = await super.beforeExecuteActionButton(clickParams);
        if (saved === false || clickParams.name !== "action_submit_next") {
            return saved;
        }
        const { resModel, resId, resIds } = this.model.root;
        const action = await this.orm.call(resModel, "action_submit_next", [[resId]]);
        if (action.res_id) {
            const next = action.res_id;
            await this.model.load({ resId: next, resIds: resIds.includes(next) ? resIds : [...resIds, next] });
            this.rootRef.el?.querySelector(".o_content")?.scrollTo(0, 0);
        } else {
            await this.actionService.doAction(action);
        }
        return false; // done here: nothing left for the button to execute
    }
}

registry.category("views").add("ems_erasmus_plan_rating_form", {
    ...formView,
    Controller: EmsErasmusPlanRatingController,
});
