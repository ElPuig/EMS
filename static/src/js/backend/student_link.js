/** @odoo-module **/

import { browser } from "@web/core/browser/browser";

// A student as the grade matrices show them: their photo, and their form in EMS, which the photo and
// the name open in a new tab so it can be looked up during an evaluation without leaving it (issue
// #1012). The form opens inside the students' action ("Educational Community"), as from its menu.
// Shared by the teacher's grid (grade_matrix_field) and the tutors' view (grade_tutor_matrix).
export function studentAvatarUrl(studentId) {
    return `/web/image/res.partner/${studentId}/image_128`;
}

export function studentFormUrl(studentId) {
    return `/odoo/action-ems.action_student_kanban/${studentId}`;
}

// The link's click opens the new tab itself: Odoo's router (web/core/browser/router.js) catches every
// click on an /odoo/ link to load it in the same tab, and only lets target="_blank" through when the
// click lands on the <a> itself, never on the photo or the name inside it. The href stays for a
// middle click and "Copy link".
export function openStudentForm(ev, studentId) {
    ev.preventDefault();
    browser.open(studentFormUrl(studentId), "_blank", "noopener");
}
