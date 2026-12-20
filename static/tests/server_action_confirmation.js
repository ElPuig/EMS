/** @odoo-module **/

import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { ServerActionConfirmationDialog } from "@web/webclient/actions/server_action_confirmation_dialog";

// Recent Odoo 18 builds ask for a confirmation before running a server action opened by its URL
// (`/odoo/action-<id>`), which every tour starting on one of EMS's server-action screens would have
// to click through. Real users keep the dialog; tours confirm it as soon as it shows.
patch(ServerActionConfirmationDialog.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => this.confirm());
    },
});
