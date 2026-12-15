/** @odoo-module **/

import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Shared by the tours of the "Add a previous record" wizard (issue #585): upload, into its
// certificate field, an invented academic record PDF the Python side serves through an xmlid.
// The file input itself is hidden behind the widget's Upload button, and a tour only triggers on
// visible elements: the step waits for the field and sets the input's files in run().
export function uploadCertificate(xmlid, filename = "certificate.pdf") {
    return {
        trigger: ".modal div[name='certificate_file']",
        content: "Upload the academic record PDF",
        async run() {
            const response = await fetch(`/web/content/${xmlid}`);
            const file = new File([await response.blob()], filename,
                                  { type: "application/pdf" });
            const transfer = new DataTransfer();
            transfer.items.add(file);
            const input = document.querySelector(
                ".modal div[name='certificate_file'] input[type='file']");
            input.files = transfer.files;
            input.dispatchEvent(new Event("change", { bubbles: true }));
        },
    };
}

// The previous curriculum import (issue #672) is reached through "Add a previous record" (issue
// #983): its third kind goes on to the import's own wizard.
export function openPreviousCurriculumImport() {
    return [
        ...clickAction("action_external_record_wizard", "Add a previous record"),
        {
            trigger: ".modal div[name='record_kind'] input[data-value='previous_curriculum']",
            content: "Choose a previous curriculum",
            run: "click",
        },
        {
            trigger: ".modal footer button[name='action_create']",
            content: "Go on to the previous curriculum import",
            run: "click",
        },
        {
            trigger: ".modal:has(div[name='certificate_file']):not(:has(div[name='record_kind']))",
            content: "The previous curriculum import is open, waiting for its document",
        },
    ];
}
