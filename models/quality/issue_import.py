# -*- coding: utf-8 -*-

import base64
import io
import re
import unicodedata
from datetime import date, datetime

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import QUALITY_STATE_CLOSED

# Each registry, told apart by a header only it has, with the prefix its records are cited by.
REGISTRIES = {
    'risk': {'marker': 'prob', 'prefix': '08.01'},
    'om': {'marker': 'tipus', 'prefix': '08.02'},
    'nc': {'marker': 'analisi de la causa', 'prefix': '08.03'},
}
PROCESS_TABS = ('PE1', 'PE2', 'PE3', 'PC1', 'PC2', 'PC3', 'PS1', 'PS2')

# The improvements registry's "Tipus" column, and its legacy spellings.
OM_TYPES = {'om': 'om', 'obs': 'obs', 'observacio': 'obs', 'pc': 'change', 'pcanvi': 'change'}

# The registries' states, by the start of their label ("Tancat (finalitzat)"...).
STATE_PREFIXES = (('nou', 'new'), ('analitzat', 'analysed'), ('en proces', 'in_progress'), ('revisio', 'review'),
                  ('tancat', QUALITY_STATE_CLOSED))

# The origins the registries wrote outside their own list, and the catalogue entry they mean.
ORIGIN_ALIASES = {
    'observacio': 'observation', 'observacio personal': 'observation',
    'comunicacio oral': 'communication', 'comunicacio (oral, email, etc.)': 'communication',
    'bustia de quexies/suggermients': 'mailbox', 'bustia de queixes/suggeriments': 'mailbox',
    'auditoria': 'audit', 'enquestes de satisfaccio': 'survey', 'rxd': 'review', 'equips de millora': 'improvement_team',
    'reunio': 'meeting', 'dafo (proces)': 'swot_process', 'dafo (pdd)': 'swot_plan', 'altres': 'other',
}

# The action each registry's plan becomes, by record type.
ACTION_TYPES = {'risk': 'preventive', 'om': 'improvement', 'obs': 'improvement', 'change': 'change'}

DOCUMENT_CODE = re.compile(r"\b(P[ECS]\d+(?:\.\d{2}){1,2})\b")
URL = re.compile(r"(https?://[^\s<>\"']+)")
# A change plan that starts by citing another record ("Relacionada amb #2", "OM 14"): proposed, never linked.
# What the registries write in a cell that has nothing to say: read as empty.
PLACEHOLDERS = {'n/a', 'na', '-', '--'}
CITATION = re.compile(r"(#\s*\d+|\b(?:OM|NC|Obs|PC)\s*\d+)", re.IGNORECASE)


def normalize(text):
    """Lowercase, no accents, one space, typographic apostrophes as plain ones."""
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode()
    return " ".join(text.replace('\u2019', "'").lower().split()).strip(' .')


def name_forms(text):
    """The spellings a post's name may take: 'Director/a' is also 'Director' and 'Directora'."""
    base = normalize(text).replace('/ a', '').replace('/a', '')
    return {base, f"{base}a"}


class EmsQualityIssueImport(models.TransientModel):
    _name = "ems.quality.issue.import"
    _description = "Import the quality registries (risks, improvements, nonconformities) from their spreadsheets."

    file_ids = fields.Many2many(string="Registries", comodel_name="ir.attachment",
                                relation="ems_quality_issue_import_attachment_rel", column1="wizard_id", column2="attachment_id",
                                help="The .xlsx exports of 08.01 Riscos, 08.02 Oportunitats... and 08.03 No Conformitats, one or several.")
    state = fields.Selection(string="Step", selection=[('upload', "Upload"), ('review', "Review"), ('done', "Done")],
                             default='upload', required=True)
    responsible_ids = fields.One2many(string="Responsible as written", comodel_name="ems.quality.issue.import.responsible",
                                      inverse_name="wizard_id")
    to_review_count = fields.Integer(string="To review", compute="_compute_to_review_count")
    record_count = fields.Integer(string="Records found", readonly=True)
    result = fields.Text(string="Result", readonly=True)

    @api.depends('responsible_ids.confirmed')
    def _compute_to_review_count(self):
        for wizard in self:
            wizard.to_review_count = len(wizard.responsible_ids.filtered(lambda line: not line.confirmed))

    # --- Steps ----------------------------------------------------------------------------------

    def action_analyse(self):
        """Read the files and list every responsible as written, mapped when the equivalence is
        obvious (one post, or a workgroup, by its name) and to review when it is not."""
        self.ensure_one()
        records = self._ems_read_files()
        counts = {}
        for record in records:
            for action in record['actions']:
                if action['responsible']:
                    counts[action['responsible']] = counts.get(action['responsible'], 0) + 1
        lines = [(5, 0, 0)]
        for text, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            role, workgroups = self._ems_auto_map(text)
            auto = role is not None or bool(workgroups)
            lines.append((0, 0, {'text': text, 'count': count, 'role_id': role.id if role else False,
                                 'workgroup_ids': [(6, 0, workgroups.ids)], 'confirmed': auto, 'is_auto': auto}))
        self.write({'responsible_ids': lines, 'record_count': len(records), 'state': 'review'})
        return self._ems_reopen()

    def action_import(self):
        """Create the records, their actions and their evolution. Idempotent: a record already
        imported (same registry, tab and row id) is skipped. Quiet: the open actions give their
        task to their responsible people, but nobody gets a notice for it."""
        self.ensure_one()
        if self.to_review_count:
            raise UserError(_("Confirm every responsible to review first: %s left.", self.to_review_count))
        mapping = {line.text: line for line in self.responsible_ids}
        Issue = self.env['ems.quality.issue'].with_context(
            ems_quality_import=True, tracking_disable=True, mail_create_nolog=True, mail_notrack=True)
        already = set(Issue.with_context(active_test=False).search([('legacy_ref', '!=', False)]).mapped('legacy_ref'))
        created, skipped, warnings, citations = {}, 0, [], []
        for record in self._ems_read_files():
            if record['legacy_ref'] in already:
                skipped += 1
                continue
            issue = self._ems_create_record(Issue, record, mapping, warnings)
            created[issue.type] = created.get(issue.type, 0) + 1
            if issue.type == 'change' and CITATION.search(record['description'][:120]):
                citations.append(f"{issue.code} ({record['legacy_ref']})")
        self.write({'state': 'done', 'result': self._ems_summary(created, skipped, warnings, citations)})
        return self._ems_reopen()

    def _ems_reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}

    # --- Mapping --------------------------------------------------------------------------------

    @api.model
    def _ems_auto_map(self, text):
        """(post, workgroups) when every part of `text` ("Equip directiu, Cap d'Estudis") is a
        workgroup or a post by its name and there is at most one post; (None, nothing) otherwise."""
        workgroups = self.env['ems.workgroup']
        role = None
        roles = self.env['ems.role'].search([])
        all_workgroups = self.env['ems.workgroup'].search([])
        for part in re.split(r"\s*(?:,|\n|\bi\b|\by\b)\s*", str(text)):
            if not part.strip():
                continue
            workgroup = all_workgroups.filtered(lambda group, part=part: normalize(group.name) == normalize(part))
            matches = roles.filtered(lambda post, part=part: name_forms(post.name) & name_forms(part))
            if len(workgroup) == 1:
                workgroups |= workgroup
            elif len(matches) == 1 and role is None:
                role = matches
            else:
                return None, self.env['ems.workgroup']
        return role, workgroups

    # --- Reading the spreadsheets ---------------------------------------------------------------

    def _ems_read_files(self):
        self.ensure_one()
        if not self.file_ids:
            raise UserError(_("Upload at least one registry."))
        records = []
        for attachment in self.file_ids:
            records += self._ems_read_registry(base64.b64decode(attachment.datas), attachment.name)
        return records

    @api.model
    def _ems_read_registry(self, content, filename):
        """Every record of one registry file: one tab per process, one row per record."""
        import openpyxl  # pylint: disable=import-outside-toplevel
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        except Exception as error:
            raise UserError(_("%(file)s could not be read as a spreadsheet: %(error)s", file=filename, error=error)) from error
        records, kind = [], None
        for tab in PROCESS_TABS:
            if tab not in workbook.sheetnames:
                continue
            sheet = workbook[tab]
            header_row = next((row for row in range(1, 12) if normalize(sheet.cell(row=row, column=1).value) == 'id'), None)
            if not header_row:
                continue
            columns = self._ems_columns(sheet, header_row)
            kind = kind or next((key for key, registry in REGISTRIES.items() if registry['marker'] in columns), None)
            if not kind:
                raise UserError(_("%s is not one of the quality registries (risks, improvements or nonconformities).", filename))
            for row in range(header_row + 1, sheet.max_row + 1):
                record = self._ems_read_row(sheet, row, header_row, columns, kind, tab)
                if record:
                    records.append(record)
        if kind is None:
            raise UserError(_("%s has none of the process tabs (PE1 to PS2) of a quality registry.", filename))
        return records

    @api.model
    def _ems_columns(self, sheet, header_row):
        """{header: [column, ...]}, in order: several blocks share a header (Data, Responsable...)."""
        columns = {}
        for cell in sheet[header_row]:
            if cell.value not in (None, ''):
                # Hidden helper columns read "[OCULTAR]\n<name>": their name is the last line.
                label = str(cell.value)
                label = label.split('\n')[-1] if '[OCULTAR]' in label.upper() else label
                columns.setdefault(normalize(label), []).append(cell.column)
        return columns

    @api.model
    def _ems_read_row(self, sheet, row, header_row, columns, kind, tab):
        def column(name, index=0):
            found = columns.get(name, [])
            return found[index] if len(found) > index else None

        def value(name, index=0):
            col = column(name, index)
            return sheet.cell(row=row, column=col).value if col else None

        def text(name, index=0):
            raw = str(value(name, index) or '').strip()
            return '' if normalize(raw) in PLACEHOLDERS else raw

        description = text('descripcio')
        if not description:
            return None
        record_id = value('id')
        record_id = int(record_id) if isinstance(record_id, (int, float)) else row - header_row
        record = {
            'legacy_ref': f"{REGISTRIES[kind]['prefix']} {tab} #{record_id}",
            'tab': tab,
            'type': kind if kind != 'om' else OM_TYPES.get(normalize(text('tipus')), 'om'),
            'raw_type': text('tipus'),
            'entry_date': self._ems_date(value('entrada')),
            'description': description,
            'impact': self._ems_int(value('impacte sobre el sistema')),
            'probability': self._ems_int(value('prob')),
            'opportunity': self._ems_int(value('avaluacio oportunitat')),
            'origin': text('origen'),
            'indicators': text('indicadors que provoquen la nc'),
            'links': self._ems_links(sheet.cell(row=row, column=column('documents i enllacos'))) if column('documents i enllacos') else '',
            'link_text': text('documents i enllacos'),
            'proposal_date': self._ems_date(value('data')),
            'analysis': text('analisi de la causa'),
            'completion': text('quan estara finalitzada'),
            'efficacy': text("com es mesurara l'eficacia"),
            'actions': [],
            'entries': [],
        }
        if kind == 'nc':
            blocks = (('repair', 0), ('corrective', 1))
        else:
            blocks = ((ACTION_TYPES[record['type']], 0),)
        for action_type, index in blocks:
            action = {'type': action_type, 'name': text('accio a emprendre', index),
                      'responsible': text('responsable', index), 'resources': text('recursos', index)}
            if action['name'] or action['responsible']:
                record['actions'].append(action)
        # The evolution: (Data, Estat, Descripció) triples after the efficacy criteria.
        efficacy = column("com es mesurara l'eficacia")
        seen = set()
        for col in [col for col in columns.get('data', []) if efficacy and col > efficacy]:
            entry = (self._ems_date(sheet.cell(row=row, column=col).value),
                     str(sheet.cell(row=row, column=col + 1).value or '').strip(),
                     str(sheet.cell(row=row, column=col + 2).value or '').strip())
            # The registries hold the same entry twice in places: kept once.
            if any(entry) and entry not in seen:
                seen.add(entry)
                record['entries'].append(entry)
        return record

    @api.model
    def _ems_date(self, raw):
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        match = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", str(raw or ''))
        if match:
            day, month, year = map(int, match.groups())
            try:
                return date(year, month, day)
            except ValueError:
                return None
        return None

    @api.model
    def _ems_int(self, raw):
        try:
            return int(float(raw)) if raw not in (None, '') else 0
        except (TypeError, ValueError):
            return 0

    @api.model
    def _ems_links(self, cell):
        """The cell as it reads, each title a hyperlink to its old address, and bare addresses in
        its text made clickable: the links are kept exactly as they were."""
        label = str(cell.value or '').strip()
        if not label or normalize(label) in PLACEHOLDERS:
            return ''
        if cell.hyperlink and cell.hyperlink.target:
            html = Markup('<a href="%s" target="_blank">%s</a>') % (cell.hyperlink.target, label)
        else:
            html = Markup('').join(Markup('<a href="%s" target="_blank">%s</a>') % (part, part) if URL.fullmatch(part) else escape(part)
                                   for part in URL.split(label))
        return Markup('<p>%s</p>') % Markup('<br/>').join(html.split('\n'))

    # --- Creating -------------------------------------------------------------------------------

    def _ems_create_record(self, Issue, record, mapping, warnings):
        ref = record['legacy_ref']
        rating = {name: record[name] for name in ('impact', 'probability', 'opportunity')}
        try:
            Issue.new({'type': record['type'], **rating})._check_scale()
        except Exception:  # pylint: disable=broad-except - reported, and imported unrated
            warnings.append(_("%(ref)s: its rating is outside the registry's scale and was left out.", ref=ref))
            rating = {name: 0 for name in rating}
        if record['raw_type'] and normalize(record['raw_type']) not in OM_TYPES:
            warnings.append(_("%(ref)s: unknown type \"%(type)s\", imported as an improvement.", ref=ref, type=record['raw_type']))
        origin = self._ems_origin(record['origin'])
        if record['origin'] and not origin:
            warnings.append(_("%(ref)s: origin \"%(origin)s\" is not in the catalogue.", ref=ref, origin=record['origin']))
        day = record['entry_date'] or record['proposal_date']
        process = self.env['ems.quality.process'].search([('code', '=', record['tab'])], limit=1)
        documents = self.env['ems.quality.document'].search(
            [('code', 'in', DOCUMENT_CODE.findall(record['link_text']))]) if record['link_text'] else self.env['ems.quality.document']
        issue = Issue.create({
            'type': record['type'], 'description': record['description'], **rating,
            'entry_date': day or self.env['ems.datetime_utils'].get_local_today(),
            'course_id': self._ems_course(day).id,
            'process_id': process.id, 'origin_id': origin.id, 'legacy_origin': record['origin'] or False,
            'indicators': record['indicators'] or False, 'links': record['links'] or False,
            'document_ids': [(6, 0, documents.ids)],
            'proposal_date': record['proposal_date'], 'analysis': record['analysis'] or False,
            'completion_criteria': record['completion'] or False, 'efficacy_criteria': record['efficacy'] or False,
            'legacy_ref': ref,
        })
        # The evolution before the actions: an action of a record already closed then never gets a task.
        previous = day
        for entry_date, state_text, description in sorted(record['entries'], key=lambda entry: entry[0] or date.max):
            state = next((key for prefix, key in STATE_PREFIXES if normalize(state_text).startswith(prefix)), None)
            if not state:
                warnings.append(_("%(ref)s: an evolution entry without a known state was imported as in progress.", ref=ref))
                state = 'in_progress'
            if not entry_date:
                warnings.append(_("%(ref)s: an evolution entry without a date took the previous one's.", ref=ref))
            previous = entry_date or previous or issue.entry_date
            self.env['ems.quality.followup'].with_context(Issue.env.context).create({
                'issue_id': issue.id, 'date': previous, 'state': state,
                'description': description or state_text, 'author_employee_id': False})
        centre = self.env['res.company']._ems_centre_env()
        for action in record['actions']:
            line = mapping.get(action['responsible'])
            self.env['ems.quality.action'].with_context(Issue.env.context).create({
                'issue_id': issue.id, 'type': action['type'], 'course_id': issue.course_id.id,
                'name': action['name'] or centre._("Action without a description in the registry"),
                'resources': action['resources'] or False,
                'responsible_role_id': line.role_id.id if line else False,
                'responsible_workgroup_ids': [(6, 0, line.workgroup_ids.ids)] if line else [],
                'responsible_employee_ids': [(6, 0, line.employee_ids.ids)] if line else [],
                'legacy_responsible': action['responsible'] or False,
            })
        return issue

    @api.model
    def _ems_origin(self, text):
        key = ORIGIN_ALIASES.get(normalize(text))
        if key:
            return self.env.ref(f'__import__.quality_origin_{key}', raise_if_not_found=False) or self.env['ems.quality.origin']
        return self.env['ems.quality.origin'].search([]).filtered(lambda origin: normalize(origin.name) == normalize(text))[:1]

    @api.model
    def _ems_course(self, day):
        """The course a date falls in (September to August); the current one without a date."""
        Course = self.env['ems.course']
        if day:
            start = day.year if day.month >= 9 else day.year - 1
            course = Course.search([('start', '=', start)], limit=1)
            if course:
                return course
        return Course.search([('is_current', '=', True)], limit=1)

    @api.model
    def _ems_summary(self, created, skipped, warnings, citations):
        labels = dict(self.env['ems.quality.issue']._fields['type']._description_selection(self.env))
        lines = [_("%s records imported.", sum(created.values()))]
        lines += [f"- {labels[key]}: {count}" for key, count in sorted(created.items())]
        if skipped:
            lines.append(_("%s records were already imported and were left as they are.", skipped))
        if citations:
            lines.append(_("Change plans that cite another record, to link by hand if they derive from it: %s", ", ".join(citations)))
        if warnings:
            lines.append(_("To check:"))
            lines += [f"- {warning}" for warning in warnings]
        return "\n".join(lines)


class EmsQualityIssueImportResponsible(models.TransientModel):
    _name = "ems.quality.issue.import.responsible"
    _description = "A responsible as the quality registries wrote it, and who it is in EMS."
    _order = "confirmed, count desc, id"

    wizard_id = fields.Many2one(comodel_name="ems.quality.issue.import", required=True, ondelete='cascade')
    text = fields.Char(string="As written", readonly=True)
    count = fields.Integer(string="Actions", readonly=True)
    role_id = fields.Many2one(string="Responsible post", comodel_name="ems.role")
    workgroup_ids = fields.Many2many(string="Responsible workgroups", comodel_name="ems.workgroup",
                                     relation="ems_quality_issue_import_responsible_workgroup_rel", column1="line_id", column2="workgroup_id")
    employee_ids = fields.Many2many(string="Responsible people", comodel_name="hr.employee.public",
                                    relation="ems_quality_issue_import_responsible_employee_rel", column1="line_id", column2="employee_id")
    is_auto = fields.Boolean(string="Mapped on its own", readonly=True)
    confirmed = fields.Boolean(string="Confirmed", help="Tick it once the post, workgroups or people are right, even if left empty on purpose.")
