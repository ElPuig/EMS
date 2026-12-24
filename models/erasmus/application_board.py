# -*- coding: utf-8 -*-
"""Issue #1065 - a call's applications as its tabs show them: whose turn each one is, its one line,
and the button that admits the ready ones. See docs/en/developers/erasmus/erasmus.md."""

from odoo import _, api, fields, models

from .application import TAB_ORDER


class EmsErasmusApplication(models.Model):
    _inherit = 'ems.erasmus.application'

    review_group = fields.Selection(string="Turn", compute='_compute_review_group', search='_search_review_group',
                                    selection=[('review', "To review"), ('waiting', "Waiting for the applicant"),
                                               ('ready', "Ready to admit")])
    review_summary = fields.Char(string="Summary", compute='_compute_review_summary')
    # The application's form (issue #1065): its second line, what comes now and its folded lines.
    header_line = fields.Char(string="Applicant's details", compute='_compute_header_line')
    now_title = fields.Char(string="What comes now", compute='_compute_now')
    now_text = fields.Char(string="What comes now, explained", compute='_compute_now')
    now_action = fields.Selection(string="What can be done now", compute='_compute_now',
                                  selection=[('admit', "Admit"), ('corrections', "Request corrections")])
    details_summary = fields.Char(string="Application details", compute='_compute_fold_summaries')
    conduct_summary = fields.Char(string="Conduct", compute='_compute_fold_summaries')

    @api.depends('state', 'call_id.state', 'call_id.has_admission_list', 'document_ids.review_state',
                 'document_ids.attachment_ids', 'document_ids.correction_requested', 'partner_id.active',
                 'partner_id.main_group_id', 'fewer_opportunities_check')
    def _compute_review_group(self):
        """The one definition of the three tabs, which never overlap. Drafts and decided ones are in
        none. To review: a document waits for the team, the corrections are still to be requested
        (after closing), or something else stops the admission that the applicant cannot solve.
        Waiting: returned or missing documents, the applicant's turn. Ready: nothing stops the bulk
        admission (`_ems_admit_blocker`)."""
        for application in self:
            group = False
            if application.state in ('submitted', 'subsanation'):
                if application.documents_to_review or application.can_request_subsanation \
                        and application._ems_documents_to_correct():
                    group = 'review'
                elif application.state == 'subsanation':
                    group = 'waiting'
                elif not application._ems_admit_blocker():
                    group = 'ready'
                else:
                    group = 'waiting' if application._ems_documents_to_correct() else 'review'
            application.review_group = group

    def _search_review_group(self, operator, value):
        values = value if isinstance(value, (list, tuple)) else [value]
        # Only those under review can be in a tab: the rest are never read.
        under_review = self.search([('state', 'in', ('submitted', 'subsanation'))])
        ids = under_review.filtered(lambda application: application.review_group in values).ids
        return [('id', 'not in' if operator in ('!=', 'not in') else 'in', ids)]

    @api.depends_context('lang')
    @api.depends('review_group', 'state', 'partner_id.main_group_id')
    def _compute_review_summary(self):
        states = dict(self._fields['state']._description_selection(self.env))
        for application in self:
            group = application.review_group
            if group == 'review' and application.documents_to_review:
                count = application.documents_to_review
                text = _("1 document to review") if count == 1 else _("%s documents to review", count)
            elif group == 'review' and application._ems_still_eligible():
                text = _("Corrections to request")
            elif group == 'review':
                text = _("No longer meets the requirements")
            elif group == 'waiting':
                count = len(application._ems_documents_to_correct())
                text = _("1 document to correct or hand in") if count == 1 else \
                    _("%s documents to correct or hand in", count) if count else states[application.state]
            elif group == 'ready':
                text = _("Ready to admit")
            else:
                text = states[application.state]
            code = application.audience == 'student' and application.partner_id.main_group_id.name
            application.review_summary = f"{code} · {text}" if code else text

    @api.depends_context('lang')
    @api.depends('audience', 'partner_id.main_group_id', 'modality_id', 'is_minor', 'call_id.name')
    def _compute_header_line(self):
        for application in self:
            if application.audience == 'student':
                who = ", ".join(filter(None, (application.partner_id.main_group_id.name,
                                              application.modality_id.name)))
                parts = [who, _("Under 18") if application.is_minor else False]
            else:
                parts = [application.call_id.name]
            application.header_line = " · ".join(filter(None, parts))

    @api.depends_context('lang', 'uid')
    @api.depends('state', 'review_group', 'documents_to_review', 'can_request_subsanation', 'audience')
    def _compute_now(self):
        """One sentence for what comes now and, at most, one action. Only whoever manages the
        applications is told what to do; anybody else reads the state."""
        states = dict(self._fields['state']._description_selection(self.env))
        can_manage = self._ems_can_manage()
        for application in self:
            title, text, action = states.get(application.state, ''), False, False
            group = can_manage and application.review_group
            count = application.documents_to_review
            if group == 'review' and count:
                title = _("Review 1 document") if count == 1 else _("Review %s documents", count)
                # Whether the validations are all it takes, or the applicant still owes something.
                if application.state == 'submitted' and not application._ems_documents_to_correct():
                    text = _("When it is valid, the application will be ready to admit.") if count == 1 \
                        else _("When they are valid, the application will be ready to admit.")
                else:
                    text = _("The applicant also has documents to correct or hand in.")
            elif group == 'review' and application.can_request_subsanation and application._ems_documents_to_correct():
                title, action = _("Request the corrections"), 'corrections'
                text = _("The call is closed: ask the applicant for the documents to correct or hand in.")
            elif group == 'review':
                title, text = _("Check the application"), application._ems_admit_blocker()
            elif group == 'waiting':
                title = _("Waiting for the applicant")
                pending = len(application._ems_documents_to_correct())
                if pending == 1:
                    text = _("1 document to correct or hand in.")
                elif pending:
                    text = _("%s documents to correct or hand in.", pending)
            elif group == 'ready':
                title, action = _("Ready to admit"), 'admit'
                text = _("Nothing stops its admission.")
            elif can_manage and application.state == 'admitted':
                text = _("Next: the interview and the scoring.") if application.audience == 'student' \
                    else _("Next: the scoring of the mobility plan.")
            application.now_title, application.now_text, application.now_action = title, text, action

    @api.depends_context('lang')
    @api.depends('image_consent', 'audience', 'course_strike_count')
    def _compute_fold_summaries(self):
        for application in self:
            application.details_summary = _("Image consent: yes") if application.image_consent \
                else _("Image consent: no")
            summary = False
            if application.audience == 'student':
                count = application.course_strike_count
                summary = _("No warnings this course") if not count else \
                    _("1 warning this course") if count == 1 else _("%s warnings this course", count)
            application.conduct_summary = summary

    @api.model
    def ems_review_board(self, call_id):
        """What the tabs of a call's applications show: the ids of each one, the total, and whether
        this user may admit the ready ones. Read with the user's own rights."""
        applications = self.search([('call_id', '=', call_id)])
        board = {group: [] for group in TAB_ORDER}
        for application in applications:
            if application.review_group:
                board[application.review_group].append(application.id)
        # "Ready" and "All" from the server: the web client's own words ("Preparat", "Tots") win there.
        return {**board, 'total': len(applications), 'ready_label': _("Ready"), 'all_label': _("All"),
                'can_admit': self._ems_can_manage(),
                'audience': self.env['ems.erasmus.call'].browse(call_id).audience}

    @api.model
    def ems_admit_ready(self, call_id):
        """The one button: the list's "Admit" on the ready ones, found again here (never the
        client's list)."""
        self._ems_check_manager()
        ready = self.search([('call_id', '=', call_id), ('review_group', '=', 'ready')])
        return ready.action_admit_bulk()
