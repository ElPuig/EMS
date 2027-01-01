/** @odoo-module **/

import { registry } from "@web/core/registry";

// Issue #1102: a former student lands on their grades, the only entry of their menu.
registry.category("web_tour.tours").add("ems_portal_former_grades", {
    steps: () => [
        {
            content: "The published evaluation of the course they left",
            trigger: "#former_grades_content .o_ems_portal_former_course .o_ems_grade_fail",
        },
        {
            content: "Nothing not published",
            trigger: "#former_grades_content:not(:has(.o_ems_grade_pass))",
        },
        {
            content: "One entry in the menu",
            trigger: ".ems-custom-navbar:has(li:only-child a[href='/my/calificaciones/historial'])",
        },
        {
            content: "The user menu has no profile",
            trigger: "#o_logout:not(:visible), body:not(:has(a[href='/my/account']))",
        },
        {
            content: "And the PDF of what the page shows",
            trigger: ".o_ems_portal_former_grades_pdf[href*='/my/calificaciones/historial/pdf']",
        },
    ],
});
