# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import date

class EmsCourse(models.Model):
	_name = "ems.course"
	_inherit = ["ems.in_use_guard.mixin"]
	_description = "Course: defines a range of time when a course is running (for example: 2024-2025)."
	_order = "start desc"
	_sql_constraints = [
		('unique_course_name', 'unique (name)', 'duplicated course!')
    ]

	name = fields.Char(string="Name", compute="_compute_name", store=True)
	short_code = fields.Char(string="Short code", compute="_compute_short_code", store=True, help="The course written as the centre writes it (2026-27). Used as the year segment of the quality codes.")
	start = fields.Integer(string="Start", default=lambda self: self.env['ems.datetime_utils'].get_local_datetime().year, required=True)
	end = fields.Integer(string="End", default=lambda self: self.env['ems.datetime_utils'].get_local_datetime().year+1, required=True)	

	# 1. Operational Course: For day-to-day operations (Attendance, Grades, Incidents)
	is_current = fields.Boolean(
		string="Current (Operational)", 
		help="Check this box if this course is currently active for daily academic management."
	)

	# 2. Enrollment default Course: For enrollments and new registrations
	is_enrollment_default = fields.Boolean(
		string="Enrollment Default", 
		help="Check this box if this is the default course for new enrollments (usually the upcoming academic year)."
	)

	@api.depends("start", "end")
	def _compute_name(self):
		for course in self:
			course.name = "%s-%s" % (course.start, course.end)

	@api.depends("start", "end")
	def _compute_short_code(self):
		"""The course as the centre writes it everywhere: 2026-27.

		Single source of that string: the quality code sequences take their prefix from here, so
		'2026-27' can never end up spelled two different ways."""
		for course in self:
			course.short_code = "%s-%s" % (course.start, str(course.end)[-2:])

	def date_range(self):
		"""The course's calendar window, as (first day, last day): 1 September of 'start' to
		31 August of 'end'. The model only stores the two years, but anything counting per-course
		(the staff health absence allowance, for one) needs real dates to filter on. Returns False
		for an empty recordset, so callers can test it directly."""
		if not self:
			return False
		self.ensure_one()
		return date(self.start, 9, 1), date(self.end, 8, 31)

	def _ems_course_day(self, boundary, year):
		"""The first ('start') or last ('end') day of classes in 'year', as set in the settings."""
		company = self.env.company
		return date(year, int(company[f'course_{boundary}_month']), company[f'course_{boundary}_day'])

	def _ems_course_start_year(self):
		"""The year the course of today's date started in: a course lasts from its first day of classes
		until the next one's, so from January to August it is the one that began the year before."""
		today = self.env['ems.datetime_utils'].get_local_today()
		return today.year if today >= self._ems_course_day('start', today.year) else today.year - 1

	def _ems_timetable_dates(self):
		"""The (first day, last day) of classes a timetable written today is for (issue #1096), with the
		dates of the settings. It is the course being taught while its classes last; once they end, the
		one that starts next.

		A course that is already ahead of the calendar wins: the centre's current course after an early
		course transition, or any in 'self' (the courses the teachers' own schedules belong to, which a
		study moved before the rest already has). One left behind never does, so a transition still
		pending in September doesn't date the new timetables in the past."""
		today = self.env['ems.datetime_utils'].get_local_today()
		start = today.year if today > self._ems_course_day('end', today.year) else today.year - 1
		start = max([start, *(self | self.env.company.current_course_id).mapped('start')])
		return self._ems_course_day('start', start), self._ems_course_day('end', start + 1)

	@api.model
	def _ems_seed_enrollment_default(self):
		"""Mark an enrollment default when no course carries one, and only then.

		'is_enrollment_default' is live application state, not configuration: the centre
		moves it when it opens the following year's campaign. That is why it must never be
		a column of a course data file - a synced column would silently revert that
		move on the next upgrade, and new enrollments would start landing on the wrong
		course (see CLAUDE.md, "fields that are live application state").

		Leaving it out of the file means something has to set the initial value instead:
		this method, called from post_init_hook (fresh installs) and from the 18.0.0.22.0
		post-migrate (installations created before the column left the file).

		The guard is what makes it safe to re-run: an instance that already flagged a
		course - whichever one, and however it got there - is left untouched. It only
		acts on the "nobody is flagged" state, which is the one that breaks every
		"which course do new enrollments belong to" lookup at once.

		The course chosen is the one after the operational course, since enrollments are
		taken for the year ahead; with no operational course to count from, the earliest
		course is as good a guess as any and the admin can move it from the course form.
		"""
		companies = self.env['res.company'].search([('enrollment_course_id', '=', False)])
		flagged = self.search([('is_enrollment_default', '=', True)], limit=1)
		if flagged:
			# Already decided: only backfill the companies whose selector never got the
			# value (installations that carried the flag before the setting existed).
			companies.enrollment_course_id = flagged
			return self.browse()
		current = self.search([('is_current', '=', True)], limit=1)
		course = self.search([('start', '>', current.start)], order='start asc', limit=1) \
			if current else self.browse()
		course = course or self.search([], order='start asc', limit=1)
		if course:
			# Through the company selector, so the flag and the setting are written by the
			# one method that owns that pairing (_sync_enrollment_course_flag).
			companies.enrollment_course_id = course
			if not course.is_enrollment_default:
				course.is_enrollment_default = True
		return course

	@api.constrains('is_current')
	def _check_unique_current(self):
		for course in self:
			if course.is_current:
				others = self.search([
					('is_current', '=', True),
					('id', '!=', course.id)
				])
				if others:
					raise ValidationError(_("Configuration Error! There can be only one Course marked as 'Current (Operational)' at a time."))

	@api.constrains('is_enrollment_default')
	def _check_unique_enrollment_default(self):
		for course in self:
			if course.is_enrollment_default:
				others = self.search([
					('is_enrollment_default', '=', True),
					('id', '!=', course.id)
				])
				if others:
					raise ValidationError(_("Configuration Error! There can be only one Course marked as 'Enrollment Default' at a time."))
