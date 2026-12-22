# -*- coding: utf-8 -*-
"""Issue #1044 - the students' interest in Erasmus+ of a course, by person: who asked for a grant,
individual or of a group, out of every student of the target levels, each one once. See
docs/en/developers/erasmus/quality.md, "Student interest"."""

from odoo import api, fields, models

from .application import NOT_APPLIED

# CFGM, CFGS and the specialisation master: the students of any other level are in neither count.
TARGET_LEVELS = ('CFGM', 'CFGS', 'EFPS')


class EmsErasmusAppliedLevel(models.AbstractModel):
    """The student's level on the day of the application or the enrolment."""
    _name = 'ems.erasmus.applied.level'
    _description = 'Erasmus+: level of the student when applying'

    applied_level_id = fields.Many2one(
        string="Level when applying", comodel_name='ems.level', compute='_compute_applied_level_id', store=True,
        help="The student's level then: moving on to another one, or leaving, never changes the interest of that course.")

    @api.depends('partner_id')  # Not on the student's group: it changes every year.
    def _compute_applied_level_id(self):
        for record in self:
            record.applied_level_id = record.sudo().partner_id.main_group_id.level_id


class EmsErasmusApplication(models.Model):
    _name = 'ems.erasmus.application'
    _inherit = ['ems.erasmus.application', 'ems.erasmus.applied.level']


class EmsErasmusGroupRegistration(models.Model):
    _name = 'ems.erasmus.group.registration'
    _inherit = ['ems.erasmus.group.registration', 'ems.erasmus.applied.level']


class EmsCourse(models.Model):
    _inherit = 'ems.course'

    # Frozen by the course's first definitive resolution, so that later enrolments never change it.
    erasmus_target_count = fields.Integer(string="Erasmus+ target students (frozen)", readonly=True, copy=False)
    erasmus_target_date = fields.Datetime(string="Erasmus+ target students frozen on", readonly=True, copy=False)

    @api.model
    def _ems_erasmus_target_count(self):
        """Every student of the target levels, as they are now."""
        return self.env['res.partner'].sudo().search_count([
            ('contact_type', '=', 'student'), ('main_group_id.level_id.acronym', 'in', TARGET_LEVELS)])

    def _ems_freeze_erasmus_target(self):
        open_courses = self.sudo().filtered(lambda course: not course.erasmus_target_date)
        if open_courses:
            open_courses.write({'erasmus_target_count': self._ems_erasmus_target_count(),
                                'erasmus_target_date': fields.Datetime.now()})

    def _ems_erasmus_student_interest(self):
        """{course: figures} of the courses with an applicant: `applicants` (each student once),
        `individual`, `group`, `both` and `target`. A handful of queries for every course, none per
        call or per group mobility. Who withdrew or renounced did apply, and counts."""
        individual = self._ems_erasmus_applicants(
            'ems.erasmus.application', 'call_id',
            [('call_id.audience', '=', 'student'), ('call_id.state', '!=', 'draft'), ('state', 'not in', NOT_APPLIED)])
        group = self._ems_erasmus_applicants('ems.erasmus.group.registration', 'group_mobility_id', [])
        today_target = None
        figures = {}
        for course in self:
            alone, together = individual.get(course, set()), group.get(course, set())
            if not alone and not together:
                continue
            target = course.sudo().erasmus_target_count
            if not course.sudo().erasmus_target_date:
                if today_target is None:
                    today_target = self._ems_erasmus_target_count()
                target = today_target
            figures[course] = {'applicants': len(alone | together), 'individual': len(alone), 'group': len(together),
                               'both': len(alone & together), 'target': target}
        return figures

    def _ems_erasmus_applicants(self, model, owner, domain):
        """{course: ids of the students} of `model`, whose `owner` (a call, a group mobility) has the course."""
        students = {}
        for record, partner_ids in self.env[model].sudo()._read_group(
                [*domain, (f'{owner}.course_id', 'in', self.ids), ('applied_level_id.acronym', 'in', TARGET_LEVELS)],
                [owner], ['partner_id:array_agg']):
            students.setdefault(record.course_id, set()).update(partner_ids)
        return students


class EmsErasmusResolution(models.Model):
    _inherit = 'ems.erasmus.resolution'

    def _ems_after_publish(self):
        """The first definitive resolution of the course, of a students' call or of a group mobility,
        freezes its target students."""
        result = super()._ems_after_publish()
        if self.kind == 'definitive' and self.call_audience != 'staff':
            (self.call_id.course_id or self.group_mobility_id.course_id)._ems_freeze_erasmus_target()
        return result
