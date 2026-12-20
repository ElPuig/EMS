/** @odoo-module **/

import { registry } from "@web/core/registry";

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
            trigger: ".o_list_view .o_data_row td[name='name']:contains('Test Erasmus Call')",
            content: "Open the call",
            run: "click",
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
            trigger: ".o_form_view .o_field_widget[name='claims_deadline'] input",
            content: "The claims moved as much",
            run() {
                if (!this.anchor.value.includes("12/14/2026")) {
                    throw new Error(`The claims deadline is ${this.anchor.value}`);
                }
            },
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
        checkTabs(["modalities", "documents", "description"]),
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
    steps: () => [checkTabs(["modalities", "documents", "description", "resolutions"]), ...settingsFolded],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_resolved", {
    test: true,
    steps: () => [
        checkTabs([
            "resolutions", "destinations", "preparation_documents", "commitment_letter", "checklist", "self_assessment",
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
    steps: () => [checkTabs(["project_places", "description", "panel", "resolutions"])],
});

registry.category("web_tour.tours").add("ems_erasmus_call_form_staff_resolved", {
    test: true,
    steps: () => [
        checkTabs(["resolutions", "preparation_documents", "checklist", "self_assessment"]),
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
        checkTabs(["answers", "documents", "interview"]),
        {
            trigger: ".o_form_view .o_notebook a.nav-link[name='interview']",
            content: "The interview tab",
            run: "click",
        },
        {
            trigger: ".o_notebook .tab-pane.active:has(.alert-info):has(.o_field_widget[name='interview_date']):not(:has(.o_field_widget[name='interview_general']))",
            content: "It says there is none yet, with only what schedules one",
        },
    ],
});
