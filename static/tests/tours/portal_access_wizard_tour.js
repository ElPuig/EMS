/** @odoo-module **/

import { registry } from "@web/core/registry";
import { searchStudent, studentRow } from "@ems/../tests/tours/student_list_helpers";
import { clickAction } from "@ems/../tests/tours/actions_dropdown_helpers";

// ems.portal.access.wizard has no menu/act_window of its own - it only opens via the
// "Portal access (students/families)" server action bound to the students list's cog
// ("Actions") menu (see action_portal_access_bulk in portal_access_wizard.xml), the same
// selection-then-cog-action mechanic already proven working by withdrawal_tour.js's bulk
// Archive tours. This tour additionally exercises widget="radio" on the `mode` field, using
// the label-click + input:checked pattern already established by limesurvey_block_tour.js.
registry.category("web_tour.tours").add("ems_portal_access_wizard_revoke", {
    test: true,
    url: "/odoo/action-ems.action_student_kanban",
    steps: () => [
        {
            trigger: ".o_control_panel",
            content: "Educational Community loaded",
        },
        {
            trigger: ".o_switch_view.o_list",
            content: "Switch to list view",
            run: "click",
        },
        {
            trigger: ".o_list_view",
            content: "List view rendered",
        },
        // 1111+ students in this dev DB, sorted alphabetically and paginated 80/page - the
        // seeded student ('Portal Wizard Tour Student', starting with 'P') is nowhere near
        // page 1, so it must be searched for rather than assumed visible.
        {
            trigger: ".o_searchview_input",
            content: "Search for the seeded student by name",
            run: "edit Portal Wizard Tour Student",
        },
        {
            trigger: ".o_searchview_input",
            content: "Submit the search",
            run: "press Enter",
        },
        {
            trigger:
                `${studentRow("Portal Wizard Tour Student")} .o_list_record_selector`,
            content: "Select the seeded student",
            run: "click",
        },
        {
            // ":has(.fa-cog)" (already the established pattern in attendance_reports_tour.js):
            // with a selection active, "#408" 's res.partner-bound "Student Schedule" print
            // report now also renders its own "Print" button inside this same
            // '.o_cp_action_menus' container, so the bare "button" selector became ambiguous
            // and could match Print instead of Actions - found 2026-09-11 via the full,
            // unscoped ./test.sh gate.
            trigger: ".o_cp_action_menus button:has(.fa-cog)",
            content: "Open the list's Actions (cog) menu",
            run: "click",
        },
        // Odoo's :contains() is case-insensitive, so a narrower "Portal access" would also
        // match the unrelated, native "Grant Portal Access" action (portal.wizard) that's
        // bound to this same list - "students/families" is unique to this action's own name.
        {
            trigger: ".o_menu_item:contains('students/families')",
            content: "Click 'Portal access (students/families)'",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='mode'] input[type='radio']:checked",
            content: "The wizard opened with 'Grant access' selected by default",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td:contains('portal.wizard.tour.student@example.com')",
            content: "The preview lists the student as recipient",
        },
        {
            trigger: ".modal .o_field_widget[name='mode'] label:contains('Revoke access')",
            content: "Select the 'Revoke access' radio option",
            run: "click",
        },
        {
            trigger:
                ".modal .o_field_widget[name='mode'] .o_radio_item:has(label:contains('Revoke access')) input[type='radio']:checked",
            content: "The radio option is actually selected (not just clicked)",
        },
        {
            trigger: ".modal footer button[name='action_apply']",
            content: "Apply — revoke portal access for the selected student",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The wizard dialog closed after a successful apply",
        },
    ],
});

// Issue #482: the same server action must also be reachable from the student's own form, not
// only from the list's cog menu (see the tour above) - opened directly on the seeded student's
// form (see test_portal_access_wizard_form_action_tour), no list/search steps needed here.
registry.category("web_tour.tours").add("ems_portal_access_wizard_form", {
    test: true,
    steps: () => [
        ...clickAction("action_portal_access_bulk", "'Portal access (students/families)' is also offered from the form"),
        {
            trigger: ".modal .o_field_widget[name='mode'] input[type='radio']:checked",
            content: "The wizard opened, same as from the list",
        },
        {
            trigger: ".modal footer button.btn-secondary",
            content: "Cancel - parity with the list is already proven by the tour above",
            run: "click",
        },
    ],
});

// Issue #1102, as the Head of Studies: a former student (archived) is given access to their grades
// from the form.
registry.category("web_tour.tours").add("ems_portal_access_wizard_former_grant", {
    test: true,
    steps: () => [
        ...clickAction("action_portal_access_bulk", "The Head of Studies is offered 'Portal access' on a former student"),
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td:contains('former.wizard.tour@example.com')",
            content: "The former student is the recipient",
        },
        {
            trigger: ".modal footer button[name='action_apply']",
            content: "Apply - give the access",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('1 access(es) granted')",
            content: "The access was given",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The wizard is closed",
        },
    ],
});

// And it is taken away from the list, where former students are behind their own filter.
registry.category("web_tour.tours").add("ems_portal_access_wizard_former_revoke", {
    test: true,
    steps: () => [
        { trigger: ".o_switch_view.o_list", content: "Switch to list view", run: "click" },
        { trigger: ".o_list_view", content: "The list is rendered" },
        {
            trigger: ".o_searchview_facet .o_facet_remove",
            content: "Remove the default filters, one by one",
            run: async () => {
                for (let attempt = 0; attempt < 20; attempt++) {
                    const remove = document.querySelector(".o_searchview_facet .o_facet_remove");
                    if (!remove) {
                        break;
                    }
                    remove.click();
                    await new Promise((resolve) => setTimeout(resolve, 300));
                }
            },
        },
        { trigger: ".o_searchview_input_container:not(:has(.o_searchview_facet))", content: "No filter left" },
        { trigger: ".o_searchview_dropdown_toggler", content: "Open the filters", run: "click" },
        { trigger: ".o_filter_menu .o_menu_item:contains('Former students')", content: "Former students", run: "click" },
        { trigger: ".o_searchview_facet:contains('Former students')", content: "The filter is applied" },
        { trigger: ".o_searchview_dropdown_toggler", content: "Close the filters", run: "click" },
        ...searchStudent("Former Wizard Tour Student"),
        {
            trigger: `${studentRow("Former Wizard Tour Student")} .o_list_record_selector`,
            content: "Select the former student",
            run: "click",
        },
        { trigger: ".o_cp_action_menus button:has(.fa-cog)", content: "Open the list's Actions menu", run: "click" },
        {
            trigger: ".o_menu_item:contains('students/families')",
            content: "Click 'Portal access (students/families)'",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='mode'] label:contains('Revoke access')",
            content: "Take it away",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row:has(.o_data_cell[name='has_portal'] input:checked):has(.o_data_cell[name='selected'] input:checked)",
            content: "Whoever has access is ticked",
        },
        { trigger: ".modal footer button[name='action_apply']", content: "Apply", run: "click" },
        { trigger: ".o_notification:contains('1 access(es) revoked')", content: "The access was taken away" },
        { trigger: "body:not(:has(.modal))", content: "The wizard is closed" },
    ],
});

// Issue #833: a student whose main email is also the family's. Run by the student's tutor: the
// form warns about it, the wizard's preview explains the login, and granting gives the student the
// corporate email as login (asserted in test_portal_access_wizard_shared_email_tour).
registry.category("web_tour.tours").add("ems_portal_access_wizard_shared_email", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_ems_shared_email_warning",
            content: "The student form warns that the main email is the family's",
        },
        ...clickAction("action_portal_access_bulk", "Open 'Portal access (students/families)'"),
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td:contains('shared.tour@shared-tour.example.com')",
            content: "The preview explains the student signs in with the corporate email",
        },
        {
            trigger: ".modal footer button[name='action_apply']",
            content: "Apply - grant portal access to the student and the family",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal))",
            content: "The wizard dialog closed after a successful apply",
        },
    ],
});

// Issue #842: changing the main email of a student without portal access asks whether to give it
// (see get_portal_email_question); the "Give portal access" button answers yes.
registry.category("web_tour.tours").add("ems_portal_email_change_dialog", {
    test: true,
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='email'] input",
            content: "Change the main email",
            run: "edit after.dialog.tour@example.com",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".modal:contains('Give portal access') .modal-footer .btn-primary",
            content: "The dialog asks whether to give portal access, with clear buttons",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
            content: "The form is saved",
        },
    ],
});
