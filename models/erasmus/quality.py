# -*- coding: utf-8 -*-

import re
from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .public_page import NotPublicAddress, check_public_url, link_key, read_public_page
from .records import safe_name
from .workflow import check_workflow_create, check_workflow_write

# The one Erasmus+ email EMS sends that is a diffusion action: the notice that a call is open.
OPENING_NOTICE = 'ems.email_template_erasmus_call_open'
CHANNELS = [
    ('ems_email', "Email from EMS"), ('email', "Other email"), ('session', "Information session"),
    ('event', "Event"), ('web', "Website"), ('social', "Social media"), ('press', "Press"), ('other', "Other"),
]
# What the network's target counts, besides each call's opening: what the centre publishes or organises.
COUNTED_CHANNELS = ('session', 'event', 'web', 'social', 'press')
# The Mobilitat FP network's Drive folders, one per objective of its annual report.
NETWORK_FOLDERS = {'management': '1-gestio', 'documentation': '2-documentacio', 'mobilities': '3-mobilitats',
                   'diffusion': '4-difusio'}
COURSE_NAME = re.compile(r'^\d{4}-\d{4}$')
# The Mobilitat FP network's objective 4: at least this many diffusion actions a school year.
DIFFUSION_TARGET = 10


class EmsErasmusQualityHistory(models.Model):
    """The Erasmus+ indicators of a course before EMS kept them, typed in by the coordination from
    its own records (a manual load, with its source), so the evolution starts from the beginning.
    A course EMS has data of uses EMS's figures instead. See docs/en/developers/erasmus/quality.md."""
    _name = 'ems.erasmus.quality.history'
    _description = 'Erasmus+ indicators of an earlier course (manual load)'
    _order = 'course_name desc'
    _sql_constraints = [
        ('course_unique', 'unique(course_name)', "There is already a manual load for this course."),
    ]

    course_name = fields.Char(string="Course", required=True, help="As EMS names the courses, e.g. 2022-2023.")
    interest_criterion = fields.Selection(
        string="Students counted", required=True, default='admitted',
        selection=[('admitted', "The admitted ones"), ('applicants', "Everyone who applied")],
        help="EMS counts everyone who applied, group mobilities included. The evolution is not joined "
             "between courses counted differently.")
    student_applicants = fields.Integer(string="Student applicants")
    student_target = fields.Integer(string="Target students", help="Every student who could apply that course.")
    staff_applicants = fields.Integer(string="Staff applicants", help="Empty or 0: no data.")
    staff_target = fields.Integer(string="Target staff", help="Empty or 0: no data.")
    satisfaction = fields.Float(string="Satisfaction (average)", digits=(4, 2),
                                help="On a scale from 0 or 1 to 10; convert other scales first (e.g. 0-4 x 2.5).")
    satisfaction_count = fields.Integer(string="Answers (n)")
    source = fields.Char(string="Source", required=True,
                         help="Where the figures come from and how they were counted.")

    @api.constrains('course_name')
    def _check_course_name(self):
        for history in self:
            if not COURSE_NAME.match(history.course_name or ''):
                raise ValidationError(_("Write the course as EMS names it, e.g. 2022-2023."))

    @api.constrains('satisfaction')
    def _check_satisfaction(self):
        for history in self:
            if not 0 <= history.satisfaction <= 10:
                raise ValidationError(_("The satisfaction goes from 0 to 10."))

    def _compute_display_name(self):
        for history in self:
            history.display_name = history.course_name


class EmsErasmusDiffusion(models.Model):
    """An Erasmus+ diffusion action (objective 4 of the Mobilitat FP network: at least 10 a year): the
    news the centre publishes, added by its link, and its sessions, events, social media and press.
    EMS records by itself the notice of each call's opening. The audience is always generic
    ("Students of CFGS"), never a name."""
    _name = 'ems.erasmus.diffusion'
    _description = 'Erasmus+ diffusion action'
    _inherit = ['ems.attachment_link_mixin']
    _order = 'date desc, id desc'
    _sql_constraints = [
        ('link_unique', 'unique(course_id, url_key)', "This link is already among the diffusion actions of the course."),
    ]

    date = fields.Date(string="Date", required=True,
                       default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    name = fields.Char(string="Action", required=True)
    url = fields.Char(string="Link", help="The address of the news or the post.")
    url_key = fields.Char(string="Link compared", compute='_compute_url_key', store=True)
    channel = fields.Selection(string="Channel", selection=CHANNELS, required=True, default='session')
    audience = fields.Char(string="Audience", help="Generic, never names: e.g. students of CFGS, FP teachers.")
    recipient_count = fields.Integer(string="People reached")
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', required=True, index=True,
                                default=lambda self: self.env.company.current_course_id)
    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', ondelete='set null', index='btree_not_null')
    attachment_ids = fields.Many2many(string="Evidence", comodel_name='ir.attachment',
                                      help="A capture of the post, the poster, the sign-in sheet... without "
                                           "personal data.")
    is_automatic = fields.Boolean(string="Recorded by EMS", readonly=True)
    is_opening = fields.Boolean(string="Notice of a call's opening", readonly=True, copy=False)
    is_counted = fields.Boolean(
        string="Counts for the target", compute='_compute_is_counted', store=True,
        help="News, social media, sessions, events, press and the notice of each call's opening. Other emails, no.")

    @api.depends('url')
    def _compute_url_key(self):
        for action in self:
            action.url_key = action.url and link_key(action.url) or False

    @api.depends('channel', 'is_opening')
    def _compute_is_counted(self):
        for action in self:
            action.is_counted = action.is_opening or action.channel in COUNTED_CHANNELS

    @api.constrains('url')
    def _check_url(self):
        for action in self.filtered('url'):
            action._ems_check_link(action.url)

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list, extra=())
        for vals in vals_list:
            if vals.get('url'):
                vals['url'] = vals['url'].strip()
        return super().create(vals_list)

    def write(self, vals):
        check_workflow_write(self, vals, extra=())
        if vals.get('url'):
            vals = {**vals, 'url': vals['url'].strip()}
        return super().write(vals)

    @api.model
    def _ems_not_public(self):
        return UserError(_("Paste the whole link of a public page (https://...): internal addresses are not read."))

    @api.model
    def _ems_check_link(self, url):
        try:
            check_public_url(url)
        except NotPublicAddress:
            raise self._ems_not_public() from None

    @api.model
    def _ems_from_link(self, url, course):
        """The values proposed for the page at `url`: its title and date when it can be read, the link
        alone when it cannot. The caller checks who asks for it: EMS's server opens the page."""
        self._ems_check_link(url)
        if self.sudo().search_count([('course_id', '=', course.id), ('url_key', '=', link_key(url))], limit=1):
            raise UserError(_("This link is already among the diffusion actions of the course."))
        try:
            page = read_public_page(url)
        except NotPublicAddress:
            raise self._ems_not_public() from None
        date = page['date']
        if date and date.tzinfo:
            date = self.env['ems.datetime_utils'].utc_datetime_to_local(date)
        return {'url': url, 'name': page['title'] or False, 'date': date and date.date(), 'channel': 'web',
                'course_id': course.id}

    def action_open(self):
        """The action from the quality screen's list."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form'}


class EmsErasmusCall(models.Model):
    _inherit = 'ems.erasmus.call'

    def _ems_announce(self, partners, xmlid):
        """The notice of the open call is a diffusion action, once per call however many times it is
        sent, recorded with a generic audience in the centre's language. The reminder before it
        closes is not (issue #1044)."""
        count = super()._ems_announce(partners, xmlid)
        if count and xmlid == OPENING_NOTICE:
            Diffusion = self.env['ems.erasmus.diffusion'].sudo()
            if not Diffusion.search_count([('call_id', '=', self.id), ('is_opening', '=', True)], limit=1):
                centre = self.with_context(lang=self.env.company.ems_lang or self.env.lang)
                Diffusion.create(centre._ems_diffusion_values(count))
        return count

    def _ems_diffusion_values(self, count):
        """In the language of `self`'s context (the centre's)."""
        self.ensure_one()
        levels = ", ".join(self.modality_ids.level_ids.mapped('acronym'))
        return {
            'date': self.env['ems.datetime_utils'].get_local_today(), 'channel': 'ems_email',
            'name': f"{_('Notice of the open call')}: {self.name}",
            'audience': _("FP teachers") if self.audience == 'staff' else _("Students of %s", levels),
            'recipient_count': count, 'course_id': (self.course_id or self.env.company.current_course_id).id,
            'call_id': self.id, 'is_automatic': True, 'is_opening': True,
        }


class EmsErasmusExport(models.Model):
    _inherit = 'ems.erasmus.export'

    scope = fields.Selection(selection_add=[('network', "Mobilitat FP evidence")], ondelete={'network': 'cascade'})
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', readonly=True, ondelete='restrict')

    def _ems_check_request(self):
        super()._ems_check_request()
        if self.scope == 'network' and not self.course_id:
            raise UserError(_("Choose the course whose evidence to export."))

    def _ems_root_name(self):
        if self.scope == 'network':
            return safe_name(f"Mobilitat FP - {self.sudo().course_id.name}")
        return super()._ems_root_name()

    def _ems_missing_count(self):
        return 0 if self.scope == 'network' else super()._ems_missing_count()

    def _ems_entries(self):
        if self.scope == 'network':
            return self._ems_network_entries()
        entries = super()._ems_entries()
        if self.scope == 'project':
            entries.append(self._ems_quality_report_entry(
                {'project_id': self.project_id.id}, '05_Informe_final_i_auditoria', '05_Informe_final_i_auditoria'))
        return entries

    def _ems_quality_report_entry(self, filters, folder, category):
        """The quality report (PDF) of the panel with `filters`, as an entry of the ZIP."""
        panel = self.env['ems.erasmus.quality.panel'].sudo().create(filters)
        pdf, _type = self.env['ir.actions.report'].sudo()._render_qweb_pdf('ems.action_report_erasmus_quality',
                                                                            panel.ids)
        name = _("Quality report")
        return {'path': f"{folder}/{safe_name(name)}.pdf", 'content': pdf, 'category': category,
                'document': name, 'status': _("Complete")}

    def _ems_network_entries(self):
        """The evidence of the Mobilitat FP network's report for one course, by the folders of its
        Drive. Only totals and generic audiences: no personal data, as the network asks."""
        course = self.sudo().course_id
        calls = self.env['ems.erasmus.call'].sudo().search([('course_id', '=', course.id), ('state', '!=', 'draft')])
        management, documentation = NETWORK_FOLDERS['management'], NETWORK_FOLDERS['documentation']
        mobilities_folder, diffusion = NETWORK_FOLDERS['mobilities'], NETWORK_FOLDERS['diffusion']
        entries = []
        # 1. Management: the Erasmus+ team's meetings, minuted in the Quality app.
        workgroup = self.env.company.erasmus_workgroup_id
        if workgroup:
            minutes = self.env['ems.minute'].sudo().search([('workgroup_id', '=', workgroup.id),
                                                            ('course_id', '=', course.id)], order='start_datetime')
            entries.append(self._ems_csv_entry(
                f"{management}/{safe_name(_('Erasmus+ team meetings'))}.csv", management, _("Meetings"),
                [_("Date"), _("Code"), _("Title")],
                [[minute.start_datetime and self._ems_local(minute.start_datetime) or '', minute.code or '',
                  minute.name or ''] for minute in minutes]))
        else:
            # Review 2026-11-05: the folder used to be missing with no word on why.
            note = _("The Erasmus+ team's meetings are listed here once the setting \"Erasmus+ team meetings\" "
                     "(EMS settings) says which workgroup's minutes they are.")
            entries.append({'path': f"{management}/{safe_name(_('Read me'))}.txt", 'content': note.encode(),
                            'category': management, 'document': _("Meetings"), 'status': _("Missing")})
        # 2. Documentation: the calls published and their calendar, the lists (totals only) and the
        # records complete.
        entries.append(self._ems_csv_entry(
            f"{documentation}/{safe_name(_('Calls'))}.csv", documentation, _("Calls"),
            [_("Call"), _("Applicants"), _("Applications open"), _("Applications close"), _("Claims deadline"),
             _("Acceptance deadline"), _("Notice sent on")],
            [[call.name, dict(call._fields['audience']._description_selection(self.env))[call.audience]]
             + [call[name] and self._ems_local(call[name]) or '' for name in
                ('date_open', 'date_close', 'claims_deadline', 'acceptance_deadline', 'announce_date')]
             for call in calls]))
        for call in calls:
            attachments = self._ems_field_attachments(call, 'rules_document').get(call.id) or self.env['ir.attachment']
            for entry in self._ems_files(f"{documentation}/{safe_name(call.name)}", attachments, versions=False,
                                         names={attachment.id: call.rules_filename for attachment in attachments}):
                entries.append({**entry, 'category': documentation, 'document': call.name, 'status': _("Complete")})
        result_labels = dict(self.env['ems.erasmus.resolution.line']._fields['result']._description_selection(self.env))
        kind_labels = dict(self.env['ems.erasmus.resolution']._fields['kind']._description_selection(self.env))
        rows = []
        for resolution in calls.resolution_ids.filtered(lambda resolution: resolution.state == 'published'):
            counts = Counter(resolution.line_ids.mapped('result'))
            rows.append([resolution.call_id.name, kind_labels.get(resolution.kind, ''),
                         self._ems_local(resolution.publish_date), len(resolution.line_ids),
                         ", ".join(f"{result_labels.get(result, result)}: {count}"
                                   for result, count in sorted(counts.items()) if result)])
        entries.append(self._ems_csv_entry(
            f"{documentation}/{safe_name(_('Published lists'))}.csv", documentation, _("Published lists"),
            [_("Call"), _("List"), _("Published on"), _("Applications"), _("Results")], rows))
        mobilities = calls.mobility_ids.filtered(lambda mobility: mobility.state in ('preparing', 'done'))
        groups = self.env['ems.erasmus.group.mobility'].sudo().search([
            ('course_id', '=', course.id), ('state', 'not in', ('draft', 'cancelled'))])
        participants = groups.participant_ids.filtered(lambda participant: participant.state == 'active')
        complete = len(mobilities.filtered(lambda mobility: not mobility.record_missing)) + len(
            participants.filtered(lambda participant: not participant.record_missing))
        total = len(mobilities) + len(participants)
        entries.append(self._ems_csv_entry(
            f"{documentation}/{safe_name(_('Complete documentation'))}.csv", documentation,
            _("Complete documentation"), [_("Participants"), _("With every required document"), _("Percentage")],
            [[total, complete, f"{100.0 * complete / total:.1f} %".replace('.', ',') if total else '-']]))
        # 3. Mobilities: the quality report of the course (interest, participants, satisfaction).
        entries.append(self._ems_quality_report_entry({'course_id': course.id}, mobilities_folder, mobilities_folder))
        # 4. Diffusion: every action of the course that counts, with its link and its evidence.
        actions = self.env['ems.erasmus.diffusion'].sudo().search(
            [('course_id', '=', course.id), ('is_counted', '=', True)], order='date, id')
        channel_labels = dict(self.env['ems.erasmus.diffusion']._fields['channel']._description_selection(self.env))
        entries.append(self._ems_csv_entry(
            f"{diffusion}/{safe_name(_('Diffusion actions'))}.csv", diffusion, _("Diffusion actions"),
            [_("Date"), _("Action"), _("Channel"), _("Audience"), _("People reached"), _("Link")],
            [[action.date.strftime('%d/%m/%Y'), action.name, channel_labels.get(action.channel, ''), action.audience or '',
              action.recipient_count or '', action.url or ''] for action in actions]))
        for action in actions.filtered('attachment_ids'):
            folder = f"{diffusion}/{safe_name(f'{action.date} {action.name}')}"
            for entry in self._ems_files(folder, action.attachment_ids, versions=False):
                entries.append({**entry, 'category': diffusion, 'document': action.name, 'status': _("Complete")})
        return entries


class ResCompany(models.Model):
    _inherit = 'res.company'

    erasmus_workgroup_id = fields.Many2one(
        string="Erasmus+ team workgroup", comodel_name='ems.workgroup',
        help="The workgroup whose minutes in the Quality app are the Erasmus+ team's meetings, for the "
             "Mobilitat FP evidence.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    erasmus_workgroup_id = fields.Many2one(related='company_id.erasmus_workgroup_id', readonly=False)

