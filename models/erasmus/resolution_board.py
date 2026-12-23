# -*- coding: utf-8 -*-
"""Issue #1065 - a resolution's form: the call's lists as steps, what comes now, and who is on it by
result. Nothing here is stored nor decides anything. See docs/en/developers/erasmus/erasmus.md."""

from odoo import _, api, fields, models

from .resolution import SINGLE_KINDS

# A group mobility has no admission list.
GROUP_KINDS = ('provisional', 'definitive')
LINE_MODEL = 'ems.erasmus.resolution.line'


class EmsErasmusResolution(models.Model):
    _inherit = 'ems.erasmus.resolution'

    title = fields.Char(string="List", compute='_compute_head')
    header_line = fields.Char(string="Whose list it is", compute='_compute_head')
    rail_html = fields.Html(string="Lists of the call", compute='_compute_rail_html', sanitize=False)
    now_title = fields.Char(string="What comes now", compute='_compute_now')
    now_text = fields.Char(string="What comes now, explained", compute='_compute_now')
    now_action = fields.Selection(string="What can be done now", compute='_compute_now',
                                  selection=[('prepare', "Prepare the list"), ('publish', "Publish")])
    # The frozen lines by result; an admission list's admitted take the place of the selected.
    selected_line_ids = fields.One2many(string="Selected or admitted", comodel_name=LINE_MODEL,
                                        compute='_compute_result_lines')
    reserve_line_ids = fields.One2many(string="Reserves", comodel_name=LINE_MODEL, compute='_compute_result_lines')
    not_selected_line_ids = fields.One2many(string="Not selected", comodel_name=LINE_MODEL,
                                            compute='_compute_result_lines')
    excluded_line_ids = fields.One2many(string="Excluded", comodel_name=LINE_MODEL, compute='_compute_result_lines')
    selected_summary = fields.Char(string="How many selected or admitted", compute='_compute_result_lines')
    reserve_summary = fields.Char(string="How many reserves", compute='_compute_result_lines')
    not_selected_summary = fields.Char(string="How many not selected", compute='_compute_result_lines')
    excluded_summary = fields.Char(string="How many excluded", compute='_compute_result_lines')
    notes_summary = fields.Char(string="Notes in one line", compute='_compute_notes_summary')
    record_summary = fields.Char(string="When the list was closed", compute='_compute_record_summary')

    @api.depends_context('lang')
    @api.depends('kind', 'call_id.name', 'group_mobility_id.name')
    def _compute_head(self):
        kinds = self._ems_kind_labels()
        for resolution in self:
            resolution.title = kinds.get(resolution.kind) or _("New resolution")
            resolution.header_line = resolution.group_mobility_id.name or resolution.call_id.name

    @api.depends_context('lang')
    @api.depends('kind', 'state', 'line_ids', 'call_id.resolution_ids.state', 'group_mobility_id.resolution_ids.state')
    def _compute_rail_html(self):
        """The lists of the call (or the group mobility) in their order. A rectification is one more step
        on its own form only: there can be several."""
        Steps = self.env['ems.erasmus.steps.mixin']
        labels = {'admission': _("Admission list"), 'provisional': _("Provisional"),
                  'definitive': _("Definitive"), 'rectification': _("Rectification")}
        for resolution in self:
            if not resolution.id or not resolution.kind:
                resolution.rail_html = False
                continue
            # sudo: only whether the call's other lists are published, for whoever reads this one.
            others = (resolution.group_mobility_id or resolution.call_id).sudo().resolution_ids
            kinds = GROUP_KINDS if resolution.group_mobility_id else SINGLE_KINDS
            if resolution.kind not in kinds:
                kinds += (resolution.kind,)
            blocks = []
            for kind in kinds:
                shown = kind == resolution.kind
                same = resolution if shown else others.filtered(lambda other: other.kind == kind)
                if 'published' in same.mapped('state'):
                    state, label = 'past', _("%(list)s: published", list=labels[kind])
                elif same:
                    state = 'now' if shown else 'next'
                    label = _("%(list)s: to publish", list=labels[kind]) if same.line_ids \
                        else _("%(list)s: to prepare", list=labels[kind])
                else:
                    state, label = 'next', _("%(list)s: pending", list=labels[kind])
                blocks.append((kind, label, state))
            resolution.rail_html = Steps._ems_rail_html(blocks, here=resolution.kind)

    @api.depends_context('lang', 'uid')
    @api.depends('kind', 'state', 'line_ids', 'notes', 'places_warning', 'publish_date', 'published_by_id')
    def _compute_now(self):
        """One sentence for what comes now and, at most, one action, only for whoever can take it. The
        server's own checks (action_prepare, action_publish) stay as they are."""
        prepare = {'admission': _("Prepare the admission list"), 'provisional': _("Prepare the provisional resolution"),
                   'definitive': _("Prepare the definitive resolution"),
                   'rectification': _("Prepare the rectification")}
        publish = {'admission': _("Publish the admission list"), 'provisional': _("Publish the provisional resolution"),
                   'definitive': _("Publish the definitive resolution"),
                   'rectification': _("Publish the rectification")}
        can_manage = self.env['ems.erasmus.application']._ems_can_manage()
        can_publish = self._ems_can_publish()
        for resolution in self:
            title, text, action = False, False, False
            if resolution.state == 'published':
                day = self.env['ems.erasmus.call']._ems_day(resolution.publish_date)
                title = _("Published on %s", day) if day else _("Published")
                text = _("It can no longer be changed: a correction is a new rectification.")
                if resolution.published_by_id:
                    text = _("By %(name)s. %(rest)s", name=resolution.published_by_id.sudo().name, rest=text)
            elif not resolution.line_ids:
                if can_manage and resolution.id:
                    title, action = prepare.get(resolution.kind), 'prepare'
                    text = _("EMS makes the list with the applications as they are now. You can update it until it is "
                             "published.")
                else:
                    title = _("The list is not prepared yet")
            elif resolution.places_warning:
                title = _("It cannot be published yet")
                text = _("More people would have a place than places.")
            elif not can_publish:
                title = _("Waiting for the Erasmus coordinator")
                text = _("The list is ready: the coordinator checks it and publishes it.")
            elif resolution.kind == 'rectification' and not (resolution.notes or '').strip():
                title = _("Explain what the rectification corrects")
                text = _("Write it in the notes for applicants: then you can publish it.")
            else:
                title, action = publish.get(resolution.kind), 'publish'
                text = _("Every applicant will receive their result by email. Once published, it cannot be changed.")
            resolution.now_title, resolution.now_text, resolution.now_action = title, text, action

    @api.depends_context('lang')
    @api.depends('line_ids.result', 'call_id.audience')
    def _compute_result_lines(self):
        for resolution in self:
            by_result = resolution.line_ids.grouped('result')
            none = self.env[LINE_MODEL]
            staff = resolution.call_id.audience == 'staff'
            for name, results in (('selected', ('admitted', 'selected')), ('reserve', ('reserve',)),
                                  ('not_selected', ('not_selected',)), ('excluded', ('excluded',))):
                lines = none.union(*(by_result.get(result, none) for result in results))
                count = len(lines)
                if not count:
                    summary = _("None")
                elif staff:
                    summary = _("1 person") if count == 1 else _("%s people", count)
                else:
                    summary = _("1 student") if count == 1 else _("%s students", count)
                resolution[f'{name}_line_ids'] = lines
                resolution[f'{name}_summary'] = summary

    @api.depends_context('lang')
    @api.depends('notes')
    def _compute_notes_summary(self):
        for resolution in self:
            notes = " ".join((resolution.notes or '').split())
            resolution.notes_summary = (f"{notes[:67]}..." if len(notes) > 70 else notes) or _("No notes")

    @api.depends_context('lang')
    @api.depends('prepare_date')
    def _compute_record_summary(self):
        Call = self.env['ems.erasmus.call']
        for resolution in self:
            resolution.record_summary = _("List closed on %s", Call._ems_day(resolution.prepare_date)) \
                if resolution.prepare_date else _("List not prepared yet")
