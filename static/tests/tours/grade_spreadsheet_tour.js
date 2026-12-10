/** @odoo-module **/

import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { inputFiles } from "@web/../tests/utils";
import { openEvaluationSubject } from "@ems/../tests/tours/grade_matrix_helpers";

// Issue #961, driven by tests/test_grade_spreadsheet_tour.py: a teacher uploads a filled-in template
// (prepared by the test as an attachment of the session: Ada's RA1 to 6 and a comment for Bea) from
// the evaluation screen's "Actions", confirms it, and the grid shows the grade.
const FILE_NAME = "ems_grade_spreadsheet_tour.xlsx";

async function preparedFile() {
    const [attachment] = await rpc("/web/dataset/call_kw/ir.attachment/search_read", {
        model: "ir.attachment", method: "search_read",
        args: [[["name", "=", FILE_NAME]], ["datas"]], kwargs: {},
    });
    const bytes = Uint8Array.from(atob(attachment.datas), (char) => char.charCodeAt(0));
    return new File([bytes], FILE_NAME, { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

registry.category("web_tour.tours").add("ems_grade_spreadsheet_upload", {
    test: true,
    url: "/odoo/action-ems.action_grade_evaluation_list",
    steps: () => [
        ...openEvaluationSubject("TGST1A", "Test Subject TGST"),
        {
            trigger: ".o_grade_matrix table tbody tr",
            content: "The session's grid is on screen",
        },
        {
            trigger: ".o_grade_evaluation_content:not(:has(.o_ems_actions_toggle))",
            content: "The form has no actions of its own here",
        },
        {
            trigger: ".o_grade_evaluation_bar .o_ems_actions_toggle",
            content: "Open the screen's Actions",
            run: "click",
        },
        {
            trigger: ".o_ems_actions_menu:has([name='action_download_grade_template']) [name='action_upload_grades']",
            content: "A teacher of the session is offered the template and the upload",
            run: "click",
        },
        {
            trigger: ".o_dialog .o_field_widget[name='file']",
            content: "Attach the filled-in template",
            run: async () => {
                await inputFiles(".o_dialog .o_field_widget[name='file'] .o_input_file", [await preparedFile()]);
            },
        },
        {
            trigger: `.o_dialog .o_field_widget[name='file'] input.o_input:value(${FILE_NAME})`,
            content: "File attached",
        },
        {
            trigger: ".o_dialog footer button[name='action_check']",
            content: "Continue",
            run: "click",
        },
        {
            trigger: ".o_dialog .o_field_widget[name='summary']:contains('1 grade(s), 1 comment(s)')",
            content: "The confirmation counts what the file changes",
        },
        {
            trigger: ".o_dialog footer button[name='action_import']",
            content: "Import",
            run: "click",
        },
        {
            trigger: "body:not(:has(.o_dialog))",
            content: "The dialog closes",
        },
        {
            trigger: ".o_grade_matrix tbody tr:first-child td.o_grade_matrix_cell span:contains('6')",
            content: "The grid is read again and shows the imported grade",
        },
    ],
});
