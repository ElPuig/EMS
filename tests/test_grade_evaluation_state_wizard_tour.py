from datetime import date, datetime

from odoo.tests.common import HttpCase, tagged

from .common import create_level_study_group, create_role_user, mock_outgoing_email, next_student_id


@tagged('post_install', '-at_install')
class TestGradeEvaluationStateWizardTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'TGSSW',
            level={'name': 'Test Level (Grade Session State Wizard Tour)'},
            study={'code': 'TGSSW001', 'name': 'Test Study (Grade Session State Wizard Tour)', 'date': date.today()},
        )
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TGSSW001', 'acronym': 'TGSSW', 'name': 'Test Subject (Grade Session State Wizard Tour)',
            'study_ids': [(4, cls.study.id)],
        })
        cls.teacher_employee = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Grade Session State Wizard Tour)', 'employee_type': 'teacher',
        })
        cls.grade_subject = cls.env['ems.grade_subject'].create({
            'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': '1',
            'teacher_id': cls.teacher_employee.id,
        })
        # The Head of Studies changes the states (issue #878), the least-privileged role allowed.
        cls.hos_user = create_role_user(cls, 'head_of_studies', 'tour_hos_state_wizard')

    def test_grade_evaluation_state_wizard_apply_tour(self):
        self.assertEqual(self.grade_subject.state, 'open')

        self.start_tour("/odoo/action-ems.action_grade_evaluation_list", "ems_grade_evaluation_state_wizard_apply", login="tour_hos_state_wizard")

        self.assertEqual(self.grade_subject.state, 'board')
        self.assertEqual(self.grade_subject.evaluation_id._ems_board_minutes().duration, 0.5)

    def test_grade_evaluation_modify_selected_tour(self):
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_evaluation_modify_selected", login="tour_hos_state_wizard")
        self.assertEqual(self.grade_subject.state, 'board')

    def test_grade_subject_state_publish_tour(self):
        self.grade_subject.evaluation_id.state = 'ready'
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_subject_state_publish", login="tour_hos_state_wizard")
        self.assertEqual(self.grade_subject.state, 'published')
        # Typed in the centre's timezone (issue #1031): a day alone starts at 00:00.
        utils = self.env['ems.datetime_utils']
        self.assertEqual(self.grade_subject.claim_date_from, utils.start_of_local_day(date(2099, 1, 10)))
        self.assertEqual(self.grade_subject.claim_date_to,
                         utils.datetime_to_odoo(utils.time_float_to_utc_datetime(date(2099, 1, 15), 12.0)))

    def _graded_student(self):
        """The evaluation with one student and one outcome; returns the outcome."""
        student = self.env['res.partner'].create({
            'name': 'TGSSW Student', 'contact_type': 'student', 'student_id': next_student_id()})
        outcome = self.env['ems.outcome'].create({
            'code': 'TGSSW001_01RA', 'acronym': 'RA1', 'name': 'Outcome (State Wizard Tour)', 'subject_id': self.subject.id})
        self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.grade_subject.fill_students()
        return outcome

    def test_grade_evaluation_closing_gaps_tour(self):
        self._graded_student()
        self.grade_subject.write({'round': '3'})
        self.grade_subject.evaluation_id.write({
            'state': 'published', 'claim_date_from': datetime(2030, 1, 1), 'claim_date_to': datetime(2030, 1, 5)})
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_evaluation_closing_gaps", login="tour_hos_state_wizard")
        self.assertEqual(self.grade_subject.state, 'published')

    def test_grade_subject_forbid_provisional_tour(self):
        outcome = self._graded_student()
        line = self.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == outcome)
        line.write({'score': 6, 'is_scored': True})
        self.grade_subject.provisional_outcome_ids = outcome
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_subject_forbid_provisional", login="tour_hos_state_wizard")
        self.assertFalse(self.grade_subject.allow_provisional or line.is_provisional)

    def test_grade_subject_reschedule_board_tour(self):
        self.env['ems.minute']._ems_book_boards(
            self.grade_subject.evaluation_id, {self.group.id: (datetime(2030, 12, 20, 9, 0), self.env['ems.space'], datetime(2030, 12, 20, 10, 0))})
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_subject_reschedule_board", login="tour_hos_state_wizard")
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '1')])
        self.assertEqual(minute.date, date(2030, 12, 22))

    def test_grade_subject_delete_unused_tour(self):
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_subject_delete_unused", login="tour_hos_state_wizard")
        self.assertFalse(self.grade_subject.exists())
