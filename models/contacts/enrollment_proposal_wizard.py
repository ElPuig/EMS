# -*- coding: utf-8 -*-
from collections import Counter

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError


class EmsEnrollmentProposalWizard(models.TransientModel):
    _name = 'ems.enrollment_proposal_wizard'
    _description = 'Enrollment proposal wizard'

    student_ids = fields.Many2many('res.partner', string='Students')
    # Not required at field level: the wizard legitimately opens with no template
    # when the students' study has none (see default_get). The form marks it
    # required and action_create_enrollments enforces it server-side.
    template_id = fields.Many2one('sale.order.template', string='Enrollment template')
    allow_other_study = fields.Boolean(
        string='Enroll in a different study',
        groups='ems.group_secretary,ems.group_academic_admin',
        help="List the enrollment templates of every study instead of only the "
             "students' own one. Needed to enroll a current student into a new "
             "study (e.g. an ESO student granted a place in SMX).")
    available_template_ids = fields.Many2many(
        'sale.order.template',
        compute='_compute_available_templates',
        string='Available templates',
    )
    dest_study_id = fields.Many2one(
        'ems.study', related='template_id.ems_study_id', string='Destination study')
    ems_group_id = fields.Many2one(
        'ems.group', string='Destination group',
        domain="[('study_id', '=', dest_study_id)]",
        help="Suggested group written to every generated enrollment. Leave empty to "
             "let each student get its own suggested group.")

    board_decision_info = fields.Char(
        string='Evaluation board', compute='_compute_board_decision_info',
        help="The evaluation board's decisions for the selected students: a student who repeats is enrolled "
             "only in the modules pending; one who promotes gets the next course's template plus the modules pending.")

    @api.depends('student_ids')
    def _compute_board_decision_info(self):
        for wizard in self:
            decisions = self._ems_board_decisions(wizard.student_ids)
            labels = self.env['ems.minute.board.student']._ems_decision_labels()
            counts = Counter(line.decision for line in decisions.values())
            wizard.board_decision_info = ", ".join(
                f"{labels[decision]} ({count})" for decision, count in sorted(counts.items())) or False

    @api.model
    def _ems_board_decisions(self, students):
        """{student id: board line} with this course's evaluation board decision (3rd evaluation or second sitting)."""
        course = self.env.company.current_course_id
        if not students or not course:
            return {}
        return self.env['ems.minute.board.student']._ems_final_decisions(students._origin, course)

    @api.model
    def _ems_board_target_year(self, student, line):
        """The course the board sends the student to (the same one if they repeat, the next one if
        they promote) or False when the decision brings no enrollment of the student's own study."""
        course = student.main_group_id.course
        if not line or not course:
            return False
        return {'repeat': course, 'promote': course + 1}.get(line.decision, False)

    @api.depends('student_ids', 'allow_other_study')
    def _compute_available_templates(self):
        for wizard in self:
            # sudo: allow_other_study is secretary-only, but every user needs the
            # computed list to render the template dropdown.
            wizard.available_template_ids = self._ems_templates_for(
                wizard.student_ids, wizard.sudo().allow_other_study)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_ids = self.env.context.get('active_ids', [])
        if not active_ids:
            return res
        students = self.env['res.partner'].browse(active_ids).filtered(
            lambda p: p.contact_type in ('student', 'applicant')
        )
        if not students:
            raise UserError(_("Select at least one student or applicant."))
        res['student_ids'] = [fields.Command.set(students.ids)]

        # Two situations the offered studies cannot serve: a mixed selection, and a
        # study with no template. Both open in free mode for the secretary, and still
        # block anyone who cannot cross studies. Destinations are what count here: two
        # students of the same study heading to different ones are a mixed selection.
        multi_study = len(self._ems_studies_for(students)) > 1
        templates = self.env['sale.order.template'] if multi_study \
            else self._ems_templates_for(students, allow_other_study=False)
        if multi_study or not templates:
            if not self._ems_can_enroll_other_study():
                if multi_study:
                    raise UserError(_(
                        "Selected students belong to different studies. "
                        "Please select students from the same group."))
                raise UserError(_(
                    "No enrollment templates available for the selected students' study."))
            res['allow_other_study'] = True
            return res

        # Preselect the template matching the granted course (preinscription_course) so
        # the secretary only reviews: both the applicant intake and the internal continuer
        # GEDAC moved to another study. Applicants sharing no single granted course fall
        # back to the lowest one. The destination group is filled by _onchange_suggest_group.
        courses = set(students.mapped('preinscription_course')) - {False}
        target = self.env['sale.order.template']
        if len(courses) == 1:
            target = templates.filtered(
                lambda t: t.study_year == int(next(iter(courses))))[:1]
        if not target:
            # The evaluation board's decision (issue #881): the same course's template
            # for those who repeat, the next one's for those who promote, when they all agree.
            decisions = self._ems_board_decisions(students)
            years = {self._ems_board_target_year(student, decisions.get(student.id)) for student in students}
            if len(years) == 1 and False not in years:
                target = templates.filtered(lambda t: t.study_year == next(iter(years)))[:1]
        if not target and all(p.contact_type == 'applicant' for p in students):
            target = templates.sorted('study_year')[:1]
        if target:
            res['template_id'] = target.id
        return res

    @api.onchange('template_id', 'student_ids')
    def _onchange_suggest_group(self):
        """Pre-fill the destination group. Applicants: the first group of the shared
        pre-enrollment shift. Continuing students: the same letter+shift when they all
        share the current group (a proposal is usually launched over one group)."""
        self.ems_group_id = False
        if not (self.template_id and self.student_ids):
            return
        applicants = self.student_ids.filtered(lambda p: p.contact_type == 'applicant')
        if applicants:
            shifts = set(applicants.mapped('preinscription_shift'))
            if len(shifts) == 1:
                self.ems_group_id = self._ems_suggested_group(applicants[0], self.template_id)
            return
        groups = self.student_ids.mapped('main_group_id')
        if len(self.student_ids) == 1 or len(groups) == 1:
            self.ems_group_id = self._ems_suggested_group(
                self.student_ids[0], self.template_id)

    def _ems_studies_for(self, students):
        """Studies whose templates are offered for `students`.

        The GEDAC destination for a user who may cross studies, the students' current
        study otherwise: a tutor must not be offered a destination the server guard
        would reject on create.
        """
        if self._ems_can_enroll_other_study():
            return students._ems_destination_study()
        return students.mapped('study_id')

    def _ems_templates_for(self, students, allow_other_study):
        """Enrollment templates offered for `students`.

        Free mode (allow_other_study) drops both filters, not just the study one:
        keeping the `study_year` floor would still hide the 1st-course template of
        the destination study from a 4th-course student.
        """
        Template = self.env['sale.order.template']
        if allow_other_study:
            return Template.search([('ems_study_id', '!=', False)])
        if not students:
            return Template
        studies = self._ems_studies_for(students)
        domain = [('ems_study_id', 'in', studies.ids)]
        # The current course is a floor only while renewing the same study. On a GEDAC
        # move it would hide the destination's 1st-course template from a 4th-course
        # student, the very reason free mode drops it too.
        if studies == students.mapped('study_id'):
            courses = students.mapped('main_group_id.course')
            domain.append(('study_year', '>=', min(courses) if courses else 1))
        return Template.search(domain)

    def _ems_can_enroll_other_study(self):
        """Only the secretary and the academic admin may cross studies. Tutors keep
        proposing same-study renewals."""
        return (
            self.env.su
            or self.env.user.has_group('ems.group_secretary')
            or self.env.user.has_group('ems.group_academic_admin')
        )

    def _ems_suggested_group(self, partner, template):
        """Suggest a destination group for a proposed enrollment.

        - Renewal in the same study: keep the same letter and shift in the destination
          course (SMX1A -> SMX2A); empty if there is no single match.
        - New entry -- an applicant, or a student GEDAC moves to another study: the
          lowest-letter group of the destination course matching the granted shift (the
          'A' group always exists; tutors redistribute the extra groups in September).
          Across studies the current letter means nothing (an ESO4E has no SMX1E to land
          in) and neither does the current shift, which is not the one GEDAC granted.
        """
        Group = self.env['ems.group']
        study = template.ems_study_id
        course = template.study_year
        if not (study and course):
            return Group
        crossing = partner.study_id and study != partner.study_id
        if partner.contact_type == 'applicant' or crossing:
            domain = [('study_id', '=', study.id), ('course', '=', course)]
            if partner.preinscription_shift:
                domain.append(('shift', '=', partner.preinscription_shift))
            return Group.search(domain, order='acronym', limit=1)
        current = partner.main_group_id
        if not current:
            return Group
        domain = [
            ('study_id', '=', study.id),
            ('course', '=', course),
            ('acronym', '=', current.acronym),
        ]
        if current.shift:
            domain.append(('shift', '=', current.shift))
        matches = Group.search(domain)
        return matches if len(matches) == 1 else Group

    def _ems_apply_board_recommendation(self, order, student, line):
        """The board's enrollment (issue #881), when the template is the course the board sends the
        student to: a student who repeats keeps only the modules pending (plus the tutorship and the
        non-module lines, such as the fee); one who promotes keeps the next course's template. Either
        way, a pending module the template lacks is added. The teaching team adds whatever else the
        student can take in the enrollment itself."""
        year = self._ems_board_target_year(student, line)
        if not year or year != self.template_id.study_year:
            return
        pending = line.minute_id._ems_board_failed_subjects(student)[student.id]
        if line.decision == 'repeat':
            dropped = order.order_line.filtered(
                lambda order_line: order_line.product_id.product_tmpl_id.ems_subject_ids
                and not order_line.product_id.product_tmpl_id.ems_subject_ids & pending
                and not any(order_line.product_id.product_tmpl_id.ems_subject_ids.mapped('is_tutorship')))
            order.order_line = [Command.unlink(order_line.id) for order_line in dropped]
        missing = pending.product_id - order.order_line.product_id
        order.order_line = [Command.create({'product_id': product.id}) for product in missing]

    @api.model
    def _ems_enrollment_course(self):
        """The course enrollments are being made for: the enrollment default, or the current one."""
        Course = self.env['ems.course']
        return Course.search([('is_enrollment_default', '=', True)], limit=1) \
            or Course.search([('is_current', '=', True)], limit=1)

    @api.model
    def _ems_existing_enrollments(self, students):
        """{student id: enrollment} the students already have for the course being enrolled in
        (not cancelled). One search."""
        course = self._ems_enrollment_course()
        orders = self.env['sale.order'].search([
            ('partner_id', 'in', students.ids), ('ems_course_id', '=', course.id),
            ('state', '!=', 'cancel')], order='id desc')
        return {order.partner_id.id: order for order in orders}

    def action_create_enrollments(self):
        self.ensure_one()
        if not self.template_id:
            raise UserError(_("Select an enrollment template."))
        dest_study = self.dest_study_id
        # The template dropdown is filtered by a view domain, which is not a security
        # rule: re-check the crossing itself before writing any enrollment.
        if not self._ems_can_enroll_other_study():
            crossing = self.student_ids.filtered(
                lambda s: s.study_id and s.study_id != dest_study)
            if crossing:
                raise UserError(_(
                    "Only the secretary can enroll a student into a study other "
                    "than its own: %(students)s",
                    students=', '.join(crossing.mapped('name')),
                ))

        current_course = self._ems_enrollment_course()
        decisions = self._ems_board_decisions(self.student_ids)
        existing = self._ems_existing_enrollments(self.student_ids)
        created = 0
        skipped = 0
        for student in self.student_ids:
            if student.id in existing:
                skipped += 1
                continue

            group = self.ems_group_id or self._ems_suggested_group(student, self.template_id)
            # The destination group carries the shift of the study the student is
            # moving into, which is the one that must reach the enrollment. Without a
            # group, a cross-study move falls back to the granted shift: the current
            # group's one belongs to the study being left behind.
            if group.shift:
                shift = group.shift
            elif student.study_id and dest_study != student.study_id:
                shift = student.preinscription_shift or student.main_group_id.shift
            else:
                shift = student.main_group_id.shift or student.preinscription_shift
            order = self.env['sale.order'].create({
                'partner_id': student.id,
                'ems_study_id': dest_study.id,
                'ems_course_id': current_course.id if current_course else False,
                'shift': shift,
                'ems_group_id': group.id if group else False,
                'sale_order_template_id': self.template_id.id,
            })
            # As superuser: the template brings the fees, which a tutor does not see (issue #544).
            order.sudo()._onchange_sale_order_template_id()
            if dest_study == student.study_id:
                self._ems_apply_board_recommendation(order, student, decisions.get(student.id))
            order.apply_authorizations()
            created += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Enrollments created'),
                'message': _('%d created, %d skipped (already had enrollment).') % (created, skipped),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }
