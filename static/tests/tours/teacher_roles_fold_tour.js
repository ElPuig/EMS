/** @odoo-module **/

import { registry } from "@web/core/registry";

const CARD = ".o_kanban_record:contains('0000 Fold Teacher')";

// Issue #597: with the style sheet on, a teacher card shows its first role and a button that
// unfolds the rest, without opening the record.
registry.category("web_tour.tours").add("ems_teacher_roles_fold", {
    steps: () => [
        { trigger: `${CARD} .o_tag:nth-child(2):not(:visible)`, content: "Only the first role is shown" },
        { trigger: `${CARD} .o_ems_roles_toggle`, content: "Unfold the roles", run: "click" },
        { trigger: `${CARD} .o_tag:nth-child(2):visible`, content: "The other role is shown" },
        { trigger: `${CARD} .o_ems_roles_toggle[aria-expanded='true']`, content: "Fold them again", run: "click" },
        { trigger: `${CARD} .o_tag:nth-child(2):not(:visible)`, content: "Folded, still on the cards" },
    ],
});

// Without the style sheet the cards are as before: every role, no button.
registry.category("web_tour.tours").add("ems_teacher_roles_unstyled", {
    steps: () => [
        { trigger: `${CARD} .o_tag:nth-child(2):visible`, content: "Every role is shown" },
        { trigger: `${CARD} .o_ems_roles_toggle:not(:visible)`, content: "No fold button" },
    ],
});
