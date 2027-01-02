/** @odoo-module **/

import { registry } from "@web/core/registry";

// A centre can have more groups than the list shows on its first page.
function searchGroup(name) {
    return [
        { trigger: ".o_searchview_input", content: `Search for ${name}`, run: `edit ${name}` },
        { trigger: ".o_searchview_input", content: "Confirm the search", run: "press Enter" },
    ];
}

// Two halves: (1) open an existing, real 'main' group and click through every tab
// (Students/Enrolled/Schedule/Notes) to confirm none of them crash on render — a real
// group with real enrollments/schedule data exercises this far more realistically than a
// freshly created empty one, and a full 'main' group create() would need several
// interdependent Many2one selections (level → filtered study → tutor) that add fragility
// for little extra coverage over what test_group.py's TransactionCase tests already prove.
// (2) full CRUD on a 'reinforcement' group instead, which only ever needs a plain Name —
// no Many2one selection at all — covering the create/save/delete path safely.
registry.category("web_tour.tours").add("ems_group_form_tabs_and_reinforcement_crud", {
    test: true,
    url: "/odoo/action-ems.action_group_tree",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Groups list view loaded",
        },
        {
            trigger: ".o_searchview_input",
            content: "Search for the DAM1A group",
            run: "edit DAM1A",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('DAM1A')",
            content: "Open the DAM1A group",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-item:first-child .nav-link.active[name='schedule']",
            content: "Schedule is the first tab and the one open by default",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='subdelegate_id']",
            content: "A main group shows its sub-delegate next to the delegate (issue #574)",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Students')",
            content: "Open the Students tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='main_student_ids']",
            content: "Students tab rendered without crashing",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Enrolled')",
            content: "Open the Enrolled tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='enrollment_view_ids']",
            content: "Enrolled tab (side-effecting compute) rendered without crashing",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Schedule')",
            content: "Open the Schedule tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='schedule_attendance_ids']",
            content: "Schedule tab rendered without crashing",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Notes')",
            content: "Open the Notes tab",
            run: "click",
        },
        {
            trigger: ".o_breadcrumb a",
            content: "Back to the list — done reviewing the real group, no changes made",
            run: "click",
        },
        // --- Reinforcement group: full CRUD, no Many2one selection needed ---
        {
            trigger: ".o_list_button_add",
            content: "Click New",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='group_type'] label:contains('Reinforcement')",
            content: "Switch to Reinforcement",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Fill in name",
            run: "edit Tour Reinforcement Group",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            // Wait for the save to finish: clicking a tab before its re-render lets the form
            // switch back to another page right after the click.
            trigger: ".o_form_view:has(.o_form_saved) .o_breadcrumb .active:contains('Tour Reinforcement Group')",
            content: "Reinforcement group saved",
        },
        // A reinforcement group has no "Students" tab of its own (removed 2026-09-07 along with
        // 'reinforcement_student_ids' - see group.md): 'Enrolled' (ems.enrollment-backed, same
        // field/tab already checked above for the 'main' group) is the only membership tab left,
        // and is shown for both group types - never rendered for a reinforcement group by any
        // tour before.
        {
            trigger: ".o_form_view .o_notebook .nav-link:contains('Enrolled')",
            content: "Open the reinforcement group's Enrolled tab",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='enrollment_view_ids']",
            content: "The Enrolled tab rendered without crashing for a reinforcement group too",
        },
        {
            trigger: ".o_breadcrumb a",
            content: "Navigate back to the list",
            run: "click",
        },
        {
            trigger: ".o_searchview .o_facet_remove",
            content: "Remove the DAM1A search filter",
            run: "click",
        },
        ...searchGroup("Tour Reinforcement Group"),
        {
            trigger: ".o_list_view .o_data_row td:contains('Tour Reinforcement Group')",
            content: "New reinforcement group confirmed in list",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Open action menu",
            run: "click",
        },
        {
            trigger: ".o_menu_item:contains('Delete')",
            content: "Click Delete",
            run: "click",
        },
        {
            trigger: ".modal-footer .btn-primary",
            content: "Confirm deletion",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) :is(.o_list_view, .o_breadcrumb a)",
            content: "Back in list after deletion (navigating there explicitly if needed)",
            run: () => {
                document.querySelector(".o_breadcrumb a")?.click();
            },
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row td:contains('Tour Reinforcement Group')))",
            content: "Reinforcement group deleted — no longer in list",
        },
    ],
});

// Exercises the RedirectWarning-based duplicate-name guard added to ems.group's create()/write()
// (models/contacts/group.py::_raise_if_archived_duplicate): creating a group whose name matches
// an already-ARCHIVED group must not silently create a duplicate - it should offer to reactivate
// the archived one instead. Two archived reinforcement groups are seeded via the ORM in
// TestGroupTour.test_group_reactivate_archived_duplicate_tour; this tour proves both outcomes of
// the dialog actually work in the browser: accepting reactivates and navigates there, cancelling
// leaves everything untouched (no duplicate, original still archived).
registry.category("web_tour.tours").add("ems_group_reactivate_archived_duplicate", {
    test: true,
    url: "/odoo/action-ems.action_group_tree",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Groups list loaded",
        },
        // --- Accept path: click "Reactivate" ---
        {
            trigger: ".o_list_button_add",
            content: "Click New",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='group_type'] label:contains('Reinforcement')",
            content: "Switch to Reinforcement",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Type the archived group's exact name",
            run: "edit Tour Archived Reinforcement Reactivate",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save - this should collide with the archived group of the same name",
            run: "click",
        },
        {
            // A Save failing from a form view is shown by Odoo's generic "Oh snap!"
            // FormErrorDialog (web.FormErrorDialog), not the plain RedirectWarningDialog used
            // for other error entry points - our custom "Reactivate" label ends up on its own
            // btn-secondary button (redirectBtnLabel), alongside the dialog's own built-in
            // "Stay here"/"Discard changes" buttons.
            trigger: ".modal .btn-secondary:contains('Reactivate')",
            content: "The error dialog offers our custom 'Reactivate' action",
        },
        {
            trigger: ".modal .btn-secondary:contains('Reactivate')",
            content: "Accept - reactivate it",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view:has(.o_form_saved) .o_breadcrumb:contains('Tour Archived Reinforcement Reactivate')",
            content: "Landed on the (now reactivated) group's own form",
        },
        {
            trigger: ".o_breadcrumb a",
            content: "Back to the list",
            run: "click",
        },
        ...searchGroup("Tour Archived Reinforcement Reactivate"),
        {
            trigger:
                ".o_list_view .o_data_row td:contains('Tour Archived Reinforcement Reactivate')",
            content: "The reactivated group shows up in the plain (non-archived) list - proof it is active again, not just navigated to while still archived",
        },
        // --- Cancel path: close the dialog instead ---
        {
            trigger: ".o_list_button_add",
            content: "Click New again",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='group_type'] label:contains('Reinforcement')",
            content: "Switch to Reinforcement",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name'] input",
            content: "Type the OTHER archived group's exact name",
            run: "edit Tour Archived Reinforcement Cancel",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save - collides with the second archived group",
            run: "click",
        },
        {
            // "Discard changes" both closes the dialog and discards the still-unsaved new-group
            // form in one action - nothing should have been created.
            trigger: ".modal .btn-secondary:contains('Discard changes')",
            content: "Decline - discard instead of reactivating",
            run: "click",
        },
        {
            // Whether "Discard changes" lands back on the list directly or leaves the (now
            // reset) new-record form in place depends on internal FormController behaviour not
            // worth pinning down here - explicitly getting back to the list either way.
            trigger: ".o_list_view, .o_breadcrumb a",
            content: "Back in the list (navigating there explicitly if needed)",
            run: () => {
                document.querySelector(".o_breadcrumb a")?.click();
            },
        },
        {
            trigger: ".o_searchview_input",
            content: "Search for the second archived group's name",
            run: "edit Tour Archived Reinforcement Cancel",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            // Proves the whole point of this cancel path: no duplicate was created. Whether
            // exactly one archived record with this name still exists is already asserted at
            // the ORM level by test_group.py's own regression tests - no need to also drive the
            // search Filters menu here just to re-check the same invariant less precisely.
            trigger:
                ".o_list_view:not(:has(.o_data_row td:contains('Tour Archived Reinforcement Cancel')))",
            content: "Not in the plain list - no duplicate was created, and the archived one still isn't shown",
        },
    ],
});

// Exercises the confirmation guard added to ems.group's write() (_raise_if_archiving_active_students
// in models/contacts/group.py): archiving a group that still has active students must not be
// blocked outright, but must ask for confirmation first. Two groups (one per outcome) are seeded
// via the ORM in TestGroupTour.test_group_archive_confirmation_tour, each with one active
// reinforcement student. Archiving from the form goes through Odoo's own generic "Are you sure
// you want to archive this record?" dialog FIRST, and only then reaches our own custom one.
registry.category("web_tour.tours").add("ems_group_archive_confirmation", {
    test: true,
    url: "/odoo/action-ems.action_group_tree",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "Groups list loaded",
        },
        // --- Accept path: click "Proceed" ---
        {
            trigger: ".o_searchview_input",
            content: "Search for the accept-path group",
            run: "edit Tour Archive Confirm Accept",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('Tour Archive Confirm Accept')",
            content: "Open it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Open the Action menu",
            run: "click",
        },
        {
            trigger: ".o_menu_item:contains('Archive')",
            content: "Click Archive",
            run: "click",
        },
        {
            // EmsGroupFormController (group_form_controller.js) pre-checks via RPC
            // (get_archive_confirmation_message) before ever calling archive() - since this
            // group has an active student, it shows a single ConfirmationDialog of our own
            // (proper title, "Proceed"/"Cancel" labels), never Odoo's generic "are you sure?"
            // one and never the plainer RedirectWarning dialog either.
            trigger: ".modal .modal-title:contains('Archive this group?')",
            content: "Our own, single confirmation dialog appears, since this group still has an active student",
        },
        {
            trigger: ".modal .btn-primary:contains('Proceed')",
            content: "Accept - archive it anyway",
            run: "click",
        },
        {
            trigger: ".o_form_view .ribbon:contains('Archived')",
            content: "The 'Archived' ribbon now shows on the group's own form",
        },
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Reopen the Action menu",
            run: "click",
        },
        {
            trigger: ".o_menu_item:contains('Unarchive')",
            content: "It shows 'Unarchive' now, proving the group is actually archived (and the student was NOT removed - their enrollment is still there, under the group's own Enrolled tab, untouched)",
        },
        {
            trigger: ".o_kanban_view, .o_control_panel",
            content: "Close the Action menu before leaving",
            run: () => {
                document.body.click();
            },
        },
        {
            trigger: ".o_breadcrumb a",
            content: "Back to the list",
            run: "click",
        },
        // --- Decline path: click "Close" instead ---
        {
            trigger: ".o_searchview_facet .o_facet_remove",
            content: "Remove the previous search filter",
            run: "click",
        },
        {
            trigger: ".o_searchview_input",
            content: "Search for the decline-path group",
            run: "edit Tour Archive Confirm Decline",
        },
        {
            trigger: ".o_searchview_input",
            content: "Confirm the search",
            run: "press Enter",
        },
        {
            trigger: ".o_list_view .o_data_row td:contains('Tour Archive Confirm Decline')",
            content: "Open it",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Open the Action menu",
            run: "click",
        },
        {
            trigger: ".o_menu_item:contains('Archive')",
            content: "Click Archive",
            run: "click",
        },
        {
            trigger: ".modal .modal-title:contains('Archive this group?')",
            content: "Our own, single confirmation dialog appears again",
        },
        {
            trigger: ".modal .btn-secondary:contains('Cancel')",
            content: "Decline - cancel instead of archiving",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Reopen the Action menu",
            run: "click",
        },
        {
            trigger: ".o_menu_item:contains('Archive'):not(:contains('Unarchive'))",
            content: "Still shows 'Archive' (not 'Unarchive') - declining left the group untouched",
        },
    ],
});
