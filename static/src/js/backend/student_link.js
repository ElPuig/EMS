/** @odoo-module **/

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
