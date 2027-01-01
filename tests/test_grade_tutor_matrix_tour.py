from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged

from .common import (create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id, write_grade_analysis, start_board
)


@tagged('post_install', '-at_install')
class TestGradeTutorMatrixTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'TGTM',
            level={'name': 'Test Level (Grade Tutor Matrix Tour)'},
            study={'code': 'TGTM001', 'name': 'Test Study (Grade Tutor Matrix Tour)', 'date': date.today()},
        )
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TGTM001', 'acronym': 'TGTM', 'name': 'Test Subject (Grade Tutor Matrix Tour)',
            'study_ids': [(4, cls.study.id)],
        })
        cls.outcome = cls.env['ems.outcome'].create({
            'code': 'TGTM001_01RA', 'acronym': 'RA1', 'name': 'Outcome 1 (Grade Tutor Matrix Tour)',
            'subject_id': cls.subject.id,
        })
        cls.outcome2, cls.outcome10 = cls.env['ems.outcome'].create([{
            'code': f'TGTM001_{number:02d}RA', 'acronym': f'RA{number}', 'name': 'Outcome',
            'subject_id': cls.subject.id,
        } for number in (2, 10)])
        cls.env['ems.planning'].create({
            'study_id': cls.study.id,
            'subject_id': cls.subject.id,
            'internal_ponderation': 90.0,
            'external_ponderation': 10.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': cls.outcome.id, 'ponderation': 60.0}),
                (0, 0, {'outcome_id': cls.outcome2.id, 'ponderation': 20.0}),
                (0, 0, {'outcome_id': cls.outcome10.id, 'ponderation': 20.0}),
            ],
        })
        # Firstname/lastname chosen so 'Alpha' sorts first (the matrix's default sort is by
        # lastname) - the tour edits the first-shown student's first cell, then pages to the
        # second, so the test needs to know exactly which student is which.
        cls.student_first = cls.env['res.partner'].create({
            'name': 'Tgtm Alpha', 'firstname': 'Tgtm', 'lastname': 'Alpha', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
        })
        cls.student_second = cls.env['res.partner'].create({
            'name': 'Tgtm Beta', 'firstname': 'Tgtm', 'lastname': 'Beta', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
        })
        for student in (cls.student_first, cls.student_second):
            cls.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id,
            })
        cls.teacher_employee = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Grade Tutor Matrix Tour)', 'employee_type': 'teacher',
        })
        cls.grade_subject = cls.env['ems.grade_subject'].create({
            'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': '1',
            'teacher_id': cls.teacher_employee.id,
        })
        cls.grade_subject.fill_students()

        # ems.grade_tutor_matrix (static/src/js/backend/grade_tutor_matrix.js) resolves the
        # students from the CLICKING user's own tutorship (student_id.tutor_id.user_id, issue
        # #878: their main group's tutor here), not from any teacher_id on the session - a dedicated tutor user/employee is needed,
        # the same pattern already established for the daily roll-call tour
        # (attendance_passlist_tour.py: real teacher accounts only, not admin).
        cls.tutor_user = create_role_user(
            cls, 'teacher', 'test_tutor_grade_tutor_matrix_tour', name='Grade Tutor Matrix Tour Tutor')
        cls.tutor_employee = create_role_employee(
            cls, cls.tutor_user, name='Grade Tutor Matrix Tour Tutor')
        cls.group.tutor_id = cls.tutor_employee

    def _to_board(self, sessions=None, start=True):
        """The students' view is only edited from the board on (issue #973), once its session is
        started."""
        sessions = sessions or self.grade_subject
        write_grade_analysis(sessions)
        sessions.evaluation_id.sudo().write({'state': 'board'})
        if start:
            start_board(sessions)

    def test_grade_tutor_matrix_entry_tour(self):
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_entry", login="test_tutor_grade_tutor_matrix_tour")

        line = self.env['ems.grade_outcome_line'].search([
            ('grade_subject_id', '=', self.grade_subject.id),
            ('student_id', '=', self.student_first.id),
            ('outcome_id', '=', self.outcome.id),
        ])
        self.assertEqual(len(line), 1)
        self.assertTrue(line.is_scored)
        self.assertEqual(line.score, 7)
        second = self.env['ems.grade_outcome_line'].search([
            ('grade_subject_id', '=', self.grade_subject.id), ('student_id', '=', self.student_second.id),
            ('outcome_id', '=', self.outcome.id)])
        self.assertEqual((second.is_pdac, second.score), (True, 1))

    def test_grade_tutor_matrix_student_link_tour(self):
        # Issue #1012: the student's photo and name open their form, as the group's tutor.
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_student_link", login="test_tutor_grade_tutor_matrix_tour")

    def test_grade_tutor_matrix_group_switch_tour(self):
        """Issue #954: switching group applies the pending grades of the group being left."""
        group_b = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': self.tutor_employee.id,
        })
        student = self.env['res.partner'].create({
            'name': 'Tgtm Gamma', 'firstname': 'Tgtm', 'lastname': 'Gamma', 'contact_type': 'student',
            'student_id': next_student_id(), 'main_group_id': group_b.id,
        })
        self.env['ems.enrollment'].create({'student_id': student.id, 'group_id': group_b.id, 'subject_id': self.subject.id})
        session_b = self.env['ems.grade_subject'].create({
            'group_id': group_b.id, 'subject_id': self.subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id,
        })
        session_b.fill_students()
        self._to_board(self.grade_subject | session_b)
        self.start_tour("/odoo", "ems_grade_tutor_matrix_group_switch", login="test_tutor_grade_tutor_matrix_tour")
        line = self.env['ems.grade_outcome_line'].search([
            ('grade_subject_id', '=', self.grade_subject.id), ('student_id', '=', self.student_first.id),
            ('outcome_id', '=', self.outcome.id)])
        self.assertEqual((line.is_scored, line.score), (True, 7))

    def test_grade_tutor_matrix_keyboard_tour(self):
        self._to_board()
        # Issue #960: the grade is kept on a click on another cell and with Shift+Tab.
        self.start_tour("/odoo", "ems_grade_tutor_matrix_keyboard", login="test_tutor_grade_tutor_matrix_tour")
        lines = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first and line.is_scored)
        self.assertEqual({line.outcome_id: line.score for line in lines}, {self.outcome: 6, self.outcome2: 7})

    def test_grade_tutor_matrix_requested_tour(self):
        """Issue #1091: "VR" instead of every grade, none of which can be typed."""
        self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student_first).with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_requested", login="test_tutor_grade_tutor_matrix_tour")
        self.assertFalse(self.grade_subject.grade_outcome_line_ids.filtered('is_scored'))

    def test_grade_tutor_matrix_orientative_tour(self):
        self.grade_subject.evaluation_id.sudo().allow_provisional = True
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_orientative", login="test_tutor_grade_tutor_matrix_tour")
        self.assertEqual(self.grade_subject.provisional_outcome_ids, self.outcome)
        line = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first and line.outcome_id == self.outcome)
        self.assertEqual((line.score, line.is_provisional), (7, True))

    def test_grade_tutor_matrix_typed_while_saving_tour(self):
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_typed_while_saving", login="test_tutor_grade_tutor_matrix_tour")
        lines = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first and line.is_scored)
        self.assertEqual(sorted(lines.mapped('score')), [6, 8])

    def test_grade_tutor_matrix_minute_breadcrumb_tour(self):
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_minute_breadcrumb", login="test_tutor_grade_tutor_matrix_tour")

    def test_grade_tutor_matrix_teachers_tour(self):
        """Issue #1014: who graded each subject under its name, also a module of another group whose
        session the tutor cannot read; and the checkbox that hides them."""
        self._closed_elsewhere(self.env['hr.employee'].create({
            'name': 'Other Group Teacher (Grade Tutor Matrix Tour)', 'employee_type': 'teacher'}))
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_teachers", login="test_tutor_grade_tutor_matrix_tour")

    def test_grade_tutor_matrix_reload_tour(self):
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_reload", login="test_tutor_grade_tutor_matrix_tour")

    def _closed_elsewhere(self, teacher=None):
        """A module the first student takes with another group, which has already closed it."""
        group_b = self.env['ems.group'].create({'course': 2, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        subject = self.env['ems.subject'].create({
            'code': 'TGTM002', 'acronym': 'ZZZ', 'name': 'Zzz closed elsewhere', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGTM002_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create({'student_id': self.student_first.id, 'group_id': group_b.id, 'subject_id': subject.id})
        closed = self.env['ems.grade_subject'].create({
            'group_id': group_b.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': (teacher or self.teacher_employee).id})
        closed.fill_students()
        closed.evaluation_id.sudo().state = 'ready'

    def test_grade_tutor_matrix_closed_elsewhere_tour(self):
        """Issue #958: a module another group has already closed is shown, read only."""
        self._closed_elsewhere()
        self._to_board()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_closed_elsewhere", login="test_tutor_grade_tutor_matrix_tour")

    def test_grade_tutor_matrix_board_comments_tour(self):
        """Issue #898: the student's line of the board minute, written from the tutors' view (the 2nd
        evaluation, which also has a decision and "Drops out")."""
        write_grade_analysis(self.grade_subject)
        self.grade_subject.sudo().write({'round': '2'})
        self.grade_subject.evaluation_id.sudo().write({'state': 'board'})
        start_board(self.grade_subject)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])
        self.assertEqual(len(minute), 1)
        self.start_tour("/odoo", "ems_grade_tutor_matrix_board_comments", login="test_tutor_grade_tutor_matrix_tour")
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student_first)
        self.assertEqual((line.comments, line.family_comment), ('Team comment from the tour', 'Family comment from the tour'))
        self.assertEqual((line.works, line.decision, line.dropout), (True, 'repeat_risk', True))
        self.assertFalse((minute.board_student_ids - line).filtered('comments'))
        notes = self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student_first).notes
        self.assertEqual(notes, 'Teacher note from the tour')

    def test_grade_tutor_matrix_board_session_tour(self):
        self._board_session("test_tutor_grade_tutor_matrix_tour")

    def test_department_chief_guides_the_board_tour(self):
        """Issue #957: with the tutor away, the Department Chief above them holds the whole board."""
        chief = create_role_user(self, 'department_chief', 'test_chief_grade_tutor_matrix_tour',
                                 name='Grade Tutor Matrix Tour Chief')
        self.tutor_employee.parent_id = create_role_employee(self, chief, name='Grade Tutor Matrix Tour Chief')
        self._board_session("test_chief_grade_tutor_matrix_tour")

    def test_board_group_save_refused_and_retried_tour(self):
        """Issue #1022: the whole group's automatic save says when it is refused."""
        self._to_board()
        minute = self.grade_subject.evaluation_id._ems_board_minutes()
        Minute = type(self.env['ems.minute'])
        write = Minute.write
        refused = []

        def refuse_once(records, vals):
            if 'board_difficulty_ids' in vals and not refused:
                refused.append(True)
                raise UserError('Refused by the test')
            return write(records, vals)

        with patch.object(Minute, 'write', refuse_once):
            self.start_tour("/odoo", "ems_grade_tutor_matrix_board_group_save_failed",
                            login="test_tutor_grade_tutor_matrix_tour")
        self.assertTrue(refused)
        self.assertIn('Saved by hand', minute.board_difficulty_ids.mapped('tests'))

    def _board_session(self, login):
        self._to_board(start=False)
        minute = self.grade_subject.evaluation_id._ems_board_minutes()
        self.start_tour("/odoo", "ems_grade_tutor_matrix_board_session", login=login)
        self.assertEqual((self.grade_subject.state, minute.state), ('ready', 'to_approve'))
        self.assertIn('Written by the tour', minute.board_difficulty_ids.mapped('tests'))
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student_second)
        self.assertEqual(line.comments, 'Applied on switching')

    def test_finishing_the_third_board_says_what_is_missing_tour(self):
        """Issue #936: finishing the 3rd evaluation's board names the grades that are missing, one just
        typed left out, and finishes anyway."""
        self.grade_subject.sudo().write({'round': '3'})
        self._to_board()
        self.grade_subject.evaluation_id._ems_board_minutes().board_student_ids.sudo().write({'decision': 'repeat'})
        self.start_tour("/odoo", "ems_grade_tutor_matrix_finish_third", login="test_tutor_grade_tutor_matrix_tour")
        self.assertEqual(self.grade_subject.state, 'ready')

    def test_grade_tutor_matrix_decision_round_tour(self):
        write_grade_analysis(self.grade_subject)
        self.grade_subject.sudo().write({'round': '3'})
        self.grade_subject.evaluation_id.sudo().write({'state': 'board'})
        start_board(self.grade_subject)
        self.start_tour("/odoo", "ems_grade_tutor_matrix_decision_round", login="test_tutor_grade_tutor_matrix_tour")
