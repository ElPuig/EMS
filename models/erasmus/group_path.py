# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date
from odoo.tools.misc import formatLang

from .economy import ECONOMY_READERS
from .grant import _secretary_users
from .group_mobility import FILE_STATES
from .payee import FIRST_PAYMENT_KINDS
from .steps import PATH_READERS
from .workflow import staff_wizard

# Who reads a group mobility's path: also its leader and accompanying teachers, whose steps are on it.
GROUP_PATH_READERS = f'{PATH_READERS},ems.group_erasmus_group_teacher'
# The leader's steps, also while they wait for a date (their role is then nobody's).
LEADER_STEPS = ('substitute', 'proposal', 'leave', 'back', 'programme', 'closure')
CLOSED_STATES = ('done', 'cancelled')


class EmsErasmusGroupParticipant(models.Model):
    """Issue #1002 - a participant who leaves the group after being paid gives it back, as whoever
    cancels an individual mobility."""
    _name = 'ems.erasmus.group.participant'
    _inherit = ['ems.erasmus.group.participant', 'ems.erasmus.refund', 'ems.erasmus.step.source']

    recovered_amount = fields.Monetary(string="Given back", readonly=True, copy=False, tracking=True,
                                       groups=ECONOMY_READERS,
                                       help="What they returned of what was transferred to them: it only goes up with "
                                            "each refund recorded.")

    def _ems_refund_depends(self):
        return super()._ems_refund_depends() + ['state', 'pocket_paid', 'group_mobility_id.state']

    def _ems_refund_owed(self):
        """Only who does not travel gives it back. While they take part, a share of the group's expenses
        that changes after a transfer (e.g. another participant leaves) asks nobody for anything."""
        leaves = self.state == 'withdrawn' or self.group_mobility_id.state == 'cancelled'
        return self.pocket_paid if leaves else 0.0

    def _ems_refund_link(self):
        return {'group_participant_id': self.id}

    def _ems_check_refund_role(self):
        self.group_mobility_id._ems_check_refund_role()


class EmsErasmusGroupMobility(models.Model):
    """Issue #1002 - a group mobility's path, with the steps mixin of the call's (#1000) and the
    individual mobility's: six blocks as the V13 prototype's "Lió · SMX2" (Inscripció, Selecció,
    Expedient, Pagament, Estada, Tornada). Each step belongs to a role (`role`): the Erasmus team, its
    coordinator, the leader teacher, the Secretary... Whoever holds it sees it as theirs, with its one
    button and a task in "Pendent"; everyone else sees who has it. See
    docs/en/developers/erasmus/group_mobility.md, "The path"."""
    _name = 'ems.erasmus.group.mobility'
    _inherit = ['ems.erasmus.group.mobility', 'ems.erasmus.steps.mixin', 'ems.erasmus.step.source',
                'ems.erasmus.path.documents']

    _ems_steps_manual_page = 'group-mobilities'

    # The mixin's fields, read by the group's teachers too.
    step_key = fields.Char(groups=GROUP_PATH_READERS)
    step_label = fields.Char(groups=GROUP_PATH_READERS)
    step_state = fields.Selection(groups=GROUP_PATH_READERS)
    step_text = fields.Char(groups=GROUP_PATH_READERS)
    step_deadline = fields.Datetime(groups=GROUP_PATH_READERS)
    step_action = fields.Char(groups=GROUP_PATH_READERS)
    steps_html = fields.Html(groups=GROUP_PATH_READERS)
    steps_rail_html = fields.Html(groups=GROUP_PATH_READERS)
    steps_card_html = fields.Html(groups=GROUP_PATH_READERS)

    path_eyebrow = fields.Char(string="Banner label", compute='_compute_path_banner')
    path_subtitle = fields.Char(string="Banner subtitle", compute='_compute_path_banner')
    # What the current step is about: who is on the ranking, each participant's documents or money.
    path_people_html = fields.Html(string="People of the step", compute='_compute_path_people_html', sanitize=False,
                                   groups=GROUP_PATH_READERS)
    # Issue #1065: under what comes now, the next steps of the reader and of the leader teacher; and what
    # the folded lines hold.
    turns_html = fields.Html(string="Next steps", compute='_compute_turns_html', sanitize=False, groups=GROUP_PATH_READERS)
    participants_summary = fields.Char(string="Participants in short", compute='_compute_path_summaries')
    money_summary = fields.Char(string="Money in short", compute='_compute_path_summaries')
    refund_pending = fields.Monetary(
        string="To give back", compute='_compute_refund_pending', compute_sudo=True,
        help="What participants who left after being paid still have to return.")

    @api.depends('project_id.kind', 'city', 'country_id', 'stay_start', 'stay_end', 'state')
    def _compute_path_banner(self):
        kinds = dict(self.env['ems.erasmus.project']._fields['kind']._description_selection(self.env))
        for mobility in self:
            start, end = mobility.stay_start, mobility.stay_end
            # The group's teachers do not read the projects: only the programme's name is shown.
            kind = kinds.get(mobility.sudo().project_id.kind, '')
            place = " · ".join(filter(None, [mobility.city, mobility.country_id.name]))
            dates = mobility._ems_date_range(start, end)
            mobility.path_eyebrow = _("%s · Group", kind)
            mobility.path_subtitle = " · ".join(filter(None, [place, dates])) or (
                _("Cancelled") if mobility.state == 'cancelled' else _("Destination pending"))

    @api.depends('state')
    def _compute_card_group(self):
        for record in self:
            record.card_group = 'finished' if record.state in CLOSED_STATES else 'active'

    @api.depends('participant_ids.refund_pending', 'recovered_amount')
    def _compute_refund_pending(self):
        """Minus what was written down for the whole group before each participant had their own."""
        for mobility in self:
            owed = sum(mobility.participant_ids.mapped('refund_pending')) - mobility.recovered_amount
            mobility.refund_pending = max(self.env.company.currency_id.round(owed), 0.0)

    # --- who does each step -------------------------------------------------------------------

    def _ems_path_roles(self):
        """{role: (how the others read it, whether the reader holds it)}. The superuser, who syncs the
        tasks, holds them all."""
        self.ensure_one()
        user, everyone = self.env.user, self.env.su
        mobility, role = self.sudo(), self._ems_role()
        is_team = role == 'team'
        admin = user.has_group('ems.group_academic_admin')
        leader = mobility.leader_id.user_id
        survey_user = mobility._ems_eu_survey_user()
        return {
            'team': (_("the Erasmus+ team"), is_team),
            'coordinator': (_("the Erasmus+ coordinator"),
                            everyone or admin or user.has_group('ems.group_erasmus_coordinator')),
            # With no user to be asked, the leader's steps are the team's.
            'leader': (_("the leader teacher"), everyone or (user == leader if leader else is_team)),
            'eu_survey': (_("the leader teacher") if survey_user == leader else ", ".join(survey_user.mapped('name')),
                          everyone or user in survey_user),
            'secretary': (_("the Secretary"), everyone or admin or user.has_group('ems.group_secretary')),
            # The Secretary sees the money arrive and gets the task; the team records it too.
            'refund': (_("the Secretary"), is_team or user.has_group('ems.group_secretary')),
        }

    def _ems_step_users(self, step):
        mobility = self.sudo()
        team = mobility._ems_team_users()
        if step['role'] == 'coordinator':
            return mobility._ems_coordinators()
        if step['role'] == 'leader':
            return mobility.leader_id.user_id or team
        if step['role'] == 'eu_survey':
            return mobility._ems_eu_survey_user()
        if step['role'] in ('secretary', 'refund'):
            return _secretary_users(self.env)
        if step['role'] == 'teachers_documents':
            return mobility._ems_teachers_to_hand_in().employee_id.user_id
        if step['role'] == 'teachers_accounts':
            return mobility._ems_without_account().employee_id.user_id
        return team

    def _ems_active_participants(self):
        return self.sudo().participant_ids.filtered(lambda participant: participant.state == 'active')

    def _ems_without_account(self):
        """Who receives pocket money and has given no bank account yet."""
        return self._ems_active_participants().filtered(
            lambda participant: participant._ems_payee_granted() and not participant._ems_payee_bank()[0])

    def _ems_teachers_to_hand_in(self):
        """The teachers with a document of the stage now still to hand in."""
        stage = self._ems_path_stage()
        return self._ems_active_participants().filtered(lambda participant: participant.role != 'student').filtered(
            lambda participant: participant.document_ids.filtered(
                lambda line: line.stage == stage and line.is_required and line.handled_by != 'team'
                and line.file_state in ('missing', 'needs_change') and line.todo_state != 'waiting_team'))

    # --- the path -----------------------------------------------------------------------------

    def _ems_steps_now(self):
        return self.env['ems.erasmus.call']._ems_now()

    def _ems_steps_can_act(self):
        # Each step says whose it is: whoever does not hold it reads it as waiting for who does.
        return True

    def _ems_step_blocks(self):
        cancelled = len(self) == 1 and self.state == 'cancelled'
        return [('enrolment', _("Enrolment")), ('selection', _("Selection")), ('record', _("Record")),
                ('payment', _("Payment")), ('stay', _("Mobility stay")),
                ('return', _("Refund") if cancelled else _("Return home"))]

    def _ems_steps_by_record(self):
        # Read as superuser, as the individual path: only counts and names whoever reads the group may
        # see. Whose step it is depends on the reader.
        mobilities = self.sudo()
        self._ems_prefetch_documents(mobilities.document_ids | mobilities.participant_ids.document_ids)
        mobilities.mapped('participant_ids.partner_id.bank_ids')
        mobilities.mapped('participant_ids.payment_ids')
        mobilities.mapped('participant_ids.satisfaction_ids')
        mobilities.mapped('invoice_ids')
        return {mobility: mobility.sudo()._ems_group_steps(
            mobility._ems_path_roles(), self.env.su, self.env.su or mobility._ems_can_read_ranking())
                for mobility in self}

    def _ems_group_steps(self, roles, everyone, ranking):
        """The steps of this group mobility, in the order of its process (see the developer doc).
        `roles`: who does each one and whether the reader does (_ems_path_roles); `everyone`: for the
        superuser, who syncs everybody's tasks; `ranking`: the reader sees the enrolments. An accompanying
        teacher does not: the steps about them name nobody."""
        self.ensure_one()
        state, today = self.state, self.env['ems.datetime_utils'].get_local_today()
        cancelled, opened = state == 'cancelled', state in (*FILE_STATES, 'done')
        started, back = state in ('stay', 'return', 'done'), state in ('return', 'done')
        steps = []

        def add(key, block, label, done, text, role='team', by=False, users=None, skip=False, **values):
            """`by`: somebody outside the staff's roles (the students, a date), or with `users` (the
            teachers among them) whoever is not one of those."""
            if by:
                role = role if users else False
                mine = bool(users) and (everyone or self.env.user in users)
            else:
                by, mine = roles[role]
            # A cancelled group keeps only what it did before, and what somebody has to give back.
            if cancelled and key != 'refund':
                skip = skip or not done or block in ('stay', 'return')
            steps.append(self._ems_step(key, block, label, done, text, skip=skip, role=role,
                                        by=False if mine else by, **values))

        self._ems_add_enrolment_steps(add)
        self._ems_add_selection_steps(add, opened, ranking)

        # Record: a free place first, then what has to be in it before leaving.
        registrations = self._ems_all_registrations()
        proposed = registrations.filtered(lambda registration: registration.substitution_state == 'proposed')
        replaced = registrations.filtered(lambda registration: registration.substitution_state == 'approved')
        reserve = self._ems_next_reserve()
        if opened and (reserve or proposed or replaced):
            add('substitute', 'record', _("Propose a substitute"), not reserve,
                _("A place is free: propose the next reserve, %s. The coordinator decides it.", reserve.partner_id.name)
                if ranking else _("A place is free: the next reserve is proposed and the coordinator decides it."),
                role='leader', parallel=bool(reserve), action='action_propose_substitution')
            add('substitution', 'record', _("Decide the substitution"), not proposed,
                _("The leader teacher proposes %(reserve)s in place of %(vacancy)s: approving it publishes the "
                  "resolution that corrects the list.", reserve=", ".join(proposed.partner_id.mapped('name')),
                  vacancy=", ".join(proposed.substitute_for_id.partner_id.mapped('name')) or _("a free place"))
                if ranking else _("A substitute is proposed for a free place: the coordinator decides it."),
                role='coordinator', skip=not (proposed or replaced), parallel=bool(proposed),
                action='action_ems_approve_substitution')
        add('destination', 'record', _("Confirm the destination"),
            opened and bool(self.host_partner_id and self.date_start and self.date_end),
            _("Write the host entity and the final dates of the stay: the commitment letters state them."),
            action='action_ems_confirm_destination')
        if opened:
            self._ems_add_document_steps(add, 'record', 'preparation')
        unsigned = self._ems_active_participants().filtered(
            lambda participant: participant.commitment_pending or participant.commitment_guardian_pending)
        students = self._ems_active_participants().filtered(lambda participant: participant.role == 'student')
        # Once the group has left no letter can be accepted any more: a date corrected then asks nobody.
        add('commitment', 'record', _("Commitment letters"), started or (opened and not unsigned),
            _("Each student accepts their letter on the portal, and the family of a minor too. Pending: %s.",
              ", ".join(unsigned.partner_id.mapped('name'))) if unsigned else
            _("Each student accepts their letter on the portal, and the family of a minor too."),
            count_text=opened and self._ems_progress(students - unsigned, students) or None,
            by=_("the students and their families"))

        self._ems_add_payment_steps(add, opened)

        # Stay.
        waits = self.date_start and today < self.date_start
        add('leave', 'stay', _("The group leaves"), started,
            _("The stay starts on %s: say so once the group has left.", format_date(self.env, self.date_start))
            if self.date_start else _("Say so once the group has left."), role='leader',
            by=waits and not started and _("the start of the stay"), deadline=self._ems_end_of_day(self.date_start),
            parallel=state == 'preparation' and not waits and bool(self.date_start), action='action_start_stay')
        lasts = self.date_end and today < self.date_end
        add('back', 'stay', _("Return of the group"), back,
            _("The teachers write down what happens in the follow-up. Once home, say that the group is back."),
            role='leader', by=lasts and not back and _("the end of the stay"),
            deadline=self._ems_end_of_day(self.date_end), parallel=state == 'stay' and not lasts,
            action='action_end_stay')

        self._ems_add_return_steps(add, back)
        return steps

    def _ems_add_enrolment_steps(self, add):
        missing = self._ems_setup_missing()
        add('setup', 'enrolment', _("Prepare the group"), self.state != 'draft',
            _("Still to fill in: %s.", ", ".join(missing)) if missing else
            _("Check the group and open the enrolment: the students of the eligible groups see it on the portal."),
            action='action_open_enrolment')
        add('enrol', 'enrolment', _("Students enrol"), self.state not in ('draft', 'enrolment'),
            _("The students enrol on the portal until the last day; EMS closes the enrolment by itself."),
            count_text=_("%(enrolled)s for %(places)s places", enrolled=self.registration_count,
                         places=self.student_places), deadline=self.enrolment_close, by=_("the students"))

    def _ems_add_selection_steps(self, add, opened, ranking):
        """The small selection inside the group: averages missing, situations to check, ties drawn, the
        leader's proposal, the provisional list, its claims and the approval."""
        enrolled = self._ems_all_registrations().filtered(lambda registration: registration.state == 'enrolled')
        ranked = self.state not in ('draft', 'enrolment')
        incidents = enrolled.filtered('grade_incident')
        if ranked and (incidents or enrolled.filtered('grade_manual')):
            add('grades', 'selection', _("Enter the averages missing"), opened or not incidents,
                _("These students have no grades in EMS: enter their average and where it comes from. %s.",
                  ", ".join(incidents.partner_id.mapped('name'))) if ranking else
                _("Some students have no grades in EMS: their average has to be entered."),
                action='action_view_registrations')
        declared = enrolled.filtered('fewer_opportunities')
        if ranked and declared:
            add('fewer_opportunities', 'selection', _("Check the fewer opportunities"), opened or not declared.filtered(
                lambda registration: registration.eligible and registration.fewer_opportunities_check == 'pending'),
                _("The Erasmus team accredits or not each situation declared: it counts for the order."),
                action='action_view_registrations')
        if self.needs_draw or self.draw_ids:
            add('draw', 'selection', _("Draw the ties"), opened or not self.needs_draw,
                _("Students with the same score: EMS draws their order and keeps the draw."), role='coordinator',
                action='action_draw_ties')
        add('proposal', 'selection', _("Send the proposal"), self.state == 'validation' or opened,
            _("The coordinator sent it back: %s. Review it and send it again.", (self.return_note or '').strip().rstrip('.'))
            if self.return_note and self.state == 'selection' else
            _("Review who is selected and who is a reserve, and send the proposal to the coordinator."),
            role='leader', action='action_submit_proposal')
        over = self.selected_count > self.student_places
        add('provisional', 'selection', _("Publish the provisional list"), opened or self.provisional_published,
            _("Choose until when the students can claim and publish the provisional list, or send the proposal back "
              "saying why."), role='coordinator', action='action_publish_provisional')
        claims = self.claim_ids
        to_answer = claims.filtered(lambda claim: claim.state == 'open')
        running = self.claims_deadline and self.claims_deadline > self._ems_steps_now()
        if to_answer and not opened:
            add('claims', 'selection', _("Answer the claims"), False,
                _("Answer each claim against the provisional list: the selection waits for them."),
                count_text=_("%s to answer", len(to_answer)), action='action_view_claims')
        else:
            add('claims', 'selection', _("Claims"), opened or (self.provisional_published and not running),
                _("The students can claim on the portal against the provisional list."),
                count_text=claims and str(len(claims)) or None, deadline=self.claims_deadline, by=_("the claims deadline"))
        add('approve', 'selection', _("Approve the selection"), opened,
            _("There are more students selected than places: move someone to reserve first.") if over else
            _("Approve it: the final list is published, each student gets their result and the files open."),
            role='coordinator', action='action_approve_selection')

    def _ems_add_payment_steps(self, add, opened):
        """What each participant receives and who transfers it. The amounts are the group's own: the
        grants minus, when the centre pays the journey, each one's share of its expenses."""
        participants = self._ems_active_participants()
        money = lambda amount: formatLang(self.env, amount, currency_obj=self.currency_id)
        no_grant = participants.filtered(lambda participant: not participant.grant_amount)
        add('grants', 'payment', _("Record the grants"), opened and not no_grant,
            _("Copy each participant's grant from the Beneficiary Module. Missing: %s.",
              ", ".join(no_grant.partner_id.mapped('name'))) if opened else
            _("Copy each participant's grant from the Beneficiary Module."),
            count_text=opened and self._ems_progress(participants - no_grant, participants) or None,
            action='action_view_grants')
        payments = participants.payment_ids
        first = payments.filtered(lambda payment: payment.kind in FIRST_PAYMENT_KINDS)
        centre_pays = self.travel_paid_by == 'centre'
        # Issue #1017: the Secretary is only asked to pay an invoice once the team has reviewed it.
        to_review = self.invoice_ids.filtered(lambda invoice: invoice.state == 'to_review')
        add('expenses', 'payment', _("Review the group's expenses") if to_review and not self.pocket_negative
            else _("Enter the group's expenses"),
            opened and not self.pocket_negative and not to_review and bool(self.invoice_ids or first),
            _("The share of the expenses is more than the grant of %s: check the amounts.", self.pocket_negative)
            if self.pocket_negative else
            _("Check %s and request the payment: the Secretary pays it.", ", ".join(to_review.mapped('name')))
            if to_review else
            _("Add the invoices the centre pays for the group (journey, accommodation): they are split among everyone."),
            skip=not centre_pays, count_text=self.expense_amount and money(self.expense_amount) or None,
            action='action_view_grants' if self.pocket_negative else 'action_review_invoices' if to_review
            else 'action_add_expense')
        to_ask = participants.filtered('can_request_prefinancing')
        no_account = self._ems_without_account() if opened else participants.browse()
        teachers = no_account.employee_id.user_id
        add('accounts', 'payment', _("Bank accounts"), opened and not no_account,
            _("Each student gives it on the portal, and each teacher here. Missing: %s.",
              ", ".join(no_account.partner_id.mapped('name'))) if no_account else
            _("Each student gives it on the portal, and each teacher here."),
            by=_("the participants"), role='teachers_accounts', users=teachers, parallel=bool(teachers),
            action=teachers and 'action_my_bank_account')
        add('pocket_money', 'payment', _("Request the pocket money"), opened and not no_grant and not to_ask,
            _("Ask the Secretary to transfer %s, what is left of the grants after the group's expenses.",
              money(sum(to_ask.mapped('pocket_amount')))) if centre_pays else
            _("Each participant pays their own journey: ask the Secretary to transfer them the whole grant, %s in all.",
              money(sum(to_ask.mapped('pocket_amount')))), action='action_request_pocket_money')
        records = [*first, *self.invoice_ids]
        paid = [record for record in records if record.state == 'paid']
        add('transfer', 'payment', _("The Secretary pays"), opened and bool(records) and not to_ask
            and len(paid) == len(records), _("The Secretary pays the group's expenses and transfers the pocket money."),
            count_text=records and self._ems_progress(paid, records) or None, by=_("the Secretary"))

    def _ems_add_return_steps(self, add, back):
        """Back home: the programme, the documents signed after the stay, the two surveys, what is left
        to pay or to give back, and the closure."""
        returning = self.state == 'return'
        answered = self.programme_execution and (
            self.programme_execution != 'changed' or bool((self.programme_changes or '').strip()))
        add('programme', 'return', _("Say how the programme went"), back and bool(answered),
            _("Was the programme carried out as planned? If not, write what changed."), role='leader',
            parallel=returning, action='action_ems_confirm_programme')
        if back:
            self._ems_add_document_steps(add, 'return', 'return')
        survey = {'deadline': self._ems_end_of_day(self.eu_survey_deadline), 'parallel': returning}
        if self.eu_survey_state == 'pending':
            add('eu_survey', 'return', _("Answer the EU Survey"), False,
                _("The European Commission's survey of the group: say it here once it is answered."),
                role='eu_survey', action='action_eu_survey_done', **survey)
        else:
            add('eu_survey', 'return', _("Validate the EU Survey"), self.eu_survey_state == 'validated',
                _("The EU Survey is answered: check it and validate it."), action='action_eu_survey_validate', **survey)
        participants = self._ems_active_participants()
        surveys = participants.satisfaction_ids
        closed = surveys.filtered(lambda survey: survey.state != 'pending')
        add('satisfaction', 'return', _("Satisfaction surveys"), back and bool(surveys) and closed == surveys
            and len(surveys) >= len(participants),
            _("Every student and every teacher answers the centre's survey, a different one from the EU Survey."),
            count_text=surveys and self._ems_progress(closed, participants) or None, by=_("the participants"))
        left = participants.filtered(lambda participant: participant.can_request_final and participant.currency_id.compare_amounts(
            participant.pocket_amount - participant.pocket_requested, 0) > 0)
        final = participants.payment_ids.filtered(lambda payment: payment.kind == 'final')
        add('final_pocket_money', 'return', _("Request the rest of the pocket money"), back and not left,
            _("Ask the Secretary to transfer what is left to each participant."),
            skip=not final and not left and self.prefinancing_percent >= 100,
            action='action_request_final_pocket_money')
        transferred = final.filtered(lambda payment: payment.state == 'paid')
        add('final_transfer', 'return', _("Transfer of the rest"), transferred == final,
            _("The Secretary transfers what is left of the pocket money."), skip=not final,
            count_text=self._ems_progress(transferred, final), by=_("the Secretary"))
        if self.refund_pending or any(self.participant_ids.mapped('recovered_amount')):
            pending = formatLang(self.env, self.refund_pending, currency_obj=self.currency_id)
            names = ", ".join(self.participant_ids.filtered('refund_pending').partner_id.mapped('name'))
            add('refund', 'return', _("Refund"), not self.refund_pending,
                _("%(names)s left after being paid and still has %(amount)s to give back: record each refund as it "
                  "arrives.", names=names, amount=pending), role='refund', parallel=bool(self.refund_pending),
                count_text=self.refund_pending and _("%s pending", pending) or None, action='action_open_refund_wizard')
        add('closure', 'return', _("Propose the closure"), self.state == 'done' or bool(self.closure_proposed_date),
            _("Everything of the group is done: say so and the Erasmus team closes it."), role='leader',
            action='action_propose_closure')
        add('close', 'return', _("Close the group"), self.state == 'done',
            _("Check the summary and close the group mobility: it stays as a record."), action='action_close')

    # --- shared with an individual mobility's path (path_shared.py) -----------------------------

    def _ems_path_lines(self):
        return self.document_ids | self.participant_ids.filtered(
            lambda participant: participant.state == 'active').document_ids

    def _ems_path_stage(self):
        return 'return' if self.state in ('return', 'done') else 'preparation'

    def _ems_check_reviewer(self):
        self._ems_check_role('team')

    def _ems_review_link(self):
        return {'group_mobility_id': self.id}

    @api.model
    def _ems_review_key(self, line):
        # By document, as the prototype's review: every grant agreement in a row.
        return line.sequence, line.call_document_id.id, line.id

    def _ems_hand_in_step(self, lines, names):
        teachers = self._ems_teachers_to_hand_in().employee_id.user_id
        return {'label': _("Documents of the participants"), 'by': _("the participants"), 'role': 'teachers_documents',
                'users': teachers, 'parallel': bool(teachers), 'action': teachers and 'action_open_my_file',
                'text': _("The students hand in their documents on the portal, and the teachers in their own file: "
                          "%s.", names)}

    # --- the next steps and the folded lines (issue #1065) ---------------------------------------

    @api.depends_context('uid', 'lang')
    def _compute_turns_html(self):
        """Two cards of at most three steps: what the reader will have to do, and what is up to the leader
        teacher (for the leader, to the Erasmus team), the last one done included."""
        for mobility, (steps, current) in self._ems_current_steps().items():
            leads = mobility._ems_path_roles()['leader'][1]
            shown = [step for step in steps if step['state'] != 'skip' and step['key'] != (current and current['key'])]
            pending = [step for step in shown if step['state'] != 'done']
            mine = [step for step in pending if not step['by'] or (leads and step['key'] in LEADER_STEPS)][:3]
            if not leads:
                others, who = LEADER_STEPS, mobility.sudo().leader_id.name
            elif mobility._ems_role() == 'leader':
                others, who = [step['key'] for step in steps if step['role'] in ('team', 'coordinator')], \
                    _("the Erasmus+ team")
            else:
                others, who = (), False
            theirs = [step for step in shown if step['key'] in others and step not in mine]
            done = [step for step in theirs if step['state'] == 'done'][-1:]
            theirs = (done + [step for step in theirs if step['state'] != 'done'])[:3] if pending else []
            cards = [('mine', _("Next, it will be your turn"), mine), ('others', _("In the hands of %s", who), theirs)]
            mobility.turns_html = Markup('').join(
                Markup("<section class='o_ems_group_turns' data-card='{}'><h2>{}</h2><ul>{}</ul></section>").format(
                    card, title, Markup('').join(
                        Markup("<li data-step='{}'><span>{}</span><small>{}</small></li>").format(
                            step['key'], step['label'], _("Done") if step['state'] == 'done' else '') for step in rows))
                for card, title, rows in cards if rows) or False

    @api.depends('participant_ids.state', 'participant_ids.role', 'participant_ids.grant_amount', 'participant_ids.pocket_paid')
    @api.depends_context('uid', 'lang')
    def _compute_path_summaries(self):
        for mobility in self:
            group = mobility.sudo()
            participants = group._ems_active_participants()
            students = len(participants.filtered(lambda participant: participant.role == 'student'))
            mobility.participants_summary = students and _(
                "%(students)s students and %(teachers)s teachers", students=students,
                teachers=len(participants) - students) or _("The students, once the selection is approved")
            # The money is read by whoever sees its block: the team and the leader.
            if mobility._ems_role() not in ('team', 'leader'):
                mobility.money_summary = False
            elif not group.grant_amount:
                mobility.money_summary = _("No grants yet")
            else:
                money = lambda amount: formatLang(self.env, amount, currency_obj=group.currency_id)
                mobility.money_summary = _("%(grants)s in grants, %(left)s still to transfer",
                                           grants=money(group.grant_amount), left=money(group.pocket_pending_total))

    # --- the card -----------------------------------------------------------------------------

    def _ems_can_read_ranking(self):
        """Not an accompanying teacher nor the Secretary (the enrolments' own access)."""
        return self._ems_role() in ('team', 'leader') or self.env.user.has_group('ems.group_head_of_studies')

    @api.depends_context('uid', 'lang')
    def _compute_path_people_html(self):
        """What the current step is about, one line per student or participant."""
        reads_money = self.env.user.has_groups(GROUP_PATH_READERS.replace('ems.group_head_of_studies,', ''))
        for mobility in self:
            key, group = mobility.step_key or '', mobility.sudo()
            if key in ('grades', 'fewer_opportunities', 'draw', 'proposal', 'provisional', 'claims', 'approve'):
                rows = group._ems_ranking_rows() if mobility._ems_can_read_ranking() else []
            elif key.startswith(('preparation_', 'return_')):
                rows = group._ems_document_rows()
            elif key in ('expenses', 'accounts', 'pocket_money', 'transfer', 'final_pocket_money', 'final_transfer'):
                rows = group._ems_money_rows() if reads_money else []
            else:
                rows = []
            mobility.path_people_html = mobility._ems_render_rows([(*row, False) for row in rows])

    def _ems_ranking_rows(self):
        results = dict(self.registration_ids._fields['result']._description_selection(self.env))
        rows = []
        for registration in self.registration_ids.filtered(lambda registration: registration.state == 'enrolled').sorted(
                lambda registration: (not registration.rank, registration.rank)):
            result = registration._ems_list_result()
            score = formatLang(self.env, registration._ems_ranking_score(), digits=2) if registration.has_average \
                else _("no average")
            name = f"{registration.rank}. {registration.partner_id.name}" if registration.rank else registration.partner_id.name
            rows.append((f"{name} · {score}", _("Tie") if registration.needs_draw else results.get(result) or _("Pending"),
                         'text-bg-warning' if registration.needs_draw or not result else
                         'text-bg-success' if result == 'selected' else 'text-bg-light border'))
        return rows

    def _ems_document_rows(self):
        """The shared documents and each participant's, with how many of the stage are not complete."""
        stage = self._ems_path_stage()
        rows = []
        for name, lines in [(_("Documents of the group"), self.document_ids)] + [
                (participant.partner_id.name, participant.document_ids) for participant in self._ems_active_participants()]:
            pending = lines._ems_pending(stage)
            lines = lines.filtered(lambda line: line.stage == stage and line.is_required)
            if lines:
                rows.append((name, _("Pending: %s", len(pending)) if pending else _("Complete"),
                             'text-bg-light border' if pending else 'text-bg-success', len(pending)))
        return [row[:3] for row in sorted(rows, key=lambda row: not row[3])]

    def _ems_money_rows(self):
        states = dict(self.participant_ids._fields['pocket_state']._description_selection(self.env))
        rows = []
        for participant in self._ems_active_participants():
            amount = formatLang(self.env, participant.pocket_amount, currency_obj=participant.currency_id)
            rows.append((f"{participant.partner_id.name} · {amount}", states[participant.pocket_state],
                         'text-bg-success' if participant.pocket_state == 'paid' else 'text-bg-light border'))
        return rows

    # --- the steps' buttons -------------------------------------------------------------------

    def action_ems_confirm_destination(self):
        """The card shows the fields, saving the form saves them; this says what is still missing."""
        self._ems_check_role('team')
        for mobility in self:
            missing = [label for field, label in (
                ('host_partner_id', _("the host entity")), ('date_start', _("the start")), ('date_end', _("the end")))
                if not mobility[field]]
            if missing:
                raise UserError(_("Fill in %s first.", ", ".join(missing)))

    def action_ems_confirm_programme(self):
        self._ems_check_role('team', 'leader')
        self._ems_check_programme_answered()

    def _ems_path_list(self, name, xmlid, model, domain, **context):
        """One of the group's lists, opened from its step (the form's own tabs are folded)."""
        return {'type': 'ir.actions.act_window', 'name': f"{name} - {self.name}", 'res_model': model,
                'view_mode': 'list', 'views': [(self.env.ref(xmlid).id, 'list')], 'domain': domain, 'context': context}

    def action_view_registrations(self):
        self.ensure_one()
        self._ems_check_role('team')
        return self._ems_path_list(_("Enrolments"), 'ems.view_erasmus_group_registration_path_list',
                                   'ems.erasmus.group.registration',
                                   [('group_mobility_id', '=', self.id), ('state', '=', 'enrolled')])

    def action_view_grants(self):
        self.ensure_one()
        self._ems_check_role('team')
        return self._ems_path_list(_("Grants"), 'ems.view_erasmus_group_participant_grant_list',
                                   'ems.erasmus.group.participant',
                                   [('group_mobility_id', '=', self.id), ('state', '=', 'active')])

    def action_view_claims(self):
        self.ensure_one()
        self._ems_check_role('team')
        return {'type': 'ir.actions.act_window', 'name': _("Claims - %s", self.name), 'res_model': 'ems.erasmus.claim',
                'view_mode': 'list,form', 'domain': [('group_mobility_id', '=', self.id)]}

    def action_review_invoices(self):
        self.ensure_one()
        self._ems_check_role('team')
        return self.env['ems.erasmus.invoice']._ems_open_to_review([('group_mobility_id', '=', self.id)])

    def action_add_expense(self):
        self.ensure_one()
        self._ems_check_role('team')
        return {'type': 'ir.actions.act_window', 'name': _("Group's expense"), 'res_model': 'ems.erasmus.invoice',
                'view_mode': 'form', 'target': 'new',
                'context': {'default_group_mobility_id': self.id, 'default_project_id': self.project_id.id}}

    def action_add_follow_up(self):
        self.ensure_one()
        self._ems_check_role('team', 'leader', 'companion')
        return {'type': 'ir.actions.act_window', 'name': _("Follow-up"), 'res_model': 'ems.erasmus.group.log',
                'view_mode': 'form', 'target': 'new', 'context': {'default_group_mobility_id': self.id}}

    def action_open_my_file(self):
        """A teacher's own file, with the documents they hand in."""
        self.ensure_one()
        participant = self.participant_ids.filtered(lambda participant: participant.employee_id.user_id == self.env.user)
        if not participant:
            raise UserError(_("You do not take part in %s as a teacher.", self.name))
        return {'type': 'ir.actions.act_window', 'name': _("My documents"), 'res_model': participant._name,
                'view_mode': 'form', 'res_id': participant.id}

    def _ems_proposed_substitutes(self):
        return self.registration_ids.filtered(lambda registration: registration.substitution_state == 'proposed')

    def action_ems_approve_substitution(self):
        self.ensure_one()
        self._ems_proposed_substitutes().action_approve_substitution()

    def action_ems_reject_substitution(self):
        self.ensure_one()
        self._ems_proposed_substitutes().action_reject_substitution()

    def _ems_check_refund_role(self):
        """The Secretary sees the money arrive; the Erasmus team records it too."""
        if not (self.env.su or self.env.user.has_group('ems.group_secretary')
                or self.env['ems.erasmus.application']._ems_can_manage()):
            raise AccessError(_("Only the Secretary or the Erasmus team records a refund."))

    def action_open_refund_wizard(self):
        """The first participant who owes something; the dialog offers the others."""
        self.ensure_one()
        self._ems_check_refund_role()
        owing = self.sudo().participant_ids.filtered('refund_pending')
        if not owing:
            raise UserError(_("Nobody of %s has anything to give back.", self.name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.refund.wizard', _("Record a refund"),
                            group_participant_id=owing[0].id, amount=owing[0].refund_pending)

    def action_close(self):
        for mobility in self.filtered('refund_pending'):
            raise UserError(_("%(name)s still has %(amount)s to get back: record the refund first.", name=mobility.name,
                              amount=formatLang(self.env, mobility.refund_pending, currency_obj=mobility.currency_id)))
        return super().action_close()

    # --- the tasks ----------------------------------------------------------------------------

    def _ems_ask_eu_survey_validation(self):
        """The path's own step asks for it."""

    def _ems_step_activities(self, key):
        """EMS already asks for these: the Secretary to pay, and the team to answer a claim."""
        activities = super()._ems_step_activities(key)
        mobility = self.sudo()
        if key in ('transfer', 'final_transfer'):
            return mobility.participant_ids.payment_ids.activity_ids | mobility.invoice_ids.filtered(
                lambda invoice: invoice.state == 'to_pay').activity_ids
        if key == 'expenses':
            return mobility.invoice_ids.filtered(lambda invoice: invoice.state == 'to_review').activity_ids
        if key == 'claims':
            return mobility.claim_ids.activity_ids
        return activities

    def _ems_sync_path_tasks(self):
        super()._ems_sync_path_tasks()
        self._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_group_step'))

    def _ems_step_owners(self):
        return [self]

    @api.model
    def _cron_group_path(self):
        """Issue #1002, hourly with the individual mobilities': what the dates change on each open
        group's path. Every other change syncs it at once (ems.erasmus.step.source). A cancelled group,
        or a closed one, counts while somebody has something to give back."""
        activity_type = self.env.ref('ems.mail_activity_erasmus_group_step')
        self.sudo().search([
            '|', '|', ('state', 'not in', CLOSED_STATES),
            '&', ('state', '=', 'cancelled'), ('participant_ids.payment_ids.state', '=', 'paid'),
            ('activity_ids.activity_type_id', '=', activity_type.id)])._ems_sync_path_tasks()
