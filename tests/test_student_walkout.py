import importlib.util
import os
from datetime import timedelta
from unittest.mock import patch

from dateutil.relativedelta import relativedelta
from lxml import etree
from markupsafe import escape

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import format_date, mute_logger

from .common import (ROLE_GROUP_XMLIDS, create_head_of_studies_branch, create_level_study_group,
                     create_role_employee,
                     create_role_user, mock_outgoing_email, next_student_id, shift_ems_clock)

PDF = b'%PDF-1.4 test union call'


def clear_holidays(cls):
    """No public holiday nor school break (removed inside the test's transaction, rolled back after
    it), so that the school-hour calendar is the same whenever the suite runs. A test adds its own
    with add_holiday()."""
    cls.env.cr.execute("DELETE FROM resource_calendar_leaves WHERE resource_id IS NULL")
    cls.env['resource.calendar.leaves'].invalidate_model()


def add_holiday(case, day):
    utils = case.env['ems.datetime_utils']
    start, end = (utils.datetime_to_odoo(utils.time_float_to_utc_datetime(day + timedelta(days=offset), 0.0))
                  for offset in (0, 1))
    case.env['resource.calendar.leaves'].sudo().create({'name': 'WLK holiday', 'date_from': start, 'date_to': end})


def create_walkout_fixtures(cls, prefix):
    """A 3rd-year group of an allowed level with a tutor below a Head of Studies, its delegate (an
    adult), its sub-delegate and a classmate (minors with a family), all three with portal access,
    and a student without it. The clock on a Monday at 10:00, no holidays and no group schedule
    (emails sent at once): a call opened now for next Monday votes until Tuesday 10:00 unless the
    delegate chooses otherwise (24 hours, the most), and joins until Thursday 00:00, 48 hours before
    the walkout, the weekend not counted. Its first walkout day is Friday. Fictitious data and addresses only (CLAUDE.md,
    "Email safety")."""
    clear_holidays(cls)
    cls.now = shift_ems_clock(cls, hour=10.0, weekdays=[0])
    cls.today = cls.now.date()
    cls.level, cls.study, cls.group = create_level_study_group(
        cls, prefix, level={'walkout_allowed': True}, group={'course': 3})
    cls.tutor = create_role_user(cls, 'tutor', f'test_walkout_tutor_{prefix.lower()}', name=f'{prefix} Tutor',
                                 email=f'tutor.{prefix.lower()}@example.com')
    cls.group.tutor_id = create_role_employee(cls, cls.tutor)
    create_head_of_studies_branch(cls, prefix, cls.group.tutor_id)
    cls.head_of_studies.email = f'hos.{prefix.lower()}@example.com'
    cls.env.company.write({'walkout_vote_min_hours': 1, 'walkout_vote_max_hours': 24, 'walkout_join_min_hours': 24,
                           'walkout_notice_hours': 48, 'walkout_hours_kind': 'real', 'walkout_count_from': 'email',
                           'walkout_count_days_off': False,
                           # Far enough for the tests that need weeks; its own test sets it.
                           'walkout_max_advance_days': 100})

    def student(name, age, portal=True, **vals):
        partner = cls.env['res.partner'].create({
            'name': f'{prefix} {name}', 'contact_type': 'student', 'main_group_id': cls.group.id,
            'birth_date': cls.today - relativedelta(years=age), 'student_id': next_student_id(),
            'student_email': f'{name.lower().replace(" ", ".")}.{prefix.lower()}@example.com', **vals,
        })
        if portal:
            cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': partner.name, 'login': f'test_walkout_{name.lower().replace(" ", "_")}_{prefix.lower()}',
                'password': f'test_walkout_{name.lower().replace(" ", "_")}_{prefix.lower()}',
                'partner_id': partner.id, 'lang': 'en_US',
                'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
            })
        return partner

    cls.delegate = student('Delegate', 19)
    cls.subdelegate = student('Subdelegate', 16)
    cls.classmate = student('Classmate', 16)
    cls.offline = student('Offline', 16, portal=False)
    cls.group.write({'delegate_id': cls.delegate.id, 'subdelegate_id': cls.subdelegate.id})
    cls.family = cls.env['res.partner'].create({
        'name': f'{prefix} Family', 'contact_type': 'family', 'email': f'family.{prefix.lower()}@example.com',
    })
    for child in (cls.subdelegate, cls.classmate):
        cls.env['res.partner.relation'].create({
            'left_partner_id': cls.family.id, 'type_id': cls.env.ref('ems.relation_type_mother').id,
            'right_partner_id': child.id,
        })
    # The family ratifies, on the portal, that a minor joins.
    cls.family_user = cls.env['res.users'].with_context(no_reset_password=True).create({
        'name': cls.family.name, 'login': f'test_walkout_family_{prefix.lower()}',
        'password': f'test_walkout_family_{prefix.lower()}', 'partner_id': cls.family.id, 'lang': 'en_US',
        'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
    })


def ratify(walkout, family, student, ratifies=True):
    """`family` ratifies (or refuses) on the portal that `student` joins `walkout`."""
    line = walkout.line_ids.filtered(lambda line: line.student_id == student)
    walkout._ems_portal_ratify(family, line, ratifies)


def open_walkout(cls, partner=None, days=7, files=None, **values):
    """Calls a walkout `days` from today (next Monday by default, the first day it can be for) as
    `partner` (the delegate by default)."""
    return cls.env['ems.student_walkout'].sudo()._ems_portal_open(partner or cls.delegate, {
        'walkout_date': cls.today + timedelta(days=days), 'notes': 'Union call', **values,
    }, files if files is not None else [('union_call.pdf', PDF)])


def reject_walkout(walkout, user, reason_xmlid='ems.student_walkout_rejection_document', details=False):
    """`user` aborts `walkout` (voting, joining) or does not validate it (closed, validated), from
    its wizard."""
    wizard = walkout.env['ems.student_walkout.reject.wizard'].with_user(user).with_context(
        active_id=walkout.id).create({'reason_id': walkout.env.ref(reason_xmlid).id, 'details': details})
    return wizard.action_reject()


def end_phase(walkout):
    """The current phase's end comes (moved to a second ago: the clock stays) and the cron runs."""
    field = 'vote_until' if walkout.state == 'voting' else 'join_until'
    walkout.sudo()[field] = fields.Datetime.now() - timedelta(seconds=1)
    walkout.env['ems.student_walkout']._cron_ems_walkout_deadlines()


@tagged('post_install', '-at_install')
class TestStudentWalkout(TransactionCase):
    """Issue #800: a student walkout called by the group's delegate with no review first, watched by
    the group's tutor (who may abort it), voted by the group, joined one by one and validated (or
    not) by the Head of Studies. Issue #839: the delegate chooses how long the group votes, between
    its least and most hours, the joining gets the rest (at least its own least) and ends when the Head
    of Studies must get the minute. See docs/en/developers/attendance/student_walkout.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_walkout_fixtures(cls, 'WLK')

    def _mails(self, records):
        return self.env['mail.mail'].sudo().search([('model', '=', records._name), ('res_id', 'in', records.ids)])

    def _tutor_mails(self, walkout):
        return self._mails(walkout).filtered(lambda mail: self.tutor.email in (mail.email_to or ''))

    def _family_mails(self, walkout):
        return self._mails(walkout.line_ids).filtered(lambda mail: self.family.email in (mail.email_to or ''))

    def _notices(self, walkout):
        return self.env['ems.info_notice'].sudo().search([('res_model', '=', walkout._name), ('res_id', '=', walkout.id)])

    def _vote(self, walkout, partner, group_vote='yes'):
        walkout._ems_portal_vote(partner, group_vote)

    def _join(self, walkout, partner, joins=True):
        walkout._ems_portal_join(partner, joins)

    def _supported(self, walkout):
        """Two of the three students with portal access vote yes: the third can no longer change it,
        so the vote ends at once and the joining opens."""
        self._vote(walkout, self.delegate, 'yes')
        self._vote(walkout, self.subdelegate, 'yes')
        self.assertEqual(walkout.state, 'joining')

    def _local(self, day_offset, hour):
        """Naive UTC of `hour` (company time) `day_offset` days from today."""
        utils = self.env['ems.datetime_utils']
        return utils.datetime_to_odoo(utils.time_float_to_utc_datetime(self.today + timedelta(days=day_offset), hour))

    def _calendar(self, now, groups=None):
        return self.env['ems.student_walkout']._ems_projected_calendar(groups or self.group, now)

    def _bounds(self, day_offset, now=None):
        """The whole calendar of a call proposed `now` for `day_offset` days from today."""
        return self.env['ems.student_walkout']._ems_request_calendar(
            self.group, self.today + timedelta(days=day_offset), now)

    def _end(self, calendar, day_offset):
        """When the joining of a call with `calendar` for `day_offset` days from today ends (False when
        too late)."""
        return self.env['ems.student_walkout']._ems_window_end(calendar, self.today + timedelta(days=day_offset))

    def _first_day(self, calendar):
        return self.env['ems.student_walkout']._ems_first_walkout_day(calendar)

    def _line(self, walkout, student):
        return walkout.line_ids.filtered(lambda line: line.student_id == student)

    # Calling

    def test_transferred_students_join_their_tutorship_group(self):
        """Issue #807: a student whose tutorship was transferred takes part in the walkouts of the
        group it was transferred to, not in their main group's."""
        other = self.env['ems.group'].create({
            'course': 2, 'acronym': 'T', 'level_id': self.level.id, 'study_id': self.study.id})
        incoming = self.env['res.partner'].create({
            'name': 'WLK Incoming', 'contact_type': 'student', 'main_group_id': other.id,
            'student_id': next_student_id(), 'birth_date': self.today - relativedelta(years=16)})
        incoming.sudo().transferred_group_id = self.group
        self.offline.sudo().transferred_group_id = other
        students = open_walkout(self).line_ids.student_id
        self.assertIn(incoming, students)
        self.assertNotIn(self.offline, students)

    def test_delegate_calls_the_vote_at_once(self):
        walkout = open_walkout(self)
        self.assertEqual(walkout.state, 'voting', "No review first: the group votes at once.")
        self.assertEqual(walkout.opener_id, self.delegate)
        self.assertEqual(walkout.line_ids.student_id,
                         self.delegate | self.subdelegate | self.classmate | self.offline)
        self.assertEqual(walkout.line_ids.filtered('has_portal').student_id,
                         self.delegate | self.subdelegate | self.classmate)
        self.assertEqual(walkout.attachment_ids.mapped('name'), ['union_call.pdf'])
        self.assertEqual(walkout.notice_hours, 48)
        # No group schedule: the email goes now, and the vote lasts 24 hours from it, the most.
        self.assertAlmostEqual(walkout.vote_start, fields.Datetime.now(), delta=timedelta(minutes=1))
        self.assertEqual(walkout.vote_until, walkout.vote_start + timedelta(hours=24))
        self.assertFalse(walkout.join_until)
        self.assertEqual(walkout.joining_deadline, self._local(3, 0.0))
        mails = self._mails(walkout.line_ids)
        self.assertEqual(len(mails), 3, "The group vote email, to each student with portal access.")
        self.assertNotIn(self.offline.student_email, ' '.join(mails.mapped('email_to')))
        self.assertTrue(self.classmate.sudo()._ems_walkout_portal_visible())
        # The tutor gets a copy at once, to abort it if needed; the Head of Studies nothing until
        # the minute.
        self.assertEqual(self._tutor_mails(walkout).mapped('email_to'), [self.tutor.email_formatted])
        self.assertNotIn(self.head_of_studies.email, ' '.join(self._mails(walkout).mapped('email_to')))
        self.assertFalse(self._notices(walkout))
        self.assertFalse(walkout.activity_ids)
        # The cron is woken up when the vote ends.
        cron = self.env.ref('ems.ir_cron_student_walkout_deadlines')
        self.assertTrue(self.env['ir.cron.trigger'].sudo().search([('cron_id', '=', cron.id),
                                                                   ('call_at', '=', walkout.vote_until)]))

    def test_name_in_the_centre_language(self):
        """The name is stored and names the minute: in the centre's date format, whoever opens it."""
        self.env.company.ems_lang = 'ca_ES'
        self.env = self.env(context=dict(self.env.context, lang='en_US'))  # e.g. an English portal user
        walkout = open_walkout(self)
        self.assertEqual(walkout.name, f"{self.group.name} - {walkout.walkout_date.strftime('%d/%m/%Y')}")

    def test_sub_delegate_may_call_but_not_a_classmate_or_a_family(self):
        self.assertTrue(open_walkout(self, self.subdelegate))
        for partner in (self.classmate, self.family):
            with self.assertRaises(UserError):
                open_walkout(self, partner, days=8)

    def test_level_and_course_allowlist(self):
        self.level.walkout_allowed = False
        with self.assertRaises(UserError):
            open_walkout(self)
        self.level.write({'walkout_allowed': True, 'walkout_course_from': 4})
        with self.assertRaises(UserError):
            open_walkout(self)
        self.level.write({'walkout_course_from': 1, 'walkout_course_to': 2})
        with self.assertRaises(UserError):
            open_walkout(self)
        self.level.write({'walkout_course_from': 3, 'walkout_course_to': 0})
        self.assertTrue(open_walkout(self))
        self.assertFalse(self.offline.sudo()._ems_walkout_portal_visible(),
                         "Somebody with no portal access never sees it.")

    def test_the_window_ends_when_the_notice_demands(self):
        """Opened on Monday at 10:00: the vote at least until 11:00, the joining at least 24 hours after
        it, and the minute 48 hours before the walkout: Thursday would end it on Tuesday 00:00, too soon;
        Friday ends it on Wednesday 00:00; the weekend does not count, so next Monday on Thursday 00:00."""
        calendar = self._calendar(self._local(0, 10.0))
        self.assertEqual((calendar['vote_start'], calendar['vote_min']), (self._local(0, 10.0), self._local(0, 11.0)))
        self.assertFalse(self._end(calendar, 3))
        self.assertEqual(self._end(calendar, 4), self._local(2, 0.0))
        self.assertEqual(self._end(calendar, 7), self._local(3, 0.0))
        self.assertEqual(self._first_day(calendar), self.today + timedelta(days=4))
        with self.assertRaisesRegex(UserError, 'too late'):
            open_walkout(self, days=3)
        with self.assertRaisesRegex(UserError, 'school day'):
            open_walkout(self, days=5)  # Saturday
        self.assertTrue(open_walkout(self, days=4))

    def test_school_hours_cross_a_break_longer_than_the_search_window(self):
        """A call shown or opened in July while the summer break runs past the first window of days
        read (hours / 24 * 3 + 60): the count goes on until the first school day instead of looping
        for ever."""
        Walkout = self.env['ems.student_walkout']
        start = fields.Datetime.now()
        break_end = fields.Date.to_date(start) + timedelta(days=120)

        def holiday_dates(_leaves, date_from, date_to):
            return {date_from + timedelta(days=n) for n in range((min(date_to, break_end) - date_from).days + 1)}

        with patch.object(type(self.env['resource.calendar.leaves']), '_ems_holiday_dates', holiday_dates):
            end = Walkout.ems_add_school_hours(start, 24)
        self.assertGreater(Walkout._ems_local_wall(end).date(), break_end)
        self.assertLess(Walkout._ems_local_wall(end).date(), break_end + timedelta(days=4))

    def test_a_walkout_in_three_days_fits_with_short_phases(self):
        """The developer's cases (issue #839): on a Monday at 18:00, a walkout on Thursday. With 48 hours
        of notice 6 hours are left: refused while joining needs 24, possible when it needs less. With 24
        hours of notice, 30 are left: the vote gets up to 6 and joining its 24, until Wednesday 00:00."""
        monday = self._local(0, 18.0)
        with self.assertRaisesRegex(UserError, 'too late'):
            self._bounds(3, monday)
        self.env.company.walkout_join_min_hours = 1
        calendar = self._bounds(3, monday)
        self.assertEqual((calendar['vote_min'], calendar['vote_default'], calendar['vote_max'], calendar['end']),
                         (self._local(0, 19.0), self._local(0, 21.0), self._local(0, 23.0), self._local(1, 0.0)),
                         "By default, half of the time available.")
        self.env.company.write({'walkout_join_min_hours': 24, 'walkout_notice_hours': 24})
        calendar = self._bounds(3, monday)
        self.assertEqual((calendar['vote_default'], calendar['vote_max'], calendar['end']),
                         (self._local(1, 0.0), self._local(1, 0.0), self._local(2, 0.0)),
                         "Half would leave the joining less than its least.")
        self.env.company.walkout_join_min_hours = 1
        calendar = self._bounds(3, monday)
        self.assertEqual((calendar['vote_default'], calendar['vote_max']), (self._local(1, 9.0), self._local(1, 18.0)))
        # Far ahead, the vote stops at its most, and so does its default.
        calendar = self._bounds(14, monday)
        self.assertEqual((calendar['vote_default'], calendar['vote_max']), (self._local(1, 18.0),) * 2)

    def test_the_boundary_is_exact_and_the_refusal_says_until_when(self):
        """For Friday, the latest proposal with an hour to vote and 24 to join is Monday at 23:00. A minute
        later it is too late, and the message says until when it could have been proposed and the first day
        still possible."""
        Walkout = self.env['ems.student_walkout']
        last = self._bounds(4, self._local(0, 23.0))
        self.assertEqual((last['vote_min'], last['vote_max'], last['end']),
                         (self._local(1, 0.0), self._local(1, 0.0), self._local(2, 0.0)))
        with self.assertRaises(UserError) as refused:
            self._bounds(4, self._local(0, 23.0) + timedelta(minutes=1))
        message = str(refused.exception)
        self.assertIn(f'could have been proposed until {Walkout.format_local_datetime(self._local(0, 23.0))}', message)
        self.assertIn('at the earliest', message)

    def test_the_delegate_chooses_how_long_the_group_votes(self):
        """Issue #839: the most by default when there is time; as chosen within the limits; kept within
        them otherwise. For Friday the joining ends on Wednesday 00:00, so the vote can last until Tuesday
        00:00 only."""
        default = open_walkout(self)
        self.assertEqual(default.vote_until, default.vote_start + timedelta(hours=24))
        chosen = open_walkout(self, days=8, vote_until=self._local(0, 18.0))
        self.assertEqual(chosen.vote_until, self._local(0, 18.0))
        early = open_walkout(self, days=9, vote_until=self._local(0, 10.5))
        self.assertEqual(early.vote_until, early.vote_start + timedelta(hours=1), "Never below its least.")
        late = open_walkout(self, days=10, vote_until=self._local(20, 0.0))
        self.assertEqual(late.vote_until, late.vote_start + timedelta(hours=24), "Never above its most.")
        short = open_walkout(self, days=4, vote_until=self._local(20, 0.0))
        self.assertEqual(short.vote_until, self._local(1, 0.0), "On the whole minute.")
        self.assertGreaterEqual(short.ems_school_hours_between(short.vote_until, short.joining_deadline), 24,
                                "Joining keeps its least.")

    def test_a_vote_that_ends_early_gives_the_joining_more_time(self):
        walkout = open_walkout(self)
        deadline = walkout.joining_deadline
        self.assertEqual(deadline, self._local(3, 0.0))
        self._supported(walkout)  # decided now: the joining starts now
        self.assertAlmostEqual(walkout.join_start, fields.Datetime.now(), delta=timedelta(minutes=1))
        self.assertEqual((walkout.join_until, walkout.joining_deadline), (deadline, deadline))
        cron = self.env.ref('ems.ir_cron_student_walkout_deadlines')
        self.assertTrue(self.env['ir.cron.trigger'].sudo().search([('cron_id', '=', cron.id),
                                                                   ('call_at', '=', deadline)]))

    def test_a_vote_ended_too_late_still_leaves_a_moment_to_join(self):
        """Only a safety net, the cron very late: no time is left before the notice."""
        walkout = open_walkout(self)
        walkout.sudo().notice_hours = 1000
        self._supported(walkout)
        self.assertAlmostEqual(walkout.join_until, walkout.join_start + timedelta(minutes=5),
                               delta=timedelta(minutes=1))

    def test_weekends_and_holidays_do_not_count(self):
        # Friday 13:00: the vote at least until 14:00; for the Monday after next, joining ends on Thursday.
        friday = self._calendar(self._local(4, 13.0))
        self.assertEqual((friday['vote_min'], self._end(friday, 14)), (self._local(4, 14.0), self._local(10, 0.0)))
        # A public holiday on Tuesday: Monday 10:00 plus 24 hours of joining is Wednesday.
        add_holiday(self, self.today + timedelta(days=1))
        calendar = self._calendar(self._local(0, 10.0))
        with self.assertRaisesRegex(UserError, 'school day'):
            self.env['ems.student_walkout']._ems_request_calendar(self.group, self.today + timedelta(days=1))
        self.assertEqual(self._first_day(calendar), self.today + timedelta(days=7))

    def test_the_phases_are_counted_like_the_notice(self):
        """A vote of 24 hours proposed on Friday at 14:00: over the weekend only when the days off count."""
        self.env.company.walkout_vote_min_hours = 24
        for rule, end in (({}, self._local(7, 14.0)),
                          ({'count_days_off': True, 'count_from': 'proposal'}, self._local(5, 14.0)),
                          ({'hours_kind': 'school'}, self._local(7, 14.0))):  # no timetable: its school days
            with self.subTest(rule=rule):
                self._rule(**rule)
                self.assertEqual(self._calendar(self._local(4, 14.0))['vote_min'], end)

    def test_a_walkout_is_proposed_at_most_some_school_days_ahead(self):
        """Issue #839: on a Monday, 10 school days ahead reach the Monday two weeks later. Holidays and
        weekends never use up the advance, and the refusal says from when the day can be proposed."""
        self.env.company.walkout_max_advance_days = 10
        Walkout = self.env['ems.student_walkout']
        calendar = self._calendar(fields.Datetime.now())
        self.assertEqual(Walkout._ems_last_walkout_day(calendar), self.today + timedelta(days=14))
        self.assertTrue(self._bounds(14))
        with self.assertRaises(UserError) as refused:
            open_walkout(self, days=15)
        message = str(refused.exception)
        self.assertIn('at most 10 school days ahead', message)
        self.assertIn(format_date(self.env, self.today + timedelta(days=1)), message)
        add_holiday(self, self.today + timedelta(days=1))
        self.assertTrue(open_walkout(self, days=15))
        # No day within the advance at all: the refusal promises none.
        self.env.company.write({'walkout_max_advance_days': 1, 'walkout_notice_hours': 200})
        with self.assertRaisesRegex(UserError, 'too late') as refused:
            self._bounds(2)
        self.assertNotIn('at the earliest', str(refused.exception))
        with self.assertRaises(Exception):
            self.env.company.walkout_max_advance_days = 0

    def test_calendar_follows_the_settings(self):
        self.env.company.write({'walkout_vote_min_hours': 2, 'walkout_vote_max_hours': 12, 'walkout_notice_hours': 72})
        calendar = self._bounds(14, self._local(0, 10.0))
        self.assertEqual((calendar['vote_min'], calendar['vote_default'], calendar['end']),
                         (self._local(0, 12.0), self._local(0, 22.0), self._local(9, 0.0)))
        walkout = open_walkout(self, days=14)
        self.assertEqual((walkout.vote_until - walkout.vote_start, walkout.notice_hours), (timedelta(hours=12), 72))
        self.env.company.write({'walkout_vote_max_hours': 48, 'walkout_notice_hours': 24})
        self._supported(walkout)
        self.assertEqual(walkout.join_until, self._local(9, 0.0), "A call keeps the notice it was opened with.")
        for values in ({'walkout_vote_min_hours': 0}, {'walkout_join_min_hours': 0},
                       {'walkout_vote_min_hours': 5, 'walkout_vote_max_hours': 4}):
            with self.assertRaises(Exception):
                self.env.company.write(values)

    def test_the_slider_goes_from_the_least_to_the_most_the_vote_lasts(self):
        Walkout = self.env['ems.student_walkout']
        slider = Walkout._ems_portal_slider(self.group, self.today + timedelta(days=7))
        # From Monday 10:00 to Thursday 00:00, 62 hours; the vote from 1 to 24 of them.
        self.assertEqual((slider['total'], slider['notice_hours']), (62, 48))
        self.assertEqual((slider['max_reason'], slider['join_min_hours']), ('vote', 24))
        positions = slider['positions']
        self.assertEqual([position['hours'] for position in positions], list(range(1, 25)))
        self.assertEqual(slider['default'], 23)
        values = [fields.Datetime.to_datetime(position['value']) for position in positions]
        self.assertAlmostEqual(values[0], self._local(0, 11.0), delta=timedelta(minutes=1))
        self.assertAlmostEqual(values[-1], self._local(1, 10.0), delta=timedelta(minutes=1))
        self.assertEqual((positions[0]['join_hours'], positions[-1]['join_hours']), (61, 38))
        self.assertEqual(slider['join_until'], Walkout.format_local_datetime(self._local(3, 0.0)))
        # Friday: the vote stops where joining would get less than its 24 hours.
        friday = Walkout._ems_portal_slider(self.group, self.today + timedelta(days=4))
        self.assertEqual((friday['positions'][-1]['hours'], friday['max_reason']), (14, 'join'))
        self.env.company.walkout_vote_max_hours = 1000
        far = Walkout._ems_portal_slider(self.group, self.today + timedelta(days=98))
        self.assertLessEqual(len(far['positions']), 203)
        self.assertEqual(far['positions'][far['default']]['hours'], round(far['total'] / 2))
        with self.assertRaisesRegex(UserError, 'too late'):
            Walkout._ems_portal_slider(self.group, self.today + timedelta(days=1))

    def test_the_phase_hours_of_an_upgraded_installation_become_the_limits(self):
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'migrations', '18.0.0.54.0', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_post_migrate_18_0_0_53_0', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE res_company ADD COLUMN IF NOT EXISTS walkout_phase_hours integer")
        self.env.cr.execute("UPDATE res_company SET walkout_phase_hours = 48")
        migration._walkout_phase_hours_to_limits(self.env.cr)
        self.env.invalidate_all()
        company = self.env.company
        self.assertEqual((company.walkout_vote_min_hours, company.walkout_vote_max_hours, company.walkout_join_min_hours),
                         (1, 48, 48))

    def test_a_supporting_document_is_required(self):
        """Issue #844: any document (a union's call, the group's assembly minute...), but always one."""
        with self.assertRaises(UserError):
            open_walkout(self, files=[])
        walkout = open_walkout(self, files=[('assembly_minute.pdf', PDF)])
        self.assertEqual(walkout.attachment_ids.mapped('name'), ['assembly_minute.pdf'])

    def test_reason_is_required(self):
        for empty in ('', '   ', False):
            with self.assertRaises(UserError):
                open_walkout(self, notes=empty)

    def test_one_call_per_group_and_day(self):
        walkout = open_walkout(self)
        with self.assertRaises(UserError):
            open_walkout(self, self.subdelegate)
        # Issue #827: the sub-delegate cancels the delegate's proposal; both managers keep seeing it.
        walkout._ems_portal_cancel(self.subdelegate)
        self.assertEqual(walkout.state, 'cancelled')
        self.assertIn(walkout, self.delegate.sudo()._ems_walkout_calls())
        self.assertIn(walkout, self.subdelegate.sudo()._ems_walkout_calls())
        self.assertFalse(self.classmate.sudo()._ems_walkout_calls(), "A cancelled call stays its managers'.")
        self.assertTrue(open_walkout(self, self.subdelegate))

    def test_the_database_keeps_one_call_per_group_and_day(self):
        """Issue #827: the delegate and the sub-delegate proposing the same day at the same moment
        both pass the check (neither transaction sees the other's proposal); the unique index refuses
        the second one with the same message."""
        walkout = open_walkout(self)
        model = type(self.env['ems.student_walkout'])
        with patch.object(model, 'search_count', return_value=0), mute_logger('odoo.sql_db'), \
                self.assertRaises(UserError) as refused:
            open_walkout(self, self.subdelegate)
        self.assertIn('already has a student walkout proposal', str(refused.exception))
        self.assertEqual(self.env['ems.student_walkout'].search([('group_id', '=', self.group.id)]), walkout)

    def test_split_group_halves_sharing_the_delegate_vote_together(self):
        half = self.group.copy({'acronym': 'B'})
        half.write({'delegate_id': self.delegate.id, 'subdelegate_id': self.subdelegate.id})
        self.group.joinable_group_ids = half
        other = self.env['res.partner'].create({
            'name': 'WLK Other Half', 'contact_type': 'student', 'main_group_id': half.id,
            'student_id': next_student_id(),
        })
        walkout = open_walkout(self)
        self.assertEqual(walkout.group_ids, self.group | half)
        self.assertIn(other, walkout.line_ids.student_id)

    def test_split_group_halves_with_different_schedules(self):
        """The latest half's class decides when an email reaches the group (and the tutor's copy waits
        for it too); with school hours, the union of both halves' class time counts."""
        half = self.group.copy({'acronym': 'B'})
        half.write({'delegate_id': self.delegate.id, 'subdelegate_id': self.subdelegate.id})
        self.group.joinable_group_ids = half
        self._schedule(15.0, 16.0)
        calendar = self.env['resource.calendar'].create({'name': 'WLK schedule B', 'attendance_ids': [(5, 0, 0)]})
        self.env['resource.calendar.attendance'].create([{
            'name': f'WLK B {day}', 'calendar_id': calendar.id, 'dayofweek': str(day), 'hour_from': 17.0,
            'hour_to': 18.0, 'group_ids': [(6, 0, half.ids)],
        } for day in range(5)])
        # The vote from 17:00; an hour later, the joining email only reaches both halves on Tuesday at 17:00:
        # 24 hours from then, Friday is too soon.
        self.assertFalse(self._end(self._calendar(self._local(0, 10.0), self.group | half), 4))
        walkout = open_walkout(self, days=8)
        self.assertEqual((walkout.vote_start, walkout.vote_until), (self._local(0, 17.0), self._local(1, 17.0)))
        self.assertEqual(set(self._mails(walkout).mapped('scheduled_date')), {self._local(0, 17.0)},
                         "The tutor's copy waits for the group too.")
        # School hours: the notice counts 15:00 to 18:00 each day.
        self._rule(hours_kind='school', walkout_join_min_hours=3)
        calendar = self._calendar(self._local(0, 10.0), self.group | half)
        self.assertEqual((calendar['vote_start'], calendar['vote_min']), (self._local(0, 17.0), self._local(0, 18.0)))
        self.assertEqual(self._end(calendar, 28), self._local(3, 18.0))

    # Aborting

    def test_a_rejected_call_frees_the_day_for_the_group(self):
        # Aborted by the tutor while voting, and not validated by the Head of Studies once closed.
        walkout = open_walkout(self)
        reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_other', "A dockers' strike")
        self.assertEqual(walkout.state, 'rejected')
        again = open_walkout(self, self.subdelegate)
        self.assertTrue(again)
        self._supported(again)
        self._join(again, self.delegate)
        end_phase(again)
        self.assertEqual(again.state, 'closed')
        reject_walkout(again, self.head_of_studies, 'ems.student_walkout_rejection_other', "Not a real call")
        self.assertEqual((again.state, again.rejected_from_state), ('rejected', 'closed'))
        self.assertTrue(open_walkout(self, self.delegate))

    def test_the_tutor_chain_may_abort_it_with_a_reason(self):
        walkout = open_walkout(self)
        for user in (self.tutor, self.department_chief, self.head_of_studies):
            self.assertTrue(walkout.with_user(user).can_abort, user.name)
        for user in (self.other_department_chief, self.other_head_of_studies):
            with self.assertRaises(Exception):  # outside the chain: they cannot even read it
                reject_walkout(walkout, user)
        with self.assertRaises(UserError):
            reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_other')  # no details
        reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_other', "A dockers' strike")
        self.assertEqual((walkout.state, walkout.rejected_by_id, walkout.rejected_from_state),
                         ('rejected', self.tutor, 'voting'))
        self.assertTrue(self.classmate.sudo()._ems_walkout_portal_visible(), "The group sees why on the portal.")
        # The Head of Studies is told of every aborted call, in the daily summary.
        notice = self._notices(walkout)
        self.assertEqual(notice.user_id, self.head_of_studies)
        self.assertIn("A dockers", str(notice.body))

    def test_the_system_administrator_is_at_the_top(self):
        """Above Direction, outside the hierarchy: may abort a call and validate another."""
        admin = create_role_user(self, 'settings_admin', 'test_walkout_sysadmin_wlk', name='WLK System Administrator')
        walkout = open_walkout(self)
        self.assertTrue(walkout.with_user(admin).can_abort)
        reject_walkout(walkout, admin, 'ems.student_walkout_rejection_region')
        self.assertEqual((walkout.state, walkout.rejected_by_id), ('rejected', admin))
        closed = open_walkout(self, days=8)
        self._supported(closed)
        self._join(closed, self.delegate)
        end_phase(closed)
        closed.with_user(admin).action_validate()
        self.assertEqual(closed.state, 'validated')
        reject_walkout(closed, admin, 'ems.student_walkout_rejection_document')  # undoes the validation
        self.assertEqual((closed.state, closed.rejected_from_state), ('rejected', 'validated'))

    def test_co_tutors_of_a_split_group(self):
        half = self.group.copy({'acronym': 'B'})
        co_tutor = create_role_user(self, 'tutor', 'test_walkout_cotutor_wlk', name='WLK Co-tutor',
                                    email='cotutor.wlk@example.com')
        half.write({'delegate_id': self.delegate.id, 'subdelegate_id': self.subdelegate.id,
                    'tutor_id': create_role_employee(self, co_tutor).id})
        self.group.joinable_group_ids = half
        walkout = open_walkout(self)
        recipients = ' '.join(self._mails(walkout).mapped('email_to'))
        self.assertIn(self.tutor.email, recipients)
        self.assertIn(co_tutor.email, recipients)
        self.assertTrue(walkout.with_user(co_tutor).can_abort)

    def test_a_group_with_no_tutor_goes_to_every_head_of_studies(self):
        self.group.tutor_id = False
        walkout = open_walkout(self)
        recipients = ' '.join(self._mails(walkout).mapped('email_to'))
        self.assertIn(self.head_of_studies.email, recipients)
        for user in (self.head_of_studies, self.other_head_of_studies):
            walkout.with_user(user).check_access('read')
            self.assertTrue(walkout.with_user(user).can_abort, user.name)
        self.assertFalse(walkout.with_user(self.tutor).can_abort)

    # Group vote

    def test_group_vote_is_anonymous_and_counted_once(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.classmate, 'yes')
        with self.assertRaises(UserError):
            self._vote(walkout, self.classmate, 'no')
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        self.assertTrue(line.voted)
        self.assertEqual((walkout.group_yes_count, walkout.group_no_count), (1, 0))
        self.assertFalse({'group_vote', 'vote'} & set(line._fields), "The line never keeps the group vote.")
        with self.assertRaises(UserError):
            self._join(walkout, self.classmate)  # joining comes after the group vote

    def test_only_students_with_portal_access_of_the_group_vote(self):
        walkout = open_walkout(self)
        with self.assertRaises(UserError):
            self._vote(walkout, self.offline)
        with self.assertRaises(UserError):
            self._vote(walkout, self.family)

    # Issue #830: a student without portal access at the proposal does not vote, but joins.

    def _give_portal_access(self, student):
        """`student` gets portal access the way the centre gives it (the portal wizard), which also
        sends the invitation email."""
        student.email = student.student_email
        wizard = self.env['portal.wizard'].with_context(active_ids=student.ids).create({})
        wizard.user_ids.filtered(lambda user: user.partner_id == student).action_grant_access()
        self.assertTrue(student.user_ids.filtered('share'))

    def _join_mails_to(self, walkout, student):
        """The emails of `student`'s line: with no access at the proposal they got no vote email, so
        these can only be the joining ones."""
        line = walkout.line_ids.filtered(lambda line: line.student_id == student)
        return self._mails(line).filtered(lambda mail: student.student_email in (mail.email_to or ''))

    def test_access_granted_after_the_proposal_joins_but_does_not_vote(self):
        walkout = open_walkout(self)
        self._give_portal_access(self.offline)
        with self.assertRaises(UserError):
            self._vote(walkout, self.offline)  # the vote's electorate is the one of the proposal
        self.assertTrue(self.offline._ems_walkout_portal_visible())
        self.assertNotIn(walkout, self.offline._ems_walkout_pending_votes())
        self._supported(walkout)
        self.assertEqual(walkout.voter_count, 3, "Getting access later never changes the vote's count.")
        self.assertIn(walkout, self.offline._ems_walkout_pending_votes(), "The portal tells them to answer.")
        self.assertTrue(self._join_mails_to(walkout, self.offline), "Joining opened: they are told too.")
        self._join(walkout, self.offline)
        self.assertIn(self.offline, walkout.joining_student_ids)
        self.assertNotIn(walkout, self.offline._ems_walkout_pending_votes())

    def test_access_granted_while_joining_sends_the_joining_email(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self.assertFalse(self._join_mails_to(walkout, self.offline), "No access: no email.")
        self._give_portal_access(self.offline)
        self.assertEqual(len(self._join_mails_to(walkout, self.offline)), 1, "Told at once that they can join.")
        self._join(walkout, self.offline, False)
        self.assertFalse(walkout.joining_student_ids & self.offline)
        # Access given again after answering, or for a call no longer joining: nothing more.
        self.offline.user_ids.action_archive()
        self._give_portal_access(self.offline)
        self.assertEqual(len(self._join_mails_to(walkout, self.offline)), 1)

    def test_vote_ends_early_once_everybody_voted(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.delegate, 'yes')
        self._vote(walkout, self.subdelegate, 'no')
        self.assertEqual(walkout.state, 'voting', "The last vote still decides it.")
        before = self._mails(walkout.line_ids)
        self._vote(walkout, self.classmate, 'yes')
        self.assertEqual(walkout.state, 'joining', "Everybody voted and more said yes: joining opens at once.")
        joining_mails = self._mails(walkout.line_ids) - before
        self.assertEqual(len(joining_mails), 3, "Each student is told the result and that they can join.")
        self.assertAlmostEqual(walkout.join_start, fields.Datetime.now(), delta=timedelta(minutes=1))
        self.assertEqual(walkout.join_until, self._local(3, 0.0), "All the time left is for joining.")

    def test_vote_ends_early_once_the_result_is_decided(self):
        """Two yes out of three: the last vote can no longer change it. Two no (or a tie at best):
        the group cannot support it."""
        walkout = open_walkout(self)
        self._supported(walkout)
        self.assertEqual(walkout.voted_count, 2)
        other = open_walkout(self, days=8)
        self._vote(other, self.delegate, 'abstain')
        self.assertEqual(other.state, 'voting', "1 abstention: two votes could still say yes.")
        self._vote(other, self.subdelegate, 'no')
        self.assertEqual(other.state, 'closed', "The last yes would only tie: not supported.")
        self.assertFalse(other.group_supports)
        self.assertTrue(other.pdf_attachment_id)

    def test_the_group_vote_result_is_pending_until_the_vote_ends(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.delegate, 'yes')
        self.assertTrue(walkout.group_supports, "One yes against no one: the count alone says so already.")
        self.assertEqual(walkout.group_vote_result, 'pending', "But the vote is still open.")
        self._vote(walkout, self.subdelegate, 'yes')
        self.assertEqual(walkout.group_vote_result, 'supports')
        other = open_walkout(self, days=8)
        self._vote(other, self.delegate, 'yes')
        self._vote(other, self.subdelegate, 'no')
        end_phase(other)
        self.assertEqual(other.group_vote_result, 'does_not_support')
        aborted = open_walkout(self, days=9)
        aborted.sudo().write({'state': 'rejected', 'rejected_from_state': 'voting'})
        self.assertFalse(aborted.group_vote_result, "Aborted before the vote ended: no result.")

    def test_the_form_tells_the_two_phases_apart(self):
        walkout = open_walkout(self)
        self.assertEqual((walkout.vote_phase_state, walkout.join_phase_state), ('open', 'waiting'))
        self._supported(walkout)
        self.assertEqual((walkout.vote_phase_state, walkout.join_phase_state), ('closed', 'open'))
        self._join(walkout, self.subdelegate)  # a minor: its family is asked
        self.assertEqual((walkout.family_agrees_count, walkout.family_disagrees_count, walkout.family_pending_count),
                         (0, 0, 1))
        ratify(walkout, self.family, self.subdelegate)
        self.assertEqual((walkout.family_agrees_count, walkout.family_pending_count), (1, 0))
        self.assertEqual(walkout.join_progress, f"{walkout.joining_count} / {len(walkout.line_ids)}")
        self.assertEqual(walkout.vote_progress, f"{walkout.voted_count} / {walkout.voter_count}")
        end_phase(walkout)
        self.assertEqual(walkout.join_phase_state, 'closed')
        other = open_walkout(self, days=8)
        self._vote(other, self.delegate, 'yes')
        self._vote(other, self.subdelegate, 'no')
        end_phase(other)
        self.assertEqual((other.vote_phase_state, other.join_phase_state), ('closed', 'not_opened'))
        aborted = open_walkout(self, days=9)
        aborted.sudo().write({'state': 'rejected', 'rejected_from_state': 'joining', 'group_yes_count': 2})
        self.assertEqual((aborted.vote_phase_state, aborted.join_phase_state), ('closed', 'aborted'))

    def test_students_may_answer_before_the_phase_starts(self):
        """The email may wait for the group's next class, but the portal lets them vote meanwhile
        (e.g. on the weekend)."""
        walkout = open_walkout(self)
        walkout.sudo().vote_start = fields.Datetime.now() + timedelta(days=2)
        self._vote(walkout, self.classmate, 'yes')
        self.assertEqual(walkout.group_yes_count, 1)

    def test_a_group_that_does_not_support_it_closes_with_nothing_to_validate(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.delegate, 'yes')
        self._vote(walkout, self.subdelegate, 'no')
        end_phase(walkout)  # the vote ends with a tie
        self.assertEqual(walkout.state, 'closed')
        self.assertFalse(walkout.group_supports)
        self.assertTrue(walkout.pdf_attachment_id, "The minute goes to the Head of Studies all the same.")
        self.assertFalse(walkout.activity_ids)
        with self.assertRaises(UserError):
            walkout.with_user(self.head_of_studies).action_validate()

    # Joining

    def test_join_can_be_changed_until_the_joining_day_ends(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate, True)
        self._join(walkout, self.classmate, False)
        self._join(walkout, self.delegate, True)
        self.assertEqual(walkout.joining_student_ids, self.delegate)
        end_phase(walkout)  # the joining ends
        self.assertEqual(walkout.state, 'closed')
        with self.assertRaises(UserError):
            self._join(walkout, self.classmate, True)

    def test_closing_sends_the_minute_and_the_task(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)
        self._join(walkout, self.subdelegate)
        end_phase(walkout)
        self.assertEqual(walkout.state, 'closed')
        self.assertTrue(walkout.pdf_attachment_id)
        self.assertGreaterEqual(walkout.ems_school_hours_between(walkout.closed_datetime, walkout.walkout_start),
                                walkout.notice_hours, "The minute arrives with the notice kept.")
        self.assertEqual(walkout.joining_student_ids, self.delegate | self.subdelegate)
        head_mail = self._mails(walkout).filtered('attachment_ids')
        self.assertEqual(len(head_mail), 1)
        self.assertIn(self.head_of_studies.email, head_mail.email_to)
        self.assertEqual(head_mail.attachment_ids.mimetype, 'application/pdf')
        self.assertEqual(walkout.activity_ids.user_id, self.head_of_studies)
        self.assertEqual(len(self._family_mails(walkout)), 1,
                         "Only the request to ratify that the minor joins: the result waits for the validation.")
        self.assertIn(self.tutor.email, ' '.join(self._mails(walkout).mapped('email_to')), "The tutor is told.")

    def test_the_minute_links_the_supporting_document(self):
        """Issue #837: the minute links each supporting document for download, and its labels are
        plain cells, so the company's rounded table layout draws one box instead of a curve per row."""
        walkout = open_walkout(self)
        html = self.env['ir.actions.report']._render_qweb_html(
            'ems.action_report_student_walkout', walkout.ids)[0].decode()
        attachment = walkout.attachment_ids
        self.assertIn(f'href="{walkout.get_base_url()}/web/content/{attachment.id}?download=true"', html)
        self.assertIn(attachment.name, html)
        page = etree.fromstring(html, etree.HTMLParser())
        self.assertFalse(page.xpath("//div[contains(@class, 'o_ems_student_walkout_report')]//tbody//th"),
                         "Row labels are cells: a <th> in a body row gets its own rounded corner.")

    # Closing the joining, and joining through the tutor (issue #839)

    def test_closing_tells_every_student_whether_they_join(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)
        self._line(walkout, self.offline).with_user(self.tutor).action_mark_join()
        walkout.line_ids.student_id.lang = 'en_US'  # the email goes in the student's language
        before = self._mails(walkout.line_ids)
        end_phase(walkout)
        told = (self._mails(walkout.line_ids) - before).filtered(lambda mail: self.family.email not in mail.email_to)
        self.assertEqual(sorted(told.mapped('email_to')), sorted(
            (self.delegate | self.subdelegate | self.classmate | self.offline).mapped('student_email')))
        bodies = {mail.email_to: mail.body_html for mail in told}
        self.assertIn('appears in the minute', ' '.join(bodies[self.offline.student_email].split()))
        self.assertIn('Joining is no longer possible', ' '.join(bodies[self.classmate.student_email].split()))

    def test_nobody_is_told_the_joining_closed_when_it_never_opened(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.delegate, 'no')
        before = self._mails(walkout.line_ids)
        self._vote(walkout, self.subdelegate, 'no')
        self.assertEqual(walkout.state, 'closed')
        self.assertEqual(len(self._mails(walkout.line_ids) - before), 3, "Only the result.")

    def test_the_tutor_chain_marks_a_joining_while_it_lasts(self):
        walkout = open_walkout(self)
        offline = self._line(walkout, self.offline)
        classmate = self._line(walkout, self.classmate)
        self.assertFalse(offline.with_user(self.tutor).can_mark_join, "Still voting.")
        with self.assertRaises(UserError):
            offline.with_user(self.tutor).action_mark_join()
        self._supported(walkout)
        admin = create_role_user(self, 'academic_admin', 'test_walkout_join_admin')
        for user in (self.tutor, self.department_chief, self.head_of_studies, admin):
            self.assertTrue(offline.with_user(user).can_mark_join, user.name)
        self.assertFalse(offline.with_user(self.other_department_chief).can_mark_join)
        with self.assertRaises(Exception):  # outside the chain: they cannot even read it
            offline.with_user(self.other_head_of_studies).action_mark_join()
        offline.with_user(self.tutor).action_mark_join()
        self.assertEqual((offline.joins, offline.join_answered, offline.join_manually), (True, True, True))
        self.assertEqual((offline.needs_ratification, offline.ratification), (True, 'pending'), "A minor.")
        self.assertEqual(len(self._family_mails(walkout)), 0, "This one has no family to ask.")
        self.assertIn(self.offline.name, str(walkout.message_ids[:1].body))
        classmate.with_user(self.tutor).action_mark_join()
        self.assertEqual(len(self._family_mails(walkout)), 1, "A minor's family is asked at once.")
        self.assertFalse(offline.with_user(self.tutor).can_mark_join)
        self.assertTrue(offline.with_user(self.tutor).can_unmark_join)
        offline.with_user(self.tutor).action_unmark_join()
        self.assertEqual((offline.joins, offline.join_answered, offline.join_manually, offline.ratification),
                         (False, False, False, False))
        # The student's own answer takes over, and is never overridden.
        self._join(walkout, self.classmate, False)
        self.assertEqual((classmate.joins, classmate.join_manually, classmate.ratification), (False, False, False))
        for action in ('action_mark_join', 'action_unmark_join'):
            with self.assertRaises(UserError):
                getattr(classmate.with_user(self.tutor), action)()
        offline.with_user(self.tutor).action_mark_join()
        end_phase(walkout)
        self.assertIn(self.offline, walkout.joining_student_ids)
        self.assertFalse(offline.with_user(self.tutor).can_unmark_join, "After the window nothing changes.")
        with self.assertRaises(UserError):
            offline.with_user(self.tutor).action_unmark_join()

    def test_validate(self):
        """Issue #844: validating justifies nothing (every student who joins is already off the roll-calls
        of the day, see TestStudentWalkoutAttendance); it confirms the walkout and tells everybody."""
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)
        self._join(walkout, self.classmate)
        self._join(walkout, self.subdelegate)  # its family never answers: told all the same
        ratify(walkout, self.family, self.classmate)
        end_phase(walkout)
        before = self._mails(walkout.line_ids)
        with self.assertRaises(UserError):
            walkout.with_user(self.tutor).action_validate()  # the Head of Studies validates
        walkout.with_user(self.head_of_studies).action_validate()
        self.assertEqual(walkout.state, 'validated')
        # Validated: each student with portal access is told, and the family of each joining minor
        # (not the adult delegate's, who does not share with a family).
        validated = self._mails(walkout.line_ids) - before
        self.assertEqual(len(validated.filtered(lambda mail: '@example.com' in mail.email_to
                                                and self.family.email not in mail.email_to)), 3)
        self.assertEqual(len(validated.filtered(lambda mail: self.family.email in mail.email_to)), 2,
                         "The families of both minors who join, ratified or not.")
        self.assertFalse(walkout.activity_ids, "The task is done.")

    # The families of minors ratify

    def test_a_minor_joining_needs_the_family_to_ratify_it(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)  # an adult: nothing to ratify
        delegate_line = walkout.line_ids.filtered(lambda line: line.student_id == self.delegate)
        self.assertFalse(delegate_line.needs_ratification)
        self._join(walkout, self.classmate)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        self.assertEqual((line.needs_ratification, line.ratification), (True, 'pending'))
        self.assertEqual(len(self._family_mails(walkout)), 1, "The family is asked at once.")
        ratify(walkout, self.family, self.classmate)
        self.assertEqual((line.ratification, line.ratified_by_id), ('ratified', self.family))
        # Withdrawing clears it; joining again asks the family again.
        self._join(walkout, self.classmate, False)
        self.assertFalse(line.needs_ratification or line.ratification)
        self._join(walkout, self.classmate)
        self.assertEqual(line.ratification, 'pending')
        self.assertEqual(len(self._family_mails(walkout)), 2)

    def test_the_tutor_chain_ratifies_by_hand_for_a_family_without_portal_access(self):
        """Issue #840: the tutor (or whoever is above them, or an administrator) marks the ratification
        of a family that cannot use the portal, until the Head of Studies validates."""
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)  # an adult: nothing to ratify
        self._join(walkout, self.classmate)
        self._join(walkout, self.subdelegate)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        adult = walkout.line_ids.filtered(lambda line: line.student_id == self.delegate)
        for user in (self.tutor, self.department_chief, self.head_of_studies):
            self.assertTrue(line.with_user(user).can_ratify_manually, user.name)
        self.assertFalse(adult.with_user(self.tutor).can_ratify_manually, "An adult has nothing to ratify.")
        self.assertFalse(line.with_user(self.other_department_chief).can_ratify_manually)
        with self.assertRaises(Exception):  # outside the chain: they cannot even read it
            line.with_user(self.other_head_of_studies).action_ratify_manually()
        with self.assertRaises(UserError):
            adult.with_user(self.tutor).action_ratify_manually()
        line.with_user(self.tutor).action_ratify_manually()
        self.assertEqual((line.ratification, line.ratified_by_id, line.ratified_manually),
                         ('ratified', self.tutor.partner_id, True))
        self.assertTrue(line.ratification_date)
        self.assertIn(self.classmate.name, str(walkout.message_ids[:1].body))
        self.assertFalse(line.with_user(self.tutor).can_ratify_manually, "Already ratified.")
        # A refusal of the family is theirs to change: the tutor does not override it.
        ratify(walkout, self.family, self.subdelegate, False)
        refused = walkout.line_ids.filtered(lambda line: line.student_id == self.subdelegate)
        self.assertFalse(refused.with_user(self.tutor).can_ratify_manually)
        # The family answering later on the portal takes over the answer.
        ratify(walkout, self.family, self.classmate, False)
        self.assertEqual((line.ratification, line.ratified_manually), ('refused', False))

    def test_a_manual_ratification_is_possible_until_the_head_of_studies_validates(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        end_phase(walkout)
        self.assertEqual(walkout.state, 'closed')
        self.assertTrue(line.with_user(self.tutor).can_ratify_manually, "Joining is over, not yet validated.")
        line.with_user(self.tutor).action_ratify_manually()
        self.assertEqual(line.ratification, 'ratified')
        walkout.with_user(self.head_of_studies).action_validate()
        self.assertEqual(walkout.state, 'validated')
        with self.assertRaises(UserError):
            line.with_user(self.tutor).action_ratify_manually()
        # Withdrawing, or being asked again, clears the manual mark.

    def test_withdrawing_clears_a_manual_ratification(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        line.with_user(self.tutor).action_ratify_manually()
        self._join(walkout, self.classmate, False)
        self.assertFalse(line.ratified_manually or line.ratification)
        self._join(walkout, self.classmate)  # joining again asks the family again
        self.assertEqual((line.ratification, line.ratified_manually), ('pending', False))
        self.assertTrue(line.with_user(self.tutor).can_ratify_manually)

    def test_the_menu_is_only_for_who_can_read_a_call(self):
        """Issue #840: a tutor, the roles above them and the administrators; a teacher who tutors no group
        would only see an empty list."""
        menu = self.env.ref('ems.menu_student_walkout')
        shown = {role for role in ROLE_GROUP_XMLIDS if menu.id in self.env(user=create_role_user(
            self, role, f'test_walkout_menu_{role}'))['ir.ui.menu']._visible_menu_ids()}
        self.assertEqual(shown, {'tutor', 'department_chief', 'head_of_studies', 'director', 'academic_admin',
                                 'settings_admin'})

    def test_a_family_that_refuses_is_heard_and_the_student_told(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.subdelegate)
        before = self._mails(walkout.line_ids)
        ratify(walkout, self.family, self.subdelegate, False)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.subdelegate)
        self.assertEqual(line.ratification, 'refused')
        told = (self._mails(walkout.line_ids) - before).filtered(
            lambda mail: self.subdelegate.student_email in mail.email_to)
        self.assertEqual(len(told), 1)
        self.assertIn('so that it is aware', told.body_html, "Its family will be told of its absence, nothing more.")
        before = self._mails(walkout.line_ids)
        ratify(walkout, self.family, self.subdelegate)  # it can change its answer while joining lasts
        self.assertEqual(line.ratification, 'ratified')
        told = (self._mails(walkout.line_ids) - before).filtered(
            lambda mail: self.subdelegate.student_email in mail.email_to)
        self.assertEqual(len(told), 1, "The student is told that their family now agrees.")
        self.assertIn('We will not notify it of any absence', told.body_html)

    def test_only_a_family_with_portal_access_ratifies_while_joining_lasts(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate)
        no_portal = self.env['res.partner'].create({'name': 'WLK Father', 'contact_type': 'family',
                                                    'email': 'father.wlk@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': no_portal.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': self.classmate.id})
        for partner in (no_portal, self.delegate):  # no portal access; not the classmate's family
            with self.assertRaises(UserError):
                ratify(walkout, partner, self.classmate)
        end_phase(walkout)
        with self.assertRaises(UserError):
            ratify(walkout, self.family, self.classmate)

    def test_the_age_counts_on_the_walkout_day(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        # 18 before the walkout day: an adult then, nothing to ratify; no birth date: a minor.
        self.classmate.birth_date = walkout.walkout_date - relativedelta(years=18)
        self.subdelegate.birth_date = False
        self._join(walkout, self.classmate)
        self._join(walkout, self.subdelegate)
        lines = {line.student_id: line for line in walkout.line_ids}
        self.assertFalse(lines[self.classmate].needs_ratification)
        self.assertTrue(lines[self.subdelegate].needs_ratification)

    def test_the_family_asked_to_ratify_is_told_why_it_ended(self):
        """Its email says what happened: aborted while joining, not validated once closed."""
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate)
        before = self._family_mails(walkout)
        reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_region')
        mail = self._family_mails(walkout) - before
        self.assertEqual(len(mail), 1)
        self.assertIn('aborted', mail.body_html)
        self.assertNotIn('withdrawn the validation', mail.body_html)

    def test_an_unratified_minor_joining_is_validated_too(self):
        """Issue #844: the family's ratification only says it knows and agrees; nobody can revoke the
        decision, so a call only unratified minors join still goes to the Head of Studies."""
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.classmate)
        end_phase(walkout)
        self.assertEqual(walkout.activity_ids.user_id, self.head_of_studies)
        walkout.with_user(self.head_of_studies).action_validate()
        self.assertEqual(walkout.state, 'validated')

    def _closed_walkout(self, days=7, joiners=()):
        """A closed call the group supports, joined by `joiners`."""
        walkout = open_walkout(self, days=days)
        self._supported(walkout)
        for student in joiners:
            self._join(walkout, student)
        end_phase(walkout)
        self.assertEqual(walkout.state, 'closed')
        return walkout

    def test_nobody_joins_is_validated_like_any_other_and_tells_nobody(self):
        """Issue #1039: a supported call nobody joined is validated by the same people, with its task,
        and nobody is told (students, families and tutors have nothing to hear)."""
        walkout = self._closed_walkout()
        self.assertEqual(walkout.activity_ids.user_id, self.head_of_studies, "The task is there all the same.")
        self.assertTrue(walkout.with_user(self.head_of_studies).can_validate)
        before = self._mails(walkout.line_ids) | self._mails(walkout)
        walkout.with_user(self.head_of_studies).action_validate()
        self.assertEqual(walkout.state, 'validated')
        self.assertFalse(walkout.activity_ids, "The task is done.")
        self.assertEqual(self._mails(walkout.line_ids) | self._mails(walkout), before, "No email leaves.")

    def test_validating_a_call_nobody_joined_follows_the_same_roles(self):
        walkout = self._closed_walkout()
        self.assertFalse(walkout.with_user(self.tutor).can_validate)
        # The tutor sees it but is not who validates; another Head of Studies cannot even read it.
        for user in (self.tutor, self.other_head_of_studies):
            with self.assertRaises(Exception):
                # A forged context changes nothing: the permission is checked in the method.
                walkout.with_user(user).with_context(active_ids=walkout.ids, force_validate=True).action_validate()
            self.assertEqual(walkout.state, 'closed')
        admin = create_role_user(self, 'academic_admin', 'test_walkout_validate_admin')
        walkout.with_user(admin).action_validate()
        self.assertEqual(walkout.state, 'validated')

    def test_a_student_without_tutor_does_not_block_a_call_nobody_joined(self):
        """Issue #1039: found on real data: a student of the proposal who left the group (no tutor)
        made `_user_may_justify` fail for everybody; with nobody joining, the group's tutor chain decides."""
        walkout = self._closed_walkout()
        self.offline.sudo().write({'main_group_id': False, 'transferred_group_id': False})
        self.assertFalse(self.offline.tutor_id)
        self.assertFalse(walkout.with_user(self.head_of_studies)._ems_validation_error())
        self.assertTrue(walkout.with_user(self.head_of_studies).can_validate)

    def test_a_call_the_group_does_not_support_cannot_be_validated_even_if_joined(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.delegate, 'yes')
        self._vote(walkout, self.subdelegate, 'no')
        end_phase(walkout)
        self.assertFalse(walkout.with_user(self.head_of_studies).can_validate)

    def test_validate_selected_validates_what_applies_and_reports_the_rest(self):
        """Issue #1039: from the list, each call is checked on its own; those that do not apply are
        named, never skipped in silence."""
        nobody = self._closed_walkout()
        joined = self._closed_walkout(days=8, joiners=(self.delegate,))
        done = self._closed_walkout(days=9)
        done.with_user(self.head_of_studies).action_validate()
        selection = (nobody | joined | done).with_user(self.head_of_studies)
        result = selection.action_validate_selected()
        self.assertEqual((nobody.state, joined.state, done.state), ('validated',) * 3)
        self.assertEqual(result['tag'], 'display_notification')
        self.assertIn(done.name, result['params']['message'], "The one already validated is reported.")
        self.assertNotIn(nobody.name, result['params']['message'])
        # Without the role nothing is validated and every call is reported.
        again = self._closed_walkout(days=10)
        result = again.with_user(self.other_head_of_studies).action_validate_selected()
        self.assertEqual(again.state, 'closed')
        self.assertIn(again.name, result['params']['message'])

    # Aborted or not validated

    def test_aborted_while_voting_tells_the_group(self):
        walkout = open_walkout(self)
        self._vote(walkout, self.classmate, 'yes')
        before = self._mails(walkout.line_ids)
        reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_region')
        self.assertEqual(walkout.state, 'rejected')
        recipients = ' '.join((self._mails(walkout.line_ids) - before).mapped('email_to'))
        for student in (self.delegate, self.subdelegate, self.classmate):
            self.assertIn(student.student_email, recipients, "The whole group knew of it: all of them are told.")
        self.assertNotIn(self.family.email, recipients, "The families had not been told anything yet.")
        self.assertTrue(self.classmate.sudo()._ems_walkout_portal_visible(), "The group sees why on the portal.")
        with self.assertRaises(UserError):
            self._vote(walkout, self.subdelegate)

    def test_rejected_after_validating_tells_the_family(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.delegate)
        self._join(walkout, self.subdelegate)
        ratify(walkout, self.family, self.subdelegate)
        end_phase(walkout)
        walkout.with_user(self.head_of_studies).action_validate()
        before = self._mails(walkout.line_ids)
        reject_walkout(walkout, self.head_of_studies, 'ems.student_walkout_rejection_document')
        self.assertEqual((walkout.state, walkout.rejected_from_state), ('rejected', 'validated'))
        self.assertFalse(self._notices(walkout), "Not an aborted call: no notice.")
        self.assertIn(self.family.email, ' '.join((self._mails(walkout.line_ids) - before).mapped('email_to')),
                      "The family told that their child joined is told it was rejected.")

    def test_not_validated_removes_the_task_and_tells_the_family_asked(self):
        walkout = open_walkout(self)
        self._supported(walkout)
        self._join(walkout, self.subdelegate)
        ratify(walkout, self.family, self.subdelegate)
        self._join(walkout, self.delegate)  # an adult who does not share with a family: no family to tell
        end_phase(walkout)
        self.assertTrue(walkout.activity_ids)
        self.assertFalse(walkout.with_user(self.tutor).can_abort, "Closed: no longer the tutor's.")
        with self.assertRaises(UserError):
            reject_walkout(walkout, self.tutor, 'ems.student_walkout_rejection_level')
        before = self._mails(walkout.line_ids)
        reject_walkout(walkout, self.head_of_studies, 'ems.student_walkout_rejection_level')
        self.assertFalse(walkout.activity_ids)
        told = self._mails(walkout.line_ids) - before
        self.assertEqual(len(told.filtered(lambda mail: self.family.email not in mail.email_to)), 3,
                         "Every student is told.")
        self.assertEqual(len(told.filtered(lambda mail: self.family.email in mail.email_to)), 1,
                         "The family asked to ratify is told too.")
        with self.assertRaises(UserError):
            reject_walkout(walkout, self.head_of_studies, 'ems.student_walkout_rejection_level')

    # School hours

    def test_phases_start_when_the_email_reaches_the_group(self):
        calendar = self.env['resource.calendar'].create({'name': 'WLK schedule', 'attendance_ids': [(5, 0, 0)]})
        slot = self.env['resource.calendar.attendance'].create([{
            'name': f'WLK {day}', 'calendar_id': calendar.id, 'dayofweek': str(day), 'hour_from': 15.0,
            'hour_to': 16.0, 'group_ids': [(6, 0, self.group.ids)],
        } for day in range(5)])
        # Monday 10:00, class from 15:00: the email waits, and the vote runs from then.
        walkout = open_walkout(self)
        self.assertEqual((walkout.vote_start, walkout.vote_until), (self._local(0, 15.0), self._local(1, 15.0)))
        self.assertEqual(set(self._mails(walkout.line_ids).mapped('scheduled_date')), {walkout.vote_start})
        # Opened on Friday at 20:00, with classes from 8:00: the vote runs from Monday 8:00 to Tuesday 8:00.
        slot.write({'hour_from': 8.0, 'hour_to': 14.0})
        friday = self._calendar(self._local(4, 20.0))
        self.assertEqual((friday['vote_start'], friday['vote_min']), (self._local(7, 8.0), self._local(7, 9.0)))
        self.assertEqual(self._bounds(14, self._local(4, 20.0))['vote_default'], self._local(8, 8.0))
        # During the group's classes it goes at once.
        walkout2 = open_walkout(self, self.subdelegate, days=8)
        self.assertFalse(any(self._mails(walkout2.line_ids).mapped('scheduled_date')))

    # How the hours are counted (issue #828)

    def _rule(self, hours_kind='real', count_from='email', count_days_off=False, **values):
        self.env.company.write({'walkout_hours_kind': hours_kind, 'walkout_count_from': count_from,
                                'walkout_count_days_off': count_days_off, **values})

    def _schedule(self, hour_from, hour_to):
        """The group has class from `hour_from` to `hour_to`, Monday to Friday."""
        calendar = self.env['resource.calendar'].create({'name': 'WLK schedule', 'attendance_ids': [(5, 0, 0)]})
        return self.env['resource.calendar.attendance'].create([{
            'name': f'WLK {day}', 'calendar_id': calendar.id, 'dayofweek': str(day), 'hour_from': hour_from,
            'hour_to': hour_to, 'group_ids': [(6, 0, self.group.ids)],
        } for day in range(5)])

    def test_real_hours_from_the_proposal_start_and_send_at_once(self):
        self._rule(count_from='proposal')
        self._schedule(15.0, 16.0)
        # Monday 10:00, the group's class at 15:00: the vote starts now and its emails leave now.
        walkout = open_walkout(self)
        self.assertEqual((walkout.hours_kind, walkout.count_from, walkout.count_days_off), ('real', 'proposal', False))
        self.assertAlmostEqual(walkout.vote_start, self._local(0, 10.0), delta=timedelta(minutes=5))
        self.assertEqual(walkout.vote_until, walkout.vote_start + timedelta(hours=24))
        self.assertFalse(any(self._mails(walkout.line_ids).mapped('scheduled_date')))
        self.assertFalse(any(self._mails(walkout).mapped('scheduled_date')), "The tutor's copy leaves at once too.")
        # The end of the vote starts the joining at that very moment, its emails at once.
        self._supported(walkout)
        self.assertAlmostEqual(walkout.join_start, fields.Datetime.now(), delta=timedelta(minutes=1))
        self.assertEqual(walkout.join_until, self._local(3, 0.0))
        self.assertFalse(any(self._mails(walkout.line_ids).mapped('scheduled_date')))
        # 24 hours from Friday 9:00 end on Monday 9:00; from Saturday 20:00 they count from Monday.
        self.assertEqual(self._bounds(14, self._local(4, 9.0))['vote_default'], self._local(7, 9.0))
        saturday = self._bounds(14, self._local(5, 20.0))
        self.assertEqual((saturday['vote_start'], saturday['vote_default']), (self._local(5, 20.0), self._local(8, 0.0)))

    def test_monday_proposal_with_24_hours_of_notice(self):
        """The case that started issue #828, with 24 hours of notice and real hours from the proposal: on
        Monday, a walkout on Thursday while an hour of vote and 24 of joining end before Wednesday 00:00."""
        self._rule(count_from='proposal', walkout_notice_hours=24)
        for hour, day in ((8.0, 3), (22.0, 3), (23.5, 4)):
            calendar = self._calendar(self._local(0, hour))
            self.assertEqual(self._first_day(calendar), self.today + timedelta(days=day), hour)
        self.assertEqual(open_walkout(self, days=3).walkout_date, self.today + timedelta(days=3))

    def test_real_hours_counting_the_days_without_class(self):
        self._rule(count_from='proposal', count_days_off=True)
        add_holiday(self, self.today + timedelta(days=1))
        # Everything counts, the holiday included.
        monday = self._calendar(self._local(0, 10.0))
        self.assertEqual(monday['vote_min'], self._local(0, 11.0))
        self.assertEqual(self._end(monday, 14), self._local(12, 0.0), "Saturday: 48 hours before Monday.")
        self.assertEqual(self._first_day(monday), self.today + timedelta(days=4))

    def test_school_hours_count_the_class_hours(self):
        self._rule(hours_kind='school', count_from='proposal', count_days_off=True, walkout_join_min_hours=7)
        self._schedule(8.0, 15.0)
        # "From the proposal" and "days without class" do not apply to school hours.
        monday = self._calendar(self._local(0, 9.0))
        self.assertEqual((monday['vote_start'], monday['vote_min']), (self._local(0, 9.0), self._local(0, 10.0)))
        # 48 class hours before the second Monday: the whole second week (35), Friday (7) and 6 of Thursday.
        self.assertEqual(self._end(monday, 14), self._local(3, 9.0))
        # The first day: the second Friday, with exactly 48 class hours from Wednesday 9:00.
        self.assertEqual(self._first_day(monday), self.today + timedelta(days=11))
        # The latest vote end leaves 7 class hours of joining before Thursday 9:00.
        self.assertEqual(self.env['ems.student_walkout']._ems_bound_calendar(monday, self._local(3, 9.0))['vote_max'],
                         self._local(2, 9.0))
        # Proposed at 17:00, after its classes: the vote starts at its next class, its emails wait.
        evening = self._calendar(self._local(0, 17.0))
        self.assertEqual((evening['vote_start'], evening['vote_min']), (self._local(1, 8.0), self._local(1, 9.0)))
        # Opened now (Monday 10:00, in class): its emails leave at once.
        walkout = open_walkout(self, days=21)
        self.assertEqual(walkout.hours_kind, 'school')
        self.assertFalse(any(self._mails(walkout.line_ids).mapped('scheduled_date')))

    def test_school_hours_skip_public_holidays_and_school_breaks(self):
        self._rule(hours_kind='school', walkout_vote_min_hours=13)
        self._schedule(8.0, 15.0)
        # A two-day school break, Tuesday and Wednesday: Monday 6 class hours, Thursday 7.
        self.env['resource.calendar.leaves'].sudo().create({
            'name': 'WLK break', 'date_from': self._local(1, 0.0), 'date_to': self._local(3, 0.0)})
        self.assertEqual(self._calendar(self._local(0, 9.0))['vote_min'], self._local(3, 15.0))

    def test_a_call_keeps_the_count_it_was_opened_with(self):
        self._schedule(15.0, 16.0)
        walkout = open_walkout(self)  # real hours from the email: the vote from 15:00
        self.assertEqual(walkout.vote_start, self._local(0, 15.0))
        self._rule(count_from='proposal')
        self._supported(walkout)
        self.assertEqual(walkout.join_start, self._local(0, 15.0), "The joining still waits for the class.")
        self.assertEqual(walkout.join_until, self._local(3, 0.0))
        self.assertEqual(set(self._mails(walkout.line_ids).mapped('scheduled_date')), {self._local(0, 15.0)})

    def test_too_late_message_explains_the_count(self):
        self._rule(count_from='proposal', count_days_off=True)
        with self.assertRaisesRegex(UserError, 'every day'):
            open_walkout(self, days=1)

    def test_the_settings_example_follows_the_real_count(self):
        """The sample of the settings: a group with class from 8:00 to 15:00 proposing on a Friday at
        17:00, for each combination, with the values the issue's design gives. The text shows the
        moments of the same calendar, so it cannot drift from the count."""
        Walkout = self.env['ems.student_walkout']
        utils = self.env['ems.datetime_utils']
        friday = self.today + timedelta(days=4)

        def local(days, hour):
            return utils.datetime_to_odoo(utils.time_float_to_utc_datetime(friday + timedelta(days=days), hour))

        proposal = local(0, 17.0)
        cases = [
            # (rule, vote's least end, its default and latest, the joining's end, first walkout day)
            ({'hours_kind': 'real', 'count_from': 'email', 'count_days_off': False},
             local(3, 9.0), local(4, 8.0), local(12, 0.0), friday + timedelta(days=7)),
            ({'hours_kind': 'real', 'count_from': 'proposal', 'count_days_off': False},
             local(0, 18.0), local(3, 17.0), local(11, 0.0), friday + timedelta(days=6)),
            ({'hours_kind': 'real', 'count_from': 'proposal', 'count_days_off': True},
             local(0, 18.0), local(1, 17.0), local(9, 0.0), friday + timedelta(days=4)),
            ({'hours_kind': 'school', 'count_from': 'proposal', 'count_days_off': False},
             local(3, 9.0), local(6, 11.0), local(14, 9.0), friday + timedelta(days=18)),
        ]
        for rule, vote_min, vote_max, end, first_day in cases:
            with self.subTest(rule=rule):
                calendar = Walkout._ems_sample_calendar(rule, (1, 24, 24), 48, 20, proposal)
                self.assertEqual(
                    (calendar['vote_min'], calendar['vote_default'], calendar['vote_max'], calendar['end'],
                     calendar['first_day']),
                    (vote_min, vote_max, vote_max, end, first_day))
                self.assertEqual(calendar['day'], first_day + timedelta(days=7))
                html = str(Walkout._ems_sample_html(rule, (1, 24, 24), 48, 20, proposal))
                for value in (vote_min, vote_max, end):
                    self.assertIn(fields.Datetime.context_timestamp(
                        Walkout.with_context(tz=utils.company_tz_name()), value).strftime('%-d/%-m, %H:%M'), html)
                for day in (first_day, calendar['day'], calendar['last_day']):
                    self.assertIn(f'{day.day}/{day.month}', html)
                self.assertIn(str(escape(Walkout._ems_count_description(rule))), html)
        # The maximum advance caps the sample's day, and says so when it leaves none.
        calendar = Walkout._ems_sample_calendar(cases[0][0], (1, 24, 24), 48, 6, proposal)
        self.assertEqual((calendar['last_day'], calendar['day']), (friday + timedelta(days=10),) * 2)
        html = str(Walkout._ems_sample_html(cases[3][0], (1, 24, 24), 48, 10, proposal))
        self.assertIn('no day could be proposed', html)
        for limits, advance in (((0, 24, 24), 10), ((5, 4, 24), 10), ((1, 24, 0), 10), ((1, 24, 24), 0)):
            self.assertFalse(Walkout._ems_sample_html(cases[0][0], limits, 48, advance),
                             "No example for invalid limits.")
        settings = self.env['res.config.settings'].create({'walkout_hours_kind': 'school'})
        self.assertIn('class hours', settings.walkout_calendar_example)

    def test_settings_that_leave_no_possible_day_are_explained(self):
        """A least joining no day of the year can fit: the example says so instead of failing, and a
        calendar with no school day ahead has no later day to offer."""
        Walkout = self.env['ems.student_walkout']
        rule = {'hours_kind': 'school', 'count_from': 'proposal', 'count_days_off': False}
        self.assertIn('no day could ever be proposed', str(Walkout._ems_sample_html(rule, (1, 24, 100000), 48, 10)))
        self.env.company.write({'walkout_hours_kind': 'school', 'walkout_join_min_hours': 100000})
        settings = self.env['res.config.settings'].create({})
        self.assertIn('no day could ever be proposed', settings.walkout_calendar_example)
        calendar = self._calendar(fields.Datetime.now())
        self.assertEqual(Walkout._ems_walkout_days(calendar), [])
        calendar['plan']['school_days'] = lambda date_from, date_to: set()
        self.assertEqual(Walkout._ems_last_walkout_day(calendar), self.today)

    # Permissions and seed

    def test_hierarchy_scope(self):
        walkout = open_walkout(self)
        walkout.with_user(self.tutor).check_access('read')
        walkout.with_user(self.head_of_studies).check_access('read')
        with self.assertRaises(AccessError):
            walkout.with_user(self.other_head_of_studies).check_access('read')
        with self.assertRaises(AccessError):
            walkout.line_ids.with_user(self.tutor).write({'joins': False})

    def test_settings_edit_the_levels_and_courses(self):
        """Settings > Levels and courses: whoever enters Settings (a settings administrator, who is
        not an academic administrator) sets the three walkout fields, and nothing else of the level."""
        settings_admin = create_role_user(self, 'settings_admin', 'test_walkout_settings_admin')
        Wizard = self.env['ems.walkout.levels.wizard'].with_user(settings_admin)
        wizard = Wizard.create({})
        line = wizard.line_ids.filtered(lambda line: line.level_id == self.level)
        self.assertTrue(line.walkout_allowed)
        line.write({'walkout_course_from': 2, 'walkout_course_to': 4})
        wizard.action_save()
        self.assertEqual((self.level.walkout_course_from, self.level.walkout_course_to), (2, 4))
        with self.assertRaises(AccessError):
            self.env['ems.walkout.levels.wizard'].with_user(self.tutor).create({})

    def test_settings_show_how_many_levels_are_allowed(self):
        """The count next to "Levels and courses", as the settings form gets it when it opens (an
        onchange on a new record, the company in the spec like the web client sends it)."""
        settings_admin = create_role_user(self, 'settings_admin', 'test_walkout_settings_count')
        expected = self.env['ems.level'].search_count([('walkout_allowed', '=', True)])
        self.assertTrue(expected)
        result = self.env['res.config.settings'].with_user(settings_admin).onchange(
            {}, [], {'company_id': {}, 'walkout_level_count': {}})
        self.assertEqual(result['value']['walkout_level_count'], expected)

    def test_seed_follows_the_law(self):
        Level = self.env['ems.level']
        levels = {acronym: Level.search([('acronym', '=', acronym)]) for acronym in ('ESO', 'BTX', 'CFGM', 'PFI')}
        if not all(levels.values()):
            self.skipTest("The catalog levels are not installed.")
        Level.search([]).write({'walkout_allowed': False, 'walkout_course_from': 0})
        Level._ems_seed_walkout_levels()
        self.assertTrue(levels['ESO'].walkout_allowed)
        self.assertEqual(levels['ESO'].walkout_course_from, 3)
        self.assertTrue(levels['BTX'].walkout_allowed and levels['CFGM'].walkout_allowed)
        self.assertFalse(levels['PFI'].walkout_allowed)
