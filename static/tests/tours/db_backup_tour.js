/** @odoo-module **/

import { registry } from "@web/core/registry";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// Settings > Backups (ems.db_backup), run by an administrator on a company with no backup
// encryption key: the list opens, a new backup is configured in its form (format and where it goes)
// and saved, and starting it is refused with the reason instead of queueing anything.
registry.category("web_tour.tours").add("ems_db_backup", {
    test: true,
    url: "/odoo/action-ems.action_ems_db_backup",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "The list of backups opens",
        },
        {
            trigger: ".o_list_button_add",
            content: "Start a new backup",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='backup_format'] .o_radio_item:nth-child(2) input",
            content: "Choose the pg_dump format",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='to_drive'] input",
            content: "Also upload it to Drive",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='to_download'] input",
            content: "Do not keep a download",
            run: "click",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the draft",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        ...clickAction("action_start", "Start the backup"),
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".modal:contains('encryption key')",
            content: "It is refused: backups are never produced without the encryption key",
        },
        {
            trigger: ".modal-footer .btn-primary, .modal-footer .btn-secondary",
            content: "Close the message",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='state'] .o_arrow_button_current:contains('Draft')",
            content: "The backup is still a draft",
        },
    ],
});
