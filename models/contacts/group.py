# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError

from ..shared.attendance_mixin import EMS_SKIP_GROUP_CLASSROOM_CASCADE

# Issue #676: what the halves of a split group share. Changing one on a half changes it on the others.
JOINABLE_SHARED_FIELDS = ("tutor_id", "delegate_id", "subdelegate_id")


class EmsGroup(models.Model):
	_name = "ems.group"
	_description = "Groups: Where the students are assigned to."
	_inherit = ["mail.thread", "mail.activity.mixin", "ems.mine_first_mixin"]
	_order = "name"

	active = fields.Boolean(default=True, help="A group that won't be used this course but may come back in a "
		"future one (e.g. a cycle not running this year) should be archived instead of deleted, so it can be "
		"reactivated later instead of being recreated as a duplicate.")
	group_type = fields.Selection(
		selection=[('main', 'Main'), ('reinforcement', 'Reinforcement')],
		string="Group Type", required=True, default="main",
		help="Main: the group a student is enrolled in (main_group_id), with a tutor, a delegate, a sub-delegate and a "
			"single study/level. Reinforcement: appears in the teaching schedule like any other group, but has no "
			"tutor/delegate/sub-delegate and can mix "
			"students from different main groups and studies.")
	course = fields.Integer(string="Course")
	acronym = fields.Char(string="Acronym")
	external_id = fields.Char(string="External ID", help="Esfera (SAGA) group code, e.g. 'ESO LOEM101'.")
	name = fields.Char(string="Name", compute="_compute_name", store=True, readonly=False) #should not be edited manually for 'main' groups
	notes = fields.Text(string="Notes")

	level_id = fields.Many2one(string='Level', comodel_name='ems.level')
	study_id = fields.Many2one(string="Study", comodel_name="ems.study")
	tutor_id = fields.Many2one(string="Tutor", comodel_name="hr.employee", domain="[('employee_type', '=', 'teacher')]")
	teaching_user_ids = fields.Many2many(string="Users teaching the group", comodel_name="res.users", compute="_compute_teaching_user_ids",
										 search="_search_teaching_user_ids", compute_sudo=True,
										 help="Whoever teaches any subject to the group (and their substitutes): the record rules that let them read its evaluation board (issue #958).")

	# Issue #676: chosen among the students of the group and of its other halves, since they share it.
	delegate_id = fields.Many2one(string="Delegate", comodel_name="res.partner", domain="[('contact_type', '=', 'student'), ('main_group_id', 'in', joinable_group_ids + [id])]")
	# Issue #574: stands in for the delegate; same students to pick from, never the delegate themselves.
	subdelegate_id = fields.Many2one(string="Sub-delegate", comodel_name="res.partner", domain="[('contact_type', '=', 'student'), ('main_group_id', 'in', joinable_group_ids + [id]), ('id', '!=', delegate_id)]")
	space_id = fields.Many2one(string="Reference classroom", comodel_name="ems.space",
		help="Updated automatically whenever the group's schedule changes: the classroom of its tutorship or, "
			"if its schedule has no tutorship, the classroom where it spends the most teaching hours. "
			"It can also be set by hand: the group's classes still in the old classroom move to the new one.")

	# Issue #622: whose students these are - its study's department or, for a reinforcement group
	# (which has no study), those of its main groups' studies. Their chiefs organise the absences
	# of this group's classes (see ems.course._is_absence_manager). Not stored: always follows
	# the studies.
	managing_department_ids = fields.Many2many(
		string="Managed by the departments", comodel_name="hr.department",
		compute="_compute_managing_department_ids", compute_sudo=True,
		help="The departments whose chiefs can organise the absences of this group's classes, besides each absent "
			"teacher's own chain of command: the one set on its study or, for a reinforcement group, on the studies "
			"of its main groups.")

	# Issue #611: a split or optative class is a group of its own ('ESO1A G1', 'Francès (1r ESO)'), so
	# without this link the main group's schedule has a hole wherever its students are split. A
	# reinforcement group can belong to several main groups (an optative mixes a whole course).
	parent_group_ids = fields.Many2many(string="Main groups", comodel_name="ems.group", relation="ems_group_parent_rel",
		column1="subgroup_id", column2="parent_id", domain="[('group_type', '=', 'main')]",
		help="The main groups whose students attend this group's classes. Its classes are also shown in the "
			"schedule of each of them.")
	subgroup_ids = fields.Many2many(string="Subgroups", comodel_name="ems.group", relation="ems_group_parent_rel",
		column1="parent_id", column2="subgroup_id")
	# The main groups are set by hand: a split or an optative of a level whose enrolment is not done
	# in EMS has no enrolled student to read them from, and a group's schedule is planned before
	# anybody enrols. When students are enrolled, this says which of their main groups are missing.
	missing_parent_group_ids = fields.Many2many(string="Main groups of its students not set",
		comodel_name="ems.group", compute="_compute_missing_parent_group_ids",
		help="The main groups of this group's enrolled students that are not among its main groups.")
	# Issue #676: the other halves of the same split group, which the guard duty board may teach
	# together (issue #660). Set by hand: sharing a lesson is not enough (DAM2A and DAM2B share some
	# without being halves). Always mutual. The halves usually share their tutor, delegate and
	# sub-delegate (JOINABLE_SHARED_FIELDS), but may have their own (issue #688): only blanks are
	# filled on their own, see _mirror_joinable_groups.
	joinable_group_ids = fields.Many2many(string="Joins with", comodel_name="ems.group", relation="ems_group_joinable_rel",
		column1="group_id", column2="joinable_id", domain="[('id', '!=', id)]",
		help="The other halves of the same split group. When a teacher is away, the guard duty board can propose "
			"that a teacher who teaches them the same subject teaches both halves together. Setting it on one half "
			"sets it on the other too. A half with no tutor, delegate or sub-delegate takes the other half's; "
			"replacing one it already has is asked first.")
	main_student_ids = fields.One2many(string="Students", comodel_name="res.partner", inverse_name="main_group_id", domain="[('contact_type', '=', 'student')]")
	enrolled_student_ids = fields.Many2many(string="Enrolled", comodel_name="res.partner", compute="_compute_enrolled_student_ids")
	enrollment_view_ids = fields.One2many(string="Enrollment", comodel_name="ems.enrollment_view", inverse_name="group_id", compute="_compute_enrollment_ids") # Contains the same data as enrolled_student_ids but filtered for the current group (sadly, it cannot be filtered on view...)
	shift = fields.Selection(selection=[('morning', 'Morning'),('afternoon', 'Afternoon'),],string="Shift",help="Morning or afternoon shift for this group.")
	# NOTE: issue #405 - see docs/en/developers/contacts/group.md's "Classroom change propagation"
	# section. Counts this group's 'resource.calendar.attendance' rows still flagged
	# 'space_pending_group_sync' (a room collision write() couldn't resolve on its own when the
	# group's own classroom last changed) - drives a persistent banner on the form with a button
	# opening 'ems.group_classroom_change_wizard', instead of a one-shot dialog that could be missed.
	pending_classroom_conflict_count = fields.Integer(string="Pending classroom conflicts", compute="_compute_pending_classroom_conflict_count")
	# NOTE: issue #446 - same gate as 'hr.employee.can_edit_schedule' (drives the Edit/Import/New
	# buttons on the teacher's own Schedule tab), mirrored here so the group form's own Schedule
	# tab knows whether to show its inline topic/classroom edit affordance (see
	# 'ReadonlyScheduleGridField', schedule_grid_readonly_field.js). Not stored - a plain
	# per-request permission check, same as the teacher's own field.
	can_edit_schedule = fields.Boolean(string="Can edit schedule", compute="_compute_can_edit_schedule", compute_sudo=True)


	def _compute_teaching_user_ids(self):
		by_group = defaultdict(lambda: self.env["hr.employee"])
		for teaching in self.env["ems.teaching"].sudo().search([("group_id", "in", self.ids)]):
			by_group[teaching.group_id.id] |= teaching.teacher_id
		for group in self:
			group.teaching_user_ids = by_group[group.id].acting_user_ids

	def _search_teaching_user_ids(self, operator, value):
		employees = self.env["hr.employee"].sudo().search([("acting_user_ids", operator, value)])
		return [("id", "in", self.env["ems.teaching"].sudo().search([("teacher_id", "in", employees.ids)]).group_id.ids)]

	@api.depends("group_type", "study_id.acronym", "course", "acronym")
	def _compute_name(self):
		for group in self:
			#TODO: validate the uniqueness
			if group.group_type == "main":
				# 'study_id'/'course'/'acronym' can be transiently empty right after switching from
				# 'reinforcement' back to 'main' (before the user fills them in) — building the string
				# anyway would render literal "False"/"0" instead of a blank name.
				group.name = "%s%s%s" % (group.study_id.acronym, group.course, group.acronym) \
					if group.study_id and group.course and group.acronym else False
			elif not group.name:
				group.name = group.acronym or group.external_id or _("New Reinforcement Group")

	@api.onchange("group_type")
	def _onchange_group_type(self):
		# NOTE: only clears the group's OWN fields (visible to the user before Save, so nothing is lost
		# without them seeing it happen first). Existing 'main_student_ids' (other res.partner records
		# pointing here via main_group_id) are deliberately NOT touched here — see
		# '_check_group_type_fields' below, which blocks the switch instead of silently orphaning them.
		for group in self:
			if group.group_type == "reinforcement":
				group.level_id = False
				group.study_id = False
				group.course = False
				group.acronym = False
				group.tutor_id = False
				group.delegate_id = False
				group.subdelegate_id = False

	@api.constrains("group_type", "level_id", "study_id", "course", "acronym", "tutor_id", "delegate_id", "subdelegate_id")
	def _check_group_type_fields(self):
		for group in self:
			if group.group_type == "main":
				if not (group.level_id and group.study_id and group.course and group.acronym):
					raise ValidationError(_("A main group requires a level, a study, a course and an acronym."))
			elif group.group_type == "reinforcement":
				if group.level_id or group.study_id or group.tutor_id or group.delegate_id or group.subdelegate_id:
					raise ValidationError(_("A reinforcement group cannot have a level, a study, a tutor, a delegate or a "
						"sub-delegate: it is meant to mix students from different main groups and studies."))
				if group.main_student_ids:
					raise ValidationError(_("This group has %d student(s) enrolled as their main group. Reassign them to "
						"another group before converting this one to reinforcement.") % len(group.main_student_ids))
			if group.delegate_id and group.delegate_id == group.subdelegate_id:
				raise ValidationError(_("The delegate and the sub-delegate of a group must be different students."))

	@api.constrains("group_type", "parent_group_ids")
	def _check_parent_groups(self):
		for group in self:
			if group.parent_group_ids and group.group_type != "reinforcement":
				raise ValidationError(_("Only a reinforcement group can belong to main groups."))
			if group.parent_group_ids.filtered(lambda parent: parent.group_type != "main"):
				raise ValidationError(_("A reinforcement group can only belong to main groups."))

	@api.constrains("group_type", "joinable_group_ids")
	def _check_joinable_groups(self):
		for group in self:
			if group.joinable_group_ids.filtered(lambda half: half.group_type != group.group_type):
				raise ValidationError(_("The halves of a split group must be of the same type: two main groups or two "
					"reinforcement groups."))

	def _compute_enrolled_student_ids(self):
		for group in self:
			group.enrolled_student_ids = self.env["ems.enrollment"].search([("group_id", "=", group.id)]).mapped("student_id") or False

	@api.depends("group_type", "parent_group_ids")
	def _compute_missing_parent_group_ids(self):
		for group in self:
			if group.group_type != "reinforcement":
				group.missing_parent_group_ids = False
				continue
			main_groups = group.enrolled_student_ids.filtered("active").main_group_id.filtered(
				lambda main: main.group_type == "main")
			group.missing_parent_group_ids = main_groups - group.parent_group_ids

	def _compute_enrollment_ids(self):
		# NOTE: deliberately a compute WITH side effects (delete + recreate ems.enrollment_view
		# rows) rather than a pure read — the only way found to expose "enrollment_view_ids
		# filtered to just this group" as a One2many, since Odoo can't filter a computed
		# relation server-side the way a stored inverse can. ems.enrollment_view is a
		# TransientModel (auto-vacuumed), so the churn is cheap, but this does mean every read
		# of an unset/stale enrollment_view_ids re-runs a delete+insert, not just a select —
		# worth knowing if this model's read patterns ever become a hot path.
		# sudo() (bug found 2026-09-06): this delete+recreate is internal scratch-data
		# bookkeeping for a computed field, not a real action the viewing user is taking - it
		# used to run as whoever opened the group's form, so a teacher/tutor (perm_create=0,
		# perm_unlink=0 on ems.enrollment_view - read-only by design) got an AccessError from
		# simply opening any group's form at all.
		EnrollmentView = self.env['ems.enrollment_view'].sudo()
		for group in self:
			EnrollmentView.search([('group_id', '=', group.id)]).unlink()
			group.enrollment_view_ids = False
			# Sources:
			# 	https://www.odoo.com/documentation/16.0/developer/reference/backend/orm.html?highlight=read_group#search-read
			#	https://www.cybrosys.com/odoo/odoo-books/odoo-15-development/ch15/grouped-data/
			for student in self.env['ems.enrollment'].read_group(domain=[('group_id', '=', group.id)], fields=['student_id'], groupby=['student_id']):
				sid = student['student_id'][0]
				subs = self.env["ems.enrollment"].search([("group_id", "=", group.id), ('student_id', '=', sid)]).mapped("subject_id")

				# Source: https://www.odoo.com/fi_FI/forum/apua-1/how-to-insert-value-to-a-one2many-field-in-table-with-create-method-28714
				EnrollmentView.create({
					"group_id": group.id,
					"student_id": sid,
					"subject_ids": subs,
				})

	def _compute_pending_classroom_conflict_count(self):
		Attendance = self.env['resource.calendar.attendance']
		for group in self:
			group.pending_classroom_conflict_count = Attendance.search_count([
				('group_ids', '=', group.id),
				('space_pending_group_sync', '=', True),
			])

	@api.depends("study_id.managing_department_id", "parent_group_ids.study_id.managing_department_id")
	def _compute_managing_department_ids(self):
		for group in self:
			group.managing_department_ids = (group.study_id | group.parent_group_ids.study_id).managing_department_id

	def _ems_class_windows(self):
		"""Issues #800, #828: each weekday's class time of these groups, {weekday: (hour_from, hour_to)},
		from the first class to the last one of any of them, from their schedule (not each student's:
		cheaper, and close enough to tell school hours from the night or a weekend). Empty with no
		schedule."""
		windows = {}
		for slot in self.env['resource.calendar.attendance'].sudo().search_read(
				[('group_ids', 'in', self.ids), ('display_type', '=', False), ('calendar_id.active', '=', True)],
				['dayofweek', 'hour_from', 'hour_to']):
			day = int(slot['dayofweek'])
			start, end = windows.get(day, (24.0, 0.0))
			windows[day] = (min(start, slot['hour_from']), max(end, slot['hour_to']))
		return windows

	def _ems_school_send_time(self, moment=None):
		"""Issue #800: when an email to this group's students may go, from `moment` (naive UTC, now
		by default). False to send it then: during its classes on a school day, or when the group has
		no schedule. Otherwise the start of its next classes (naive UTC), skipping weekends, public
		holidays and school breaks (ems.datetime_utils.ems_class_send_moment)."""
		self.ensure_one()
		moment = moment or fields.Datetime.now()
		send = self.env['ems.datetime_utils'].ems_class_send_moment(moment, self._ems_class_windows())
		return send != moment and send

	def _ems_walkout_allowed(self):
		"""Issue #800: whether this group may call a student walkout, by its level and course
		(Settings > Student Walkout Settings)."""
		self.ensure_one()
		return self.group_type == "main" and bool(self.level_id) and self.level_id._ems_allows_walkout(self.course)

	@api.model
	def _ems_my_ids(self):
		"""The groups the user tutors or teaches, also as a substitute (acting_user_ids, issue #748)."""
		uid = self.env.uid
		taught = self.env['ems.teaching'].sudo().search([('teacher_id.acting_user_ids', '=', uid)]).group_id
		return self.sudo().search(['|', ('tutor_id.acting_user_ids', '=', uid), ('id', 'in', taught.ids)]).ids

	@api.model
	def _managed_by_departments_domain(self, departments):
		"""Domain of the groups these departments, or one of their sub-departments, manage (issue
		#622): through the group's study or, for a reinforcement group, its main groups' studies -
		the same reading as managing_department_ids, which is not searchable."""
		return ['|', ('study_id.managing_department_id', 'child_of', departments.ids),
				('parent_group_ids.study_id.managing_department_id', 'child_of', departments.ids)]

	def _absence_manager_users(self):
		"""The users who organise the absences of this group's classes (issue #622): the chiefs
		of the departments that manage it, whoever heads a department or area they hang from,
		and the Director. Empty when no department manages the group."""
		self.ensure_one()
		departments = self.sudo().managing_department_ids
		if not departments:
			return self.env['res.users']
		return departments._chief_users() | self.env.company.sudo().director_id.user_id

	def _compute_can_edit_schedule(self):
		can_edit = self.env.user.has_group('ems.group_department_chief')
		for group in self:
			group.can_edit_schedule = can_edit

	def _sanitize_group_type_vals(self, vals):
		# NOTE: '_onchange_group_type' already does this client-side, purely so the user SEES the fields
		# clear before Save — it cannot be the only place this happens: it never runs for a write() that
		# doesn't go through this exact form (RPC, batch action, an import), and even in the form its
		# timing relative to other onchange/compute triggers isn't something to depend on. This is the
		# actual guarantee that '_check_group_type_fields' below never rejects a plain group_type switch.
		group_type = vals.get("group_type")
		if group_type == "reinforcement":
			for field in ("level_id", "study_id", "course", "acronym", "tutor_id", "delegate_id", "subdelegate_id"):
				vals.setdefault(field, False)
			# A main group turned into a reinforcement one no longer has subgroups of its own.
			vals.setdefault("subgroup_ids", [(5, 0, 0)])
		elif group_type == "main":
			vals.setdefault("parent_group_ids", [(5, 0, 0)])

	def _sync_tutor_role(self, employees):
		"""Keep 'employees' Tutor role and security groups in sync with whether they
		currently tutor at least one group. Shared by create() (a group created with
		tutor_id already set) and write() (tutor_id assigned/reassigned/cleared later) so
		both paths behave the same way instead of only write() doing the sync. As superuser: it
		follows from a change the user may make (a Department Chief sets a group's tutor), but the
		user may not edit employees (issue #676)."""
		employees.sudo().update_tutor_role()
		employees._sync_security_groups()

	def _raise_if_archived_duplicate(self, groups):
		# 'name' (e.g. 'DAM1A') is the group's real-world identity and is confirmed unique in
		# practice: a group not running this course may well come back in a future one, so the
		# right move is to reactivate the existing (archived) record, not create a second one
		# with the same name. Raised from inside a savepoint (see create()/write() below), so
		# the offending create/rename never actually persists once this propagates out.
		for group in groups:
			archived = self.with_context(active_test=False).search([
				("name", "=", group.name), ("active", "=", False), ("id", "!=", group.id),
			], limit=1)
			if archived:
				raise RedirectWarning(
					_("A group named \"%s\" already exists but is archived. Reactivate it instead "
						"of creating a duplicate?") % group.name,
					self.env.ref("ems.action_server_group_reactivate").id,
					_("Reactivate"),
					{"active_model": self._name, "active_id": archived.id, "active_ids": archived.ids},
				)

	@api.model_create_multi
	def create(self, vals_list):
		for vals in vals_list:
			self._sanitize_group_type_vals(vals)
		with self.env.cr.savepoint():
			groups = super().create(vals_list)
			self._raise_if_archived_duplicate(groups)
		self._sync_tutor_role(groups.mapped('tutor_id'))
		groups.filtered('joinable_group_ids')._mirror_joinable_groups({})
		return groups

	def _mirror_joinable_groups(self, before):
		"""Keep 'Joins with' mutual (issue #676): every group added to (removed from) a group's
		halves gets (loses) that group too. Linking only fills blanks (issue #688): a half just added
		takes this group's tutor, delegate and sub-delegate where it has none, and this group the
		half's where it has none. Replacing a value either side already has is the form's question
		(see get_joinable_confirmation_message). `before`: `{group id: its previous halves}`."""
		Group = self.env['ems.group']
		for group in self:
			previous = before.get(group.id, Group)
			added = group.joinable_group_ids - previous
			sources = {field: added.filtered(field)[:1] for field in JOINABLE_SHARED_FIELDS if not group[field]}
			blanks = {field: source[field].id for field, source in sources.items() if source}
			if blanks:
				group.with_context(ems_skip_joinable_mirror=True).write(blanks)
			for half in added:
				half.with_context(ems_skip_joinable_mirror=True).write({
					'joinable_group_ids': [(4, group.id)],
					**{field: group[field].id for field in JOINABLE_SHARED_FIELDS if group[field] and not half[field]}})
			for half in previous - group.joinable_group_ids:
				half.with_context(ems_skip_joinable_mirror=True).write({'joinable_group_ids': [(3, group.id)]})

	def _fill_joinable_blanks(self, fields_):
		"""A later change of shared `fields_` reaches only the halves that have none (issue #688):
		replacing a half's own (a co-tutor) is the form's question."""
		for group in self:
			for half in group.joinable_group_ids:
				blanks = {field: group[field].id for field in fields_ if group[field] and not half[field]}
				if blanks:
					half.with_context(ems_skip_joinable_mirror=True).write(blanks)

	def get_joinable_confirmation_message(self, joinable_ids, values):
		"""RPC-callable from the group form before saving (issue #688): which halves in
		`joinable_ids` (the form's, `self` empty when new) would get a tutor, delegate or
		sub-delegate of `values` (`{field: id or False}`, as on the form) in place of one of their
		own: those being linked, for every shared value, and those already linked, for the values
		this save changes (a difference already there, a co-tutor say, is kept). Saving never
		replaces them by itself: the form asks, and replicates (action_replicate_joinable_fields)
		only if told to. `{'message', 'replicate': [[half id, field]]}`, or False when nothing
		would be lost."""
		self.check_access('write')
		linked = self.joinable_group_ids
		lines, replicate = [], []
		for half in self.browse(joinable_ids):
			for field in JOINABLE_SHARED_FIELDS:
				current, new = half[field], values.get(field)
				if not new or not current or current.id == new or (half in linked and self[field].id == new):
					continue
				lines.append(_("%(group)s: %(field)s %(current)s will be replaced by %(new)s.",
					group=half.name, field=self._fields[field].get_description(self.env)['string'],
					current=current.display_name, new=current.browse(new).display_name))
				replicate.append([half.id, field])
		if not lines:
			return False
		return {'message': "\n".join([
			_("The halves of a split group usually share their tutor, delegate and sub-delegate. If you replicate them:"),
			*lines,
			"",
			_("Replicate them, or keep each half's own (co-tutors, a delegate per half)?"),
		]), 'replicate': replicate}

	def action_replicate_joinable_fields(self, replicate):
		"""Called by the group form after saving, when the user chose to replicate (issue #688):
		gives each half of `replicate` (`[[half id, field]]`, see get_joinable_confirmation_message)
		this group's value of that field."""
		self.ensure_one()
		self.check_access('write')
		for half_id, field in replicate:
			half = self.browse(half_id)
			if half not in self.joinable_group_ids or field not in JOINABLE_SHARED_FIELDS:
				raise UserError(_("Only the tutor, delegate and sub-delegate of a group's other halves can be replicated."))
			half.with_context(ems_skip_joinable_mirror=True).write({field: self[field].id})

	def _archive_confirmation_message(self):
		# Archiving is always allowed (it never removes/unenrolls anyone) - this only builds the
		# confirmation message when there's something worth confirming (at least one active
		# student). Shared by the write()-time safety net below and by
		# 'get_archive_confirmation_message()', which the client calls proactively so it can show
		# its OWN dialog (proper title, "Proceed"/"Cancel" labels) instead of ever letting Odoo's
		# generic RedirectWarning dialog ("Odoo Warning" title, no control over button styling) be
		# what the user actually sees.
		# 'main' groups: membership is main_group_id's inverse (main_student_ids), already
		# active_test-filtered by default. 'reinforcement' groups have no membership field of
		# their own since 'reinforcement_student_ids' was removed (2026-09-07, see group.md) -
		# 'enrolled_student_ids' (derived from ems.enrollment.group_id) is what a reinforcement
		# group's real members look like, and needs an explicit .filtered("active") since it's
		# built via mapped() rather than an inverse search. Counting BOTH fields for every group
		# (like a plain sum would) would double-count a 'main' group's students, who normally
		# also show up in 'enrolled_student_ids' via their own subject enrollments.
		count = 0
		for group in self:
			if group.group_type == "reinforcement":
				count += len(group.enrolled_student_ids.filtered("active"))
			else:
				count += len(group.main_student_ids)
		if not count:
			return False
		return "\n\n".join([
			_("This group still has %(count)s active student(s) as members.") % {"count": count},
			_("Archiving is allowed and will not remove or unenroll any student. The group's "
				"member list stays exactly as it is, they simply won't appear in the default "
				"(non-archived) views anymore."),
			_("If these students are still here because the end-of-course transition hasn't run "
				"yet, that process will move or clear them from this group when it does, the same "
				"as for any other group. Archiving this one now has no effect on that, and doesn't "
				"need to wait for it either."),
			_("Do you want to archive this group anyway?"),
		])

	def get_archive_confirmation_message(self):
		"""RPC-callable: returns the confirmation message (or False if none is needed) so
		EmsGroupFormController/EmsGroupListController can show their own dialog BEFORE ever
		calling archive - the normal, expected path. write()'s own guard below still exists as a
		safety net for anything that archives outside that UI (a direct ORM call, an import
		script, an RPC client), where it falls back to the plainer RedirectWarning dialog."""
		return self._archive_confirmation_message()

	def _raise_if_archiving_active_students(self):
		# Self-retriggering RedirectWarning, same pattern Odoo core uses for e.g.
		# account.account's Unmerge: the button re-runs this same write() with a context flag
		# that skips the check the second time, so declining (closing the dialog) leaves the
		# group untouched - nothing has been written yet at the point this raises.
		if self.env.context.get("ems_group_archive_confirmed"):
			return
		message = self._archive_confirmation_message()
		if not message:
			return
		raise RedirectWarning(
			message,
			self.env.ref("ems.action_server_group_confirm_archive").id,
			_("Proceed"),
			{"active_model": self._name, "active_ids": self.ids},
		)

	def write(self, vals):
		self._sanitize_group_type_vals(vals)
		if vals.get("active") is False:
			self._raise_if_archiving_active_students()
		old_tutor = self.tutor_id
		# NOTE: captured before super().write() - need each group's OWN previous room to detect who
		# actually changed and what to move away from (see _propagate_classroom_change below).
		old_space_by_group = {group.id: group.space_id for group in self} if 'space_id' in vals else {}
		name_affecting = vals.keys() & {"name", "course", "acronym", "study_id", "group_type", "external_id"}
		skip_mirror = self.env.context.get('ems_skip_joinable_mirror')
		mirror = 'joinable_group_ids' in vals and not skip_mirror
		shared = [] if skip_mirror else [field for field in JOINABLE_SHARED_FIELDS if field in vals]
		old_halves = {group.id: group.joinable_group_ids for group in self} if mirror else {}
		# Issue #708: the groups whose managing departments may change with this write.
		departments_affecting = vals.keys() & {"study_id", "parent_group_ids", "subgroup_ids"}
		affected = self | self.subgroup_ids if departments_affecting else self.browse()
		with self.env.cr.savepoint():
			res = super(EmsGroup, self).write(vals)
			if name_affecting:
				self._raise_if_archived_duplicate(self)
		if mirror:
			self._mirror_joinable_groups(old_halves)
		if shared:
			self.filtered('joinable_group_ids')._fill_joinable_blanks(shared)
		new_tutor = self.tutor_id

		if departments_affecting:
			self.env['hr.employee']._gw_enqueue_group_changes(
				[('teaching_ids.group_id', 'in', (affected | self.subgroup_ids).ids)])
		if 'tutor_id' in vals:
			# NOTE: tutor_id field changes when the tutor is assigned from the teacher form, but the old tutor's role
			# should be updated and must be done from here once changed.
			self._sync_tutor_role(old_tutor | new_tutor)
		if 'space_id' in vals and not self.env.context.get(EMS_SKIP_GROUP_CLASSROOM_CASCADE):
			# NOTE: best-effort, issue #405 - deliberately AFTER super().write() has already fully
			# succeeded (see docs/en/developers/contacts/group.md's "Classroom change propagation"
			# section for why this never raises/rolls back: an earlier design used RedirectWarning
			# here and discarded every other field change made in the same save whenever a room
			# collision showed up, which is not acceptable).
			for group in self:
				old_space = old_space_by_group[group.id]
				if old_space and old_space != group.space_id:
					# Issue #458: the classes being moved must not recompute this same space_id
					# halfway through (see EMS_SKIP_GROUP_CLASSROOM_CASCADE) - the edit is the
					# user's call, the schedule follows it.
					group.with_context(**{EMS_SKIP_GROUP_CLASSROOM_CASCADE: True})._propagate_classroom_change(
						old_space, group.space_id)
		return res

	def action_reactivate(self):
		self.ensure_one()
		self.active = True
		return {
			"type": "ir.actions.act_window",
			"res_model": self._name,
			"res_id": self.id,
			"view_mode": "form",
			"target": "current",
		}

	def action_confirm_archive(self):
		self.with_context(ems_group_archive_confirmed=True).write({"active": False})
		return {
			"type": "ir.actions.client",
			"tag": "soft_reload",
		}

	def action_fill_parent_groups(self):
		"""Adds to a reinforcement group's main groups those of its enrolled students that are
		missing (see missing_parent_group_ids). Never removes one: a main group set by hand may have
		no student enrolled yet. As the user: whoever cannot edit the group cannot do this either."""
		for group in self.filtered(lambda group: group.group_type == "reinforcement" and group.missing_parent_group_ids):
			group.parent_group_ids |= group.missing_parent_group_ids
		return True

	def action_open_classroom_change_wizard(self):
		"""Opens 'ems.group_classroom_change_wizard' for this group's pending classroom conflicts
		(see 'pending_classroom_conflict_count' and the banner button on the form). Creates the
		wizard record here, before ever opening the form - see that model's own create() override
		for why its conflict lines must already be real, persisted records rather than staged via
		context defaults on a not-yet-created one."""
		self.ensure_one()
		wizard = self.env['ems.group_classroom_change_wizard'].create({'group_id': self.id})
		return {
			"type": "ir.actions.act_window",
			"res_model": "ems.group_classroom_change_wizard",
			"res_id": wizard.id,
			"view_mode": "form",
			"target": "new",
		}

	def _get_reference_space(self):
		"""Issue #458 - the classroom this group's schedule says it belongs to: the room of its
		tutorship blocks or, when its schedule has no tutorship (e.g. a reinforcement group), the
		room where it spends the most teaching hours. Most hours wins either way, ties broken by
		room name then id so the result is deterministic. Only active teaching blocks on active
		calendars count; a block still flagged 'space_pending_group_sync' is skipped, since it sits
		in a room it's waiting to leave (see '_propagate_classroom_change'). Empty when the group
		has no such block at all."""
		self.ensure_one()
		blocks = self.env['resource.calendar.attendance'].with_context(active_test=True).search([
			('group_ids', '=', self.id),
			('subject_id', '!=', False),
			('space_id', '!=', False),
			('space_pending_group_sync', '=', False),
			('calendar_id.active', '=', True),
		])
		blocks = blocks.filtered('subject_id.is_tutorship') or blocks
		hours_by_space = {}
		for block in blocks:
			hours_by_space[block.space_id] = hours_by_space.get(block.space_id, 0.0) + (block.hour_to - block.hour_from)
		if not hours_by_space:
			return self.env['ems.space']
		return sorted(hours_by_space.items(), key=lambda item: (-item[1], item[0].name or '', item[0].id))[0][0]

	def _sync_reference_space(self):
		"""Issue #458 - sets each group's 'space_id' to '_get_reference_space()', called by
		'resource.calendar.attendance'/'resource.calendar' whenever a schedule changes. Never
		clears it: a group with no schedule keeps whatever room it was given by hand, which the
		working-schedules import wizard still needs as its fallback. Written without moving any
		class (EMS_SKIP_GROUP_CLASSROOM_CASCADE): the schedule is the source here, so moving the
		rest of the group's classes after its tutorship would be wrong. sudo: whoever edits a
		schedule may have no write access to ems.group (same as '_mark_public_schedule_dirty')."""
		if self.env.context.get(EMS_SKIP_GROUP_CLASSROOM_CASCADE):
			return
		for group in self.sudo().with_context(**{EMS_SKIP_GROUP_CLASSROOM_CASCADE: True}).exists():
			space = group._get_reference_space()
			if space and space != group.space_id:
				group.space_id = space

	def _propagate_classroom_change(self, old_space, new_space):
		"""Best-effort propagation of a group's classroom change to its own teaching schedule (issue
		#405) - moves every currently-active teaching block ('resource.calendar.attendance') still
		using 'old_space' to 'new_space' (see '_resolve_or_flag_pending_block'). NEVER raises - see
		write()'s own comment for why (nothing here may ever cause the group's own save to roll
		back). Guard-duty/break/meeting blocks ('non_teaching' set, 'subject_id' empty) are out of
		scope - the user-facing ask is specifically about "the classroom for some subject", not
		every use of a room."""
		self.ensure_one()
		blocks = self.env['resource.calendar.attendance'].search([
			('group_ids', '=', self.id),
			('subject_id', '!=', False),
			('space_id', '=', old_space.id),
			('calendar_id.active', '=', True),
		])
		for block in blocks:
			self._resolve_or_flag_pending_block(block, new_space)

	def _resolve_or_flag_pending_block(self, block, new_space):
		"""Thin wrapper for 'resource.calendar.attendance.relocate_or_flag_pending()' (moved there
		2026-09-12, issue #444's follow-up - the block being relocated and the pending flag itself
		both genuinely belong to that model, not this one; see that method's own docstring for the
		full behaviour). Kept here, unchanged in name/signature, since it's shared by
		'_propagate_classroom_change' (a block just left in 'old_space') and
		'ems.group_classroom_change_wizard' (re-checking an already-flagged block when the wizard
		opens, in case the collision it was flagged for has since resolved itself)."""
		self.ensure_one()
		return block.relocate_or_flag_pending(new_space)

	def _ems_equivalent_for_course(self, course):
		"""The group where a subject of a different `course` is actually taught for a
		student currently in this group: exact acronym (and shift, when this group has
		one) match in that course, else the first group of that study+course in the
		model's own order (see _order), so a subject genuinely pending from another
		course always lands somewhere concrete instead of being left unplaced. Empty
		only when that study+course has no group at all."""
		self.ensure_one()
		domain = [("study_id", "=", self.study_id.id), ("course", "=", course),
			("group_type", "=", "main")]
		Group = self.env["ems.group"]
		exact_domain = domain + [("acronym", "=", self.acronym)]
		if self.shift:
			exact_domain.append(("shift", "=", self.shift))
		return Group.search(exact_domain, limit=1) or Group.search(domain, order="name", limit=1)

	def _ems_group_for_subject(self, subject):
		"""The group where 'subject' is taught for a student whose main group is this one:
		this same group, unless the study's enrollment templates sell the subject for a
		single different course (e.g. a 1st-year module pending for a 2nd-year student),
		in which case its equivalent group in that course (see _ems_equivalent_for_course).
		Shared by every flow that enrolls a student in a subject - the enrollment placement,
		the study-change refresh and the manual line on the student's form - so all of them
		land on the same group for the same subject."""
		self.ensure_one()
		course = self.study_id._ems_subject_course(subject.product_id) if self.study_id else False
		if course and course != self.course:
			return self._ems_equivalent_for_course(course) or self
		return self


class EmsEnrollmentView(models.TransientModel):
	_name = "ems.enrollment_view"
	_description = "Transient model for displaying enrollment data within groups but filtered (allows ems.group.enrollment_view_ids to work: contains the same data as enrolled_student_ids but filtered for the current group because it cannot be filtered on view...)."

	group_id = fields.Many2one(comodel_name="ems.group")
	student_id = fields.Many2one(comodel_name="res.partner")
	subject_ids = fields.Many2many(comodel_name="ems.subject")
	image_1920 = fields.Binary(string="Image", related='student_id.image_1920')