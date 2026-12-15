# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..shared import base

# Deleting a record added to the academic history by mistake (issue #984): a previous record typed
# in from a certificate or a document (ems.student.year_record with is_external), a record imported
# from a file (is_imported, issue #998) or a previous curriculum record
# (ems.student.previous_curriculum_record), e.g. imported onto the wrong student or twice. Never a
# record EMS generated from the grade sessions: a wrong grade there is corrected with the grade
# review. The confirmation says exactly what goes, and the deletion is left on the student's chatter
# with that same summary.


# Where a record opened from its own menu goes back to once deleted.
LIST_ACTIONS = {
    'ems.student.year_record': 'ems.action_year_record_list',
    'ems.student.previous_curriculum_record': 'ems.action_previous_curriculum_record_list',
}


class EmsHistoryRecordDeleteWizard(models.TransientModel):
    _name = 'ems.history_record_delete_wizard'
    _description = 'Delete a record added to the academic history by mistake, after confirming what is deleted.'

    year_record_id = fields.Many2one(string="Year record", comodel_name='ems.student.year_record',
                                     ondelete='cascade')
    previous_curriculum_record_id = fields.Many2one(
        string="Previous curriculum record", comodel_name='ems.student.previous_curriculum_record',
        ondelete='cascade')
    summary = fields.Html(string="Summary", compute='_compute_summary')

    @api.depends('year_record_id', 'previous_curriculum_record_id')
    def _compute_summary(self):
        for wizard in self:
            wizard.summary = base.EmsBase.build_html_list(self, wizard._summary_lines())

    @api.model
    def action_open(self, record):
        """The confirmation for one record of either model, after checking it may be deleted."""
        self._check_deletable(record)
        field = 'year_record_id' if record._name == 'ems.student.year_record' else 'previous_curriculum_record_id'
        return {
            'type': 'ir.actions.act_window',
            'name': _("Delete from the academic history"),
            'res_model': self._name,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {f'default_{field}': record.id,
                        'ems_history_dialog': self.env.context.get('ems_history_dialog', False)},
        }

    @api.model
    def _check_deletable(self, record):
        if not self.env['ems.base'].get_user_can_edit_history():
            raise UserError(_("Only the secretariat, the academic administration, the Head of Studies "
                              "and the Director may delete a record of the academic history."))
        if record._name == 'ems.student.year_record' and not (record.is_external or record.is_imported):
            raise UserError(_("Only the records added by hand or imported from a file can be deleted: a "
                              "record generated from the grades is corrected with the grade review."))

    def _record(self):
        self.ensure_one()
        return self.year_record_id or self.previous_curriculum_record_id

    def _summary_lines(self):
        """What is deleted, as the confirmation and the student's chatter say it."""
        record = self._record().sudo()
        if not record:
            return []
        lines = [_("Student: %s", record.student_id.display_name)]
        if record._name == 'ems.student.year_record':
            lines += [_("Course: %s", record.course_id.name), _("Studies: %s", record.study_name or '')]
            centre, country, modules = record.origin_centre_name, record.origin_country_id, record.subject_count
            if record.is_document_only:
                document = dict(record._fields['document_type']._description_selection(self.env)).get(
                    record.document_type)
                lines.append(_("Document: %s", document or ''))
                modules = None  # a record without modules (issue #983)
        else:
            if record.start_year:
                lines.append(_("Years: %(start)s-%(end)s", start=record.start_year, end=record.end_year))
            lines.append(_("Studies: %s", record.curriculum_name))
            centre, country, modules = record.centre_name, False, record.module_count
        if centre:
            lines.append(_("Origin centre: %s", centre))
        if country:
            lines.append(_("Origin country: %s", country.name))
        if modules is not None:
            lines.append(_("Modules: %s", modules))
        return lines

    def action_delete(self):
        """Delete the record, with its modules and its document, and leave it on the student's
        chatter. Then, as the record no longer exists: opened from a student's (or a convalidation's)
        history, reload that form, which closes the dialogs; opened from its own menu, back to its
        list, like a native deletion."""
        self.ensure_one()
        record = self._record()
        self._check_deletable(record)
        student = record.student_id
        body = Markup("<p>{}</p>").format(_("Record deleted from the academic history by %s:",
                                            self.env.user.name))
        body += base.EmsBase.build_html_list(self, self._summary_lines())
        # Same as the creation of a previous record: an automatic audit entry, not a message.
        student._message_log(body=body)
        # sudo: the role was checked above, and only the administrator has the right to delete
        # history records otherwise.
        list_action = LIST_ACTIONS[record._name]
        record.sudo().unlink()
        if self.env.context.get('ems_history_dialog'):
            return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        action = self.env['ir.actions.act_window']._for_xml_id(list_action)
        action['target'] = 'main'
        return action
