/** @odoo-module **/

import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";

// Issue #1065 - a teacher's application in three steps. Each step starts at the top of the page, and
// leaving with "Save and exit" or "Submit" takes the application's place in the breadcrumb: executed as
// ordinary actions, they would leave this temporary form in it.
const LEAVING = ["action_save", "action_save_submit"];

export class EmsErasmusStaffApplicationController extends formView.Controller {
    async beforeExecuteActionButton(clickParams) {
        const saved = await super.beforeExecuteActionButton(clickParams);
        if (saved === false || !LEAVING.includes(clickParams.name)) {
            return saved;
        }
        const { resModel, resId, data } = this.model.root;
        let action = await this.orm.call(resModel, clickParams.name, [[resId]]);
        if (action.params?.next) {
            const { next, ...params } = action.params;
            await this.actionService.doAction({ ...action, params });
            action = next;
        }
        // Opened from the call, the application comes after it; opened from the application, back to it.
        const depth = this.env.config.breadcrumbs.length;
        await this.actionService.doAction(action, { index: Math.max(depth - (data.open_application ? 1 : 2), 0) });
        return false; // done here: nothing left for the button to execute
    }

    async afterExecuteActionButton(clickParams) {
        await super.afterExecuteActionButton(clickParams);
        if (clickParams.name.startsWith("action_go_")) {
            this.rootRef.el?.querySelector(".o_content")?.scrollTo(0, 0);
        }
    }
}

registry.category("views").add("ems_erasmus_staff_application_form", {
    ...formView,
    Controller: EmsErasmusStaffApplicationController,
});
