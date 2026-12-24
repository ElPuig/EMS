from odoo.tests.common import TransactionCase

from .common import create_role_user


class TestTopAdmin(TransactionCase):
    """Who counts as the administrator at the top of the permission pyramid (issue #885)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.academic = create_role_user(cls, 'academic_admin', 'test_top_academic')
        cls.system = create_role_user(cls, 'teacher', 'test_top_system', groups_id=[
            (6, 0, [cls.env.ref('base.group_user').id, cls.env.ref('base.group_system').id])])
        cls.teacher = create_role_user(cls, 'teacher', 'test_top_teacher')

    def _checks(self, user):
        env = self.env(user=user)
        return {
            'helper': env['ems.base'].get_user_is_top_admin(),
            'roll call limits': env['ems.attendance_session_line']._ems_unlimited_roll_call(),
            'absences': env['hr.leave']._ems_is_absence_admin(),
            'ex officio withdrawals': env['ems.ex_officio_withdrawal']._ems_user_is_admin(),
        }

    def test_both_administrators_pass_and_nobody_else(self):
        for user, expected in ((self.academic, True), (self.system, True), (self.teacher, False)):
            for name, result in self._checks(user).items():
                with self.subTest(user=user.login, check=name):
                    self.assertEqual(result, expected)

    def test_sudo_is_system_code_but_never_makes_the_user_an_administrator(self):
        env = self.env(user=self.teacher, su=True)
        self.assertTrue(env['ems.base'].get_user_is_top_admin())
        self.assertFalse(env.user._ems_is_top_admin())
