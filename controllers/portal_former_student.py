# -*- coding: utf-8 -*-

from odoo import _, http
from odoo.http import content_disposition, request
from odoo.addons.portal.controllers.portal import CustomerPortal

from ..models.contacts.portal_ir_http import FORMER_STUDENT_URL


class EmsPortalFormerStudentController(CustomerPortal):
    """Issue #1102 - the grades of a student who has left the centre, for themself or for the family.
    `student` is only looked up among the ones this account may consult (_ems_portal_former_students);
    any other id is as good as none. Whoever has nothing else on the portal gets no other page
    (ir.http._pre_dispatch)."""

    def _former_student(self, students, student_id):
        chosen = students.filtered(lambda student: str(student.id) == student_id)
        return (chosen or students[:1]).sudo()

    @http.route(FORMER_STUDENT_URL, type='http', auth='user', website=True)
    def portal_former_grades(self, student=None, **kwargs):
        partner = request.env.user.partner_id
        students = partner._ems_portal_former_students()
        if not students and not partner._ems_is_former_only():
            return request.redirect('/my')
        student = self._former_student(students, student)
        return request.render('ems.portal_former_grades', {
            'page_name': 'former_grades',
            'former_students': students,
            'student': student,
            'courses': student._ems_former_grade_courses() if student else [],
        })

    @http.route(f'{FORMER_STUDENT_URL}/pdf', type='http', auth='user', website=True)
    def portal_former_grades_pdf(self, student=None, **kwargs):
        """Non-official, rendered on request and never stored."""
        student = self._former_student(request.env.user.partner_id._ems_portal_former_students(), student)
        if not student:
            return request.redirect(FORMER_STUDENT_URL)
        content, _content_type = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'ems.report_former_student_grades', student.ids)
        return request.make_response(content, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', content_disposition(f"{_('Grades')} - {student.name}.pdf")),
        ])
