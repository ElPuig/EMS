# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def _fix_staff_calendars_without_the_staff_flag(env):
    """Issue #992: the own calendar of a staff (ASP) member made before the staff flag existed was
    never flagged, so the blocks saved on it had no type and the Schedule tab hid them while its
    hours summary still counted them. Flags those calendars and types their blocks as a working day."""
    work = env.ref("ems.non_teaching_work")
    env.cr.execute("""
        UPDATE resource_calendar calendar SET is_asp_schedule = TRUE
          FROM hr_employee employee
         WHERE calendar.employee_id = employee.id AND employee.resource_calendar_id = calendar.id
           AND employee.employee_type = 'asp' AND calendar.is_asp_schedule IS NOT TRUE""")
    env.cr.execute("""
        UPDATE resource_calendar_attendance attendance SET non_teaching = %s
          FROM resource_calendar calendar
         WHERE attendance.calendar_id = calendar.id AND calendar.is_asp_schedule AND calendar.employee_id IS NOT NULL
           AND attendance.non_teaching IS NULL AND attendance.subject_id IS NULL""", [work.id])


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _fix_staff_calendars_without_the_staff_flag(env)
