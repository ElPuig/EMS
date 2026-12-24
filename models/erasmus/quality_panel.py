# -*- coding: utf-8 -*-

import statistics

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_round

from .application import NOT_APPLIED
from .quality import DIFFUSION_TARGET
from .satisfaction import PARTICIPANT_TYPES

# The two indicators of the Erasmus+ quality system (ISO 9001) and the Mobilitat FP network.
SATISFACTION_TARGET = 8.5
STUDENT_INTEREST_TARGET = 5.0
ADMITTED = ('admitted', 'selected', 'reserve', 'not_selected', 'accepted', 'renounced')
SELECTED = ('selected', 'accepted', 'renounced')
FILTERS = ('call_id', 'project_id', 'participant_type', 'study_id', 'host_partner_id')


class EmsErasmusQualityPanel(models.TransientModel):
    """Erasmus+ › Quality (issue #1044): the course's two indicators (student interest, satisfaction)
    with their target, their evolution, and the rest folded: the surveys, the diffusion actions and
    the breakdown, the only part the filters narrow. The cards, the evolution and the PDF read one
    calculation (`_ems_course_figures`), so they always give the same figure. Only the surveys' list
    shows names; the PDF carries none. See docs/en/developers/erasmus/quality.md."""
    _name = 'ems.erasmus.quality.panel'
    _description = 'Erasmus+ quality panel'

    course_id = fields.Many2one(string="Course", comodel_name='ems.course')
    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call')
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project')
    participant_type = fields.Selection(string="Participant type", selection=PARTICIPANT_TYPES)
    study_id = fields.Many2one(string="Cycle", comodel_name='ems.study')
    host_partner_id = fields.Many2one(string="Host entity", comodel_name='res.partner',
                                      domain="[('is_erasmus_host', '=', True)]")
    news_url = fields.Char(string="Link of the news")

    # Issue #1065: a card per indicator, its figure over its chart.
    interest_card_html = fields.Html(string="Student interest", compute='_compute_course', sanitize=False)
    interest_chart = fields.Json(string="Student interest (%)", compute='_compute_course')
    satisfaction_card_html = fields.Html(string="Satisfaction", compute='_compute_course', sanitize=False)
    satisfaction_chart = fields.Json(string="Satisfaction (1-10)", compute='_compute_course')
    criterion_note = fields.Char(string="Change of criterion", compute='_compute_course')
    evolution_html = fields.Html(string="Evolution by course", compute='_compute_course', sanitize=False)
    survey_ids = fields.Many2many(string="Satisfaction surveys", comodel_name='ems.erasmus.satisfaction',
                                  compute='_compute_course')
    survey_note = fields.Char(string="Surveys answered", compute='_compute_course')
    low_note = fields.Char(string="Low scores without improvement", compute='_compute_course')
    diffusion_ids = fields.Many2many(string="Diffusion actions", comodel_name='ems.erasmus.diffusion',
                                     compute='_compute_course')
    diffusion_note = fields.Char(string="Diffusion of the course", compute='_compute_course')
    breakdown_html = fields.Html(string="Breakdown", compute='_compute_breakdown', sanitize=False)

    def _compute_display_name(self):
        self.display_name = _("Quality")

    @api.onchange('course_id')
    def _onchange_course_id(self):
        """A call belongs to one course: another course's one would leave the breakdown empty."""
        if self.call_id.course_id != self.course_id:
            self.call_id = False

    # --- the screen ------------------------------------------------------------------------------

    @api.depends('course_id')
    def _compute_course(self):
        self._ems_check_access()
        Survey, Diffusion = self.env['ems.erasmus.satisfaction'], self.env['ems.erasmus.diffusion']
        figures = self._ems_course_figures()
        rows = self._ems_evolution_rows(figures)
        for panel in self:
            course = panel.course_id
            panel.interest_card_html, panel.satisfaction_card_html = map(panel._ems_card, panel._ems_cards(figures))
            panel.interest_chart = panel._ems_chart(figures, 'interest', STUDENT_INTEREST_TARGET)
            panel.satisfaction_chart = panel._ems_chart(figures, 'satisfaction', SATISFACTION_TARGET)
            panel.criterion_note = panel._ems_criterion_note(figures)
            panel.evolution_html = panel._ems_table(panel._ems_headers()['evolution'], rows)
            surveys = Survey.search([('course_id', '=', course.id)]) if course else Survey
            answered = surveys.filtered(lambda survey: survey.state == 'answered')
            low = len(surveys.filtered(lambda survey: survey.is_low and not survey.improvement_action_id))
            panel.survey_ids = surveys
            panel.survey_note = surveys and _("%(answered)s of %(total)s answered", answered=len(answered),
                                              total=len(surveys)) or False
            panel.low_note = low and (_("1 low score without improvement") if low == 1 else
                                      _("%s low scores without improvement", low)) or False
            actions = Diffusion.search([('course_id', '=', course.id), ('is_counted', '=', True)]) if course else Diffusion
            panel.diffusion_ids = actions
            panel.diffusion_note = _("%(count)s of the %(target)s a year the Mobilitat FP network asks for",
                                     count=len(actions), target=DIFFUSION_TARGET)

    @api.depends('course_id', *FILTERS)
    def _compute_breakdown(self):
        self._ems_check_access()
        headers = self._ems_headers()
        for panel in self:
            data = panel._ems_breakdown()
            panel.breakdown_html = Markup('').join(
                Markup('<h5>{}</h5>{}').format(title, panel._ems_table(headers[name], data[name]))
                for name, title in self._ems_breakdown_titles())

    @api.model
    def _ems_breakdown_titles(self):
        return [('selection', _("Interest and answers")), ('by_type', _("Satisfaction by participant type")),
                ('by_host', _("Satisfaction by host entity")), ('funnel', _("Calls"))]

    @api.model
    def _ems_headers(self):
        """The columns of each table, shared by the screen and its PDF."""
        return {
            'indicators': [_("Indicator"), _("Value"), _("Target"), _("Met"), _("Where it comes from")],
            'selection': [_("Indicator"), _("Value"), _("People")],
            'by_type': [_("Participant type"), _("Average"), _("Median"), _("n")],
            'by_host': [_("Host entity"), _("Average"), _("Median"), _("n")],
            'funnel': [_("Call"), _("Cycle"), _("Applications"), _("Admitted"), _("With a place"),
                       _("Mobilities done"), _("Renounced or cancelled")],
            'evolution': [_("Course"), _("Student interest"), _("Staff interest"), _("Satisfaction"), _("n")],
            'actions': [_("Code"), _("Content"), _("State"), _("Deadline")],
        }

    # --- actions ---------------------------------------------------------------------------------

    def _ems_check_access(self):
        if not (self.env.user.has_group('ems.group_erasmus') or self.env.user.has_group('ems.group_academic_admin')):
            raise AccessError(_("Only the Erasmus team sees the quality panel."))

    @api.model
    def action_open_panel(self):
        """The menu opens a panel already created, on the current course, so that its title is its
        name and not "New" (review 2026-11-05)."""
        self._ems_check_access()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_quality_panel')
        return dict(action, res_id=self.create({'course_id': self.env.company.current_course_id.id}).id)

    def action_print_report(self):
        self._ems_check_access()
        self.ensure_one()
        return self.env.ref('ems.action_report_erasmus_quality').report_action(self)

    def action_network_export(self):
        """The evidence of the Mobilitat FP network's report for the panel's course, as a ZIP."""
        self._ems_check_access()
        self.ensure_one()
        if not self.course_id:
            raise UserError(_("Choose the course first."))
        export = self.env['ems.erasmus.export'].create({'scope': 'network', 'course_id': self.course_id.id})
        return export.action_generate()

    def _ems_open_list(self, xmlid, **context):
        """One of the lists the screen opens, on its course. Emptied, the course's own filters."""
        self._ems_check_access()
        self.ensure_one()
        return dict(self.env['ir.actions.act_window']._for_xml_id(xmlid),
                    domain=[('course_id', '=', self.course_id.id)], context=context)

    def action_open_surveys(self):
        return self._ems_open_list('ems.action_erasmus_satisfaction')

    def action_open_low_scores(self):
        """Issue #789 (12.6): the course's low scores, those without an improvement action first."""
        action = self._ems_open_list('ems.action_erasmus_satisfaction_low', search_default_no_action=1)
        return dict(action, domain=[('is_low', '=', True), *action['domain']])

    def action_open_diffusion(self):
        return self._ems_open_list('ems.action_erasmus_diffusion', default_course_id=self.course_id.id)

    def action_add_news(self):
        """A diffusion action from the link pasted: the page's title and date come proposed, to be
        checked before saving; whatever could not be read is typed in."""
        self._ems_check_access()
        self.ensure_one()
        url = (self.news_url or '').strip()
        if not url:
            raise UserError(_("Paste the link of the news first."))
        values = self.env['ems.erasmus.diffusion']._ems_from_link(url, self.course_id)
        self.news_url = False
        return {'type': 'ir.actions.act_window', 'res_model': 'ems.erasmus.diffusion', 'name': _("Add a news item"),
                'view_mode': 'form', 'views': [(self.env.ref('ems.view_erasmus_diffusion_news_form').id, 'form')],
                'target': 'new', 'context': {f'default_{name}': value for name, value in values.items()}}

    # --- the course's figures --------------------------------------------------------------------

    @api.model
    def _ems_course_figures(self):
        """{course name: figures} of every course with any: EMS's own and, for what it has none of,
        the manual load of the earlier courses. The one calculation the cards, the evolution and the
        PDF read. Every course at once: no query per course, call or group mobility."""
        Course = self.env['ems.course'].sudo()
        figures = {}

        def of(name):
            return figures.setdefault(name, {
                'interest': None, 'criterion': 'applicants', 'interest_manual': False, 'staff': None,
                'satisfaction': None, 'answers': 0, 'surveys': 0, 'satisfaction_manual': False})

        for course, counts in Course.search([])._ems_erasmus_student_interest().items():
            of(course.name).update(counts, interest=self._ems_rate(counts['applicants'], counts['target']))
        staff_calls = self.env['ems.erasmus.call'].sudo().search(
            [('state', '!=', 'draft'), ('audience', '=', 'staff'), ('course_id', '!=', False)])
        interest = staff_calls._ems_interest_by_call()
        for course, calls in staff_calls.grouped('course_id').items():
            of(course.name)['staff'] = self._ems_rate(*(sum(values) for values in zip(*(interest[call] for call in calls))))
        for course, state, count, average in self.env['ems.erasmus.satisfaction'].sudo()._read_group(
                [('course_id', '!=', False)], ['course_id', 'state'], ['__count', 'score:avg']):
            row = of(course.name)
            row['surveys'] += count
            if state == 'answered':
                row.update(satisfaction=average, answers=count)
        for history in self.env['ems.erasmus.quality.history'].sudo().search([]):
            row = of(history.course_name)
            if row['interest'] is None and history.student_target:
                row.update(interest=self._ems_rate(history.student_applicants, history.student_target),
                           criterion=history.interest_criterion, interest_manual=True,
                           applicants=history.student_applicants, target=history.student_target)
            if row['staff'] is None and history.staff_target:
                row['staff'] = self._ems_rate(history.staff_applicants, history.staff_target)
            if row['satisfaction'] is None and history.satisfaction:
                row.update(satisfaction=history.satisfaction, answers=history.satisfaction_count,
                           satisfaction_manual=True)
        return dict(sorted(figures.items()))

    @api.model
    def _ems_rate(self, part, total):
        return 100.0 * part / total if total else None

    def _ems_cards(self, figures):
        """The two indicators of the panel's course: name, value, target, whether it is met (None
        without data) and one line saying where the figure comes from."""
        row = figures.get(self.course_id.name, {})
        interest, satisfaction = row.get('interest'), row.get('satisfaction')
        return [
            {'name': _("Student interest"), 'value': interest, 'number': self._ems_number(interest, '%'),
             'target': _("more than %s", self._ems_number(STUDENT_INTEREST_TARGET, '%', digits=0)),
             'met': None if interest is None else interest > STUDENT_INTEREST_TARGET,
             'source': self._ems_interest_source(row)},
            {'name': _("Satisfaction"), 'value': satisfaction, 'number': self._ems_number(satisfaction),
             'target': _("more than %s", self._ems_number(SATISFACTION_TARGET)),
             'met': None if satisfaction is None else satisfaction > SATISFACTION_TARGET,
             'source': self._ems_satisfaction_source(row)},
        ]

    @api.model
    def _ems_interest_source(self, row):
        if row.get('interest') is None:
            return _("Nobody has applied yet.")
        if row['interest_manual']:
            text = _("%(count)s students admitted out of %(target)s (manual load).") if row['criterion'] == 'admitted' \
                else _("%(count)s applicants out of %(target)s students (manual load).")
            return text % {'count': row['applicants'], 'target': row['target']}
        text = _("%(count)s of %(target)s students: %(individual)s individual and %(group)s group.") if not row['both'] \
            else _("%(count)s of %(target)s students: %(individual)s individual and %(group)s group (%(both)s in both).")
        return text % {'count': row['applicants'], **row}

    @api.model
    def _ems_satisfaction_source(self, row):
        if row.get('satisfaction_manual'):
            return _("%s answers (manual load).", row['answers'])
        if not row.get('surveys'):
            return _("No stay is over yet.")
        return _("%(answered)s of %(total)s participants have answered.", answered=row['answers'], total=row['surveys'])

    @api.model
    def _ems_card(self, card):
        """The top of an indicator's card: its name, target, figure, whether it is met and where it comes from."""
        if card['value'] is None:
            figure = Markup('<span class="o_ems_quality_empty">{}</span>').format(_("No data yet"))
        else:
            figure = Markup('<strong>{}</strong><span class="o_ems_quality_badge {}"><i class="fa {}" aria-hidden="true"></i> {}'
                            '</span>').format(card['number'], *(
                                ('o_ems_quality_met', 'fa-check', _("Met")) if card['met']
                                else ('o_ems_quality_not_met', 'fa-times', _("Not met"))))
        return Markup('<h2>{}</h2><p class="o_ems_quality_goal">{}</p><div class="o_ems_quality_figure">{}</div>'
                      '<p class="o_ems_money_why">{}</p>').format(
            card['name'], _("Target: %s", card['target']), figure, card['source'])

    @api.model
    def _ems_chart(self, figures, name, target):
        """What the ems_target_line widget draws: a point per course with data, and where the line
        is cut (the criterion of the students counted changes)."""
        points = [(course, row) for course, row in figures.items() if row[name] is not None]
        previous = [None] + [row['criterion'] for _course, row in points[:-1]]
        return {
            'target': target, 'target_label': _("Target: %s", self._ems_number(target, digits=0 if target == int(target) else 1)),
            'points': [{'label': course, 'value': float_round(row[name], precision_digits=1, rounding_method='HALF-UP'),
                        'text': self._ems_number(row[name]),
                        'cut': name == 'interest' and before not in (None, row['criterion'])}
                       for (course, row), before in zip(points, previous)],
        }

    @api.model
    def _ems_criterion_note(self, figures):
        """Said only while the line is cut."""
        counted = {}
        for course, row in figures.items():
            if row['interest'] is not None:
                counted.setdefault(row['criterion'], []).append(course)
        if len(counted) < 2:
            return False
        return _("Up to %(last)s the students admitted were counted. From %(first)s, everyone who applied, group "
                 "mobilities included.", last=counted['admitted'][-1], first=counted['applicants'][0])

    @api.model
    def _ems_evolution_rows(self, figures):
        return [[_("%s (manual load)", course) if row['interest_manual'] or row['satisfaction_manual'] else course,
                 self._ems_number(row['interest'], '%'), self._ems_number(row['staff'], '%'),
                 self._ems_number(row['satisfaction']), row['answers']] for course, row in figures.items()]

    # --- the breakdown, by the filters -----------------------------------------------------------

    def _ems_survey_domain(self):
        return [(name, '=', self[name].id if name.endswith('_id') else self[name])
                for name in ('course_id', *FILTERS) if self[name]]

    def _ems_calls(self):
        """The calls of the selection: the one chosen, those of the course or those with mobilities
        charged to the project. A participant type narrows them to the students' or the staff's."""
        domain = [('state', '!=', 'draft')]
        if self.call_id:
            domain.append(('id', '=', self.call_id.id))
        if self.course_id:
            domain.append(('course_id', '=', self.course_id.id))
        if self.participant_type:
            domain.append(('audience', '=', 'staff' if self.participant_type == 'staff' else 'student'))
        if self.project_id:
            domain.append(('mobility_ids.project_id', '=', self.project_id.id))
        return self.env['ems.erasmus.call'].sudo().search(domain)

    def _ems_breakdown(self):
        """The tables of the selection as plain values, shared by the screen and the PDF."""
        self.ensure_one()
        Survey = self.env['ems.erasmus.satisfaction'].sudo()
        surveys = Survey.search(self._ems_survey_domain())
        answered = surveys.filtered(lambda survey: survey.state == 'answered')
        calls = self._ems_calls()
        # A call's own interest (frozen with its definitive resolution), one row per call and never
        # added up: whoever applied to two would count twice. The students' only when the selection is
        # narrower than the course, whose figure is the card's.
        narrowed = self.call_id or self.project_id
        interest_calls = calls.filtered(lambda call: call.audience == 'staff' or narrowed).sorted('name')
        interest = interest_calls._ems_interest_by_call()
        labels = {'student': _("Student interest"), 'staff': _("Staff interest")}
        selection = [[f"{labels[call.audience]}: {call.name}", self._ems_number(self._ems_rate(*interest[call]), '%'),
                      f"{interest[call][0]} / {interest[call][1]}"] for call in interest_calls]
        average = statistics.fmean(answered.mapped('score')) if answered else None
        selection += [
            [_("Satisfaction"), self._ems_number(average), len(answered)],
            [_("Survey response rate"), self._ems_number(self._ems_rate(len(answered), len(surveys)), '%'),
             f"{len(answered)} / {len(surveys)}"]]
        types = dict(Survey._fields['participant_type']._description_selection(self.env))
        by_type = answered.grouped('participant_type')
        by_host = [self._ems_stats_row(host.name or _("Not set"), group)
                   for host, group in answered.grouped('host_partner_id').items()]
        return {
            'selection': selection, 'by_type': [self._ems_stats_row(types[key], by_type[key]) for key in types if key in by_type],
            'by_host': sorted(by_host, key=lambda row: str(row[0])), 'funnel': self._ems_funnel(calls), 'surveys': surveys,
        }

    @api.model
    def _ems_stats_row(self, label, surveys):
        scores = surveys.mapped('score')
        return [label, self._ems_number(statistics.fmean(scores)), self._ems_number(statistics.median(scores)), len(scores)]

    def _ems_funnel(self, calls):
        """Each call's way from the applications to the mobilities done, in total and by cycle
        (the study of the applicant's group; staff have none)."""
        rows = []
        # The mobilities of every call in one search, not one per call.
        mobilities_by_call = self.env['ems.erasmus.mobility'].sudo().search(
            [('call_id', 'in', calls.ids)]).grouped('call_id')
        for call in calls.sorted(lambda call: (call.course_id.name or '', call.name or '')):
            applications = call.sudo().application_ids.filtered(
                lambda application: application.state not in NOT_APPLIED)
            mobilities = mobilities_by_call.get(call, self.env['ems.erasmus.mobility'].sudo())
            by_study = applications.grouped(lambda application: application.partner_id.main_group_id.study_id)
            groups = [(_("Total"), applications)]
            if call.audience == 'student' and len(by_study) > 1:
                groups += sorted(((study.acronym or study.name or _("Not set"), group)
                                  for study, group in by_study.items()), key=lambda item: str(item[0]))
            for label, group in groups:
                group_mobilities = mobilities.filtered(lambda mobility: mobility.application_id in group)
                rows.append([
                    call.name if label == _("Total") else '', label, len(group),
                    len(group.filtered(lambda application: application.state in ADMITTED)),
                    len(group.filtered(lambda application: application.state in SELECTED)),
                    len(group_mobilities.filtered(lambda mobility: mobility.state == 'done')),
                    # Cancelling a mobility also marks its application renounced: each person once.
                    len(group.filtered(lambda application: application.state == 'renounced')
                        | group_mobilities.filtered(lambda mobility: mobility.state == 'cancelled').application_id),
                ])
        return rows

    # --- the PDF ---------------------------------------------------------------------------------

    def _ems_report_values(self):
        """What the PDF shows: the screen's figures, the breakdown and the improvement actions of the
        selection, the filters and the generation date. No name of any participant."""
        self.ensure_one()
        figures = self._ems_course_figures()
        breakdown = self._ems_breakdown()
        filters = [(self._fields[name].get_description(self.env)['string'], self[name].display_name)
                   for name in FILTERS if name.endswith('_id') and self[name]]
        if self.participant_type:
            filters.append((_("Participant type"), dict(self._fields['participant_type']._description_selection(
                self.env))[self.participant_type]))
        states = dict(self.env['ems.quality.action']._fields['state']._description_selection(self.env))
        met = {None: '-', True: _("Met"), False: _("Not met")}
        return {
            'course': self.course_id.name,
            'indicators': [[card['name'], _("No data yet") if card['value'] is None else card['number'], card['target'],
                            met[card['met']], card['source']] for card in self._ems_cards(figures)],
            'evolution': self._ems_evolution_rows(figures), 'criterion_note': self._ems_criterion_note(figures),
            'filters': filters, 'headers': self._ems_headers(),
            'breakdown': [(title, name, breakdown[name]) for name, title in self._ems_breakdown_titles()],
            'actions': [(action.code or '', action.name, states.get(action.state, ''),
                         action.deadline_date and str(action.deadline_date) or '')
                        for action in breakdown['surveys'].improvement_action_id],
            'date': self.env['ems.datetime_utils'].get_local_datetime().strftime('%d/%m/%Y %H:%M'),
        }

    # --- rendering -------------------------------------------------------------------------------

    @api.model
    def _ems_number(self, value, unit='', digits=1):
        if value is None:
            return '-'
        # Half up, as people round (81.25 % is 81.3 %, not Python's 81.2).
        value = float_round(value, precision_digits=digits, rounding_method='HALF-UP')
        return f"{value:.{digits}f}{' ' + unit if unit else ''}".replace('.', ',')

    @api.model
    def _ems_table(self, header, rows):
        if not rows:
            return Markup('<p class="text-muted">{}</p>').format(_("No data yet."))
        head = Markup('').join(Markup('<th>{}</th>').format(cell) for cell in header)
        body = Markup('').join(
            Markup('<tr>{}</tr>').format(Markup('').join(Markup('<td>{}</td>').format(escape(cell)) for cell in row))
            for row in rows)
        return Markup('<div class="table-responsive"><table class="table table-sm o_ems_erasmus_quality_table">'
                      '<thead><tr>{}</tr></thead><tbody>{}</tbody></table></div>').format(head, body)
