/** @odoo-module **/

import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ems_form_readonly", {
    steps: () => [{ trigger: ".o_form_view .o_form_renderer.o_form_readonly", content: "Plain reading" }],
});

registry.category("web_tour.tours").add("ems_form_editable", {
    steps: () => [{ trigger: ".o_form_view .o_form_renderer.o_form_editable", content: "Editable" }],
});
