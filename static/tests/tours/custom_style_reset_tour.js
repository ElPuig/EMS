/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #597 - the style sheet of the settings shows the one in use and can be restored.
registry.category("web_tour.tours").add("ems_custom_style_reset", {
    steps: () => [
        { trigger: "a.tab[data-key='ems']", run: "click" },
        { trigger: "#ems_custom_style summary", run: "click" },
        { trigger: "#ems_custom_style .ace_content:contains('ems-own-sheet')" },
        { trigger: "button[name='action_ems_reset_custom_style']", run: "click" },
        { trigger: ".modal-footer .btn-primary", run: "click" },
        { trigger: "a.tab[data-key='ems']", run: "click" },
        { trigger: "#ems_custom_style summary", run: "click" },
        { trigger: "#ems_custom_style .ace_content:contains('EMS')" },
        {
            content: "The whole sheet scrolls inside a short editor",
            trigger: "#ems_custom_style .ace_editor",
            run() {
                if (this.anchor.offsetHeight > 600) {
                    console.error(`The style sheet editor is ${this.anchor.offsetHeight}px tall`);
                }
            },
        },
    ],
});
