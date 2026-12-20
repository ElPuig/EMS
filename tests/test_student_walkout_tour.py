# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email
from .test_student_walkout import create_walkout_fixtures, end_phase, open_walkout


@tagged('post_install', '-at_install')
class TestStudentWalkoutTour(HttpCase):
    """Issue #800: the group's tutor (the least privileged role that aborts a walkout call) aborts a
    call being voted with a reason; the Head of Studies (the one who validates) validates a closed
    one. List and form. Issue #844: a student joins and a family ratifies on the portal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_walkout_fixtures(cls, 'WLT')
        cls.head_of_studies.lang = 'en_US'
        cls.tutor.lang = 'en_US'
        cls.walkout = open_walkout(cls)
        for student in (cls.delegate, cls.subdelegate):
            cls.walkout._ems_portal_vote(student, 'yes')
        cls.walkout._ems_portal_join(cls.delegate, True)
        cls.walkout._ems_portal_join(cls.classmate, True)  # a minor: its family must ratify it
        end_phase(cls.walkout)  # the joining ended: closed
        cls.voting = open_walkout(cls, days=8)

    def test_tutor_aborts(self):
        self.start_tour("/odoo", "ems_student_walkout_abort", login=self.tutor.login)
        self.assertEqual((self.voting.state, self.voting.rejected_by_id), ('rejected', self.tutor))
        self.assertEqual(self.walkout.state, 'closed')

    def test_tutor_ratifies_by_hand(self):
        """Issue #840: the family of a minor cannot use the portal; the tutor marks its ratification."""
        self.start_tour("/odoo", "ems_student_walkout_ratify_by_hand", login=self.tutor.login)
        line = self.walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        self.assertEqual((line.ratification, line.ratified_by_id, line.ratified_manually),
                         ('ratified', self.tutor.partner_id, True))

    def test_head_of_studies_validates(self):
        self.start_tour("/odoo", "ems_student_walkout_validate", login=self.head_of_studies.login)
        self.assertEqual(self.walkout.state, 'validated')

    def _closed_nobody_joined(self):
        walkout = open_walkout(self, days=10)
        for student in (self.delegate, self.subdelegate):
            walkout._ems_portal_vote(student, 'yes')
        end_phase(walkout)
        self.assertEqual(walkout.state, 'closed')
        return walkout

    def test_head_of_studies_validates_a_call_nobody_joined(self):
        """Issue #1039."""
        nobody = self._closed_nobody_joined()
        self.start_tour("/odoo", "ems_student_walkout_validate_nobody", login=self.head_of_studies.login)
        self.assertEqual((nobody.state, self.walkout.state), ('validated', 'closed'))

    def test_head_of_studies_validates_several_calls_from_the_list(self):
        """Issue #1039: two closed calls (one nobody joined) and one still being voted."""
        nobody = self._closed_nobody_joined()
        self.start_tour("/odoo", "ems_student_walkout_validate_selected", login=self.head_of_studies.login)
        self.assertEqual((nobody.state, self.walkout.state, self.voting.state), ('validated', 'validated', 'voting'))

    def _joining(self):
        walkout = open_walkout(self, days=9)
        for student in (self.delegate, self.subdelegate):
            walkout._ems_portal_vote(student, 'yes')
        self.assertEqual(walkout.state, 'joining')
        return walkout

    def test_tutor_marks_a_joining(self):
        """Issue #839: a student without portal access joins through their tutor."""
        walkout = self._joining()
        self.start_tour("/odoo", "ems_student_walkout_join_by_hand", login=self.tutor.login)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.offline)
        self.assertEqual((line.joins, line.join_manually), (True, True))

    def test_delegate_splits_the_time_on_the_portal(self):
        """Issue #839: the delegate shortens the group vote with the slider."""
        self.start_tour("/my/vagues/nova", "ems_student_walkout_portal_split", login=self.delegate.user_ids.login)
        walkout = self.env['ems.student_walkout'].search([('group_id', '=', self.group.id)]) - self.walkout - self.voting
        self.assertEqual(len(walkout), 1)
        self.assertAlmostEqual(walkout.vote_until, walkout.vote_start + timedelta(hours=1), delta=timedelta(minutes=5))

    def test_student_joins_on_the_portal(self):
        """Issue #844: the form closes on the answer and a pop-up says it is saved."""
        walkout = self._joining()
        login = self.classmate.user_ids.login
        self.start_tour(f"/my/vagues/{walkout.id}", "ems_student_walkout_portal_join", login=login)
        self.assertEqual(walkout.joining_student_ids, self.classmate)

    def test_family_ratifies_on_the_portal(self):
        walkout = self._joining()
        walkout._ems_portal_join(self.classmate, True)
        # Through the email's link (issue #1036): the family has two children and only the second one
        # joins, so it must land on that one, not on the first one selected by default.
        self.start_tour(f"/my/vagues?ems_student={self.classmate.id}", "ems_student_walkout_portal_ratify",
                        login=self.family_user.login)
        line = walkout.line_ids.filtered(lambda line: line.student_id == self.classmate)
        self.assertEqual(line.ratification, 'ratified')

    def test_settings_admin_sets_the_levels(self):
        settings_admin = create_role_user(self, 'settings_admin', 'test_walkout_tour_settings_admin')
        self.start_tour("/odoo", "ems_student_walkout_levels", login=settings_admin.login)
        self.assertEqual(self.level.walkout_course_from, 2)

    def test_settings_admin_sees_the_calendar_example(self):
        """Issue #828: the count's controls and their example, in Settings."""
        settings_admin = create_role_user(self, 'settings_admin', 'test_walkout_tour_calendar_admin')
        self.start_tour("/odoo", "ems_student_walkout_calendar", login=settings_admin.login)
