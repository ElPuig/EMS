/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { EmsErasmusBoardFold } from "@ems/js/backend/erasmus_board_header";

// Issue #1065 - Erasmus+ "Configuration": the host entities, the support rates and the earlier courses'
// indicators on one screen, each folded in one line. A client action because a view shows one model and
// these are three; it only paints ems.erasmus.configuration.get_configuration and opens the native forms
// and lists, where everything is done.
export class EmsErasmusConfiguration extends Component {
    static template = "ems.ErasmusConfiguration";
    static components = { EmsErasmusBoardFold };
    static props = { ...standardActionServiceProps };

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        // What was unfolded, as it was when coming back from a record; the first section at first.
        this.open = useState(this.props.state?.open || { hosts: true });
        useSetupAction({ getLocalState: () => ({ open: { ...this.open } }) });
        onWillStart(async () => {
            this.sections = await this.orm.call("ems.erasmus.configuration", "get_configuration", []);
        });
    }

    onToggle(section, open) {
        this.open[section.key] = open;
    }

    // A row's form or, with no `id`, a new one's.
    openForm(section, id = false) {
        return this.action.doAction({ ...section.form, res_id: id });
    }

    openList(section) {
        return this.action.doAction(section.list);
    }
}

registry.category("actions").add("ems.erasmus_configuration", EmsErasmusConfiguration);
