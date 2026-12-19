# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# What the new group takes as it was written in the wizard.
GROUP_FIELDS = ('name', 'project_id', 'student_places', 'leader_id', 'enrolment_open', 'enrolment_close',
                'date_start_planned', 'date_end_planned', 'travel_paid_by', 'grade_source', 'grade_source_note')


class EmsErasmusGroupNewWizard(models.TransientModel):
    """Issue #1002 - a new group mobility with the few answers everything else depends on, as the V13
    prototype's "Nou grup": who goes, who pays the journey, and where the participants come from (the
    eligible groups, with the averages EMS has or, when they have no grades, entered by hand with their
    source). The rest is filled in on its path."""
    _name = 'ems.erasmus.group.new.wizard'
    _description = 'Erasmus+ new group mobility'

    name = fields.Char(string="Name", required=True)
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', required=True,
                                 domain=[('kind', '=', 'ka121_vet')], default=lambda self: self._default_project_id())
    group_ids = fields.Many2many(string="Eligible groups", comodel_name='ems.group', required=True,
                                 relation='ems_erasmus_group_new_wizard_group_rel',
                                 help="The students whose main group is one of these can enrol.")
    student_places = fields.Integer(string="Student places", default=8, required=True)
    leader_id = fields.Many2one(string="Leader teacher", comodel_name='hr.employee', required=True)
    companion_ids = fields.Many2many(string="Other accompanying teachers", comodel_name='hr.employee',
                                     relation='ems_erasmus_group_new_wizard_companion_rel')
    enrolment_open = fields.Datetime(string="Enrolment opens")
    enrolment_close = fields.Datetime(string="Enrolment closes")
    date_start_planned = fields.Date(string="Planned start")
    date_end_planned = fields.Date(string="Planned end")
    travel_paid_by = fields.Selection(
        string="Who pays the journey?", required=True,
        selection=[('centre', "The centre: the pocket money is what is left of each grant"),
                   ('participant', "Each participant: they receive their whole grant")])
    grade_source = fields.Selection(
        string="Where do the averages come from?", required=True, default='ems',
        selection=[('ems', "From the grades in EMS"), ('manual', "The groups have no grades: entered by hand")])
    grade_source_note = fields.Char(string="Source of the averages",
                                    help="E.g. the final records of the previous course.")

    @api.model
    def _default_project_id(self):
        """The only open project of groups, when there is one."""
        projects = self.env['ems.erasmus.project'].search([('kind', '=', 'ka121_vet')], limit=2)
        return projects if len(projects) == 1 else False

    def action_confirm(self):
        self.ensure_one()
        if self.grade_source == 'manual' and not (self.grade_source_note or '').strip():
            raise UserError(_("Say where the averages come from."))
        values = {name: self._fields[name].convert_to_write(self[name], self) for name in GROUP_FIELDS}
        # As the user: the group mobility's own access rights and checks apply.
        mobility = self.env['ems.erasmus.group.mobility'].create({
            **values, 'group_ids': [(6, 0, self.group_ids.ids)], 'companion_ids': [(6, 0, self.companion_ids.ids)],
            'teacher_places': max(len(self.leader_id | self.companion_ids), 1)})
        return {'type': 'ir.actions.act_window', 'res_model': mobility._name, 'res_id': mobility.id, 'view_mode': 'form',
                'views': [(False, 'form')]}
