from odoo.tests.common import TransactionCase

from .common import write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestMinuteBoardCourse(TransactionCase):
    """Issue #947: a group keeps its minutes from one course to the next, while its grades are new
    each course. A board minute belongs to the course whose evaluation it records."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        write_grade_analysis(cls.grade_session)
        cls.course = cls.env['ems.minute']._ems_board_course()
        cls.past_course = cls.env['ems.course'].search([('start', '<', cls.course.start)], order='start desc', limit=1) \
            or cls.env['ems.course'].create({'start': cls.course.start - 1, 'end': cls.course.start})

    def _to_board(self):
        self.grade_session.with_user(self.head_of_studies).write({'state': 'board'})
        return self.grade_session._ems_board_minutes()

    def _past_minute(self):
        """A minute left from the previous course for the same group and evaluation."""
        old = self._to_board()
        old.sudo().course_id = self.past_course
        self.grade_session.with_user(self.head_of_studies).write({'state': 'open'})
        return old

    def _line(self, minute):
        return minute.board_student_ids.filtered(lambda line: line.student_id == self.student)

    def test_a_new_course_gets_its_own_minute(self):
        old = self._past_minute()
        new = self._to_board()
        self.assertEqual(len(new), 1)
        self.assertNotEqual(new, old)
        self.assertEqual(new.course_id, self.course)

    def test_the_minute_keeps_its_course_whenever_it_is_held(self):
        """A board held after 31 August, before the course transition, is still this course's."""
        minute = self._to_board()
        minute.sudo().start_datetime = f'{self.course.end}-09-10 08:00:00'
        self.assertEqual(minute.course_id, self.course)

    def test_the_tutors_view_reads_this_course_only(self):
        old = self._past_minute()
        new = self._to_board()
        lines = self.env['ems.minute.board.student'].with_user(self.tutor_user).search([
            ('minute_id.group_id', '=', self.group.id), ('minute_id.grade_round', '=', '1'),
            ('minute_id.board_is_current', '=', True)])
        self.assertEqual(lines.minute_id, new)
        self.assertFalse(old.board_is_current)

    def test_the_family_reads_this_course_comments_only(self):
        old = self._past_minute()
        self._line(old).sudo().family_comment = 'Last year'
        self.assertFalse(self.student._ems_portal_board_comments())
        new = self._to_board()
        self._line(new).sudo().family_comment = 'This year'
        self.assertEqual(self.student._ems_portal_board_comments(), {'1': 'This year'})

    def test_the_grades_leave_an_earlier_minute_alone(self):
        old = self._past_minute()
        self._line(old).sudo().write({'passed_count': 7, 'evaluated_count': 7})
        self.env['ems.grade_session'].with_user(self.teacher_user).apply_grade_changes(
            {self.line2.id: {'score': 8, 'is_scored': True}}, {})
        old.sudo().action_board_refresh_grades()
        self.assertEqual((self._line(old).passed_count, self._line(old).evaluated_count), (7, 7))
        self.assertFalse(old.board_analysis_warning)
        self.assertFalse(old._ems_board_sessions())
        self.grade_session.sudo().state = 'ready'
        self.assertFalse(old.with_user(self.tutor_user).board_family_comment_frozen)

    def test_the_term_starts_over_with_the_course(self):
        old = self._past_minute()
        old.sudo().date = f'{self.course.start}-12-01'
        new = self._to_board()
        new.sudo().grade_round = '2'
        self.assertEqual(new.sudo()._ems_board_period()[0].strftime('%m-%d'), '09-01')
