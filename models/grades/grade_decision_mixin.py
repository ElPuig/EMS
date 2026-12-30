# -*- coding: utf-8 -*-

from odoo import models

from ..shared import base


class EmsGradeDecisionMixin(models.AbstractModel):
    """What a grade claim (ems.grade_claim, filed by the student) and a grade change request
    (ems.grade_change_request, filed by the teacher or the tutor) share: both are about one student
    (`student_id`), are decided by the studies management and correct grades of an evaluation that
    nobody may edit any more."""
    _name = "ems.grade_decision_mixin"
    _description = "Grade corrections decided by the Head of Studies"

    def _ems_head_users(self):
        """The Heads of Studies above the student's tutor (the Director too, when they hold the role)."""
        self.ensure_one()
        return self.student_id.tutor_id.sudo().tutor_scope_user_ids.filtered(lambda user: user.has_group("ems.group_head_of_studies"))

    def _ems_user_mediates(self):
        """Whether the user is the Head of Studies in the student's tutor's chain (tutor_scope_user_ids,
        which reaches the Director too) or an administrator. Not the department chiefs (developer,
        issue #1041: the studies management is responsible for the grades once the board is over)."""
        self.ensure_one()
        user = self.env.user
        if user.has_group("ems.group_academic_admin"):
            return True
        return user.has_group("ems.group_head_of_studies") and base.EmsBase.user_acts_as_tutor(self, self.student_id.tutor_id)

    def _ems_correcting(self):
        """These records in the only environment that writes a grade of an evaluation closed to
        everybody: sudo and the flag, together (the flag alone, which any RPC can send, opens nothing).
        Call it once whoever decides has been checked."""
        return self.sudo().with_context(ems_grade_claim_apply=True)

    def _ems_mail_student(self, template_xmlid, **context):
        """Email the student (and the family while a minor), in their language. Queued, sent by the
        mail queue."""
        self.ensure_one()
        template = self.env.ref(template_xmlid).sudo()
        for recipient in self.student_id._ems_informed_recipients().filtered("email"):
            lang = recipient.lang or self.student_id.lang or self.env.lang
            template.with_context(lang=lang, **context).send_mail(self.id, force_send=False, email_values={"email_to": recipient.email})

    def _ems_grades_portal_url(self):
        # The grades layout's button (ems.mail_layout_grades): the student's own link.
        return self.student_id._ems_grades_portal_url()
