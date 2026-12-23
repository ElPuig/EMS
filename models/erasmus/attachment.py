# -*- coding: utf-8 -*-

from odoo import _, api, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

# What makes a file another file, or someone else's: its content and the record it belongs to.
CONTENT_FIELDS = {'datas', 'raw', 'db_datas', 'store_fname', 'url', 'type', 'res_model', 'res_id', 'res_field'}


class IrAttachment(models.Model):
    """Audit 2026-10-25 (R-01): the file of a valid document, of a closed mobility or the receipt of a
    paid transfer is evidence. The line already refuses to drop it (EmsErasmusApplicationDocument.write),
    but the file itself could be deleted, overwritten or moved to another record directly."""
    _inherit = 'ir.attachment'

    def _ems_erasmus_labels(self):
        """How the files are named to their owner: a link by its address, a file by its name."""
        return [attachment.url if attachment.type == 'url' else attachment.name for attachment in self]

    def write(self, vals):
        if CONTENT_FIELDS & set(vals):
            self._ems_erasmus_check_kept()
        return super().write(vals)

    def unlink(self):
        self._ems_erasmus_check_kept()
        return super().unlink()

    def _ems_erasmus_check_kept(self):
        if not self or self.env.context.get(MODULE_UNINSTALL_FLAG):
            return
        kept = self.env['ems.erasmus.application.document'].sudo().search([
            '|', ('attachment_ids', 'in', self.ids), ('prepared_attachment_ids', 'in', self.ids),
        ])._ems_kept_attachments()
        for model in ('ems.erasmus.payment', 'ems.erasmus.invoice', 'ems.erasmus.partner.payment'):
            kept |= self.env[model].sudo().with_context(active_test=False).search([
                ('receipt_ids', 'in', self.ids), ('state', '=', 'paid')]).receipt_ids
        if kept := self.filtered(lambda attachment: attachment.id in kept.ids):
            raise UserError(_("These files are kept as evidence of an Erasmus+ record and cannot be changed, moved or "
                              "deleted (upload a new version instead): %s", ", ".join(kept.sudo().mapped('name'))))


class EmsErasmusFilesMixin(models.AbstractModel):
    """Issue #1071 - a record with files (many2many to ir.attachment): linking one gives it to everyone who
    reads the record, so only somebody who can read the file links it. Odoo checks the record's own
    rights, never the linked file's."""
    _name = 'ems.erasmus.files.mixin'
    _description = 'Erasmus+ record with files'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._ems_check_linked_files(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._ems_check_linked_files(vals)
        return super().write(vals)

    def _ems_check_linked_files(self, vals):
        if self.env.su:
            return
        for name in vals:
            field = self._fields.get(name)
            if not field or field.type != 'many2many' or field.comodel_name != 'ir.attachment':
                continue
            linked = set()
            for command in vals[name] or []:
                if isinstance(command, int):
                    linked.add(command)
                elif command[0] == Command.LINK:
                    linked.add(command[1])
                elif command[0] == Command.SET:
                    linked.update(command[2])
            # What the record already holds is sent back as it is by some forms.
            if linked := linked - set(self.sudo()[name].ids if len(self) == 1 else []):
                self.env['ir.attachment'].browse(linked).check('read')
