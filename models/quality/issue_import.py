# -*- coding: utf-8 -*-

import base64
import io
import re
import unicodedata
from datetime import date, datetime

import xlsxwriter
from markupsafe import Markup, escape
from xlsxwriter.utility import xl_col_to_name

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..shared.server_flag import SERVER_FLAG
from ..shared.spreadsheet import cell_text
from .common import EARLIEST_YEAR, IMPORT_FLAG, QUALITY_STATE_CLOSED
from .issue import PHASE_FLAG

# The template's sheets and their columns, in order. EMS writes these keys in a hidden first row and
# reads the columns by them, so a translated or renamed header or sheet changes nothing.
RECORD_COLUMNS = ('ref', 'type', 'entry_date', 'process', 'description', 'origin', 'impact', 'probability', 'opportunity',
                  'indicators', 'links', 'documents', 'proposal_date', 'analysis', 'completion', 'efficacy', 'parent')
ACTION_COLUMNS = ('ref', 'type', 'name', 'role', 'workgroups', 'people', 'resources', 'deadline')
EVOLUTION_COLUMNS = ('ref', 'date', 'state', 'description')
SHEETS = {'records': RECORD_COLUMNS, 'actions': ACTION_COLUMNS, 'evolution': EVOLUTION_COLUMNS}
# Columns offered as a drop-down, and the list each one takes its values from.
DROPDOWNS = {('records', 'type'): 'type', ('records', 'process'): 'process', ('records', 'origin'): 'origin',
             ('actions', 'type'): 'action_type', ('actions', 'role'): 'role', ('evolution', 'state'): 'state'}
DATE_COLUMNS = {'entry_date', 'proposal_date', 'deadline', 'date'}
WIDE_COLUMNS = {'description', 'name', 'links', 'analysis'}
MEDIUM_COLUMNS = {'workgroups', 'people', 'role', 'origin', 'process', 'indicators', 'completion', 'efficacy'}
# The action types a record's plan may use: an agreement belongs to a minute.
RECORD_ACTION_TYPES = ('immediate', 'repair', 'corrective', 'preventive', 'improvement', 'change')
FIRST_ROW = 3  # 1: hidden keys, 2: headers
TEMPLATE_ROWS = 1000  # rows offered with drop-down lists
URL = re.compile(r"(https?://[^\s<>\"']+)")
SEPARATOR = re.compile(r"\s*;\s*")


# A word followed by '/a', the feminine ending of a post's name.
GENDER_SLASH = re.compile(r"(\w+) ?/ ?a\b")


def normalize(text):
    """Lowercase, no accents, one space, typographic apostrophes as plain ones."""
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode()
    return " ".join(text.replace('\u2019', "'").lower().split()).strip(' .')


def name_forms(text):
    """The spellings a post's name may take: 'Director/a de departament' is also 'Director de departament'
    and 'Directora de departament' (an '-o/a' word becomes '-a'). A name without '/a' may still be written
    in the feminine: 'Director' is also 'Directora'."""
    text = normalize(text)
    if not GENDER_SLASH.search(text):
        return {text, f"{text}a"}
    feminine = GENDER_SLASH.sub(lambda match: f"{match[1].removesuffix('o')}a", text)
    return {GENDER_SLASH.sub(r'\1', text), feminine}


class EmsQualityIssueImport(models.TransientModel):
    """Issue #889: quality records (risks, nonconformities, improvements, observations, change plans),
    with their actions and evolution, from a template EMS gives out. "Download the template" builds an
    .xlsx with a sheet per kind of row and drop-down lists of what EMS holds (types, processes, origins,
    posts, states); "Check" reads the filled file and lists what it would create and every error, without
    writing anything; "Import" creates it all, quietly and only once per reference.

    Bringing in a centre's own registries is a migration of that centre: it fills this template, by hand
    or with a script of its own, so EMS knows no centre's format. The file is kept in the transient
    record (attachment=False) and downloaded through /web/content, as the grade spreadsheet does."""
    _name = "ems.quality.issue.import"
    _description = "Import quality records from the EMS template."

    state = fields.Selection(string="Step", selection=[('upload', "Upload"), ('check', "Check"), ('done', "Done")],
                             default='upload', required=True)
    file = fields.Binary(string="File", attachment=False)
    file_name = fields.Char(string="File name")
    template_file = fields.Binary(string="Template", attachment=False, readonly=True)
    template_name = fields.Char(string="Template name", readonly=True)
    summary = fields.Text(string="Summary", readonly=True)
    issues_html = fields.Html(string="Errors", readonly=True)
    has_errors = fields.Boolean(string="Has errors", readonly=True)
    warnings_html = fields.Html(string="Warnings", readonly=True)

    # --- Steps ----------------------------------------------------------------------------------

    def action_download_template(self):
        self.ensure_one()
        self.write({'template_file': base64.b64encode(self._ems_build_template()),
                    'template_name': f"{_('Quality records')}.xlsx"})
        return {
            'type': 'ir.actions.act_url',
            'url': f"/web/content/?model={self._name}&id={self.id}&field=template_file&filename_field=template_name&download=true",
            'target': 'download',
        }

    def action_check(self):
        """Read the file and say what it would create, or what stops it, without writing anything."""
        self.ensure_one()
        data = self._ems_read_file()
        if data['errors']:
            summary = _("The file has %s error(s): correct them in the spreadsheet and upload it again. Nothing has been imported.",
                        len(data['errors']))
        else:
            new = [record for record in data['records'] if not record['done']]
            summary = _("%(records)s record(s), %(actions)s action(s) and %(entries)s evolution entry(ies) will be created.",
                        records=len(new), actions=sum(len(record['actions']) for record in new),
                        entries=sum(len(record['entries']) for record in new))
            skipped = len(data['records']) - len(new)
            if skipped:
                summary += " " + _("%s record(s) were already imported and will be left as they are.", skipped)
        build_html_list = self.env['ems.base'].build_html_list
        self.write({'state': 'check', 'summary': summary, 'has_errors': bool(data['errors']),
                    'issues_html': build_html_list(data['errors']),
                    'warnings_html': build_html_list(data['warnings'])})
        return self._ems_reopen()

    def action_back(self):
        self.ensure_one()
        self.write({'state': 'upload', 'summary': False, 'issues_html': False, 'warnings_html': False, 'has_errors': False})
        return self._ems_reopen()

    def action_import(self):
        """Create what the file holds, read again. Quiet: the open actions give their task to their
        responsible people, but nobody gets a notice and nothing is posted on the agreements."""
        self.ensure_one()
        data = self._ems_read_file()
        if data['errors']:
            raise UserError(_("The file has errors: check it again."))
        Issue = self.env['ems.quality.issue'].with_context(
            **{IMPORT_FLAG: SERVER_FLAG, PHASE_FLAG: SERVER_FLAG}, tracking_disable=True, mail_create_nolog=True, mail_notrack=True)
        created = {}
        for record in data['records']:
            if not record['done']:
                created[record['ref']] = self._ems_create_record(Issue, record)
        for record in data['records']:
            if record['ref'] in created and record['parent']:
                parent = created.get(record['parent']) or self._ems_existing(record['parent'])
                created[record['ref']].write({'parent_id': parent.id})
        counts = {}
        for issue in created.values():
            counts[issue.type] = counts.get(issue.type, 0) + 1
        labels = dict(self.env['ems.quality.issue']._fields['type']._description_selection(self.env))
        lines = [_("%s record(s) imported.", len(created))] + [f"- {labels[key]}: {count}" for key, count in sorted(counts.items())]
        skipped = len(data['records']) - len(created)
        if skipped:
            lines.append(_("%s record(s) were already imported and were left as they are.", skipped))
        self.write({'state': 'done', 'summary': "\n".join(lines), 'issues_html': False, 'warnings_html': False})
        return self._ems_reopen()

    def _ems_reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}

    # --- What the template offers ---------------------------------------------------------------

    def _ems_headers(self):
        return {
            'records': {
                'ref': _("Reference"), 'type': _("Type"), 'entry_date': _("Entry date"), 'process': _("Process"),
                'description': _("Description"), 'origin': _("Origin"), 'impact': _("Impact on the system"),
                'probability': _("Probability"), 'opportunity': _("Opportunity assessment"), 'indicators': _("Indicators"),
                'links': _("Documents and links"), 'documents': _("Controlled documents"), 'proposal_date': _("Proposal date"),
                'analysis': _("Cause analysis"), 'completion': _("When will it be finished"),
                'efficacy': _("How will efficacy be measured"), 'parent': _("Derives from"),
            },
            'actions': {
                'ref': _("Record reference"), 'type': _("Action type"), 'name': _("Action"), 'role': _("Responsible post"),
                'workgroups': _("Responsible workgroups"), 'people': _("Responsible people"), 'resources': _("Resources"),
                'deadline': _("Deadline"),
            },
            'evolution': {'ref': _("Record reference"), 'date': _("Date"), 'state': _("State"), 'description': _("Description")},
        }

    def _ems_choices(self):
        """{list: [(value, label)]}: what each drop-down offers, labels in the context's language."""
        Issue, Action = self.env['ems.quality.issue'], self.env['ems.quality.action']
        action_types = dict(Action._fields['type']._description_selection(self.env))
        return {
            'type': Issue._fields['type']._description_selection(self.env),
            'process': [(process.id, f"{process.code} - {process.name}")
                        for process in self.env['ems.quality.process'].search([]).sorted('code')],
            'origin': [(origin.id, origin.name) for origin in self.env['ems.quality.origin'].search([])],
            'action_type': [(key, action_types[key]) for key in RECORD_ACTION_TYPES],
            'state': self.env['ems.quality.followup']._fields['state']._description_selection(self.env),
            'role': [(role.id, role.name) for role in self.env['ems.role'].search([]).sorted('name')],
            'workgroup': [(group.id, group.name) for group in self.env['ems.workgroup'].search([]).sorted('name')],
            # No drop-down (a record may cite several): the codes to write in "Controlled documents".
            'document': [(document.id, f"{document.code} - {document.name}")
                         for document in self.env['ems.quality.document'].search([('code', '!=', False)]).sorted('code')],
        }

    def _ems_instructions(self):
        return [
            _("Quality records: one row per record in the Records sheet; its actions in Actions and its evolution in "
              "Evolution, one row each, linked by the record's reference."),
            _("Reference: any text that identifies the record, unique in the file (for example its registry, tab and row). "
              "A record already imported with the same reference is left as it is, so the file can be uploaded again."),
            _("Type, process, origin, action type, responsible post and state: choose them from the drop-down lists, "
              "which are also in the Lists sheet."),
            _("Rating: impact and probability from 1 to 5 for risks; impact and opportunity from 1 to 10 for improvements, "
              "observations and change plans; impact from 1 to 10 for nonconformities. Leave them empty if it was not rated."),
            _("Responsible workgroups and people: several separated by semicolons; workgroups by their name, as in the "
              "Lists sheet, and people by their name or work email, as in EMS."),
            _("Controlled documents: their codes separated by semicolons. Documents and links: free text, its links are kept."),
            _("Derives from: the reference of another record in this file or the code of a record already in EMS."),
            _("Evolution: each entry with its date and state; the latest one sets the record's state. Without evolution, a "
              "record with actions is Analysed and one without them is New."),
            _("Dates as dates or as dd/mm/yyyy. Do not delete the hidden first row of each sheet: EMS reads the columns by it."),
        ]

    def _ems_build_template(self):
        headers, choices = self._ems_headers(), self._ems_choices()
        titles = {'records': _("Records"), 'actions': _("Actions"), 'evolution': _("Evolution")}
        list_titles = {'type': _("Type"), 'process': _("Process"), 'origin': _("Origin"), 'action_type': _("Action type"),
                       'state': _("State"), 'role': _("Responsible post"), 'workgroup': _("Responsible workgroups"),
                       'document': _("Controlled documents")}
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header = workbook.add_format({'bold': True, 'bg_color': '#F1EDEE', 'border': 1, 'valign': 'top', 'text_wrap': True})
        day = workbook.add_format({'num_format': 'dd/mm/yyyy'})
        instructions = workbook.add_worksheet(_("Instructions"))
        instructions.set_column(0, 0, 120, workbook.add_format({'text_wrap': True, 'valign': 'top'}))
        for row, line in enumerate(self._ems_instructions()):
            instructions.write(row, 0, line)
        sheets = {key: workbook.add_worksheet(titles[key]) for key in SHEETS}
        lists = workbook.add_worksheet(_("Lists"))
        sheet_ref = lists.get_name().replace("'", "''")
        # Each list: its values in a hidden column, beside the labels the drop-downs offer, and its key
        # in the hidden first row, for whoever fills the template with a script.
        ranges = {}
        for index, (key, options) in enumerate(choices.items()):
            column = index * 2
            lists.write(0, column, key)
            lists.write(0, column + 1, key)
            lists.write(1, column + 1, list_titles[key], header)
            for row, (value, label) in enumerate(options, 2):
                lists.write(row, column, value)
                lists.write(row, column + 1, label)
            lists.set_column(column, column, None, None, {'hidden': True})
            lists.set_column(column + 1, column + 1, 40)
            letter = xl_col_to_name(column + 1)
            ranges[key] = f"='{sheet_ref}'!${letter}$3:${letter}${max(len(options), 1) + 2}"
        lists.set_row(0, None, None, {'hidden': True})
        for sheet_key, columns in SHEETS.items():
            sheet = sheets[sheet_key]
            for column, key in enumerate(columns):
                sheet.write(0, column, f"{sheet_key}.{key}")
                sheet.write(1, column, headers[sheet_key][key], header)
                width = 60 if key in WIDE_COLUMNS else 30 if key in MEDIUM_COLUMNS else 16
                sheet.set_column(column, column, width, day if key in DATE_COLUMNS else None)
                if (sheet_key, key) in DROPDOWNS:
                    sheet.data_validation(FIRST_ROW - 1, column, FIRST_ROW + TEMPLATE_ROWS - 2, column,
                                          {'validate': 'list', 'source': ranges[DROPDOWNS[sheet_key, key]]})
            sheet.set_row(0, None, None, {'hidden': True})
            sheet.freeze_panes(2, 1)
        workbook.close()
        return output.getvalue()

    # --- Reading the file -----------------------------------------------------------------------

    def _ems_read_file(self):
        """{'records': [...], 'errors': [...], 'warnings': [...]}: every record with its actions and
        evolution, resolved to EMS values, every error found and every date to check, which does not
        stop the import, each with its sheet and row."""
        self.ensure_one()
        if not self.file:
            raise UserError(_("Upload the filled template first."))
        import openpyxl  # pylint: disable=import-outside-toplevel
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(self.file)), data_only=True)
        except Exception as error:
            raise UserError(_("The file could not be read as a spreadsheet: %s", error)) from error
        rows = {key: [] for key in SHEETS}
        found = False
        for sheet in workbook.worksheets:
            keys = [str(cell.value or '') for cell in sheet[1]]
            kind = next((key for key in SHEETS if keys and keys[0] == f"{key}.ref"), None)
            if not kind:
                continue
            found = True
            columns = {key.split('.', 1)[1]: index + 1 for index, key in enumerate(keys) if key.startswith(f"{kind}.")}
            for row in range(FIRST_ROW, sheet.max_row + 1):
                cells = {key: sheet.cell(row=row, column=column) for key, column in columns.items()}
                if any(cell.value not in (None, '') for cell in cells.values()):
                    rows[kind].append((f"{sheet.title} {row}", cells))
        if not found:
            raise UserError(_("The file is not the EMS template for quality records."))
        if not rows['records']:
            raise UserError(_("The Records sheet is empty."))
        return self._ems_resolve(rows)

    def _ems_resolve(self, rows):
        errors, warnings, records = [], [], {}
        today = self.env['ems.datetime_utils'].get_local_today()
        lookup = self._ems_lookups()
        headers = self._ems_headers()
        refs = [self._ems_text(cells.get('ref')) for _where, cells in rows['records']]
        already = set(self.env['ems.quality.issue'].with_context(active_test=False).search(
            [('legacy_ref', 'in', refs)]).mapped('legacy_ref'))

        def pick(where, cells, sheet, key, table, required=None):
            """The EMS value a drop-down cell names; an error if it names nothing EMS knows, or
            `required` (the error) when it is empty."""
            text = self._ems_text(cells.get(key))
            if not text:
                if required:
                    errors.append(required)
                return False
            value = lookup[table].get(normalize(text))
            if not value:
                errors.append(_("%(where)s: %(label)s \"%(value)s\" is not one EMS knows.",
                                where=where, label=headers[sheet][key], value=text))
            return value or False

        def read_date(where, cells, sheet, key, done, future=False, found=warnings):
            """The date of a cell, noting in `found` if it is too old or, unless `future`, still to come."""
            day = self._ems_date(where, cells.get(key), errors)
            if day and not done:
                values = {'where': where, 'label': headers[sheet][key], 'date': self._ems_format_date(day)}
                if day.year < EARLIEST_YEAR:
                    found.append(_("%(where)s: %(label)s %(date)s is too long ago.", **values))
                elif day > today and not future:
                    found.append(_("%(where)s: %(label)s %(date)s is in the future.", **values))
            return day

        for where, cells in rows['records']:
            ref = self._ems_text(cells.get('ref'))
            if not ref:
                errors.append(_("%s: the record has no reference.", where))
                continue
            if ref in records:
                errors.append(_("%(where)s: the reference %(ref)s is repeated.", where=where, ref=ref))
                continue
            description = self._ems_text(cells.get('description'))
            if not description:
                errors.append(_("%s: the record has no description.", where))
            vals = {
                'type': pick(where, cells, 'records', 'type', 'type', _("%s: the record has no type.", where)),
                'description': description,
                'entry_date': read_date(where, cells, 'records', 'entry_date', ref in already),
                'process_id': pick(where, cells, 'records', 'process', 'process'),
                'origin_id': pick(where, cells, 'records', 'origin', 'origin'),
                'impact': self._ems_int(where, cells.get('impact'), errors),
                'probability': self._ems_int(where, cells.get('probability'), errors),
                'opportunity': self._ems_int(where, cells.get('opportunity'), errors),
                'indicators': self._ems_text(cells.get('indicators')) or False,
                'links': self._ems_links(cells.get('links')) or False,
                'proposal_date': read_date(where, cells, 'records', 'proposal_date', ref in already),
                'analysis': self._ems_text(cells.get('analysis')) or False,
                'completion_criteria': self._ems_text(cells.get('completion')) or False,
                'efficacy_criteria': self._ems_text(cells.get('efficacy')) or False,
                'legacy_ref': ref,
            }
            codes = {code for code in SEPARATOR.split(self._ems_text(cells.get('documents'))) if code}
            documents = self.env['ems.quality.document'].search([('code', 'in', list(codes))]) if codes else self.env['ems.quality.document']
            for code in sorted(codes - set(documents.mapped('code'))):
                errors.append(_("%(where)s: there is no controlled document with code %(code)s.", where=where, code=code))
            vals['document_ids'] = [(6, 0, documents.ids)]
            if vals['type']:
                try:
                    self.env['ems.quality.issue'].new(
                        {key: vals[key] for key in ('type', 'impact', 'probability', 'opportunity')})._check_scale()
                except ValidationError as error:
                    errors.append(f"{where}: {error.args[0]}")
            records[ref] = {'ref': ref, 'done': ref in already, 'parent': self._ems_text(cells.get('parent')),
                            'vals': vals, 'actions': [], 'entries': []}

        for where, cells in rows['actions']:
            record = self._ems_owner(where, cells, records, errors)
            name = self._ems_text(cells.get('name'))
            if not name:
                errors.append(_("%s: the action has no description.", where))
            vals = {
                'type': pick(where, cells, 'actions', 'type', 'action_type', _("%s: the action has no type.", where)),
                'name': name,
                'responsible_role_id': pick(where, cells, 'actions', 'role', 'role'),
                'responsible_workgroup_ids': [(6, 0, self._ems_many(where, cells, 'workgroups', lookup['workgroup'], headers, errors))],
                'responsible_employee_ids': [(6, 0, self._ems_many(where, cells, 'people', lookup['person'], headers, errors))],
                'resources': self._ems_text(cells.get('resources')) or False,
                'deadline_date': read_date(where, cells, 'actions', 'deadline', record and record['done'], future=True),
            }
            if record:
                record['actions'].append(vals)

        for index, (where, cells) in enumerate(rows['evolution']):
            record = self._ems_owner(where, cells, records, errors)
            # The evolution sets the state: a wrong date in it stops the import, as by hand.
            entry_date = read_date(where, cells, 'evolution', 'date', record and record['done'], found=errors)
            if not entry_date and not self._ems_text(cells.get('date')):
                errors.append(_("%s: the evolution entry has no date.", where))
            state = pick(where, cells, 'evolution', 'state', 'state', _("%s: the evolution entry has no state.", where))
            if record:
                record['entries'].append((entry_date or date.min, index, {
                    'date': entry_date, 'state': state, 'description': self._ems_text(cells.get('description')) or False}))

        for record in records.values():
            if record['parent'] and record['parent'] not in records and not self._ems_existing(record['parent']):
                errors.append(_("%(ref)s derives from %(parent)s, which is neither in the file nor in EMS.",
                                ref=record['ref'], parent=record['parent']))
            action_types = [action['type'] for action in record['actions'] if action['type']]
            plan_error = record['vals']['type'] and self.env['ems.quality.issue']._ems_plan_error(record['vals']['type'], action_types)
            if plan_error and not record['done']:
                errors.append(f"{record['ref']}: {plan_error}")
            if not record['done']:
                warnings += self._ems_reopened_warning(record)
        return {'records': list(records.values()), 'errors': errors, 'warnings': warnings}

    @api.model
    def _ems_reopened_warning(self, record):
        """[warning] if the record was closed but its latest entry says otherwise: it was opened again, or
        one of the dates is wrong."""
        entries = [entry[2] for entry in sorted(record['entries'], key=lambda entry: entry[:2])]
        closed = [entry for entry in entries if entry['state'] == QUALITY_STATE_CLOSED]
        if not closed or entries[-1]['state'] == QUALITY_STATE_CLOSED or not (closed[-1]['date'] and entries[-1]['date']):
            return []
        return [_("%(ref)s: closed on %(closed)s, but its latest entry, of %(latest)s, leaves it open.", ref=record['ref'],
                  closed=self._ems_format_date(closed[-1]['date']), latest=self._ems_format_date(entries[-1]['date']))]

    @api.model
    def _ems_format_date(self, day):
        return f"{day:%d/%m}/{day.year:04d}"

    def _ems_lookups(self):
        """{list: {normalized label or value: value}}. Labels in the user's language and in English
        both match, a process also by its code, a post by its other spellings and a person by name or
        work email."""
        choices, english = self._ems_choices(), self.with_context(lang='en_US')._ems_choices()
        lookup = {}
        for key, options in choices.items():
            table = {}
            for value, label in options + english[key]:
                table.setdefault(normalize(label), value)
                if isinstance(value, str):
                    table.setdefault(normalize(value), value)
            lookup[key] = table
        for process in self.env['ems.quality.process'].search([]):
            lookup['process'].setdefault(normalize(process.code), process.id)
        for value, label in choices['role']:
            for form in name_forms(label):
                lookup['role'].setdefault(form, value)
        # By name or work email. No two people share a name: their working calendar is named after them.
        lookup['person'] = {key: employee.id for employee in self.env['hr.employee.public'].search([])
                            for key in {normalize(employee.name), normalize(employee.work_email)} - {''}}
        return lookup

    @api.model
    def _ems_owner(self, where, cells, records, errors):
        ref = self._ems_text(cells.get('ref'))
        if ref not in records:
            errors.append(_("%(where)s: there is no record with reference \"%(ref)s\" in the Records sheet.", where=where, ref=ref))
            return None
        return records[ref]

    @api.model
    def _ems_existing(self, ref):
        return self.env['ems.quality.issue'].search(['|', ('legacy_ref', '=', ref), ('code', '=', ref)], limit=1)

    @api.model
    def _ems_many(self, where, cells, key, table, headers, errors):
        """The ids of the names, separated by semicolons, of a workgroups or people cell."""
        ids = []
        for name in SEPARATOR.split(self._ems_text(cells.get(key))):
            if not name:
                continue
            value = table.get(normalize(name))
            if value:
                ids.append(value)
            else:
                errors.append(_("%(where)s: %(label)s \"%(value)s\" is not one EMS knows.",
                                where=where, label=headers['actions'][key], value=name))
        return ids

    @api.model
    def _ems_text(self, cell):
        return cell_text(cell.value if cell is not None else None)

    @api.model
    def _ems_date(self, where, cell, errors):
        value = cell.value if cell is not None else None
        if value in (None, ''):
            return False
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        match = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", str(value))
        if match:
            day, month, year = map(int, match.groups())
            try:
                return date(year, month, day)
            except ValueError:
                pass
        errors.append(_("%(where)s: \"%(value)s\" is not a date.", where=where, value=value))
        return False

    @api.model
    def _ems_int(self, where, cell, errors):
        value = cell.value if cell is not None else None
        if value in (None, ''):
            return 0
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.5
        if not number.is_integer():
            errors.append(_("%(where)s: \"%(value)s\" is not a whole number.", where=where, value=value))
            return 0
        return int(number)

    @api.model
    def _ems_links(self, cell):
        """The cell as it reads, a hyperlink on it kept and bare addresses in its text made clickable."""
        label = self._ems_text(cell)
        if not label:
            return ''
        if cell.hyperlink and cell.hyperlink.target:
            html = Markup('<a href="%s" target="_blank">%s</a>') % (cell.hyperlink.target, label)
        else:
            html = Markup('').join(Markup('<a href="%s" target="_blank">%s</a>') % (part, part) if URL.fullmatch(part) else escape(part)
                                   for part in URL.split(label))
        return Markup('<p>%s</p>') % Markup('<br/>').join(html.split('\n'))

    # --- Creating -------------------------------------------------------------------------------

    def _ems_create_record(self, Issue, record):
        vals = dict(record['vals'])
        vals['entry_date'] = vals['entry_date'] or vals['proposal_date'] or self.env['ems.datetime_utils'].get_local_today()
        vals['course_id'] = self._ems_course(vals['entry_date']).id
        issue = Issue.create(vals)
        # The evolution before the actions: an action of a record already closed never gets a task.
        Followup = self.env['ems.quality.followup'].with_context(Issue.env.context)
        for entry in sorted(record['entries'], key=lambda entry: entry[:2]):
            Followup.create({**entry[2], 'issue_id': issue.id, 'author_employee_id': False})
        Action = self.env['ems.quality.action'].with_context(Issue.env.context)
        for action in record['actions']:
            Action.create({**action, 'issue_id': issue.id, 'course_id': issue.course_id.id})
        return issue

    @api.model
    def _ems_course(self, day):
        """The course a date falls in (September to August); the current one if there is none."""
        Course = self.env['ems.course']
        start = day.year if day.month >= 9 else day.year - 1
        return Course.search([('start', '=', start)], limit=1) or Course.search([('is_current', '=', True)], limit=1)
