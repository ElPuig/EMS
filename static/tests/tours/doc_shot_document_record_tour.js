/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";
import { uploadCertificate } from "@ems/../tests/tours/external_record_helpers";

// Preparation tour for the manual screenshot of a previous record without modules (issue #983,
// tests/test_docs_screenshots_academic_history.py): fills the wizard in from an invented
// homologation and stops before creating it, which is what the test photographs (it deliberately
// ends on an unsaved form, see allow_end_on_form). Labels are matched in Catalan, the language of
// the screenshot user.
registry.category("web_tour.tours").add("ems_doc_shot_document_record", {
    test: true,
    steps: () => [
        { trigger: ".o_form_view .o_form_sheet", content: "The student form is loaded" },
        ...clickAction("action_external_record_wizard", "Add a previous record"),
        {
            trigger: ".modal div[name='record_kind'] input[data-value='document']",
            content: "Choose a record without modules",
            run: "click",
        },
        {
            trigger: ".modal div[name='accredited_year'] input",
            content: "Type the year of the accredited qualification",
            run: "edit 2022",
        },
        {
            trigger: ".modal div[name='document_studies_name'] input",
            content: "Type the studies as the document names them",
            run: "edit Enseignement secondaire collégial",
        },
        {
            trigger: ".modal div[name='document_course_name']:contains('2021-2022')",
            content: "The course is named from the year",
        },
        {
            trigger: ".modal div[name='study_id'] input",
            content: "Pick the equivalent study",
            run: "edit Educació Secundària Obligatòria",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Educació Secundària Obligatòria')",
            content: "Select it",
            run: "click",
        },
        {
            trigger: ".modal div[name='origin_country_id'] input",
            content: "Pick the origin country",
            run: "edit Marroc",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Marroc')",
            content: "Select it",
            run: "click",
        },
        {
            trigger: ".modal div[name='document_type'] select",
            content: "The document is a homologation",
            run: "selectByLabel Homologació",
        },
        uploadCertificate("ems.doc_shot_document_record_file", "homologacio.pdf"),
        {
            trigger: ".modal div[name='certificate_file'] .o_clear_file_button",
            content: "The document is attached",
        },
        {
            trigger: ".modal div[name='title_obtained'] input",
            content: "The title was obtained",
            run: "click",
        },
        {
            trigger: ".modal div[name='title_date'] input",
            content: "Type the title date",
            run: "edit 30/06/2022",
        },
        {
            trigger: ".modal div[name='average_grade'] input",
            content: "Type the average grade",
            run: "edit 7,45",
        },
        {
            trigger: ".modal div[name='notes'] textarea",
            content: "Leave the focus on the notes, so the average grade is committed",
            run: "click",
        },
    ],
});
