/** @odoo-module **/

import { registry } from "@web/core/registry";

// Settings > Backups (ems.db_backup), run by an administrator on a company with no backup
// encryption key: the list opens, a new backup is configured in its form (its format)
// and saved, which is what takes it: it is refused with the reason instead of queueing anything.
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
            trigger: ".o_form_statusbar button.btn-primary",
            content: "Start backup (saving the new one): creating a backup is taking it",
            run: "click",
        },
        {
            trigger: ".modal:contains('encryption key')",
            content: "It is refused: backups are not taken without the encryption key",
        },
        {
            trigger: ".modal-footer .btn-primary, .modal-footer .btn-secondary",
            content: "Close the message",
            run: "click",
        },
        {
            trigger: ".o_form_button_cancel",
            content: "Discard the backup that was not taken",
            run: "click",
        },
        {
            trigger: ".o_list_view",
            content: "Back in the list, nothing was created",
        },
    ],
});
