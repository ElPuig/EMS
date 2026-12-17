import importlib.util
from datetime import timedelta
from pathlib import Path

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import ROLE_GROUP_XMLIDS, create_level_study, create_role_employee, create_role_user, next_student_id, start_board, write_grade_analysis


class TestGradeReinforcement(TransactionCase):
    """Issue #989: the subject a student takes in a reinforcement group is graded in an evaluation of
    that group while it is open, and shows in the student's main group from the board on. The
    reinforcement group has no board of its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.level, cls.study = create_level_study(cls, 'RFL', level={'name': 'Reinforcement Level'}, study={
            'code': 'RFSTD1', 'acronym': 'RFS', 'name': 'Reinforcement Study'})
        cls.subject, cls.own_subject = cls.env['ems.subject'].create([
            {'code': f'RFSUB{number}', 'acronym': f'RFS{number}', 'name': f'Reinforcement subject {number}',
             'study_ids': [Command.link(cls.study.id)]} for number in (1, 2)])
        cls.outcome = cls.env['ems.outcome'].create({
            'code': 'RFSUB1_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': cls.subject.id})
        cls.planning = cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': cls.subject.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [Command.create({'outcome_id': cls.outcome.id, 'ponderation': 100.0})]})
        cls.main = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'R', 'level_id': cls.level.id, 'study_id': cls.study.id})
        cls.reinforcement = cls.env['ems.group'].create({
            'name': 'Test reinforcement', 'group_type': 'reinforcement', 'acronym': 'RFZ',
            'parent_group_ids': [Command.link(cls.main.id)]})
        cls.student = cls.env['res.partner'].create({
            'name': 'Reinforced Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.main.id})
        cls.env['ems.enrollment'].create(
            {'student_id': cls.student.id, 'group_id': cls.main.id, 'subject_id': cls.own_subject.id})
        cls.env['ems.enrollment'].create(
            {'student_id': cls.student.id, 'group_id': cls.reinforcement.id, 'subject_id': cls.subject.id})
        cls.head = create_role_user(cls, 'head_of_studies', 'test_hos_reinforcement')
        cls.when = fields.Datetime.now().replace(second=0, microsecond=0) + timedelta(days=30)

    def _create_evaluation(self):
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head).create(
            {'mode': 'group', 'group_ids': [Command.set(self.main.ids)]})
        wizard.line_ids.filtered(lambda line: line.group_id == self.main).start_datetime = self.when
        wizard.with_context(queue_job__no_delay=True).action_create_sessions()
        return self.env['ems.grade_subject'].search([('group_id', 'in', (self.main | self.reinforcement).ids)])

    def _move(self, **vals):
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self.head).create(
            {'mode': 'group', 'group_ids': [Command.set(self.main.ids)], **vals})
        wizard.with_context(queue_job__no_delay=True).action_apply_state()

    def test_the_reinforcement_gets_its_session_with_the_main_group(self):
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head).create(
            {'mode': 'group', 'group_ids': [Command.set(self.main.ids)]})
        self.assertEqual(wizard.line_ids.group_id, self.main | self.reinforcement)
        sessions = self._create_evaluation()
        session = sessions.filtered(lambda session: session.group_id == self.reinforcement)
        self.assertEqual(session.subject_id, self.subject)
        self.assertEqual(session.grade_subject_line_ids.student_id, self.student)
        self.assertEqual(session.planning_id, self.planning)
        self.assertEqual(session.grade_outcome_line_ids.ponderation, 100.0)
        self.assertEqual(sessions.filtered(lambda session: session.group_id == self.main).subject_id, self.own_subject)

    def test_selecting_the_reinforcement_evaluation_brings_its_main_group(self):
        # Issue #1020: both are moved together.
        sessions = self._create_evaluation()
        reinforcement = sessions.evaluation_id.filtered(lambda evaluation: evaluation.group_id == self.reinforcement)
        action = reinforcement.with_user(self.head).action_modify_selected()
        self.assertEqual(action['context']['default_group_ids'], self.main.ids)

    def test_by_study_reaches_the_reinforcement_too(self):
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head).create(
            {'mode': 'study', 'study_ids': [Command.set(self.study.ids)]})
        self.assertIn(self.reinforcement, wizard.line_ids.group_id)

    def test_the_reinforcement_has_no_board(self):
        self._create_evaluation()
        minutes = self.env['ems.minute'].search([('group_id', 'in', (self.main | self.reinforcement).ids)])
        self.assertEqual(minutes.group_id, self.main)
        sessions = self.env['ems.grade_subject'].search([('group_id', 'in', (self.main | self.reinforcement).ids)])
        write_grade_analysis(sessions)
        self._move(target_state='board')
        minutes = self.env['ems.minute'].search([('group_id', 'in', (self.main | self.reinforcement).ids)])
        self.assertEqual(minutes.group_id, self.main)

    def test_the_state_moves_for_both_groups(self):
        sessions = self._create_evaluation()
        write_grade_analysis(sessions)
        self._move(target_state='board')
        self.assertEqual(set(sessions.mapped('state')), {'board'})

    def test_the_evaluation_of_the_reinforcement_lists_its_students(self):
        self._create_evaluation()
        evaluation = self.env['ems.grade_evaluation'].search([('group_id', '=', self.reinforcement.id)])
        self.assertTrue(evaluation)
        view = evaluation.get_evaluation_view(self.reinforcement.id, '1')
        self.assertEqual(view['mode'], 'subjects')
        self.assertEqual([session['name'] for session in view['sessions']], [self.subject.display_name])
        lines = self.env['ems.grade_subject_line'].search(view['lines_domain'])
        self.assertEqual(lines.student_id, self.student)

    def test_the_subject_shows_in_the_main_group_from_the_board(self):
        sessions = self._create_evaluation()
        write_grade_analysis(sessions)
        self._move(target_state='board')
        view = self.env['ems.grade_evaluation'].get_evaluation_view(self.main.id, '1')
        lines = self.env['ems.grade_subject_line'].search(view['lines_domain'])
        self.assertEqual(lines.grade_subject_id.subject_id, self.subject | self.own_subject)

    def test_who_grades_the_reinforcement_subject(self):
        """The teacher of the reinforcement while it is open, the main group's tutor from the board."""
        teacher_user = create_role_user(self, 'teacher', 'test_teacher_reinforcement')
        tutor_user = create_role_user(self, 'tutor', 'test_tutor_reinforcement')
        self.env['ems.teaching'].create({
            'teacher_id': create_role_employee(self, teacher_user).id, 'group_id': self.reinforcement.id, 'subject_id': self.subject.id})
        self.main.tutor_id = create_role_employee(self, tutor_user)
        sessions = self._create_evaluation()
        session = sessions.filtered(lambda session: session.group_id == self.reinforcement)
        line = session.grade_outcome_line_ids
        line.with_user(teacher_user).write({'score': 7, 'is_scored': True})
        with self.assertRaises(UserError):
            line.with_user(tutor_user).write({'score': 8, 'is_scored': True})
        write_grade_analysis(sessions)
        self._move(target_state='board')
        start_board(sessions)
        line.with_user(tutor_user).write({'score': 8, 'is_scored': True})
        with self.assertRaises(UserError):
            line.with_user(teacher_user).write({'score': 9, 'is_scored': True})

    def _run_migration(self):
        path = Path(__file__).parent.parent / 'migrations' / '18.0.0.55.11' / 'post-migrate.py'
        spec = importlib.util.spec_from_file_location('migration_55_11', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._open_reinforcement_sessions(self.env)

    def _open_evaluation_without_reinforcement(self):
        """An evaluation opened before the reinforcement groups had their own sessions."""
        sessions = self._create_evaluation()
        sessions.filtered(lambda session: session.group_id == self.reinforcement).unlink()
        return self.env['ems.grade_subject'].search([('group_id', '=', self.reinforcement.id)])

    def test_migration_gives_an_open_evaluation_its_reinforcement_session(self):
        self.assertFalse(self._open_evaluation_without_reinforcement())
        self._run_migration()
        session = self.env['ems.grade_subject'].search([('group_id', '=', self.reinforcement.id)])
        self.assertEqual((session.subject_id, session.round, session.state), (self.subject, '1', 'open'))
        self.assertEqual(session.grade_subject_line_ids.student_id, self.student)
        self.assertTrue(session.planning_id)
        self.assertTrue(self.env['ems.grade_evaluation'].search([('group_id', '=', self.reinforcement.id)]))
        self._run_migration()
        self.assertEqual(self.env['ems.grade_subject'].search_count([('group_id', '=', self.reinforcement.id)]), 1)

    def test_migration_leaves_an_evaluation_already_in_the_board_alone(self):
        self._open_evaluation_without_reinforcement()
        write_grade_analysis(self.env['ems.grade_subject'].search([('group_id', '=', self.main.id)]))
        self._move(target_state='board')
        self._run_migration()
        self.assertFalse(self.env['ems.grade_subject'].search([('group_id', '=', self.reinforcement.id)]))

    def test_the_main_group_is_not_ready_for_the_board_while_its_reinforcement_is_not_graded(self):
        self._create_evaluation()
        evaluation = self.env['ems.grade_evaluation'].search([('group_id', '=', self.main.id)])
        self.assertEqual(evaluation.board_readiness, 'no')
        self.assertIn(f'{self.subject.display_name} [{self.reinforcement.name}] (grades', evaluation.board_missing)

    def test_every_role_has_the_same_rights_on_a_reinforcement_session_as_on_a_main_one(self):
        """Permission audit: with no link to either group, a role reads and grades the reinforcement
        session exactly as it does the main group's."""
        self.env['ems.outcome'].create({
            'code': 'RFSUB2_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': self.own_subject.id})
        sessions = self._create_evaluation()
        main_line = sessions.filtered(lambda session: session.group_id == self.main).grade_outcome_line_ids
        self.assertTrue(main_line)
        reinforcement_line = sessions.filtered(lambda session: session.group_id == self.reinforcement).grade_outcome_line_ids

        def rights(user, line, group):
            try:
                readable = bool(self.env['ems.grade_evaluation'].with_user(user).search_count([('group_id', '=', group.id)]))
            except AccessError:
                readable = False
            try:
                line.with_user(user).write({'score': 5, 'is_scored': True})
                return readable, True
            except Exception:  # AccessError or UserError: either way it is refused
                return readable, False

        for role in ROLE_GROUP_XMLIDS:
            user = create_role_user(self, role, f'test_audit_reinforcement_{role}')
            with self.subTest(role=role):
                self.assertEqual(rights(user, reinforcement_line, self.reinforcement), rights(user, main_line, self.main))
