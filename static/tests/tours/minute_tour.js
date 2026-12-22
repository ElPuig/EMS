/** @odoo-module **/

import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { inputFiles } from "@web/../tests/utils";
import { checkActions, clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// A department head writes a department minute end to end: the type lays out the sections, the
// attendees arrive preloaded from the department, an agreement is added, and it goes for approval.
// Structural selectors rather than label text, so the tour does not depend on the session language.
registry.category("web_tour.tours").add("ems_minute_write", {
    test: true,
    url: "/odoo/action-ems.action_minute",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Minutes list opens with its default facets",
        },
        {
            trigger: ".o_list_button_add",
            content: "Start a new minute",
            run: "click",
        },
        {
            // Before anything is chosen the form asks for the type and nothing else.
            trigger: ".o_form_view:not(:has(.o_notebook)) .o_field_widget[name='code_preview']:contains('ACTA')",
            content: "A new minute starts with its type, with no tabs yet",
        },
        {
            // The type names are the centre's own data, the same in every language.
            trigger: ".o_form_view .o_field_widget[name='type_id'] input",
            content: "Look at the generic minute first",
            run: "edit genèrica",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:contains('genèrica')",
            content: "Pick the generic type",
            run: "click",
        },
        {
            // Issue #821: no scope comes chosen; the field is required until someone picks one.
            trigger: ".o_field_widget.o_required_modifier[name='scope_choice'] select:has(option[value='false']:checked)",
            content: "A generic minute asks for its scope, empty",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='type_id'] input",
            content: "Look for the department minute",
            run: "edit departament",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:contains('departament')",
            content: "Pick the type, which is what lays the minute out",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='department_id'] input",
            content: "The type asks for its department right after",
            run: "edit 0000 Minute Tour",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:contains('0000 Minute Tour Department')",
            content: "Pick the department",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='code_preview']:contains('ACTA-000DEP-'):contains('-001')",
            content: "The code has built up from the type, the department and the date",
        },
        {
            trigger: ".o_field_widget[name='start_datetime'] input",
            content: "The date and time come proposed",
        },
        {
            trigger: ".o_field_widget[name='duration'] input",
            content: "And so does how long the meeting lasts",
        },
        {
            trigger: ".o_field_widget[name='attendance_mode'] input[data-value='nfc']",
            content: "Attendance will be taken with the NFC tag",
            run: "click",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_saved .o_field_widget[name='code_preview']:contains('ACTA-000DEP-'):contains('-001')",
            content: "The code has been issued",
        },
        {
            trigger: ".o_notebook .nav-item:first-child .nav-link",
            content: "Back to the attendance tab",
            run: "click",
        },
        {
            // While the meeting is prepared the kiosk is not offered: it opens once the meeting starts.
            trigger: ".o_notebook .alert-info:not(:has(button[name='action_open_attendance_kiosk']))",
            content: "The kiosk waits for the meeting to start",
        },
        ...checkActions({ offered: ["action_send_call", "action_start_meeting", "action_delete"], notOffered: ["action_submit", "action_approve"] },
            "While it is prepared, a meeting offers to send its call, to start and to be deleted"),
        ...clickAction("action_start_meeting", "Start the meeting"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary",
            content: "Confirm the change of state",
            run: "click",
        },
        {
            trigger: "div[name='block_attendance'] button[name='action_open_attendance_kiosk']",
            content: "Once the meeting has started, its kiosk is ready to be opened",
        },
        {
            // The type lays the minute out: its text sections are there, each with its own box
            // (the section names are the centre's own data, the same in every language).
            trigger: ".o_ems_text_block_title:contains('Precs i preguntes')",
            content: "The sections of this type are laid out",
        },
        {
            // The minute is now written from top to bottom: no tabs, one block after another.
            trigger: ".o_form_view:not(:has(.o_notebook)) .o_ems_text_block_add",
            content: "Add an item to discuss",
            run: "click",
        },
        {
            trigger: ".o_ems_text_block .o_ems_text_block_title .o_field_widget[name='name'] input",
            content: "Name the item",
            run: "edit Budget for the workshop",
        },
        {
            trigger: ".o_ems_text_block:has(.o_field_widget[name='name']) .o_ems_text_block_body .odoo-editor-editable",
            content: "Write what is said about it, in its own box",
            run: "editor The department agrees on the list of materials.",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_saved .o_ems_text_block .o_ems_text_block_body:contains('The department agrees on the list of materials.')",
            content: "What was written on the item is kept",
        },
        {
            trigger: ".o_ems_text_block_body .o-we-toolbar",
            content: "Each box has its formatting toolbar in sight",
        },
        {
            // A saved item is as editable as a new one: every box stays open for writing.
            trigger: ".o_ems_text_block:has(.o_field_widget[name='name']) .o_ems_text_block_body .odoo-editor-editable",
            content: "Go on writing on the item already saved",
            run: "editor Two quotes will be asked for.",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save again",
            run: "click",
        },
        {
            trigger: ".o_form_saved .o_ems_text_block .o_ems_text_block_body:contains('Two quotes will be asked for.')",
            content: "The change to the saved item is kept too",
        },
        {
            trigger: ".o_ems_text_block:has(.o_ems_text_block_title:contains('Precs i preguntes')) .odoo-editor-editable",
            content: "Write something and leave it there, without saving",
            run: "editor Nobody asks anything.",
        },
        {
            // Nobody clicked Save: the form did, in the writer's pause.
            trigger: ".o_form_saved .o_ems_text_block:contains('Nobody asks anything.')",
            content: "The minute saved itself",
            timeout: 40000,
        },
        {
            trigger: ".o_field_widget[name='agreement_ids'] .o_ems_record_card_add",
            content: "Add an agreement, which is a card of its own",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='agreement_ids'] .o_ems_record_card_body[data-name='name'] textarea",
            content: "Write what is agreed, at full width",
            run: "edit Buy the materials for the workshop",
        },
        {
            // Issue #1055: a post held by several people gives each of them the task.
            trigger: ".o_field_widget[name='agreement_ids'] .o_ems_record_card_cell[data-name='responsible_role_id'] input",
            content: "Choose a post held by several people",
            run: "edit 0000 Tour Shared Post",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('0000 Tour Shared Post')",
            content: "Pick the post",
            run: "click",
        },
        {
            trigger: ".modal:contains('0000 Tour Shared Post') .modal-footer .btn-primary",
            content: "EMS warns that every holder of the post gets the task",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='agreement_ids'] .o_ems_record_card_cell[data-name='is_closed_in_minute'] input[type='checkbox']",
            content: "A decision nobody has to carry out is done in the same meeting",
            run: "click",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the agreement",
            run: "click",
        },
        {
            trigger: ".o_form_saved .o_field_widget[name='agreement_ids'] .o_ems_record_card_cell[data-name='code']:contains('ACORD-000DEP-')",
            content: "The agreement got its code",
        },
        {
            trigger: ".o_form_saved .o_field_widget[name='agreement_ids'] .o_ems_record_card_cell[data-name='is_closed_in_minute'] input:checked",
            content: "It stays done once saved",
        },
        {
            // Issue #803: a file from the writer's own computer, not only a document already in EMS.
            trigger: ".o_field_widget[name='annex_attachment_ids'] .o_attach",
            content: "Attach a file of one's own as an annex",
            async run() {
                const files = [new File(["%PDF-1.4"], "Budget 2026.pdf", { type: "application/pdf" })];
                await inputFiles(".o_field_widget[name='annex_attachment_ids'] .o_input_file", files);
            },
        },
        {
            trigger: ".o_field_widget[name='annex_attachment_ids'] .o_attachment[title='Budget 2026.pdf']:not(.o_attachment_uploading)",
            content: "The file is listed among the annexes",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the annex",
            run: "click",
        },
        {
            trigger: ".o_form_saved .o_field_widget[name='annex_attachment_ids'] .o_attachment[title='Budget 2026.pdf']",
            content: "It stays once saved",
        },
        ...clickAction("action_open_submit_dialog", "Send it for approval"),
        {
            // Everybody convened gets the draft, whether they passed the tag or not.
            trigger: ".o_dialog .o_field_widget[name='send_draft'] input:checked",
            content: "Sending the draft to the participants is offered, and ticked",
        },
        {
            trigger: ".o_dialog .modal-footer .btn-primary[name='action_confirm']",
            content: "Send it for approval, with its draft",
            run: "click",
        },
        {
            trigger: ".o-mail-Message:contains('Draft sent to')",
            content: "The draft has gone to everybody convened, as the minute's history says",
        },
        {
            trigger: ".o_statusbar_status .o_arrow_button_current",
            content: "The state moved on",
        },
        ...checkActions({ offered: ["action_back_to_meeting", "action_send_draft"], notOffered: ["action_send_call", "action_delete"] },
            "Sent for approval, it can no longer be called nor deleted, but its draft can be sent"),
    ],
});

// A teacher who only attended the meeting opens its minute: the form is plain reading - nothing to
// type into, no line to add, no action that would change it - instead of fields the save refuses.
registry.category("web_tour.tours").add("ems_minute_read_only", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_form_renderer.o_form_readonly .o_field_widget[name='attendee_ids']",
            content: "The minute opens read-only",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_editable)):not(:has([contenteditable='true'])):not(:has(.o_field_x2many_list_row_add))",
            content: "Nothing can be typed in or added",
        },
        {
            // Issue #803: the files attached are there to open, with no button to attach another.
            trigger: ".o_field_widget[name='annex_attachment_ids']:not(:has(.o_attach)) .o_attachment[title='Annex.pdf'] a[download]",
            content: "The annexes can be downloaded, not changed",
        },
        {
            trigger: ".o_form_view:not(:has(.o_form_status_indicator_buttons:not(.invisible)))",
            content: "No save button",
        },
        {
            // Neither the Actions dropdown nor a lone header button (see actions_dropdown_helpers).
            trigger: ".o_form_view .o_form_statusbar:not(:has(.o_ems_actions_toggle)):not(:has(button[name^='action_']))",
            content: "No action that would change the minute",
        },
    ],
});

// Whoever writes the minute moves somebody from the attendees to the absentees by dragging their
// tag, and adds somebody else to the absentees by name: nobody stays in both lists.
registry.category("web_tour.tours").add("ems_minute_attendance_lists", {
    test: true,
    steps: () => [
        {
            trigger: ".o_field_widget[name='attendee_ids'] .o_tag:contains('Drag Tour Alpha')",
            content: "Drag an attendee who did not come",
            run: "drag_and_drop .o_field_widget[name='absentee_ids'] .o_field_tags",
        },
        {
            trigger: ".o_field_widget[name='absentee_ids'] .o_tag:contains('Drag Tour Alpha')",
            content: "They are among the absentees",
        },
        {
            trigger: ".o_field_widget[name='attendee_ids']:not(:has(.o_tag:contains('Drag Tour Alpha')))",
            content: "And no longer among the attendees",
        },
        {
            trigger: ".o_field_widget[name='absentee_ids'] input",
            content: "Add another one to the absentees by name",
            run: "edit Drag Tour Beta",
        },
        {
            trigger: ".o-autocomplete--dropdown-menu li:contains('Drag Tour Beta')",
            content: "Pick them",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='attendee_ids']:not(:has(.o_tag:contains('Drag Tour Beta')))",
            content: "They left the attendees too",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "The minute is saved",
        },
    ],
});

// Issue #755: the minute saves by itself while it is written, and that save must not take the
// cursor away from the text box being written in: whoever writes carries on typing without looking.
// Two pauses, together longer than the least time between two saves plus the writer's pause and
// one tick of the autosave (minute_form.js); each one shorter than a tour step's time limit.
const AUTOSAVE_WAIT = 7500;

function wait(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

function keepsWriting(blockIndex, text) {
    const editable = `.o_field_widget[name='agenda_ids'] .o_ems_text_block:nth-child(${blockIndex}) .o_ems_text_block_body .odoo-editor-editable`;
    return [
        {
            trigger: editable,
            content: "Write the first words of what is said about the item",
            run: `editor ${text}`,
        },
        {
            trigger: editable,
            content: "Pause, long enough for the form to save by itself",
            run: () => wait(AUTOSAVE_WAIT),
        },
        {
            trigger: editable,
            content: "Still pausing",
            run: () => wait(AUTOSAVE_WAIT),
        },
        {
            trigger: editable,
            content: "The cursor is still in the same text box, so writing goes on there",
            run() {
                const active = document.activeElement;
                if (!active || !active.closest || active.closest(".odoo-editor-editable") !== this.anchor) {
                    throw new Error(`The autosave took the focus away from the text being written (now on ${active && active.outerHTML.slice(0, 80)})`);
                }
                document.execCommand("insertText", false, " and more");
            },
        },
        {
            trigger: `${editable}:contains('${text} and more')`,
            content: "What is typed after the save lands right after the first words",
        },
    ];
}

registry.category("web_tour.tours").add("ems_minute_autosave_keeps_focus", {
    test: true,
    steps: () => [
        ...keepsWriting(1, "First words"),
        {
            trigger: ".o_field_widget[name='agenda_ids'] .o_ems_text_block_add",
            content: "Add a new item during the meeting",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='agenda_ids'] .o_ems_text_block:nth-child(2) .o_field_widget[name='name'] input",
            content: "Name it",
            run: "edit Second item",
        },
        ...keepsWriting(2, "New words"),
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save by hand",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// Issue #755: sending for approval offers to send the draft to everybody convened, and it can be
// sent again afterwards.
registry.category("web_tour.tours").add("ems_minute_submit_with_draft", {
    test: true,
    steps: () => [
        ...clickAction("action_open_submit_dialog", "Send it for approval"),
        {
            trigger: ".o_dialog .o_field_widget[name='send_draft'] input:checked",
            content: "Sending the draft to the participants is offered, and ticked",
        },
        {
            trigger: ".o_dialog .modal-footer .btn-primary[name='action_confirm']",
            content: "Send it for approval, with its draft",
            run: "click",
        },
        {
            trigger: ".o-mail-Message:contains('Draft sent to 1 people')",
            content: "The draft has gone to everybody convened, as the minute's history says",
        },
        ...clickAction("action_send_draft", "Send the draft again"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o-mail-Message:contains('Draft sent to 1 people') ~ .o-mail-Message:contains('Draft sent to 1 people'), .o-mail-Thread:has(.o-mail-Message:contains('Draft sent to 1 people') + .o-mail-Message:contains('Draft sent to 1 people'))",
            content: "Sent again",
        },
    ],
});


// Issue #756: an approved minute's approval is undone to change it, and given again.
registry.category("web_tour.tours").add("ems_minute_undo_approval", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='state'] .o_arrow_button_current[data-value='approved']",
            content: "The minute is approved",
        },
        ...clickAction("action_reopen", "Undo the approval to change it"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='state'] .o_arrow_button_current[data-value='to_approve']",
            content: "Waiting for approval again",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='absence_notes']:not(.o_readonly_modifier) input:visible",
            content: "It can be written again",
            run: "edit Corrected after undoing the approval",
        },
        ...clickAction("action_approve", "Approve it again"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='state'] .o_arrow_button_current[data-value='approved']",
            content: "Approved again",
        },
    ],
});

// Issues #906 and #907: an improvement team is constituted. Its members come from the workgroup
// and the writer marks the facilitator; its objectives are a table the form offers before it has
// any row, its meeting calendar is written like any text, and the minute is approved.
registry.category("web_tour.tours").add("ems_minute_team_constitution", {
    test: true,
    steps: () => [
        {
            trigger: "div[name='block_team'] .o_field_widget[name='member_line_ids'] .o_data_row:contains('Team Tour Member') td[name='team_role']",
            content: "The workgroup's member is already there: open their post",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='member_line_ids'] .o_selected_row .o_field_widget[name='team_role'] select",
            content: "Mark them as the facilitator",
            run: "selectByLabel Facilitator",
        },
        {
            trigger: "div[name='block_team'] .o_field_widget[name='objective_line_ids'] .o_field_x2many_list_row_add a",
            content: "Add an objective",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='objective_line_ids'] .o_selected_row .o_field_widget[name='name'] input",
            content: "State the objective",
            run: "edit Staff check in with EMS",
        },
        {
            // The section names are the centre's own data, the same in every language.
            trigger: ".o_ems_text_block:has(.o_ems_text_block_title:contains('Calendari')) .o_ems_text_block_body .odoo-editor-editable",
            content: "Write the meeting calendar",
            run: "editor Releases every week or fortnight.",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
        ...clickAction("action_open_submit_dialog", "Send it for approval"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary[name='action_confirm']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='state'] .o_arrow_button_current[data-value='to_approve']",
            content: "Waiting for approval",
        },
        ...clickAction("action_approve", "Approve it"),
        {
            trigger: ".o_dialog .modal-footer .btn-primary",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view .o_field_widget[name='state'] .o_arrow_button_current[data-value='approved']",
            content: "Approved",
        },
    ],
});

// The "Previous minute" tab of a meeting being prepared (issue #912): whoever cannot read the
// previous minute sees which one it is, but not the button that opens its PDF.
const previousMinuteTour = (name, buttonTrigger, content) =>
    registry.category("web_tour.tours").add(name, {
        test: true,
        steps: () => [
            {
                trigger: ".o_form_view .o_notebook a[name='previous']",
                content: "Open the previous minute tab",
                run: "click",
            },
            {
                trigger: buttonTrigger,
                content,
            },
        ],
    });
const PREVIOUS_PAGE = ".o_notebook .tab-pane:has(.o_field_widget[name='previous_minute_id']:contains('ACTA-'))";
previousMinuteTour("ems_minute_previous_unreadable",
    `${PREVIOUS_PAGE}:not(:has(button[name='action_open_previous_pdf']))`, "No button to a PDF they cannot open");
previousMinuteTour("ems_minute_previous_readable",
    `${PREVIOUS_PAGE}:has(button[name='action_open_previous_pdf'])`, "The button for whoever can read it");

// Issue #1059: while attendance is taken at the kiosk, the minute's lists follow the tags passed at
// it without anybody touching the form: it reads them again every 15 s (minute_form.js), which is
// more than a step's usual time limit. The scans go through the kiosk's own anonymous route, the
// token and the tags set by the test (test_quality_minute_tour.py).
const KIOSK_TOKEN = "ems-live-lists-tour";
const LISTS_WAIT = 30000;
const LIVE_EDITABLE = ".o_field_widget[name='agenda_ids'] .o_ems_text_block:nth-child(1) .o_ems_text_block_body .odoo-editor-editable";

function passTag(barcode) {
    return async () => {
        const answer = await rpc(`/ems/presence/${KIOSK_TOKEN}/scan`, { barcode });
        if (answer.status !== "ok") {
            throw new Error(`The kiosk did not take the tag ${barcode}: ${answer.status}`);
        }
    };
}

registry.category("web_tour.tours").add("ems_minute_kiosk_lists_live", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='attendee_ids']:contains('Live Tour Colleague')",
            content: "Before anybody passes their tag, the lists are the ones the minute was preloaded with",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "The writer has nothing to save",
            run: passTag("TESTLIVETOUR1"),
        },
        {
            trigger: ".o_form_view .o_field_widget[name='absentee_ids']:contains('Live Tour Colleague')",
            content: "The writer passed their tag: the colleague who has not is missing, without reloading the form",
            timeout: LISTS_WAIT,
        },
        {
            trigger: ".o_form_view .o_form_renderer.o_form_saved",
            content: "Bringing the lists up to date leaves nothing for the writer to save",
        },
        {
            trigger: LIVE_EDITABLE,
            content: "The writer takes notes on the first item",
            run: "editor Notes taken live",
        },
        {
            trigger: LIVE_EDITABLE,
            content: "The colleague arrives and passes their tag",
            run: passTag("TESTLIVETOUR2"),
        },
        {
            trigger: ".o_form_view .o_field_widget[name='attendee_ids']:contains('Live Tour Colleague')",
            content: "The colleague is among the attendees",
            timeout: LISTS_WAIT,
        },
        {
            trigger: ".o_form_view .o_field_widget[name='absentee_ids']:not(:has(.o_tag))",
            content: "Nobody is missing any more",
        },
        {
            trigger: LIVE_EDITABLE,
            content: "The cursor is still in the notes, so writing goes on there",
            run() {
                const active = document.activeElement;
                if (!active || !active.closest || active.closest(".odoo-editor-editable") !== this.anchor) {
                    throw new Error(`Bringing the lists up to date took the focus away (now on ${active && active.outerHTML.slice(0, 80)})`);
                }
                document.execCommand("insertText", false, " and more");
            },
        },
        {
            trigger: `${LIVE_EDITABLE}:contains('Notes taken live and more')`,
            content: "What is typed lands right after the notes",
        },
        {
            trigger: ".o_form_view .o_form_button_save",
            content: "Save by hand",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "Saved",
        },
    ],
});

// The items to discuss are put in order by dragging their handle, and the agenda sent with the
// call follows that order.
registry.category("web_tour.tours").add("ems_minute_reorder_items", {
    test: true,
    steps: () => [
        {
            trigger: ".o_notebook .nav-link[name='agenda']",
            content: "Open the items to discuss",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='agenda_ids'] .o_data_row:nth-child(2) .o_row_handle",
            content: "Drag the second item above the first",
            run: "drag_and_drop .o_field_widget[name='agenda_ids'] .o_data_row:first-child",
        },
        {
            trigger: ".o_field_widget[name='agenda_ids'] .o_data_row:first-child:contains('Reorder Tour Second')",
            content: "The second item now goes first",
        },
        {
            trigger: ".o_field_widget[name='agenda_html'] li li:first-child:contains('Reorder Tour Second')",
            content: "And the agenda follows the new order",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "The new order is saved",
        },
    ],
});
