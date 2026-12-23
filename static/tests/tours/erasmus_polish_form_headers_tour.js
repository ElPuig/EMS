/** @odoo-module **/

import { registry } from "@web/core/registry";
import { openFold, APPLICATIONS, ANSWERS } from "@ems/../tests/tours/erasmus_call_form_helpers";
import { openRecord } from "@ems/../tests/tours/erasmus_path_helpers";

// Issues #783 and #784 - empty lists, help texts, form headers and smart buttons. Records seeded by
// tests/test_erasmus_polish_form_headers_tour.py; structural selectors (field and button names).

const STUDENT = "Erasmus Test Student";

function openTab(name) {
    return {
        trigger: `.o_notebook a.nav-link[name='${name}']`,
        content: `The ${name} tab`,
        run: "click",
    };
}

// 2.7: a number on every button of the call; the ranking stays after the definitive resolution.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_call", {
    test: true,
    steps: () => [
        openFold(APPLICATIONS, "The applications' block"),
        {
            trigger: ".o_form_view button[name='action_view_mobilities'] .o_stat_value:contains('2')",
            content: "The mobilities button counts them",
        },
        {
            trigger: ".o_form_view .o_ems_call_links button[name='action_view_ranking'] .o_stat_value",
            content: "The ranking, with its number, after the definitive resolution too",
        },
        {
            trigger: ".o_form_view .o_ems_call_links button[name='action_view_resolutions'] .o_stat_value",
            content: "The resolutions, counted",
        },
    ],
});

registry.category("web_tour.tours").add("ems_erasmus_form_headers_application", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view details.o_ems_path_fold > summary .o_field_widget[name='rank']",
            content: "The rank, on the scoring's line",
        },
        openFold(ANSWERS, "The application's details"),
        {
            trigger: ".o_form_view details.o_ems_fold_answers:has(.o_field_widget[name='image_consent']):has(.o_field_widget[name='exclusion_reason'])",
            content: "What they declared and what else admits or excludes the application",
        },
        {
            trigger: ".o_form_view .o_ems_application_card .o_field_widget[name='document_ids']",
            content: "The documents, first",
        },
    ],
});

// 5.4, 8.5, 5.6, 8.6, 5.9: short breadcrumb, the application as a button, the record as a bar,
// the commitment letter in one line.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_mobility", {
    test: true,
    steps: () => [
        {
            trigger: `.o_breadcrumb .active:contains('${STUDENT}'):not(:contains('Test Erasmus Call'))`,
            content: "The breadcrumb says who",
        },
        {
            trigger: ".o_form_view button[name='action_open_application']",
            content: "The application, as a button",
        },
        {
            trigger: ".o_form_view .o_inner_group:first:not(:has(.o_field_widget[name='rank']))",
            content: "No rank on the mobility",
        },
        openRecord(),
        openTab("documents"),
        {
            trigger: ".o_field_widget[name='record_done'] .o_progressbar",
            content: "The record as one bar",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='eu_survey_state']:visible))",
            content: "No EU Survey before the stay ends",
        },
        openTab("commitment"),
        {
            trigger: ".o_field_widget[name='commitment_status']:not(:empty)",
            content: "Whether the letter is signed, in one line",
        },
    ],
});

// 4.8: the time left to answer.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_offers", {
    test: true,
    steps: () => [
        {
            trigger: ".o_list_view thead th:contains('Time left')",
            content: "A column with how long is left to answer (filled in while pending)",
        },
    ],
});

// 10.5, 10.7, 10.10: the Documentation tab explains itself and keeps the retention.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_project", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_path_card:not(:has(.o_field_widget[name='keep_until']))",
            content: "No retention on top of the project",
        },
        openRecord(),
        openTab("documents"),
        {
            trigger: ".o_notebook .tab-pane.active .fa-info-circle",
            content: "A line says what goes here",
        },
        {
            trigger: ".o_notebook .tab-pane.active .o_field_widget[name='retention_hold']",
            content: "The retention with the documents",
        },
    ],
});

// 13.5, 13.7: the host entity's mobilities; its notes say who reads them.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_host", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view button[name='action_view_erasmus_mobilities'] .o_stat_value:contains('1')",
            content: "The mobilities it has hosted",
        },
        {
            trigger: ".o_form_view:not(:has(button[name='schedule_meeting']))",
            content: "No meetings button on a host entity",
        },
        {
            trigger: ".o_form_view .o_ems_host_notes .fa-eye",
            content: "Who reads the notes",
        },
    ],
});

// 9.4, 9.15: the dates and who pays.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_group", {
    test: true,
    steps: () => [
        openRecord(),
        openTab("expenses"),
        {
            trigger: ".o_field_widget[name='travel_paid_by'] input[data-value='centre']:checked",
            content: "Who pays the travel and accommodation, asked in positive",
        },
        {
            trigger: ".o_field_widget[name='prefinancing_percent']",
            content: "The pocket money percentage",
        },
    ],
});

// P01, P02, P07: the teacher's staff calls, the call's information and the upload dialog.
registry.category("web_tour.tours").add("ems_erasmus_form_headers_teacher", {
    test: true,
    steps: () => [
        {
            trigger: ".o_control_panel .o_switch_view.o_list",
            content: "The list, the second view (issue #1056)",
            run: "click",
        },
        {
            trigger: ".o_list_view:not(:has(th[data-name='is_accepting']))",
            content: "No 'accepts applications' column",
        },
        {
            trigger: ".o_list_view .o_data_row:first .o_data_cell[name='name']",
            content: "Open the call",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_ems_fold_information > summary .o_ems_fold_title:not(:empty)",
            content: "The information for applicants has its title",
        },
        openFold("o_ems_fold_information", "Read it"),
        {
            trigger: ".o_form_view .o_field_widget[name='description']:contains('Tour information for applicants')",
            content: "And the team's text",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='is_accepting']:visible))",
            content: "No grey checkbox",
        },
        {
            trigger: ".o_form_view .o_ems_path_now button[name='action_staff_apply']",
            content: "Open my application, from the blue block",
            run: "click",
        },
        openFold("o_ems_fold_documents", "The documents"),
        {
            trigger: ".o_field_widget[name='document_ids'] .o_data_row:first button[name='action_staff_upload']",
            content: "Hand in a document",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='attachment_ids']",
            content: "The upload button",
        },
        {
            trigger: ".modal:not(:has(label.o_form_label:contains('Files')))",
            content: "No label repeating the button",
        },
        {
            trigger: ".modal-footer .btn-secondary",
            content: "Close",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
        },
    ],
});
