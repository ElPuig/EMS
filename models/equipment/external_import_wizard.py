# -*- coding: utf-8 -*-

import base64
import json
import re
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .equipment_external import SOURCES, plain

# The first guess for each column, by what its title contains; afterwards EMS remembers what was chosen.
TITLES = {
    'serial': ('serie', 'serial', 'n/s', 's/n'), 'sace': ('sace',), 'state': ('estat', 'estado', 'status', 'state'),
    'last_seen': ('ultim inventari', 'ultimo inventario', 'last inventory', 'ultim contacte', 'last contact', 'data d\'inventari',
                  'ultima actualitzacio', 'ultima actualizacion', 'last update'),
    'model': ('model',),
    # GLPI's usual list does not say what each computer is, but the place tells the laptops apart.
    'type': ('subcategor', 'tipo', 'type', 'ubicaci', 'location')}
SOURCE_TARGETS = {'indic': ('serial', 'sace', 'model', 'type', 'state'), 'glpi': ('serial', 'model', 'type', 'last_seen')}
# What a computer answers when its manufacturer did not write its serial number.
NO_SERIAL = {'NONE', 'N/A', 'NA', '-', '0', 'DEFAULTSTRING', 'TOBEFILLEDBYO.E.M.', 'SYSTEMSERIALNUMBER', 'NOTSPECIFIED', 'UNKNOWN'}


class EmsEquipmentImportWizard(models.TransientModel):
    """Compares EMS with a file downloaded from INDIC or GLPI. INDIC's also has names, identity
    documents and disk recovery keys: the file is never stored, only the columns chosen."""
    _name = 'ems.equipment.import_wizard'
    _description = "Compare with INDIC or GLPI"

    source = fields.Selection(selection=SOURCES, string="Inventory", required=True, default='indic')
    # Read by the onchange and by create(), which only keeps `rows`: it never reaches the database.
    file = fields.Binary(string="File", store=False)
    file_name = fields.Char(string="File name")
    column_ids = fields.One2many(string="Columns", comodel_name='ems.equipment.import_wizard.column', inverse_name='wizard_id')
    rows = fields.Json(readonly=True)
    state = fields.Selection(selection=[('file', "File"), ('done', "Done")], default='file', readonly=True)
    read_count = fields.Integer(string="Read", readonly=True)
    created_count = fields.Integer(string="New in this inventory", readonly=True)
    gone_count = fields.Integer(string="Not in the file any more", readonly=True)
    sace_count = fields.Integer(string="SACE codes copied to EMS", readonly=True)
    skipped_count = fields.Integer(string="Without a valid serial number", readonly=True)
    warning_count = fields.Integer(string="Warnings now", readonly=True)

    # --- the file ------------------------------------------------------------------------------

    @api.model
    def _ems_read_file(self, content, name):
        """The titles and the rows of a spreadsheet or a CSV, read as Odoo's own import does."""
        reader = self.env['base_import.import'].new({
            'file': base64.b64decode(content), 'file_name': name, 'file_type': 'text/csv'})
        try:
            _length, rows = reader._read_file({'quoting': '"', 'separator': '', 'encoding': '', 'has_headers': True})
        except UserError:
            raise
        except Exception as error:  # noqa: BLE001 - whatever the reader of each format raises
            raise UserError(_("EMS cannot read this file: use the one INDIC or GLPI gives, in Excel or CSV.")) from error
        # A title or some notes may come before the header: it is the first of the widest rows at the top.
        widths = [sum(bool(str(cell).strip()) for cell in row) for row in rows[:15]]
        if not widths or max(widths) < 1:
            raise UserError(_("The file is empty."))
        start = widths.index(max(widths))
        titles = [re.sub(r'\s+', ' ', str(cell)).strip() for cell in rows[start]]
        return titles, rows[start + 1:]

    @api.model
    def _ems_memory_key(self, source):
        return f'ems.equipment_import_columns.{source}'

    def _ems_guess(self, source, titles):
        """{column: what it is}: what was chosen the last time or, failing that, what its title suggests."""
        remembered = json.loads(self.env['ir.config_parameter'].sudo().get_param(self._ems_memory_key(source)) or '{}')
        guess = {}
        for target in SOURCE_TARGETS[source]:
            free = [title for title in titles if title and title not in guess]
            chosen = next((title for title in free if remembered.get(title) == target), None) or next(
                (title for words in TITLES[target] for title in free if words in plain(title)), None)
            if chosen:
                guess[chosen] = target
        return guess

    @api.onchange('file', 'source')
    def _onchange_file(self):
        self.column_ids = [(5, 0, 0)]
        if self.file:
            titles, _rows = self._ems_read_file(self.file, self.file_name)
            guess = self._ems_guess(self.source, titles)
            self.column_ids = [(0, 0, {'position': position, 'name': title, 'target': guess.get(title)})
                               for position, title in enumerate(titles) if title]

    @api.model_create_multi
    def create(self, vals_list):
        kept = []
        for vals in vals_list:
            vals = dict(vals)
            content = vals.pop('file', None)
            for name in ('rows', 'state'):
                vals.pop(name, None)
            if content:
                chosen = {column[2]['position']: (column[2]['name'], column[2]['target']) for column in vals.get('column_ids') or []
                          if column[0] == 0 and column[2].get('target')}
                vals.update(self._ems_extract(vals.get('source') or 'indic', content, vals.get('file_name'), chosen))
                # Not even the titles of the rest are needed.
                vals.pop('column_ids', None)
            kept.append(vals)
        return super().create(kept)

    @api.model
    def _ems_extract(self, source, content, name, chosen):
        """Only the chosen columns of the file, cleaned."""
        targets = [target for _title, target in chosen.values()]
        if 'serial' not in targets:
            raise UserError(_("Say which column is the serial number."))
        if len(targets) != len(set(targets)):
            raise UserError(_("Two columns cannot be the same thing."))
        if set(targets) - set(SOURCE_TARGETS[source]):
            raise UserError(_("One of the columns chosen does not belong to this inventory."))
        _titles, lines = self._ems_read_file(content, name)
        rows, skipped = [], 0
        for line in lines:
            row = {target: str(line[position]).strip() if position < len(line) else '' for position, (_title, target) in chosen.items()}
            serial = re.sub(r'\s', '', row.pop('serial')).upper()
            if not re.fullmatch(r'(?=.*\d)[A-Z0-9][A-Z0-9./-]{4,29}', serial) or serial in NO_SERIAL:
                skipped += any(str(cell).strip() for cell in line)
                continue
            if row.get('sace'):
                # A spreadsheet may give a long number as a decimal one.
                row['sace'] = re.sub(r'\s|\.0$', '', row['sace']).upper()
            if 'last_seen' in row:
                day = self._ems_day(row['last_seen'])
                row['last_seen'] = day and day.isoformat()
            rows.append({'raw_serial': serial, **{key: value for key, value in row.items() if value}})
        if not rows:
            raise UserError(_("That column has no serial numbers."))
        self.env['ir.config_parameter'].sudo().set_param(self._ems_memory_key(source), json.dumps(dict(chosen.values())))
        return {'rows': rows, 'skipped_count': skipped}

    @api.model
    def _ems_day(self, text):
        """2026-10-05 or 05/10/2026, with or without the time."""
        match = re.match(r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})', text) or re.match(r'(\d{1,2})[-/](\d{1,2})[-/](\d{4})', text)
        if not match:
            return None
        parts = [int(part) for part in match.groups()]
        try:
            return date(*parts) if parts[0] > 31 else date(*reversed(parts))
        except ValueError:
            return None

    # --- actions -------------------------------------------------------------------------------

    def action_confirm(self):
        self.ensure_one()
        if not self.rows:
            raise UserError(_("Choose the file first."))
        self.env['ems.equipment'].check_access('create')
        rows = [{**row, 'last_seen': fields.Date.to_date(row['last_seen'])} if row.get('last_seen') else row for row in self.rows]
        # sudo: what the other inventories say is only written by this import.
        result = self.env['ems.equipment.external'].sudo()._ems_import(self.source, rows)
        self.write({
            'state': 'done', 'rows': False, 'read_count': result['read'], 'created_count': result['created'],
            'gone_count': result['gone'], 'sace_count': result['sace'],
            'warning_count': self.env['ems.equipment.warning'].search_count([])})
        return {'type': 'ir.actions.act_window', 'name': _("Compare with INDIC or GLPI"), 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'new'}

    def action_open_warnings(self):
        return self.env['ir.actions.act_window']._for_xml_id('ems.action_equipment_warning')


class EmsEquipmentImportWizardColumn(models.TransientModel):
    """One column of the file. Only its title: its content may be somebody's personal data."""
    _name = 'ems.equipment.import_wizard.column'
    _description = "Column of a file of INDIC or GLPI"
    _order = 'position'

    wizard_id = fields.Many2one(comodel_name='ems.equipment.import_wizard', required=True, ondelete='cascade')
    position = fields.Integer()
    name = fields.Char(string="Column of the file")
    target = fields.Selection(string="What it is", selection=[
        ('serial', "Serial number"), ('sace', "SACE code"), ('model', "Model"), ('type', "Type of equipment"), ('state', "State"),
        ('last_seen', "Last seen on the network")])
