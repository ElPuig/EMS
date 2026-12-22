from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import create_erasmus_fixtures
from .test_erasmus_mobility import ErasmusMobilityCase


class ErasmusPendingTourMixin:
    """Issue #1001 - "Pendent" in the browser: a teacher (the least-privileged role with the screen)
    and the mobility technician (the team's), each at desktop and phone width."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        erasmus = cls.env['ems.erasmus.pending']._ems_models()
        create_erasmus_fixtures(cls)
        cls.call.name = 'Tour pending call'
        # Only the tour's tasks: the database's own calls give the team theirs (rolled back).
        cls.env['mail.activity'].search([('res_model', 'in', erasmus)]).unlink()
        cls.teacher = create_role_user(cls, 'teacher', 'test_pending_tour_teacher')
        cls.technician = create_role_user(cls, 'erasmus', 'test_pending_tour_technician',
                                          email='technician@example.com')
        secretary = create_role_user(cls, 'secretary', 'test_pending_tour_secretary')
        # A teacher reads the staff calls once published (rule_erasmus_call_staff_own).
        cls.staff_call = cls.env['ems.erasmus.call'].create({
            'name': 'Tour pending staff call', 'audience': 'staff',
            'staff_level_ids': [(6, 0, cls.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, cls.technician.ids)],
            'date_open': fields.Datetime.now() - timedelta(days=1),
            'date_close': fields.Datetime.now() + timedelta(days=10)})
        cls.staff_call.action_publish()
        cls.teacher_task = cls._task(cls.teacher, 'Tour teacher task', record=cls.staff_call)
        for day in range(1, 8):
            cls._task(cls.technician, f'Tour own task {day}', day)
        cls._task(cls.erasmus_user, 'Tour team step', -1)
        cls._task(secretary, 'Tour secretary task', 2)
        cls.call.with_user(cls.technician).message_post(body='Tour bases checked')

    @classmethod
    def _task(cls, user, summary, days=0, record=None):
        return (record or cls.call).sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=user.id, summary=summary,
            date_deadline=cls.env['ems.datetime_utils'].get_local_today() + timedelta(days=days))

    @classmethod
    def _interviews(cls, evaluator, count):
        """`count` interviews already started for `evaluator` (issue #1054: one row)."""
        for index in range(count):
            student = cls.env['res.partner'].create({
                'name': f'Tour interviewed {index}', 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': cls.group.id, 'birth_date': '2000-01-01'})
            application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, student)
            application.interview_date = fields.Datetime.now() - timedelta(hours=1)
            cls.env['ems.erasmus.interview'].create({'application_id': application.id, 'evaluator_id': evaluator.id})

    def test_pending_scores_tour(self):
        evaluator = create_role_user(self, 'teacher', 'test_pending_tour_evaluator')
        self._interviews(evaluator, 3)
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_scores', login=evaluator.login)

    def test_pending_scores_team_tour(self):
        self.erasmus_user.name = 'Tour Coordinator'
        self._interviews(self.erasmus_user, 2)
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_scores_team', login=self.technician.login)

    def test_pending_teacher_tour(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_teacher', login=self.teacher.login)
        self.assertFalse(self.teacher_task.ems_postponed_until, "Brought back.")

    def test_pending_team_tour(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_team', login=self.technician.login)


@tagged('post_install', '-at_install')
class TestErasmusPendingTour(ErasmusPendingTourMixin, HttpCase):
    # Odoo's loader only collects a class's own test methods unless told otherwise.
    allow_inherited_tests_method = True

    def test_scroll_tour(self):
        """Issue #1054: on a computer only, since Odoo lets a phone scroll by itself."""
        for day in range(8, 31):
            self._task(self.technician, f'Tour long task {day}', day)
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_scroll', login=self.technician.login)

    def test_navbar_tour(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_navbar', login=self.teacher.login)

    def test_navbar_narrow_tour(self):
        self.browser_size = '800x700'
        self.technician.lang = 'ca_ES'  # Longer names than in English, where they all fit.
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_navbar_narrow', login=self.technician.login)


@tagged('post_install', '-at_install')
class TestErasmusPendingTourPhone(ErasmusPendingTourMixin, HttpCase):
    allow_inherited_tests_method = True
    browser_size = '390x844'
    touch_enabled = True

    def test_navbar_phone_tour(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_navbar_phone', login=self.teacher.login)


@tagged('post_install', '-at_install')
class TestErasmusIniciStepTour(HttpCase, ErasmusMobilityCase):
    """Issue #1065 - "Continua" opens the form on the step the row names."""

    def test_inici_step_tour(self):
        mock_outgoing_email(self)
        mobility, _second = self._accepted()
        today = self.env['ems.datetime_utils'].get_local_today()
        # Long ago, so that its task goes before anything else of the database.
        mobility.sudo().write({'state': 'preparing', 'date_start': today - timedelta(days=430),
                               'date_end': today - timedelta(days=400)})
        self.env['mail.activity'].search(
            [('res_model', 'in', self.env['ems.erasmus.pending']._ems_models())]).unlink()
        mobility._ems_portal_eu_survey()
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_pending_step', login=self.erasmus_user.login)
        self.assertEqual(mobility.eu_survey_state, 'validated')
