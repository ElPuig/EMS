/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, CONFIG, ALL_STEPS } from "@ems/../tests/tours/erasmus_call_form_helpers";

// Issue #1003 - the call and application forms only show what their phase needs, as the Mobility
// technician. Records seeded by tests/test_erasmus_call_form_tour.py; structural selectors.

/** Only one level of tabs, and exactly these ones. */
function checkTabs(names) {
    return {
        trigger: `.o_form_view .o_notebook a.nav-link[name='${names[0]}']`,
        content: `The tabs: ${names.join(", ")}`,
        run() {
            const shown = [...document.querySelectorAll(".o_form_view .o_notebook a.nav-link")].map((tab) =>
                tab.getAttribute("name")
            );
            if (shown.join() !== names.join()) {
                throw new Error(`Expected the tabs ${names.join()}, got ${shown.join()}`);
            }
            if (document.querySelector(".o_form_view .o_notebook .o_notebook")) {
                throw new Error("A notebook inside another one");
            }
        },
    };
}

/** One path, no status bar in view, and the three folded lines. */
const onePath = {
    trigger: ".o_form_view.o_ems_call_form .o_ems_rail",
    content: "One path only, and three folded lines (issue #1065)",
    run() {
        const form = document.querySelector(".o_form_view");
        const count = (selector) => form.querySelectorAll(selector).length;
        if (count(".o_ems_rail") !== 1 || count(".o_statusbar_status") !== 0) {
            throw new Error("Expected one path and no status bar");
        }
        const folds = [...form.querySelectorAll(".o_form_sheet > details.o_ems_path_fold")];
        if (folds.length !== 3) {
            throw new Error(`Expected three folded lines, got ${folds.length}`);
        }
    },
};

const openedConfig = [
    onePath,
    {
        trigger: ".o_form_view details.o_ems_call_config:not([open])",
        content: "The configuration of a published call is folded",
    },
    openFold(CONFIG, "Unfold the configuration"),
];

const settingsFolded = [
    {
        trigger: ".o_form_view details.o_ems_erasmus_call_settings:not([open]) > summary .o_field_widget[name='audience']",
        content: "The settings are one folded line",
    },
    {
        trigger: ".o_form_view details.o_ems_erasmus_call_settings > summary",
        content: "Unfold them",
        run: "click",
    },
    {
        trigger: ".o_form_view details.o_ems_erasmus_call_settings[open]:not(:has(.o_field_widget[name='min_score'] input)):not(:has(.o_field_widget[name='course_id'] input))",
        content: "And nothing in them can be written",
    },
];

// In list and form, the call action's two view modes.
registry.category("web_tour.tours").add("ems_erasmus_call_form_draft", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call",
    steps: () => [
        {
            trigger: ".o_kanban_view .o_kanban_record:contains('Test Erasmus Call')",
            content: "Open the call",
            run: "click",
        },
        onePath,
        {
            trigger: ".o_form_view details.o_ems_call_config[open] .o_field_widget[name='name'] input",
            content: "A draft opens with its configuration unfolded",
        },
        checkTabs(["modalities", "documents", "description"]),
        {
            trigger: ".o_form_view .o_group:not(:has(details.o_ems_erasmus_call_settings)) .o_field_widget[name='min_score'] input",
            content: "A draft's settings are open",
            run: "edit 45",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] .o_field_x2many_list_row_add",
            content: "And so are its modalities",
        },
        {
            trigger: ".o_form_view details.o_ems_erasmus_call_deadlines > summary",
            content: "Unfold the deadlines",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='interview_deadline'] input",
            content: "Two days later",
            run: "edit 12/09/2026 14:00:00 && press Tab",
        },
        {
            // In the trigger, so the step waits for the server's answer.
            trigger: ".o_form_view .o_field_widget[name='claims_deadline'] input:value(12/14/2026)",
            content: "The claims moved as much",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_published", {
    test: true,
    steps: () => [
        ...openedConfig,
        checkTabs(["modalities", "documents", "description", "panel"]),
        ...settingsFolded,
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids']:not(:has(.o_field_x2many_list_row_add)) .o_data_row td[name='places']",
            content: "No modality can be added, but its places can change",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] .o_data_row .o_field_widget[name='places'] input",
            content: "Seven places",
            run: "edit 7",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] .o_data_row:not(:has(td[name='name'] input))",
            content: "Not its name",
        },
        {
            trigger: ".o_form_view .o_notebook a.nav-link[name='documents']",
            content: "The documents",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='document_ids'] table:not(:has(.o_field_x2many_list_row_add)):not(:has(.o_list_record_remove button))",
            content: "Only to read",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_closed", {
    test: true,
    steps: () => [...openedConfig, checkTabs(["modalities", "documents", "description", "resolutions", "panel"]), ...settingsFolded],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_resolved", {
    test: true,
    steps: () => [
        ...openedConfig,
        checkTabs([
            "resolutions",
            "panel", "destinations", "preparation_documents", "commitment_letter", "checklist", "self_assessment",
        ]),
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids']:not(:has(.o_field_x2many_list_row_add)) .o_data_row td[name='places']",
            content: "The places, with the resolutions, can still change",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='modality_ids'] .o_data_row .o_field_widget[name='places'] input",
            content: "Eight places",
            run: "edit 8",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_staff_closed", {
    test: true,
    steps: () => [...openedConfig, checkTabs(["project_places", "description", "resolutions", "panel"])],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_staff_resolved", {
    test: true,
    steps: () => [
        ...openedConfig,
        checkTabs(["resolutions", "panel", "preparation_documents", "checklist", "self_assessment"]),
        {
            trigger: ".o_form_view .o_field_widget[name='project_place_ids'] .o_data_row td[name='places']",
            content: "The places per project, with the resolutions",
        },
    ],
});

// An admitted student with no interview yet.
registry.category("web_tour.tours").add("ems_erasmus_application_no_interview", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view details.o_ems_fold_interview > summary",
            content: "Only what its phase has: details and interview, neither scoring nor results",
            run() {
                const folds = [...document.querySelectorAll(".o_form_view details.o_ems_path_fold")]
                    .map((fold) => fold.className);
                for (const name of ["o_ems_fold_scoring", "o_ems_fold_staff_scoring", "o_ems_fold_results"]) {
                    if (folds.some((classes) => classes.includes(name))) {
                        throw new Error(`${name} is shown before its phase`);
                    }
                }
                this.anchor.closest("details").open = true;
            },
        },
        {
            trigger: ".o_form_view details.o_ems_fold_interview:has(.alert-info):has(.o_field_widget[name='interview_date']):not(:has(.o_field_widget[name='interview_general']))",
            content: "It says there is none yet, with only what schedules one",
        },
    ],
});

// Issue #1065: a required field missing on save opens the fold that holds it.
registry.category("web_tour.tours").add("ems_erasmus_call_form_missing_field", {
    test: true,
    steps: () => [
        openFold(CONFIG, "Unfold the configuration"),
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Empty the name",
            run: "clear && press Tab",
        },
        {
            trigger: ".o_form_view details.o_ems_call_config > summary",
            content: "Fold the configuration again",
            run: "click",
        },
        {
            trigger: ".o_form_view details.o_ems_call_config:not([open])",
            content: "Folded",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view details.o_ems_call_config[open] .o_field_invalid[name='name']",
            content: "The fold opens on the missing field",
        },
        {
            trigger: ".o_form_button_cancel",
            content: "Discard",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Discarded",
        },
    ],
});

// Issue #1065: a new call opens unfolded, its three lines down to the configuration alone.
registry.category("web_tour.tours").add("ems_erasmus_call_form_new", {
    test: true,
    url: "/odoo/action-ems.action_erasmus_call/new",
    steps: () => [
        {
            trigger: ".o_form_view details.o_ems_call_config[open] .o_field_widget[name='name'] input",
            content: "A new call's configuration is open",
        },
        {
            trigger: ".o_form_view details.o_ems_call_applications:not(:visible), .o_form_view:not(:has(details.o_ems_call_applications))",
            content: "Nothing about applications yet",
        },
    ],
});

// Issue #1065: the Head of Studies reads the same form, without the step's buttons.
registry.category("web_tour.tours").add("ems_erasmus_call_form_reader", {
    test: true,
    steps: () => [
        ...openedConfig,
        checkTabs(["modalities", "documents", "description", "panel"]),
        {
            trigger: ".o_form_view .o_ems_call_next_step:not(:has(.o_ems_path_now_buttons button))",
            content: "What comes now, with no button",
        },
        openFold(ALL_STEPS, "Every step"),
        {
            trigger: ".o_form_view .o_ems_call_path [data-step='publish'][data-state='done']",
            content: "And every step",
        },
    ],
});
