from datetime import timedelta

from odoo.tests import tagged, HttpCase

from .common import create_role_employee, create_role_user, mock_outgoing_email, shift_ems_clock


@tagged('post_install', '-at_install')
class TestSpaceReservationTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A minute's chief and convened people get emails: nothing leaves this box from a test.
        mock_outgoing_email(cls)

    def test_space_reservation_tour(self):
        # The least-privileged role that reserves spaces: a teacher (docs/en/developers/facilities/space_reservation.md).
        teacher = create_role_user(self, 'teacher', 'test_teacher_space_reservation_tour')
        create_role_employee(self, teacher)
        busy = self.env['ems.space'].create({'code': 'TSRT-A', 'name': '000 Tour Busy Space'})
        self.env['ems.space'].create({'code': 'TSRT-B', 'name': '000 Tour Free Space'})
        # The first tour reserves the free space: the third one chooses this one.
        self.env['ems.space'].create({'code': 'TSRT-C', 'name': '000 Tour Spare Space'})
        # 08:00 company time, so the wizard's default (that day at 10:00, one hour) is still ahead
        # whenever the suite runs; the busy space is held across that hour.
        now = shift_ems_clock(self, hour=8.0)
        self.env['ems.space_reservation'].create({
            'space_id': busy.id, 'user_id': teacher.id, 'reason': 'Tour held', 'duration': 3.0,
            'start_datetime': self.env['ems.datetime_utils'].local_datetime_to_utc(now + timedelta(hours=1.5)).replace(tzinfo=None),
        })
        self.start_tour("/odoo", "ems_space_reservation", login="test_teacher_space_reservation_tour")
        self.start_tour("/odoo", "ems_space_reservation_by_space", login="test_teacher_space_reservation_tour")
        self.start_tour("/odoo", "ems_space_reservation_search_again", login="test_teacher_space_reservation_tour")
        # Someone else's reservation opens read only (the teacher may not change it).
        colleague = create_role_user(self, 'teacher', 'test_colleague_space_reservation_tour', name='Tour Colleague')
        others = self.env['ems.space'].create({'code': 'TSRT-D', 'name': '000 Tour Others Space'})
        self.env['ems.space_reservation'].create({
            'space_id': others.id, 'user_id': colleague.id, 'reason': 'Tour colleague reason', 'duration': 1.0,
            'start_datetime': self.env['ems.datetime_utils'].local_datetime_to_utc(now + timedelta(hours=8)).replace(tzinfo=None),
        })
        self.start_tour("/odoo", "ems_space_reservation_others_read_only", login="test_teacher_space_reservation_tour")

    def test_space_reservation_now_line_tour(self):
        teacher = create_role_user(self, 'teacher', 'test_teacher_space_reservation_now')
        create_role_employee(self, teacher)
        self.env['ems.space'].create({'code': 'TSRT-N', 'name': '000 Tour Free Space'})
        # 12:00 company time of a school day, so today's column is on the grid with the line in the
        # middle of it (the clock keeps running from there).
        now = shift_ems_clock(self, hour=12.0, weekdays=(0, 1, 2, 3, 4))
        # Held from 15:00 to 16:00 today: a time typed over it is refused.
        self.env['ems.space_reservation'].create({
            'space_id': self.env['ems.space'].search([('code', '=', 'TSRT-N')]).id, 'user_id': teacher.id,
            'reason': 'Tour held', 'duration': 1.0,
            'start_datetime': self.env['ems.datetime_utils'].local_datetime_to_utc(now + timedelta(hours=3)).replace(tzinfo=None)})
        # The tour ends on the wizard with a time chosen and nothing reserved, on purpose.
        self.allow_end_on_form = True
        self.start_tour("/odoo", "ems_space_reservation_now_line", login="test_teacher_space_reservation_now")

    def test_meeting_absorbs_own_reservation_tour(self):
        """Issue #911, as a Department Chief (the least-privileged role that starts a department
        minute): the room they reserved for 10:00-12:00 is chosen for their 10:00-11:00 meeting."""
        department = self.env['hr.department'].create({'name': '0000 Absorb Tour Department'})
        chief = create_role_user(self, 'department_chief', 'test_chief_absorb_tour')
        department.manager_id = create_role_employee(self, chief, department_id=department.id)
        room = self.env['ems.space'].create({'code': 'TSRT-E', 'name': '000 Tour Absorb Room'})
        first = self.env['ems.space'].create({'code': 'TSRT-F', 'name': '000 Tour First Room'})
        utc = lambda moment: self.env['ems.datetime_utils'].local_datetime_to_utc(moment).replace(tzinfo=None)
        now = shift_ems_clock(self, hour=8.0)
        start = utc(now + timedelta(hours=2))
        minute = self.env['ems.minute'].with_user(chief).sudo().create({
            'type_id': self.env.ref('__import__.minute_type_dep').id, 'department_id': department.id,
            'space_id': first.id, 'start_datetime': start, 'duration': 1.0})
        mine = self.env['ems.space_reservation'].create({
            'space_id': room.id, 'user_id': chief.id, 'reason': 'Tour mine', 'duration': 2.0, 'start_datetime': start})
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_absorbs_own_reservation",
                        login="test_chief_absorb_tour")
        self.assertEqual(minute.space_reservation_ids.space_id, room)
        self.assertEqual((mine.start_datetime, mine.end_datetime), (start + timedelta(hours=1), start + timedelta(hours=2)))
