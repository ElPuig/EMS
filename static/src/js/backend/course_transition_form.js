/** @odoo-module **/

import { onMounted, onWillUnmount } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";

const REFRESH = 3000;
const UNDER_WAY = ["preparing", "applying", "cleaning"];

/** A course transition under way, which goes on in the background: reads it again every few seconds,
 * until it ends (issue #1100). */
export class CourseTransitionFormController extends FormController {
    setup() {
        super.setup();
        let timer, loading = false;
        onMounted(() => {
            timer = browser.setInterval(async () => {
                if (loading || document.hidden || !UNDER_WAY.includes(this.model.root.data.state)) {
                    return;
                }
                loading = true;
                try {
                    await this.model.root.load();
                } catch {
                    // The server may be restarting: the next one will do.
                } finally {
                    loading = false;
                }
            }, REFRESH);
        });
        onWillUnmount(() => browser.clearInterval(timer));
    }
}

registry.category("views").add("ems_course_transition_form", { ...formView, Controller: CourseTransitionFormController });
