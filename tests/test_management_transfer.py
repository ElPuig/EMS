from datetime import timedelta

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_employee, create_role_user, mock_outgoing_email


@tagged('post_install', '-at_install')
class TestManagementTransfer(TransactionCase):
    """Issue #1007: a teacher of a department of one area, on the staff of another one. The Area
    Manager of the latter acts as their Head of Studies; their Department Chief stays."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        for xmlid in ('ems.role_hos', 'ems.role_dhos', 'ems.role_secretary'):
            cls.env.ref(xmlid).sudo().with_context(ems_syncing_roles=True).write({'employee_ids': [(5, 0, 0)]})
        cls.env.company.director_id = False
        Department = cls.env['hr.department']
        cls.head = create_role_user(cls, 'head_of_studies', 'test_mt_head', name='TMT Head of Studies', email='test_mt_head@example.com')
        cls.deputy = create_role_user(cls, 'head_of_studies', 'test_mt_deputy', name='TMT Deputy', email='test_mt_deputy@example.com')
        cls.chief = create_role_user(cls, 'department_chief', 'test_mt_chief', name='TMT Dept Chief', email='test_mt_chief@example.com')
        cls.teacher_user = create_role_user(cls, 'teacher', 'test_mt_teacher', name='TMT Teacher', email='test_mt_teacher@example.com')
        head, deputy, chief = (create_role_employee(cls, user) for user in (cls.head, cls.deputy, cls.chief))
        cls.school = Department.create({
            'name': 'TMT School', 'is_top_level': True, 'top_level_area': 'academic', 'top_level_role': 'hos',
            'manager_id': head.id})
        cls.vet = Department.create({
            'name': 'TMT VET', 'is_top_level': True, 'top_level_area': 'academic', 'top_level_role': 'dhos',
            'manager_id': deputy.id})
        cls.languages = Department.create({
            'name': 'TMT Languages', 'parent_id': cls.school.id, 'manager_id': chief.id})
        cls.teacher = create_role_employee(cls, cls.teacher_user, department_id=cls.languages.id)

    def _transfer(self):
        self.teacher.transferred_area_id = self.vet

    def _leave(self):
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=14)
        day -= timedelta(days=day.weekday())
        return self.env['hr.leave'].with_user(self.teacher_user).create({
            'employee_id': self.teacher.id, 'holiday_status_id': self.env.ref('ems.leave_type_health').id,
            'request_date_from': day, 'request_date_to': day})

    def test_without_a_transfer_their_own_area_manages_them(self):
        self.assertEqual(self.teacher.leave_manager_id, self.head)
        self.assertEqual(self.teacher.find_head_of_studies().user_id, self.head)
        self.assertFalse(self.teacher.released_user_ids)

    def test_the_other_areas_manager_acts_as_their_head_of_studies(self):
        self._transfer()

        self.assertEqual(self.teacher.parent_id.user_id, self.chief, "their Department Chief stays")
        self.assertEqual(self.teacher.leave_manager_id, self.deputy)
        self.assertEqual(self.teacher.attendance_manager_id, self.deputy)
        self.assertEqual(self.teacher.find_head_of_studies().user_id, self.deputy)
        self.assertEqual(self.teacher._find_attendance_approvers(), self.deputy)
        self.assertEqual(self.teacher.released_user_ids, self.head)
        self.assertTrue(self.teacher._ems_is_attendance_approver(self.deputy))
        self.assertFalse(self.teacher._ems_is_attendance_approver(self.head))

    def test_the_tutor_scope_and_its_search_agree(self):
        self._transfer()
        Employee = self.env['hr.employee']
        for user, expected in ((self.chief, True), (self.deputy, True), (self.head, False)):
            with self.subTest(user=user.name):
                self.assertEqual(user in self.teacher.tutor_scope_user_ids, expected)
                self.assertEqual(
                    self.teacher in Employee.search([('tutor_scope_user_ids', 'in', user.ids)]), expected)

    def test_guards_and_absences_are_organised_by_the_new_area_and_their_chief(self):
        self._transfer()
        Course = self.env['ems.course']
        for user, expected in ((self.chief, True), (self.deputy, True), (self.head, False)):
            with self.subTest(user=user.name):
                self.assertEqual(Course.with_user(user)._is_absence_manager(self.teacher), expected)
                self.assertEqual(Course.with_user(user)._can_move_teacher(self.teacher), expected)
                offered = self.env['hr.employee'].with_user(user).search(
                    self.env['ems.absence_pending'].with_user(user)._domain_employee_id())
                self.assertEqual(self.teacher in offered, expected)

    def test_the_previous_head_neither_reads_nor_enters_a_detected_absence(self):
        self._transfer()
        Pending = self.env['ems.absence_pending']
        today = self.env['ems.datetime_utils'].get_local_today()
        vals = {'employee_id': self.teacher.id,
                'date_from': f'{today + timedelta(days=7)} 08:00:00',
                'date_to': f'{today + timedelta(days=7)} 10:00:00'}
        with self.assertRaises(AccessError):
            Pending.with_user(self.head).create(dict(vals))

        pending = Pending.with_user(self.deputy).create(dict(vals))

        self.assertFalse(Pending.with_user(self.head).search([('id', '=', pending.id)]))
        self.assertEqual(Pending.with_user(self.chief).search([('id', '=', pending.id)]), pending)

    def test_only_the_new_area_decides_on_their_requests(self):
        self._transfer()
        leave = self._leave()

        self.assertEqual(leave.sudo().activity_ids.user_id, self.deputy)
        as_head = leave.with_user(self.head)
        self.assertFalse(as_head.is_absence_head)
        self.assertFalse(as_head.can_approve)
        with self.assertRaises(AccessError):
            as_head.action_approve()
        with self.assertRaises(AccessError):
            as_head.action_refuse()
        with self.assertRaises(AccessError):
            as_head.write({'request_hour_from': '9'})

        leave.with_user(self.deputy).action_approve()

        self.assertEqual(leave.state, 'validate')

    def test_a_pending_request_is_handed_over(self):
        leave = self._leave()
        self.assertEqual(leave.sudo().activity_ids.user_id, self.head)

        self._transfer()

        self.assertEqual(leave.sudo().activity_ids.user_id, self.deputy)
        self.assertIn(self.deputy.partner_id, leave.sudo().message_partner_ids)
        self.assertNotIn(self.head.partner_id, leave.sudo().message_partner_ids)

    def test_they_count_in_the_new_area(self):
        self._transfer()
        Employee = self.env['hr.employee']
        self.assertIn(self.teacher, Employee.search(Employee._ems_area_domain(self.vet)))
        self.assertNotIn(self.teacher, Employee.search(Employee._ems_area_domain(self.school)))
        self.assertEqual(
            self.env['ems.staff_walkout_report']._get_employee_areas(self.teacher), {self.teacher.id: self.vet.id})

    def test_a_new_manager_of_the_area_takes_over(self):
        self._transfer()
        other = create_role_user(self, 'head_of_studies', 'test_mt_other', name='TMT Other Deputy',
                                 email='test_mt_other@example.com')
        self.vet.manager_id = create_role_employee(self, other)

        self.assertEqual(self.teacher.leave_manager_id, other)
