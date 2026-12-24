# -*- coding: utf-8 -*-

import base64
from collections import defaultdict
from datetime import timedelta

from pytz import UTC

from odoo import SUPERUSER_ID, models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.sql import escape_psql

from ..shared import base
from ..shared.attendance_mixin import EMS_SKIP_AUTO_SCHEDULE_SYNC
from ..shared.schedule_report_mixin import HOUR_EPSILON

employee_types = [
    ("asp", "Administrative and Services Personnel"),
    ("teacher", "Teacher")
]

WEEKDAYS = ('0', '1', '2', '3', '4')

# Every chief rung of the chain implies it: Seminar/Department Chief, Head of Studies, Director.
TUTOR_SCOPE_CHIEF_GROUP = 'ems.group_department_chief'

# Classifies a real entry or a candidate break into "works mornings"/"works afternoons" for
# '_get_derived_break_entries' - computed directly from 'hour_from' rather than trusting the
# stored 'day_period' field, since two different write paths populate that field with two
# different, equally arbitrary thresholds of their own (13h here, matching the Schedule tab
# widget's own 'card.hourFrom < 13' convention in schedule_grid_field.js; 15h in the XML planner
# importer, working_schedule.py's '_parse_schedule_entries') - real data has already been found
# disagreeing with itself at that boundary (a 14:25 entry stored as 'morning' by the importer's
# own rule while genuinely being a teacher's only afternoon work) - not reliable as a single
# source of truth for this classification. Applying ONE consistent rule uniformly to both sides
# of the comparison (a teacher's own entries AND every candidate break) keeps the two immune to
# that pre-existing inconsistency, regardless of what either side's own stored 'day_period' says.
DAY_PERIOD_SPLIT_HOUR = 13

# Marks write_photo()'s own internal write so hr.employee.write() below skips its own
# guard/push logic for it - otherwise write_photo(employee, ...) writing employee.image_1920
# would re-enter hr.employee.write() with 'image_1920' in vals again, calling write_photo()
# again, forever (RecursionError). Only hr.employee needs this: write_photo() is only ever
# called with an hr.employee or res.partner record (never res.users), and only hr.employee
# has its own write() override that could loop back into write_photo() this way - res.partner
# (models/contacts/contact.py) has no photo-sync logic of its own to re-enter.
EMS_PHOTO_SYNC_CONTEXT_KEY = 'ems_syncing_photo'

# Marks a role_ids write coming from one of the 5 internal update_*_role() sync methods below
# (the only legitimate way any of the 7 hierarchy-managed roles may change - see
# check_role_hierarchy() and docs/en/developers/employees/role_hierarchy.md) so
# check_role_hierarchy() skips its own validation for it. Any write NOT carrying this key -
# the employee's own form widget (fixed up first by _onchange_role_ids(), so it never reaches
# the constrains inconsistent in practice), ems.role's own 'employee_ids' reverse field, direct
# write()/API/import/list edit - is validated for real, closing every bypass at once.
EMS_ROLE_SYNC_CONTEXT_KEY = 'ems_syncing_roles'

_UNSET = object()

# image.mixin's resized copies of image_1920 - each stored as its OWN ir_attachment,
# recomputed automatically whenever image_1920 changes.
_IMAGE_SIZE_FIELDS = ('image_1920', 'image_1024', 'image_512', 'image_256', 'image_128')


def write_photo(record, value):
    """Write `value` into record.image_1920, after deleting every existing image_*
    attachment (1920 down to 128) for this record.

    Odoo never re-detects an ir_attachment's mimetype when overwriting its content in
    place (ir_attachment._inverse_datas computes file_size/checksum/store_fname but never
    touches mimetype - only Model.create() does, via _check_contents). This feature
    writes genuinely different kinds of content into the same fields over time (a real
    photo, or Odoo's own initials-placeholder SVG) - without deleting the old attachments
    first, each one keeps whichever mimetype it had before, and browsers refuse to render
    the new bytes under the stale Content-Type (visible as literal "Binary file" text
    instead of the picture). Deleting them (image_1024/512/256/128 included - they are
    each their own attachment, independently recomputed from image_1920, and independently
    subject to the same stale-mimetype problem) forces every one of them through create()
    on the next write/recompute, which always detects the mimetype fresh."""
    record.env['ir.attachment'].sudo().search([
        ('res_model', '=', record._name),
        ('res_field', 'in', _IMAGE_SIZE_FIELDS),
        ('res_id', 'in', record.ids),
    ]).unlink()
    record.invalidate_recordset(_IMAGE_SIZE_FIELDS)
    raw = record.with_context(**{EMS_PHOTO_SYNC_CONTEXT_KEY: True})
    raw.image_1920 = value
    # image_1024/512/256/128 are related, store=True fields recomputed lazily - only on
    # the next actual read, by whoever that happens to be. Left alone, that read (and the
    # ir_attachment.create() it triggers) could happen well after this call returns, as
    # some other, unprivileged viewer (e.g. the employee themselves opening their own
    # kanban card) - re-triggering ir_attachment._check_contents's SVG-mimetype-forced-to-
    # text/plain restriction for THAT create(), under THEIR privilege level, undoing the
    # work of writing this value under this call's (possibly elevated) one. Reading them
    # now, still as whoever `record` is bound to, forces that create() to happen here
    # instead, once, correctly.
    for field in _IMAGE_SIZE_FIELDS[1:]:
        _ = raw[field]


class ems_employee_base(models.AbstractModel):
    _name = "hr.employee.base"
    _inherit = ["hr.employee.base", "ems.quality.can.edit"]
    
    notes = fields.Text(string="Notes")
    employee_type = fields.Selection(string="Employee Type", selection="_get_new_employee_type")
    contract_type_id = fields.Many2one(string="Contract Type", comodel_name="hr.contract.type")
    job_id = fields.Many2one(string="Job Position", comodel_name="hr.job", domain="[('employee_type', '=', employee_type)]")
    teaching_ids = fields.One2many(string="Teaching", comodel_name="ems.teaching", inverse_name="teacher_id")
    attendance_template_ids = fields.Many2many(string="Attendance templates", comodel_name="ems.attendance_template", relation="ems_attendance_template_teacher_rel")
    schedule_attendance_ids = fields.One2many(string="Schedule", comodel_name="resource.calendar.attendance", related="resource_calendar_id.attendance_ids")
   
    #Note: manual relation is needed, otherwise Odoo creates two tables within the BBDD, one for 'hr.employee.public' and one for 'hr.employee.base' 
    role_ids = fields.Many2many(string="Roles", comodel_name="ems.role", relation="hr_employee_public_ems_role_rel", column1="hr_employee_public_id", column2="ems_role_id", domain="[('employee_type', '=', employee_type)]")
    teaching_reduction_ids = fields.Many2many(string="Teaching hour reductions", comodel_name="ems.teaching_reduction_type", relation="hr_employee_public_ems_teaching_reduction_type_rel", column1="hr_employee_public_id", column2="ems_teaching_reduction_type_id")
    tutorship_ids = fields.One2many(string="Tutorships", comodel_name="ems.group", inverse_name="tutor_id")
    headed_department_ids = fields.One2many(string="Departments Headed", comodel_name="hr.department", inverse_name="manager_id")
    seminar_department_ids = fields.One2many(string="Seminars Led", comodel_name="hr.department", inverse_name="seminar_chief_id")
    # Issue #1007: a teacher who belongs to a department of one area but is on the staff of another
    # (e.g. a language teacher of ESO/BTX who only teaches in the vocational families). The area it
    # names manages them in place of their own one; their Department and Seminar Chief stay.
    transferred_area_id = fields.Many2one(
        string="Management transferred to", comodel_name="hr.department", domain="[('is_top_level', '=', True)]", index=True,
        help="For someone who is on the staff of another area than their department's. The manager of that area "
             "acts as their Head of Studies instead of their own area's one, who no longer manages them: absences, "
             "check-in corrections, guards and walkouts. Their Department and Seminar Chief stay.")
    released_user_ids = fields.Many2many(
        string="Users no longer managing", comodel_name="res.users",
        compute="_compute_released_user_ids", search="_search_released_user_ids", compute_sudo=True)
    directed_company_ids = fields.One2many(string="Companies Directed", comodel_name="res.company", inverse_name="director_id")

    # The presence dot (issue #575) must not depend on who is looking. Its state is a non-stored
    # compute that reads the employee's last check-in ('last_attendance_id'/'attendance_state',
    # restricted by hr_attendance to HR and attendance officers); computed as a teacher or a tutor,
    # those came back empty, so a colleague at work showed "out of working hours" (grey) on their
    # form while the Teachers kanban, loaded another way, showed them present (green). Computed as
    # superuser, everyone sees the same state; nothing new is exposed - the dot was already shown
    # to them, and only says present / absent / on leave / out of working hours.
    hr_presence_state = fields.Selection(compute_sudo=True)
    hr_icon_display = fields.Selection(compute_sudo=True)
    show_hr_icon_display = fields.Boolean(compute_sudo=True)

    #This fields are computed in order to display string data within some views.
    roles = fields.Char(string="Role names", compute="_compute_roles_str", store=True)	
    tutorships = fields.Char(string="Tutorship names", compute="_compute_tutorships_str", store=True)	

    # Users who act as this employee's tutees' tutor (issue #483): the employee's own user, every
    # chief above them in the hierarchy (Seminar Chief, Department Chief, Head of Studies - all in
    # group_department_chief) and the Director. Record rules and tutor checks match on this field
    # instead of tutor_id.user_id, so permissions escalate along the real chain of command, not by
    # role centre-wide. Not stored: always follows the current hierarchy.
    tutor_scope_user_ids = fields.Many2many(
        string="Users acting as tutor", comodel_name="res.users",
        compute="_compute_tutor_scope_user_ids", search="_search_tutor_scope_user_ids", compute_sudo=True)

    # Issue #748: the users who act as this teacher in their teaching - their own user and those of
    # the teachers substituting them (substitute_of_id, through the chain). The "own" record rules of
    # a teacher's roll-calls and grades match on it instead of user_id. Not stored: it follows the
    # substitutions as they start and end.
    acting_user_ids = fields.Many2many(
        string="Users acting as this teacher", comodel_name="res.users",
        compute="_compute_acting_user_ids", search="_search_acting_user_ids", compute_sudo=True)

    # This field is used to set the entire form as read-only; compute_sudo needed to compute on read-only.
    read_only = fields.Boolean(string="Read only", compute="_compute_read_only", compute_sudo=True, store=False)

    # NOTE: gates the Schedule tab's Edit/Import/New buttons (schedule_grid_field.js reads this
    # field from the record, since ir.model.access.csv alone can't drive an OWL widget's own
    # button visibility). 'PDF' export is intentionally NOT gated by this field — every role that
    # can already read a schedule may also export it.
    can_edit_schedule = fields.Boolean(string="Can edit schedule", compute="_compute_can_edit_schedule", compute_sudo=True, store=False)

    def _ems_area(self):
        """The area (top-level department) that manages this employee: the one their management is
        transferred to (issue #1007), otherwise the one their department hangs from."""
        self.ensure_one()
        employee = self.sudo()
        return employee.transferred_area_id or employee.department_id._top_level_department()

    @api.model
    def _ems_area_domain(self, areas):
        """Domain of the employees `areas` manage, the searchable reading of _ems_area()."""
        return ['|', ('transferred_area_id', 'in', areas.ids),
                '&', ('transferred_area_id', '=', False), ('department_id', 'child_of', areas.ids)]

    def _ems_released_user(self):
        """The user of their own area's manager, who no longer manages an employee transferred to
        another area (issue #1007). Never whoever is also their Department or Seminar Chief or
        manages the new area, nor the Director or an administrator, who are above everybody."""
        self.ensure_one()
        employee = self.sudo()
        nobody = self.env['res.users']
        target = employee.transferred_area_id
        if not target:
            return nobody
        department = employee.department_id
        area = department._top_level_department()
        if target == area:
            return nobody
        manager = area.manager_id
        if manager == target.manager_id or manager == employee.company_id.director_id or (
                department != area and manager in (department.manager_id | department.seminar_chief_id)):
            return nobody
        user = manager.user_id
        if not user or any(user.has_group(xmlid) for xmlid in ('base.group_system', 'ems.group_academic_admin')):
            return nobody
        return user

    @api.depends('transferred_area_id', 'department_id')
    def _compute_released_user_ids(self):
        for employee in self:
            employee.released_user_ids = employee._ems_released_user()

    def _search_released_user_ids(self, operator, value):
        user_ids = set(self._ems_user_ids_operand('in' if operator in ('in', 'not in') else '=', value))
        transferred = self.env['hr.employee'].sudo().with_context(active_test=False).search(
            [('transferred_area_id', '!=', False)])
        released = transferred.filtered(lambda employee: employee._ems_released_user().id in user_ids)
        return [('id', 'not in' if operator in ('not in', '!=') else 'in', released.ids)]

    @api.constrains('transferred_area_id')
    def _check_transferred_area_id(self):
        # The field's domain only filters the form; an RPC write could name any department.
        if any(department and not department.is_top_level for department in self.sudo().mapped('transferred_area_id')):
            raise ValidationError(_("The management can only be transferred to an area (a top-level department)."))

    def _ems_substitution_map(self):
        """`{titular id: their active substitutes}` for the whole centre, in one query: there are
        only a handful of substitutions at a time. Active only, whatever the caller's context (an
        archived substitute's substitution is over, issue #748)."""
        Employee = self.env['hr.employee'].sudo().with_context(active_test=True)
        substitutes_of = defaultdict(lambda: Employee)
        for substitute in Employee.search([('substitute_of_id', '!=', False)]):
            substitutes_of[substitute.substitute_of_id.id] |= substitute
        return substitutes_of

    def _ems_substitutes(self, substitutes_of=None):
        """The teachers substituting these (issue #748), through the chain: whoever replaces a
        substitute also replaces the teacher they replace. As hr.employee, also from the public
        profile. `substitutes_of` (_ems_substitution_map) when already read."""
        if substitutes_of is None:
            substitutes_of = self._ems_substitution_map()
        found = self.env['hr.employee'].sudo()
        pending = list(self.ids)
        while pending:
            for substitute in substitutes_of.get(pending.pop(), ()):
                if substitute not in found:
                    found |= substitute
                    pending.append(substitute.id)
        return found

    def _ems_substituted(self):
        """The mirror of _ems_substitutes: the teachers these substitute, through the chain. Only
        while the substitute is active: archiving them (the titular is back) ends the substitution,
        even if their user is still active (_ems_substitutes skips them the same way)."""
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        found, current = Employee, Employee.browse(self.ids).filtered('active').substitute_of_id
        while current:
            found |= current
            current = current.filtered('active').substitute_of_id - found
        return found

    @staticmethod
    def _ems_user_ids_operand(operator, value):
        """The user ids a search on a users field of this model asks for ('=' or 'in' only)."""
        if operator not in ('=', 'in'):
            raise NotImplementedError(_("Unsupported search operator on a users field: %s", operator))
        return [user_id for user_id in ([value] if isinstance(value, int) else value or []) if user_id]

    def _compute_acting_user_ids(self):
        substitutes_of = self._ems_substitution_map()
        for employee in self:
            employee.acting_user_ids = employee.user_id | employee._ems_substitutes(substitutes_of).user_id

    def _search_acting_user_ids(self, operator, value):
        """The employees the given users act as: their own, and those they substitute."""
        own = self.env['hr.employee'].sudo().with_context(active_test=False).search(
            [('user_id', 'in', self._ems_user_ids_operand(operator, value))])
        return [('id', 'in', (own | own._ems_substituted()).ids)]

    def _compute_tutor_scope_user_ids(self):
        substitutes_of = self._ems_substitution_map()
        for employee in self:
            users = employee.user_id | employee.company_id.director_id.user_id | employee._ems_substitutes(substitutes_of).user_id
            ancestor, seen = employee.parent_id, employee
            while ancestor and ancestor not in seen:
                if ancestor.user_id and ancestor.user_id.has_group(TUTOR_SCOPE_CHIEF_GROUP):
                    users |= ancestor.user_id
                seen |= ancestor
                ancestor = ancestor.parent_id
            # Issue #1007: the manager of the area their management is transferred to takes the
            # place of their own area's one.
            head = employee.sudo().transferred_area_id.manager_id.user_id
            if head and head.has_group(TUTOR_SCOPE_CHIEF_GROUP):
                users |= head
            employee.tutor_scope_user_ids = users - employee._ems_released_user()

    def _search_tutor_scope_user_ids(self, operator, value):
        """The mirror of the compute, for record rules: the employees whose tutees the given users
        tutor - their own employee records, everyone below them when they are a chief, everyone
        in a company they direct."""
        user_ids = self._ems_user_ids_operand(operator, value)
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        own = Employee.search([('user_id', 'in', user_ids)])
        # Issue #748: a substitute tutors the tutees of the teacher they replace. Only as that
        # teacher, never with their chief rung: a role is personal and does not pass on.
        substituted = own._ems_substituted()
        chiefs = own.filtered(lambda employee: employee.user_id.has_group(TUTOR_SCOPE_CHIEF_GROUP))
        if chiefs:
            released = Employee.search([('released_user_ids', 'in', user_ids)])
            own |= Employee.search([('id', 'child_of', chiefs.ids)]) - released
            own |= Employee.search([('transferred_area_id.manager_id', 'in', chiefs.ids)])
        directed = own.directed_company_ids
        own |= substituted
        domain = [('id', 'in', own.ids)]
        if directed:
            domain = ['|', ('company_id', 'in', directed.ids)] + domain
        return domain

    def _compute_read_only(self):
        # compute_sudo=True (needed so a read-only user can compute this field at all — see
        # the field's own comment) also means `self` runs as superuser here, so
        # self.check_access_rights('write') would always see full rights and this field
        # would always read False regardless of who's actually looking — re-checking
        # against a recordset explicitly bound to the real calling user (self.env.user
        # itself is unaffected by compute_sudo) restores the real per-user answer.
        # _filtered_access, rather than check_access_rights alone, also applies the record rules
        # on top of the model-level ACL: since issue #391 the answer is per record, not per user -
        # the Head of Studies and the TAC coordinator may write a teacher's record but not an ASP
        # one (security/rules/employees.xml). A record still being created carries a NewId, which
        # _check_access deliberately skips the rule pass for, so a brand-new form stays editable.
        writable = self.with_user(self.env.user)._filtered_access('write')
        for employee in self:
            employee.read_only = employee not in writable

    def _compute_can_edit_schedule(self):
        can_edit_teachers = self.env.user.has_group('ems.group_department_chief')
        can_edit_staff = self.env.user._ems_manages_asp_schedules()
        for employee in self:
            employee.can_edit_schedule = can_edit_staff if employee.sudo().employee_type == 'asp' else can_edit_teachers

    def get_derived_break_attendance_data(self):
        """RPC-friendly version of '_get_derived_break_entries()', meant to be fetched
        explicitly by the Schedule tab's widget (orm.call in onWillStart/save, the same
        pattern already used there for 'catalog.subjects'/'get_schedule_hours_summary') —
        deliberately NOT exposed as a form field. An earlier version did exactly that (a
        computed Many2many, hidden, with its own embedded <list> sub-view) and the derived
        break silently never rendered in the widget despite computing correctly server-side
        (proven by the PDF report, which calls the same underlying method directly in
        Python) — an invisible x2many field with its own embedded list doesn't reliably load
        its sub-fields client-side the way a plain Many2one/Boolean field does. Returns
        plain '.read()' dicts (Many2one as a (id, name) tuple, matching the array shape
        'entry.data.non_teaching[1]'/'entry.data.space_id[1]' already expect elsewhere in
        the widget), not 'web_read()' dicts."""
        self.ensure_one()
        return self._get_derived_break_entries().read(
            ['dayofweek', 'hour_from', 'hour_to', 'name', 'non_teaching', 'non_teaching_is_break'])

    def _get_derived_break_entries(self):
        """Fills this teacher's own weekly schedule with a break/patio period taken from the
        schedule framework(s) of the level(s) they ACTUALLY teach (`teaching_ids.group_id.
        level_id` — kept in sync with the real calendar by `apply_schedule_changes`/
        `_sync_from_schedule`, so it reflects what the teacher genuinely teaches right now, not a
        UI convenience field like `source_framework_id`). A teacher spanning several levels whose
        frameworks happen to define the exact same break (e.g. ESO and Batxillerat, at this
        centre) sees it once, same as before — no special-casing needed, the existing per-slot
        dedup below already collapses it; a teacher genuinely spanning DIFFERENT break
        configurations (e.g. ESO and a CCFF program) sees every one of their own relevant
        breaks, still scoped to what they actually teach, never an unrelated program's. Falls
        back to searching EVERY framework, unscoped, only when the teacher has no identifiable
        level at all (no active teaching assignment, or their level(s) have no framework
        configured yet) — the same "no fallback guess beyond an honest best effort" spirit the
        gap/overlap checks below already follow. Developer's own spec (2026-08-11, found via a
        real teacher whose weekly calendar mixed a CCFF program's own break with two unrelated
        ESO breaks that never applied to them): "si el docente solo da clase en CCFF, se muestran
        los patios de CCFF [...] si es de ESO, los patios de la mañana de la ESO [...] si da
        clase en una mezcla [...] debería verse un hueco sin docencia donde encaja un patio."

        Classifies both the teacher's own real entries and every candidate break into "works
        mornings"/"works afternoons" (see DAY_PERIOD_SPLIT_HOUR) using a WHOLE-WEEK span per
        half, not a per-day one: for each half the teacher genuinely works AT ALL during the
        week (on any weekday), every matching break candidate for that half is shown on EVERY
        weekday — including a day the teacher happens to be off entirely. Developer's own spec
        (2026-08-11, replacing an earlier per-day-span design after a real case exposed it: a
        teacher who only ever works afternoons never got their own break shown at all on a day
        their real entries didn't happen to literally span into the break's own hour): "si el
        docente trabaja de mañana, se muestra siempre el patio de la mañana [...] de tarde [...]
        de mañana y tarde, se muestran ambos [...] aunque ese día el docente no trabaje." A break
        candidate is still skipped on any specific day it would overlap one of that day's own
        real entries. A half the teacher never works at all (on any weekday) contributes no
        break. Two frameworks defining the exact same break (same day and hours) collapse into
        one result, not a visually-duplicated stack."""
        self.ensure_one()
        if self.sudo().employee_type == 'asp':
            return self.env['resource.calendar.attendance']
        weekday_entries = self.resource_calendar_id.attendance_ids.filtered(lambda attendance: attendance.dayofweek in WEEKDAYS)
        levels = self.teaching_ids.group_id.level_id
        frameworks = self.env['resource.calendar'].search([
            ('is_framework', '=', True), ('level_id', 'in', levels.ids),
        ]) if levels else self.env['resource.calendar']
        candidate_domain = [('dayofweek', 'in', list(WEEKDAYS)), ('non_teaching.is_break', '=', True)]
        candidate_domain.append(('calendar_id', 'in', frameworks.ids) if frameworks else ('calendar_id.is_framework', '=', True))
        candidate_domain.append(('calendar_id.is_asp_schedule', '=', False))
        candidate_breaks = self.env['resource.calendar.attendance'].search(candidate_domain)

        period_spans = {}
        for is_morning in (True, False):
            period_entries = weekday_entries.filtered(
                lambda attendance, is_morning=is_morning: (attendance.hour_from < DAY_PERIOD_SPLIT_HOUR) == is_morning)
            if period_entries:
                period_spans[is_morning] = (min(period_entries.mapped('hour_from')), max(period_entries.mapped('hour_to')))

        breaks = self.env['resource.calendar.attendance']
        seen_slots = set()
        for day in WEEKDAYS:
            day_entries = weekday_entries.filtered(lambda attendance, day=day: attendance.dayofweek == day)
            for candidate in candidate_breaks.filtered(lambda attendance, day=day: attendance.dayofweek == day):
                span = period_spans.get(candidate.hour_from < DAY_PERIOD_SPLIT_HOUR)
                if not span:
                    continue
                period_start, period_end = span
                if candidate.hour_from < period_start - HOUR_EPSILON or candidate.hour_to > period_end + HOUR_EPSILON:
                    continue
                overlaps_real_entry = any(
                    min(entry.hour_to, candidate.hour_to) - max(entry.hour_from, candidate.hour_from) > HOUR_EPSILON
                    for entry in day_entries)
                if overlaps_real_entry:
                    continue
                slot = (day, candidate.hour_from, candidate.hour_to)
                if slot in seen_slots:
                    continue
                seen_slots.add(slot)
                breaks |= candidate
        return breaks

    def _teaching_entries_from_calendar(self):
        """This teacher's current teaching entries, read straight off their own
        'resource_calendar_id.attendance_ids' — the same {'subject_id', 'group_ids', ...} shape
        'ems.teaching._sync_from_schedule()'/'ems.attendance_template._sync_from_schedule_batch()'
        already expect. Extracted from what used to be inline in
        'ems.attendance_template._regenerate_all_from_calendars()' so course transition's own
        teaching resync ('course_transition_wizard._apply_teaching_resync()', added 2026-09-01)
        can reuse the exact same entries without duplicating the dict-building logic — both need
        "what does this teacher's calendar say they teach, right now" as their single source of
        truth. Only rows with a real 'subject_id' count; a non-teaching commitment (guard duty, a
        meeting...) is never a teaching entry."""
        self.ensure_one()
        return [{
            'subject_id': attendance.subject_id.id,
            # Part of the attendance template's identity (issue #633), not of ems.teaching's.
            'topic': attendance.topic or False,
            'group_ids': attendance.group_ids.ids,
            'dayofweek': attendance.dayofweek,
            'hour_from': attendance.hour_from,
            'hour_to': attendance.hour_to,
            'space_id': attendance.space_id.id,
            # 'date_from'/'date_to' — core Odoo's own fields on resource.calendar.attendance,
            # see that model's own NOTE (working_schedule.py) for why they're reused as-is.
            'date_from': attendance.date_from,
            'date_to': attendance.date_to,
        } for attendance in self.resource_calendar_id.attendance_ids if attendance.subject_id]

    def _ems_sync_schedule_from_calendar(self):
        """Bottom-up sync redesign, Phase 3 (2026-09-08, docs/en/developers/attendance/
        attendance_template.md's "Bottom-up sync redesign" section) - the per-teacher "sync me
        from my own calendar, right now" step, one level above the template-level Phase 1+2
        pieces ('ems.attendance_template._decide_schedule_line_changes'/
        '_apply_schedule_line_archive_pass'/'_apply_schedule_line_write_pass') and one level below
        the automatic 'resource.calendar.attendance' hook (Phase 4, see
        '_ems_sync_schedule_from_calendar_unless_suppressed' below). Not new reconciliation logic -
        both 'ems.teaching._sync_from_schedule' and 'ems.attendance_template._sync_from_schedule'
        already correctly reduce to a single-teacher case ('_sync_from_schedule_batch([(teacher,
        entries)])' already runs through the exact same Phase 1+2 pipeline for a batch of one, no
        code changed there for this to be true). This just gives that case its own clear name and
        home, at the level ('hr.employee', the calendar's own "container") the whole redesign's
        naming principle asks for - mirrors exactly what 'resource.calendar.
        apply_schedule_changes()' already does inline for the Schedule tab's own save (to be
        simplified to reuse this instead, Phase 5)."""
        self.ensure_one()
        entries = self._teaching_entries_from_calendar()
        self.env['ems.teaching']._sync_from_schedule(self, entries)
        self.env['ems.attendance_template']._sync_from_schedule(self, entries)

    def _ems_sync_schedule_from_calendar_unless_suppressed(self):
        """Bottom-up sync redesign, Phase 4 (2026-09-08) - recordset-level wrapper around
        '_ems_sync_schedule_from_calendar' above (Phase 3): syncs every teacher in 'self', unless
        'EMS_SKIP_AUTO_SCHEDULE_SYNC' is set in context (see that constant's own docstring in
        'ems.attendance_mixin' for when/why a caller sets it). This is the ONE place that checks
        the flag - 'resource.calendar.attendance's own create()/write()/unlink() hook
        (models/employees/working_schedule.py) only ever derives WHICH teachers are affected and
        calls this, never checks the flag itself, so there is exactly one spot to reason about."""
        if self.env.context.get(EMS_SKIP_AUTO_SCHEDULE_SYNC):
            return
        # The staff teach nothing (issue #899), and whoever edits their hours can't write teachings.
        for teacher in self.filtered(lambda employee: employee.sudo().employee_type != 'asp'):
            teacher._ems_sync_schedule_from_calendar()

    def _get_new_employee_type(self):
        return employee_types
    
    @api.onchange('tutorship_ids')
    def _onchange_tutorship_ids(self):
        self.update_tutor_role()

    @api.depends('department_id')
    def _compute_parent_id(self):
        """Replaces hr.employee.base's native default (department.manager_id for everyone) with
        the Department Chief / Seminar Chief cascade, plus a cross-department cascade for whoever
        chiefs a department themselves (Department Chief of a regular department, or Area Manager
        of a top-level one - see 'ems.department'):

        - Whoever directs the company (directed_company_ids, i.e. res.company.director_id) always
          has their own Manager cleared, unconditionally - the Director sits above the whole
          hierarchy, regardless of whether they merely belong to a department, chief one, or head
          a top-level one themselves. This takes priority over every other rule below.
        - Anyone who chiefs ANY department (headed_department_ids) is excluded from every OTHER
          department's own intra-cascade entirely, including their own nominal department_id if
          it differs from what they head (e.g. an employee nominally in "Computer Science" who
          actually heads "VET"). Their own Manager instead comes from whichever headed department
          has a parent department - that parent's *effective* Manager (see
          'ems.department._effective_manager()': the nearest ancestor's own Manager, walking up
          through any department that shares its Manager with its parent) becomes their Manager.
          If a headed department is itself top-level (no parent by definition), the company's own
          Director (res.company.director_id) becomes their Manager instead. Either way, a
          candidate that resolves back to the employee themselves is discarded (self-reference
          guard - e.g. someone who is both a top-level Area Manager AND the Department Chief of
          one of its own child departments must never end up as their own Manager). If none of
          these applies (no parent chief, no Director set, or the only candidate was themselves),
          their own Manager is cleared.
        - Otherwise (not chiefing anything): the Seminar Chief's Manager is the Department Chief
          (or, if the department has no Manager of its own, whichever ancestor's Manager it
          resolves to via 'ems.department._effective_manager()'); every other member's Manager is
          the Seminar Chief, or that same effective Manager if the department has no Seminar Chief.
        """
        for employee in self:
            if employee.directed_company_ids:
                # The Director sits above the whole hierarchy (see 'ems.department's own
                # docstring) - unconditionally, regardless of whether they merely belong to a
                # department, chief one, or head a top-level one themselves. Without this, a
                # Director who is only a REGULAR member of a department (not its Chief) falls
                # through to the generic branch below and ends up with that department's own
                # Chief/Seminar Chief as their Manager - putting someone above the Director.
                employee.parent_id = False
                continue

            headed = employee.headed_department_ids
            if headed:
                # Explicitly (re)assigned every time, including to an empty recordset (False) -
                # a transition INTO heading a department (e.g. becoming a top-level Area Manager
                # with no parent above it yet) must clear whatever manager a PREVIOUS cascade
                # left behind, not silently keep it.
                parent_chief = self.env['hr.employee']
                for department in headed:
                    if department.is_top_level:
                        candidate = department.company_id.director_id
                    elif department.parent_id:
                        candidate = department.parent_id._effective_manager()
                    else:
                        candidate = self.env['hr.employee']
                    if candidate and candidate != employee:
                        parent_chief = candidate
                employee.parent_id = parent_chief
                continue

            department = employee.department_id
            if not department:
                employee.parent_id = False
                continue
            if employee == department.seminar_chief_id:
                employee.parent_id = department._effective_manager()
            elif department.seminar_chief_id:
                employee.parent_id = department.seminar_chief_id
            else:
                employee.parent_id = department._effective_manager()

    @api.depends("tutorship_ids")
    def _compute_tutorships_str(self):
        for employee in self:
            employee.tutorships = ""
            for tutorship in employee.tutorship_ids:
                employee.tutorships = "%s, %s" % (employee.tutorships, tutorship.name)
            employee.tutorships = employee.tutorships.lstrip(", ")

    @api.depends("role_ids")
    def _compute_roles_str(self):
        for employee in self:
            employee.roles = ""
            for role in employee.role_ids:
                employee.roles = "%s, %s" % (employee.roles, role.name)
            employee.roles = employee.roles.lstrip(", ")
    
    def _get_own_groups(self):
        """The groups this employee actually works with: the ones they teach plus the ones
        they tutor. Backs res.partner's 'is_my_student' (issue #421) - see
        docs/en/developers/contacts/contact.md.

        Both sources are needed. A tutoring assignment is normally already an ordinary
        ems.teaching row, on the group's tutorship subject (ems.subject.is_tutorship), so
        'teaching_ids' alone covers the usual case - but a tutor set by hand on the group
        form has no ems.teaching row behind it at all, and that really happens (6 groups
        were in exactly that state when this was written, 2 of them with students)."""
        return self.teaching_ids.group_id | self.tutorship_ids

    def _ems_role_hierarchy_truth(self):
        """Returns a (role, should_be_assigned, message) tuple per hierarchy-managed role (the
        7 roles whose role_ids membership is derived entirely from department/company/group
        data via update_tutor_role()/update_department_head_role()/update_seminar_chief_role()/
        update_area_manager_role()/update_director_role(), never a legitimate manual edit - see
        docs/en/developers/employees/role_hierarchy.md). Single source of truth for
        '_onchange_role_ids' (in-form UX, below) and 'check_role_hierarchy' (the real
        server-side barrier)."""
        self.ensure_one()
        top_level_headed = self.headed_department_ids.filtered('is_top_level')
        return [
            (self.env.ref('ems.role_tutor'), len(self.tutorship_ids) > 0,
             _("The tutor role cannot be assigned manually, it will be set automatically if any group is added to the 'tutorship' field.")),
            (self.env.ref('ems.role_dchieff'), len(self.headed_department_ids.filtered(lambda d: not d.is_top_level)) > 0,
             _("The department chief role cannot be assigned or removed manually, it is set automatically from the department's own form.")),
            (self.env.ref('ems.role_seminar'), len(self.seminar_department_ids) > 0,
             _("The Seminar Chief role cannot be assigned or removed manually, it is set automatically from the department's own form.")),
            (self.env.ref('ems.role_hos'), len(top_level_headed.filtered(lambda d: d.top_level_role == 'hos')) > 0,
             _("The Head of Studies role cannot be assigned or removed manually, it is set automatically from the top-level department's own form.")),
            (self.env.ref('ems.role_dhos'), len(top_level_headed.filtered(lambda d: d.top_level_role == 'dhos')) > 0,
             _("The Deputy Head of Studies role cannot be assigned or removed manually, it is set automatically from the top-level department's own form.")),
            (self.env.ref('ems.role_secretary'), len(top_level_headed.filtered(lambda d: d.top_level_role == 'secretary')) > 0,
             _("The Secretary role cannot be assigned or removed manually, it is set automatically from the top-level department's own form.")),
            (self.env.ref('ems.role_director'), len(self.directed_company_ids) > 0,
             _("The Director role cannot be assigned or removed manually, it is set automatically from Settings.")),
        ]

    @api.onchange('role_ids')
    def _onchange_role_ids(self):
        for employee in self:
            # Each correction below is itself a role_ids write, immediately re-validated by
            # check_role_hierarchy() - including outside a real Form()-driven onchange (e.g.
            # this method called directly, as several tests do). Marking every correction as
            # a trusted internal sync (like the 5 update_*_role() methods) is what lets ALL
            # mismatches get fixed within this same pass instead of the first correction's own
            # write raising because a LATER role is still mismatched at that intermediate
            # moment - each correction, by construction, only ever moves a role TOWARD its
            # computed truth, so this is safe unconditionally.
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            truth = employee._ems_role_hierarchy_truth()
            role_tutor, is_tutor, tutor_message = truth[0]
            messages = []

            # Tutor is special-cased: removing the tag while tutorship_ids is still non-empty
            # cascades into clearing every tutorship instead of reverting the tag - the
            # employee genuinely stops tutoring, rather than being blocked from removing it.
            is_role_tutor = role_tutor.id in employee.role_ids.ids
            if not is_role_tutor and is_tutor:
                synced.tutorship_ids = False
            elif is_role_tutor and not is_tutor:
                synced.role_ids = [(3, role_tutor.id)]
                messages.append(tutor_message)

            # The remaining 6 all follow the same revert-and-warn pattern. Every one is
            # checked in this same pass (no early return) so a save with more than one role
            # simultaneously out of sync gets ALL of them corrected together, not just the
            # first one found.
            for role, should_be_assigned, message in truth[1:]:
                is_assigned = role.id in employee.role_ids.ids
                if is_assigned != should_be_assigned:
                    synced.role_ids = [(4 if should_be_assigned else 3, role.id)]
                    messages.append(message)

            if messages:
                return {
                    'warning': {
                        'title': _("Not allowed"),
                        'message': "\n".join(messages),
                        'type': 'notification',
                    }
                }

    @api.constrains('role_ids')
    def check_role_hierarchy(self):
        """The real, server-side barrier behind '_onchange_role_ids' (in-form UX only, above):
        fires on every write()/create(), from any path (ems.role's own 'employee_ids' reverse
        field, direct write(), API, import, list edit included) - not just the employee form's
        own tag widget. EMS_ROLE_SYNC_CONTEXT_KEY marks the one legitimate way any of these 7
        roles may change (the 5 update_*_role() methods below); everything else is held to the
        same department/company/group-derived truth."""
        if self.env.context.get(EMS_ROLE_SYNC_CONTEXT_KEY):
            return
        for employee in self:
            messages = []
            for role, should_be_assigned, message in employee._ems_role_hierarchy_truth():
                is_assigned = role.id in employee.role_ids.ids
                if is_assigned != should_be_assigned:
                    messages.append(message)
            if messages:
                raise ValidationError("\n".join(messages))

    def update_tutor_role(self):
        role_tutor = self.env.ref('ems.role_tutor').ids[0]
        for employee in self:
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            synced.role_ids = [(4 if len(employee.tutorship_ids) > 0 else 3, role_tutor)] # link if tutor, otherwise unlink

    def update_department_head_role(self):
        role_dchieff = self.env.ref('ems.role_dchieff').ids[0]
        for employee in self:
            is_dchieff = len(employee.headed_department_ids.filtered(lambda department: not department.is_top_level)) > 0
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            synced.role_ids = [(4 if is_dchieff else 3, role_dchieff)]

    def update_seminar_chief_role(self):
        role_seminar = self.env.ref('ems.role_seminar').ids[0]
        for employee in self:
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            synced.role_ids = [(4 if len(employee.seminar_department_ids) > 0 else 3, role_seminar)]

    def update_area_manager_role(self):
        role_hos = self.env.ref('ems.role_hos').ids[0]
        role_dhos = self.env.ref('ems.role_dhos').ids[0]
        role_secretary = self.env.ref('ems.role_secretary').ids[0]
        for employee in self:
            top_level_headed = employee.headed_department_ids.filtered('is_top_level')
            is_hos = len(top_level_headed.filtered(lambda department: department.top_level_role == 'hos')) > 0
            is_dhos = len(top_level_headed.filtered(lambda department: department.top_level_role == 'dhos')) > 0
            is_secretary = len(top_level_headed.filtered(lambda department: department.top_level_role == 'secretary')) > 0
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            synced.role_ids = [
                (4 if is_hos else 3, role_hos),
                (4 if is_dhos else 3, role_dhos),
                (4 if is_secretary else 3, role_secretary),
            ]

    def update_director_role(self):
        role_director = self.env.ref('ems.role_director').ids[0]
        for employee in self:
            is_director = len(employee.directed_company_ids) > 0
            synced = employee.with_context(**{EMS_ROLE_SYNC_CONTEXT_KEY: True})
            synced.role_ids = [(4 if is_director else 3, role_director)]

    def _ems_role_job_groups(self):
        """Security groups granted by this employee's current roles and job position."""
        self.ensure_one()
        # sudo: a position's group is only readable by administrators, whoever syncs it.
        groups = self.role_ids.group_id | self.sudo().job_id.group_id
        # Issue #899: a role grants a single group, and the Secretary also manages the staff's
        # schedules, which the secretariat staff holding 'group_secretary' must not.
        if self.env.ref('ems.role_secretary', raise_if_not_found=False) in self.role_ids:
            groups |= self.env.ref('ems.group_asp_schedule_manager')
        return groups

    def _sync_security_groups(self, previous_groups=None):
        """Grant the security groups this employee's roles/job carry, and revoke only the ones a
        role/job stopped granting in this change.

        'previous_groups' maps employee id -> '_ems_role_job_groups()' before the change; a group
        in there that no current role/job grants any longer is revoked. Without it nothing is
        revoked. A group granted by hand (Settings > Users) is therefore kept by any sync that
        doesn't take away a role/job which granted it - it used to be wiped on every sync of that
        employee, including the one each EMS upgrade triggers by reloading
        data/custom/hr.department.csv (issue #510). Archived employees are synced too: a departed
        teacher's tutorship is usually cleared after archiving them."""
        previous_groups = previous_groups or {}
        # Users needing the same change are written together: a position's group can change for
        # more than a hundred holders at once.
        changes = defaultdict(lambda: self.env['res.users'].sudo())
        synced = []
        for employee in self.sudo().with_context(active_test=False):
            user = employee.user_id
            if not user:
                continue
            should_have = employee._ems_role_job_groups()
            lost = previous_groups.get(employee.id, self.env['res.groups']) - should_have
            commands = tuple((4, group.id) for group in should_have - user.groups_id)
            commands += tuple((3, group.id) for group in lost & user.groups_id)
            if commands:
                changes[commands] |= user
            synced.append((employee, should_have))
        for commands, users in changes.items():
            users.write({'groups_id': list(commands)})
        for employee, should_have in synced:
            self._sync_secretary_home_action(employee, should_have)

    def _sync_secretary_home_action(self, sudo_employee, should_have):
        """Secretary staff never have a session of their own to take (see
        ems.attendance_session_header.get_normal_sessions_and_planned) and land on
        "Educational Community" instead - never overwrites a Home Action the user (or an admin)
        has deliberately set to anything other than an Attendance-app screen, so this only ever
        fixes an obviously-still-default value, never a real personal choice. See issue #440."""
        if self.env.ref('ems.group_secretary') not in should_have:
            return
        user = sudo_employee.user_id.sudo()
        safe_to_override_action_ids = (
            self.env.ref('ems.action_attendance_passlist').id,
            self.env.ref('ems.action_attendance_session_tree').id,
        )
        if not user.action_id or user.action_id.id in safe_to_override_action_ids:
            user.write({'action_id': self.env.ref('ems.action_student_kanban').id})

    def write(self, vals):
        if "tutorship_ids" in vals:
            # NOTE: I don't know why, but unlink (3, ID) does not arrive when unlinked from '_onchange_role_ids' (I tried everything!!!), but a remove... (2, ID)
            for command in vals["tutorship_ids"]:
                if command[0] == 2: command[0] = 3
        sync_groups = {'role_ids', 'tutorship_ids', 'job_id', 'user_id'} & vals.keys()
        previous_groups = {employee.id: employee._ems_role_job_groups() for employee in self} if sync_groups else {}
        # Issue #815: the ASP staff's job position is their department's.
        moving = 'department_id' in vals and 'job_id' not in vals
        inherited = self._ems_with_inherited_job(vals['department_id']) if moving else self.browse()
        heads = {employee.id: employee._ems_heads() for employee in self} if 'transferred_area_id' in vals else {}
        res = super(ems_employee_base, self).write(vals)
        if heads:
            self._ems_hand_over_tasks(heads)
        if sync_groups:
            self._sync_security_groups(previous_groups)
        if moving:
            self.filtered(lambda employee: employee.employee_type == 'asp').department_id._apply_job_to_members()
            # Issue #832: the job taken from the old department (and its security group) does not
            # follow the employee to a department without one.
            inherited.filtered(lambda employee: not employee.sudo().department_id.job_id).write({'job_id': False})
        return res

    def _ems_heads(self):
        """The users who decide on this employee's absences and attendance."""
        self.ensure_one()
        return self.sudo().leave_manager_id | self.sudo()._find_attendance_approvers()

    def _ems_hand_over_tasks(self, previous):
        """Gives whoever now decides for these employees the open tasks on their records that the
        previous ones (`{employee id: users}`) had (issue #1007)."""
        for employee in self.env['hr.employee'].sudo().browse(self.ids):
            gone = previous[employee.id] - employee._ems_heads()
            if not gone:
                continue
            heirs = {
                'hr.leave': employee.leave_manager_id,
                'ems.absence_pending': employee._find_attendance_approvers()[:1],
                'ems.attendance_correction': employee._find_attendance_approvers()[:1],
            }
            for model, heir in heirs.items():
                records = self.env[model].sudo().search([('employee_id', '=', employee.id)])
                if heir:
                    self.env['mail.activity'].sudo().search([
                        ('res_model', '=', model), ('res_id', 'in', records.ids), ('user_id', 'in', gone.ids),
                    ]).with_context(mail_activity_quick_update=True).write({'user_id': heir.id})
                if model == 'hr.leave':
                    # Those still in progress leave the previous one's conversation.
                    records = records.filtered(lambda leave: leave.ems_status not in ('approved', 'refused', 'cancel'))
                    records.message_unsubscribe(partner_ids=gone.partner_id.ids)
                    records._ems_sync_followers(announce=False)

    def _ems_with_inherited_job(self, new_department_id):
        """The ASP staff among these who are leaving a department whose job position they hold."""
        # sudo only to compare: the department's job is restricted to employee managers.
        return self.browse(self.sudo().filtered(
            lambda employee: employee.employee_type == 'asp' and employee.job_id
            and employee.job_id == employee.department_id.job_id
            and employee.department_id.id != new_department_id).ids)
                        
    @api.model
    def _get_employee_working_now(self):
        """hr counts anyone with a slot of their schedule within the next hour as "should be
        working now", so a teacher showed as Absent (the yellow presence dot) up to an hour before
        their first class and in every gap shorter than an hour between two (issue #555). Here
        only the current instant counts: a slot must already have started and not yet ended."""
        start = self.env['ems.datetime_utils'].utc_datetime_to_local(fields.Datetime.now().replace(tzinfo=UTC))
        stop = start + timedelta(seconds=1)
        working_now = self.browse()
        for calendar in self.resource_calendar_id:
            if calendar._work_intervals_batch(start, stop)[False]:
                working_now |= self.filtered(lambda employee: employee.resource_calendar_id == calendar)
        return working_now.ids

    @api.constrains("role_ids")
    def check_limit(self):
        for employee in self:
            for role in employee.role_ids:
                role.check_limit()


class ems_employee(models.AbstractModel):
    _inherit = ["hr.employee"]

    # Info: groups are needed to allow read-only access to teachers
    employee_type = fields.Selection(string="Employee Type", selection_add = employee_types, groups="base.group_system,hr.group_hr_user,ems.group_teacher", ondelete={
        'asp': 'set default',
        'teacher': 'set default'
    })

    # Kept in sync with 'leave_manager_id' (absence.py's own compute) rather than left as
    # Odoo's native manually-set field: EMS never gave admins a way to set it (the whole
    # 'Approvers' group is hidden on the teacher form, see 'view_employee_form_inherit_
    # hr_attendance' below), so it was permanently empty for every employee while
    # 'leave_manager_id' was always populated - the same person is meant to approve both an
    # absence and an attendance correction (the Area Manager of the employee's top-level
    # department), so there is no reason for the two to ever diverge.
    attendance_manager_id = fields.Many2one(
        compute="_compute_attendance_manager_id", store=True,
        groups="hr_attendance.group_hr_attendance_officer,ems.group_teacher")
    activity_ids = fields.One2many(groups="hr.group_hr_user,ems.group_teacher")
    activity_exception_decoration = fields.Selection(groups="hr.group_hr_user,ems.group_teacher")
    activity_exception_icon = fields.Char(groups="hr.group_hr_user,ems.group_teacher")
    activity_state = fields.Selection(groups="hr.group_hr_user,ems.group_teacher")
    activity_summary = fields.Char(groups="hr.group_hr_user,ems.group_teacher")
    activity_type_id = fields.Many2one(groups="hr.group_hr_user,ems.group_teacher")
    activity_type_icon = fields.Char(groups="hr.group_hr_user,ems.group_teacher")

    # groups=: mandatory on every field that lives on hr.employee and not on
    # hr.employee.public, per the rule in Odoo's own hr.employee docstring - without it the
    # ORM prefetches the field for a user who only reaches the employee through
    # hr.employee.public (no hr.group_hr_user, e.g. a secretary) and hr.employee.fetch()
    # raises AccessError over it, anywhere in the codebase an employee field happens to be
    # read (issue #492). Same trio as employee_type above: base.group_system carries its own
    # read ACL on hr.employee (hr/security/ir.model.access.csv), so it never reaches the
    # public profile, and listing it keeps the form's own elements - which are shown to it -
    # consistent with the fields they depend on.
    schedule_import_code = fields.Char(
        string="Schedule import code", copy=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Raw placeholder code (e.g. 'X1') from a working-schedule import, kept only "
             "while the teacher's real identity is still unknown.")
    pending_identification = fields.Boolean(
        string="Pending identification", compute="_compute_pending_identification", store=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="A schedule was imported for this teacher before their real identity was known.")
    # Issue #584: the form's choice between a named teacher and a vacancy nobody fills yet. Not a
    # column of its own: a teacher is a vacancy exactly while schedule_import_code is set, which is
    # also what the schedule importer sets, so the two can never disagree and the importer's
    # placeholders show up as vacancies without a migration.
    staffing_type = fields.Selection(
        selection=[('named', "Named teacher"), ('vacancy', "Vacancy pending identification")],
        string="Staffing type", compute="_compute_staffing_type", inverse="_inverse_staffing_type",
        readonly=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="A vacancy has its department, schedule and so on, but nobody filling it yet: it gets "
             "no Google account and no EMS user. Switching it to a named teacher, with their real "
             "name and personal email, creates them.")

    # Feeds the shared 'ems_archived_reason_ribbon' field widget (form + kanban, same widget
    # used by res.partner - see static/src/js/backend/archived_reason_ribbon_field.js). Every
    # departure reason is ribbon-worthy here (unlike res.partner.contact_type, which needs its
    # own compute to filter down to just alumni/withdrawal/expelled), so a plain related=
    # suffices - see docs/en/developers/employees/employee.md.
    archived_reason_label = fields.Char(
        string="Archived reason", related="departure_reason_id.name",
        groups="hr.group_hr_user,ems.group_teacher")
    archived_reason_color = fields.Char(
        string="Archived reason color", related="departure_reason_id.color",
        groups="hr.group_hr_user,ems.group_teacher")

    # Issue #748: a teacher who replaces another one while they are away. Custom on purpose: no Odoo
    # core HR module nor any OCA repository this project uses has a teacher substitution (a copy of
    # the schedule plus the tutor scope), checked 2026-11-24. Setting it copies the
    # replaced teacher's schedule onto this one (_ems_start_substitution). It ends when the
    # replaced teacher is back and the substitute is archived (their calendar goes with them);
    # clearing it by hand only corrects it, the schedule stays. Unarchiving a substitute ends their
    # old substitution (_ems_end_substitution). While it is set on an active teacher, the
    # replaced teacher leaves the guard duty board and this one acts as them: acting_user_ids, and
    # through it tutor_scope_user_ids, give them what the replaced teacher sees as a teacher and as a
    # tutor. Their own absences, check-ins, strikes and roles stay theirs. A substitute can be
    # replaced in turn (the chain is followed), and a teacher can have several substitutes.
    substitute_of_id = fields.Many2one(
        string="Substitute of", comodel_name="hr.employee", index=True, tracking=True,
        domain="[('employee_type', '=', 'teacher'), ('id', '!=', id)]",
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="The teacher this one replaces while they are away. Setting it replaces this teacher's "
             "schedule with a copy of theirs. The substitution ends when this teacher is archived.")
    substituted_by_ids = fields.One2many(
        string="Substituted by", comodel_name="hr.employee", inverse_name="substitute_of_id",
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")
    # The ribbon of both sides (shared 'ems_archived_reason_ribbon' widget), only when not archived.
    substitution_label = fields.Char(
        string="Substitution", compute="_compute_substitution_label",
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")
    substitution_color = fields.Char(
        string="Substitution color", compute="_compute_substitution_label",
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")

    # NOTE: issue #444's follow-up (2026-09-12) - same field/action pair as 'ems.group's own
    # 'pending_classroom_conflict_count'/'action_open_classroom_change_wizard' (models/contacts/
    # group.py), for the OTHER origin a 'resource.calendar.attendance' block can be flagged
    # 'space_pending_group_sync' from: a single class's room change requested from THIS
    # teacher's own calendar (the "Schedule" tab), not the group-wide default-classroom change
    # issue #405 was originally built for. Not stored, same reasoning as the group's own field -
    # cheap to compute, and pending conflicts are rare/short-lived by design.
    pending_classroom_conflict_count = fields.Integer(
        string="Pending classroom conflicts", compute="_compute_pending_classroom_conflict_count",
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")

    # The native identification_id/ssnid carry groups="hr.group_hr_user", which a Department
    # Chief does not have (and cannot be given: it would open every employee's private data
    # centre-wide). These read-only copies, shown to them in the "Private Information" tab,
    # reach the chain of command instead: the employee, every chief above them and the
    # Director (tutor_scope_user_ids). Blank for anyone else. The HR officers (Head of Studies
    # and above, TAC, the secretariat) edit the native fields in the same tab, and
    # can_view_identity is always True for them, since it also decides whether the tab shows.
    can_view_identity = fields.Boolean(
        string="Can view identity", compute="_compute_scoped_identity", compute_sudo=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")
    scoped_identification_id = fields.Char(
        string="Identity document", compute="_compute_scoped_identity", compute_sudo=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")
    scoped_ssnid = fields.Char(
        string="Social Security No", compute="_compute_scoped_identity", compute_sudo=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher")

    @api.depends('substitute_of_id', 'substituted_by_ids', 'active')
    def _compute_substitution_label(self):
        # Active substitutes only, whatever the caller's context (see _ems_substitution_map).
        for employee in self.with_context(active_test=True):
            if not employee.active:
                employee.substitution_label = False
            elif employee.substitute_of_id:
                employee.substitution_label = _("Substitute")
            elif employee.substituted_by_ids:
                employee.substitution_label = _("Substituted")
            else:
                employee.substitution_label = False
            # Orange (the substitute, at work) and grey (the teacher away), never the archived red.
            employee.substitution_color = '#EF902A' if employee.substitute_of_id else '#6c757d'

    @api.onchange('substitute_of_id')
    def _onchange_substitute_of_id(self):
        if self.substitute_of_id and self.substitute_of_id != self._origin.substitute_of_id:
            return {'warning': {
                'title': _("The schedule will be replaced"),
                'message': _("On saving, %(teacher)s's schedule is replaced with a copy of %(replaced)s's.",
                             teacher=self.name, replaced=self.substitute_of_id.name),
            }}
        return None

    @api.depends("schedule_import_code")
    def _compute_pending_identification(self):
        for employee in self:
            employee.pending_identification = bool(employee.schedule_import_code)

    @api.depends("schedule_import_code")
    def _compute_staffing_type(self):
        for employee in self:
            employee.staffing_type = 'vacancy' if employee.schedule_import_code else 'named'

    def _inverse_staffing_type(self):
        for employee in self:
            if employee.staffing_type == 'named':
                employee._ems_confirm_identity()
            elif employee.employee_type != 'teacher':
                raise ValidationError(_("Only teachers can be created as a vacancy."))
            elif not employee.schedule_import_code:
                raise ValidationError(_("A vacancy needs its vacancy code (e.g. X1)."))

    @api.depends_context('uid')
    @api.depends('identification_id', 'ssnid', 'parent_id', 'user_id')
    def _compute_scoped_identity(self):
        # compute_sudo=True: self runs as superuser, but self.env.user is still the real viewer.
        user = self.env.user
        hr_officer = user.has_group('hr.group_hr_user')
        for employee in self:
            allowed = hr_officer or user in employee.tutor_scope_user_ids
            employee.can_view_identity = allowed
            employee.scoped_identification_id = employee.identification_id if allowed else False
            employee.scoped_ssnid = employee.ssnid if allowed else False

    def _compute_pending_classroom_conflict_count(self):
        Attendance = self.env['resource.calendar.attendance']
        for employee in self:
            employee.pending_classroom_conflict_count = Attendance.search_count([
                ('calendar_id', '=', employee.resource_calendar_id.id),
                ('space_pending_group_sync', '=', True),
            ])

    def action_print_schedule_declaration(self):
        """Issue #723: from the form's Actions dropdown, for this teacher only (a type="action"
        button would print every record of the form's pager)."""
        self.env['ems.base'].check_can_print_schedule_declaration()
        return self.env.ref('ems.action_report_schedule_declaration').report_action(self)

    def action_open_classroom_change_wizard(self):
        """Opens 'ems.group_classroom_change_wizard' for this teacher's own pending classroom
        conflicts (see 'pending_classroom_conflict_count' and the banner button on the "Schedule"
        tab) - issue #444's follow-up, 2026-09-12. Same pattern as 'ems.group's own action of the
        same name: creates the wizard record here, before ever opening the form, with 'group_id'
        left empty so the wizard's own create() knows to build its conflict lines from this
        teacher's calendar instead of a group's."""
        self.ensure_one()
        wizard = self.env['ems.group_classroom_change_wizard'].create({'employee_id': self.id})
        return {
            "type": "ir.actions.act_window",
            "res_model": "ems.group_classroom_change_wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.depends("leave_manager_id")
    def _compute_attendance_manager_id(self):
        # An Area Manager is the approver of their own absence (issue #693), but not of their
        # own attendance corrections: those stay the Director's.
        for employee in self:
            manager = employee.leave_manager_id
            if manager and manager == employee.user_id:
                director = employee.company_id.director_id
                manager = director.user_id if director != employee else self.env['res.users']
            employee.attendance_manager_id = manager

    def _inverse_work_contact_details(self):
        # hr's inverse writes work_email/mobile_phone to the linked user's partner, and
        # res.partner.write() then demands write access on res.users, which only the "Access
        # Rights" group holds - so a Head of Studies who may edit a teacher could not remove or
        # fix its manual corporate email (issue #552). The employee write check has already
        # passed by now, so its partner is written as superuser; except when the linked user
        # manages access rights, whose email (and so password reset) stays under the native guard.
        linked = self.filtered(
            lambda e: e.user_id and not e.user_id.sudo().has_group('base.group_erp_manager'))
        super(ems_employee, linked.sudo())._inverse_work_contact_details()
        super(ems_employee, self - linked)._inverse_work_contact_details()

    @api.constrains('schedule_import_code', 'active')
    def _check_schedule_import_code_unique(self):
        # The schedule importer finds a vacancy by this code, so two active ones sharing it would
        # be ambiguous (issue #584). An archived vacancy no longer blocks its code.
        for employee in self.filtered(lambda employee: employee.active and employee.schedule_import_code):
            if self.sudo()._search_by_schedule_import_code(employee.schedule_import_code) - employee:
                raise ValidationError(_(
                    "Another active teacher already has the vacancy code %s.") % employee.schedule_import_code)

    @api.constrains('substitute_of_id')
    def _check_substitute_of(self):
        for employee in self.filtered('substitute_of_id'):
            if employee.employee_type != 'teacher' or employee.substitute_of_id.employee_type != 'teacher':
                raise ValidationError(_("Only a teacher can substitute another teacher."))
        if self._has_cycle('substitute_of_id'):
            raise ValidationError(_("A teacher can't substitute themselves, not even through another substitute."))

    @api.constrains('private_email')
    def _check_private_email_not_corporate(self):
        # The personal email is the Google Workspace account's recovery address, so it can't be
        # the corporate account itself (issue #514).
        for employee in self:
            employee.company_id._ems_check_personal_email(employee.private_email)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._strip_schedule_import_code(vals)
            # A vacancy may come without a name (the form doesn't require one, issue #584), but
            # its resource.resource can't: it takes its code, free of any language or gender.
            if vals.get('schedule_import_code') and not vals.get('name'):
                vals['name'] = vals['schedule_import_code']
        employees = super().create(vals_list)
        # A user linked from the start gets what the roles and job position given here grant.
        employees.filtered('user_id')._sync_security_groups()
        employees.filtered(lambda employee: employee.employee_type == 'asp' and not employee.job_id).department_id._apply_job_to_members()
        # NOTE: every teacher gets their OWN calendar, always — 'resource_calendar_id' arrives
        # already pre-filled by resource.mixin's client-side default (the company's shared
        # calendar), so it can never be used to detect "nothing was set yet". Sharing a calendar
        # between teachers would break the 1:1 assumption 'apply_schedule_changes' relies on.
        # See '_ems_create_personal_calendar' for why this is a shared method, not inline here.
        employees._ems_create_personal_calendar()
        employees.filtered('user_id')._refresh_stale_avatar_placeholder()
        employees.filtered('substitute_of_id')._ems_start_substitution()
        return employees

    def _ems_start_substitution(self):
        """Issue #748: replaces each substitute's schedule with a copy of the teacher they replace,
        through the same path the Schedule tab saves by (apply_schedule_changes, which also re-derives
        their teachings and roll-calls). The copied classes are the replaced teacher's, so they become
        co-teaching and the roll-calls already taken stay where they are. sudo: whoever may set the
        field on the employee may set the schedule that comes with it."""
        for employee in self.sudo():
            employee._ems_create_personal_calendar()
            source = employee.substitute_of_id.resource_calendar_id
            calendar = employee.resource_calendar_id
            if calendar.employee_id == employee and source.employee_id == employee.substitute_of_id:
                calendar.apply_schedule_changes(source._ems_schedule_cells(), source.source_framework_id.id)

    def _ems_acting_teacher(self):
        """Who acts as each of these teachers now (issue #748): the teacher replacing them, at the end
        of the chain when the substitute is replaced too, or themselves. The tutor's notices and tasks
        go to them. With several substitutes, the first one (a split job has one tutor)."""
        acting = self.browse()
        for employee in self:
            current = employee.sudo().with_context(active_test=True)  # active substitutes only
            while current.substituted_by_ids:
                current = current.substituted_by_ids.sorted('id')[:1]
            acting |= current.with_env(self.env)
        return acting

    def _ems_end_substitution(self):
        """Issue #748: a substitute coming back to the centre (unarchived) does not take up their old
        substitution again: the field is cleared and the copy of the old titular's schedule, restored
        with their calendar, is emptied the usual way (the roll-calls already taken keep their
        history). If they come back to substitute someone, the field is set again."""
        for employee in self.sudo():
            employee.substitute_of_id = False
            calendar = employee.resource_calendar_id
            if calendar.employee_id == employee:
                calendar.apply_schedule_changes([])

    def _ems_create_personal_calendar(self):
        """Creates and assigns a personal 'resource.calendar' for every teacher in 'self' that
        doesn't already have their OWN one - shared between create() (every new teacher, above)
        and the one-time backfill for a teacher that predates create()'s own auto-calendar
        override (added commit bc29e04b, 18.0.0.20.0, 2026-07-12 - see '__init__.py's
        'post_init_hook' and 'migrations/18.0.0.22.0/post-migrate.py' for the two backfill call
        sites this same method feeds, and 'plans/calendar_driven_attendance_templates.md' for the
        real import bug that surfaced the gap). 'employee_id'/'course_id' (added 2026-08-06) make
        the new calendar a permanent, queryable historical record on its own terms - see
        plans/course_transition_teacher_schedule_archival.md. 'name' is auto-derived from them by
        'resource.calendar's own create() override - no name string built here by hand.

        Deliberately NOT 'not employee.resource_calendar_id' - 'resource.mixin.resource_calendar_id'
        carries a field-level 'default=lambda self: self.env.company.resource_calendar_id', which
        applies on EVERY create() (server-side calls included, not just through a view), so a
        brand-new teacher already arrives with a truthy (but shared, non-personal)
        'resource_calendar_id' before this method ever runs - a plain truthiness check would
        silently skip them, leaving them sharing the company's own calendar (found the hard way
        while testing this method: two teachers created back-to-back ended up on the exact same
        calendar, tripping 'apply_schedule_changes' co-teaching and getting a
        'ValueError: Expected singleton' from 'get_employee()'s own reverse-search fallback).
        Checking 'employee_id != employee' instead correctly tells apart "no calendar at all"
        (backfill's real scenario) and "the shared company default" (create()'s own scenario) from
        "a genuine pre-existing PERSONAL calendar" (skipped, matching a personal calendar's own
        'employee_id' back-reference, set by this same method) - safe to call on any recordset
        mixing all three cases."""
        for employee in self.filtered(lambda employee: employee.employee_type == 'teacher' and employee.resource_calendar_id.employee_id != employee):
            schedule = self.env['resource.calendar'].create({
                'employee_id': employee.id,
                'course_id': employee.company_id.current_course_id.id,
            })
            schedule.seed_from_framework(employee.company_id.default_schedule_framework_id)
            employee.resource_calendar_id = schedule

    def write(self, vals):
        # write_photo() re-enters here to actually store image_1920 (see its own comment) -
        # let that one through untouched, skipping the guard/push logic below entirely.
        if self.env.context.get(EMS_PHOTO_SYNC_CONTEXT_KEY):
            return super().write(vals)

        self._strip_schedule_import_code(vals)
        # A vacancy only ever turns into a named teacher, never back (issue #584): once it has
        # a real person, that person's account and history are tied to the record.
        if (vals.get('staffing_type') == 'vacancy' or vals.get('schedule_import_code')) \
                and self.sudo().filtered(lambda employee: not employee.schedule_import_code):
            raise ValidationError(_("A named teacher can't be turned back into a vacancy."))
        photo = vals.pop('image_1920', _UNSET)
        if photo is not _UNSET:
            for employee in self:
                if employee.user_id and employee.user_id.image_disabled:
                    raise UserError(_("The profile picture is disabled; it cannot be changed."))

        result = super().write(vals)

        if vals.get('substitute_of_id'):
            self._ems_start_substitution()

        if photo is not _UNSET:
            for employee in self:
                write_photo(employee, photo)

        if 'name' in vals:
            for employee in self:
                employee.resource_calendar_id._refresh_personal_name()
            self._sync_user_name()
        if 'name' in vals or vals.get('user_id'):
            self._refresh_stale_avatar_placeholder()

        if photo is not _UNSET:
            for employee in self:
                if employee.user_id:
                    write_photo(employee.user_id.partner_id.sudo(), employee.image_1920)

        if 'name' in vals:
            # Issue #453 - a group's public schedule PDF prints its teachers and its tutor.
            Group = self.env['ems.group']
            Group._mark_public_schedule_dirty_for_blocks([('employee_id', 'in', self.ids)])
            Group.sudo().search([('tutor_id', 'in', self.ids)])._mark_public_schedule_dirty()

        return result

    def _sync_user_name(self):
        """Give the linked EMS user the employee's name (issue #542).

        Native hr only syncs the other way (a renamed user renames its employee), so a
        name fixed on the employee form - e.g. a pending-identification placeholder
        replaced by the real teacher's name - used to leave the user with the old one.
        firstname/lastname are written rather than `name`: writing `name` on res.users
        would bounce straight back to the employee through that same native sync. sudo():
        HR officers edit employees but not users.
        """
        for employee in self.sudo().filtered('user_id'):
            if employee.user_id.name != employee.name:
                given, family = employee._gw_split_name()
                employee.user_id.write({'firstname': given, 'lastname': family or False})

    def _refresh_stale_avatar_placeholder(self):
        """Regenerate the initials placeholder for any employee in `self` whose
        `image_1920` already holds a self-generated SVG, so a rename doesn't leave it
        showing the OLD initial, and after linking a user (issue #714).

        Linking copies the user's placeholder onto an employee without a photo (native
        `_sync_user()`), and creating the user had already baked it, both as whoever acts:
        Odoo stores an SVG as text/plain for someone who can't write ir.ui.view (a Head of
        Studies creating a teacher's account), which shows as "Binary file". Rewriting it
        here as the superuser stores it as an image on both the employee and the user.

        Three, otherwise unrelated, code paths bake a real SVG into the normally-empty
        `image_1920` instead of leaving it to the live `avatar.mixin` compute the rest
        of the app relies on: native Odoo's own `hr.employee.create()` (every new
        employee with no photo, teacher/ASP or not - includes every pending-
        identification teacher, always created with a placeholder name that is renamed
        later during Google account creation), native `res.users.create()` (copied onto
        the employee on linking, see above) and this module's own "Disable profile
        picture" (`res.users.image_disabled`, see `user.py`). All of them use
        `_avatar_generate_svg()`, which always produces SVG - and `fields.Image`'s
        upload pipeline (PIL-based) cannot store a genuinely uploaded SVG photo, so
        sniffing the content this way never risks overwriting a real photo.

        Deliberately generates from the EMPLOYEE's own (just-changed) name rather than
        delegating to user.py's own `_refresh_photo_placeholder()` (which sources the
        linked partner's name instead) - the two can differ, and it is the employee's
        name that just changed here.
        """
        stale = self.filtered(
            lambda employee: employee.image_1920
            and base64.b64decode(employee.image_1920).lstrip().startswith(b'<?xml'))
        for employee in stale:
            # with_user(SUPERUSER_ID): see user.py's _refresh_photo_placeholder for why
            # a plain .sudo() does not, on its own, clear ir_attachment's SVG-mimetype-
            # forced-to-text/plain check - without it, whoever renamed this employee
            # (not necessarily privileged enough to write ir.ui.view) would get a
            # mislabeled attachment the browser refuses to render as an image.
            synced = employee.with_user(SUPERUSER_ID)
            placeholder = synced._avatar_generate_svg()
            write_photo(synced, placeholder)
            if employee.user_id:
                write_photo(employee.user_id.sudo().with_user(SUPERUSER_ID).partner_id, placeholder)

    def unlink(self):
        # NOTE: every teacher has their OWN personal calendar (never a shared or framework one — see
        # create() above), so it has no purpose once the employee is gone. Deleting it also cascades to
        # its attendance lines. Re-check after unlink in case two employees ever ended up pointing at
        # the same calendar, and never touch a framework or a company's own base calendar.
        calendars = self.resource_calendar_id.filtered(lambda calendar: not calendar.is_framework)
        result = super().unlink()
        if calendars:
            company_calendar_ids = self.env['res.company'].sudo().search([]).resource_calendar_id.ids
            still_used = self.env['hr.employee'].with_context(active_test=False).search(
                [('resource_calendar_id', 'in', calendars.ids)]
            ).resource_calendar_id
            orphaned = (calendars - still_used).filtered(lambda calendar: calendar.id not in company_calendar_ids)
            orphaned.sudo().unlink()
        return result

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        # No Archive/Unarchive for a plain teacher: see EmsBase.fields_get_active_readonly_for_teachers.
        return base.EmsBase.fields_get_active_readonly_for_teachers(
            self, super().fields_get(allfields, attributes))

    def action_archive(self):
        """Cascades to this teacher's own personal calendar - mirrors 'ems_working_schedule.
        action_archive()''s own cascade to its 'attendance_ids' (models/employees/
        working_schedule.py), one level up. Without this, archiving a teacher directly (a
        mid-course departure, never going through '_apply_calendar_rollover()') left their
        calendar - and every guard-duty/coordination-meeting row still on it - active
        indefinitely, keeping them visible on any screen that aggregates across every teacher's
        calendar rather than going through this one employee's own 'resource_calendar_id' (found
        2026-09-06 via the Guard Duty Board still showing a departed teacher, a distinct gap from
        the course-transition-rollover cascade already fixed 2026-09-01/02). 'employee_id ==
        employee' - not merely 'not is_framework' - is what actually identifies a calendar as
        this teacher's own: it also excludes a calendar shared with other teachers (see
        hr.employee.unlink()'s own same-shaped guard, just above)."""
        result = super().action_archive()
        for employee in self:
            calendar = employee.resource_calendar_id
            if calendar.employee_id == employee and calendar.active:
                # sudo: the schedule follows the employee, whoever may archive them (issue #899).
                calendar.sudo().action_archive()
        return result

    def action_unarchive(self):
        """Symmetric with action_archive() above: reactivates this teacher's own personal calendar
        and the blocks archived together with it (issue #722), so a returning teacher gets their
        schedule and roll-calls back. Blocks archived earlier for another reason stay archived (see
        'resource.calendar._restore_blocks_archived_with_calendar()')."""
        result = super().action_unarchive()
        for employee in self:
            calendar = employee.resource_calendar_id
            if calendar.employee_id == employee and not calendar.active:
                calendar.sudo().action_unarchive()
                calendar.sudo()._restore_blocks_archived_with_calendar()
        self.filtered('substitute_of_id')._ems_end_substitution()
        return result

    @api.model
    def _search_by_schedule_import_code(self, code):
        """Active employees whose vacancy code is `code`, ignoring case and surrounding spaces, so
        'x1' typed on the form and 'X1' in a schedule file are the same vacancy (issue #584)."""
        code = (code or '').strip()
        if not code:
            return self.browse()
        return self.search([('schedule_import_code', '=ilike', escape_psql(code))])

    @staticmethod
    def _strip_schedule_import_code(vals):
        if vals.get('schedule_import_code'):
            vals['schedule_import_code'] = vals['schedule_import_code'].strip()

    def _ems_confirm_identity(self):
        """Turn a vacancy into a named teacher: note the code it was created with in the chatter
        and clear it. Reached by switching the form's staffing type to a named teacher (issue
        #584) and by linking the EMS user of an adopted corporate account. Clearing the code is
        what lets the automatic Google account creation run (see _gw_ready())."""
        for employee in self:
            code = employee.sudo().schedule_import_code
            if not code:
                continue
            employee.message_post(body=_(
                "Identity confirmed: this teacher was created as a vacancy pending "
                "identification, with code '%s'.") % code)
            employee.sudo().schedule_import_code = False

    def get_report_role_lines(self):
        """One display line per role_ids entry for the working-schedule PDF header, appending
        context for the roles that need it: a tutor's own tutored group(s) ('ems.role_tutor'), a
        department head's own headed department(s) ('ems.role_dchieff'), a Seminar Chief's own
        led department(s) ('ems.role_seminar'), or an Area Manager's own top-level department(s)
        ('ems.role_hos'/'ems.role_dhos'/'ems.role_secretary'), or the Director's own directed
        company/companies ('ems.role_director')."""
        self.ensure_one()
        role_tutor = self.env.ref('ems.role_tutor', raise_if_not_found=False)
        role_dchieff = self.env.ref('ems.role_dchieff', raise_if_not_found=False)
        role_seminar = self.env.ref('ems.role_seminar', raise_if_not_found=False)
        role_hos = self.env.ref('ems.role_hos', raise_if_not_found=False)
        role_dhos = self.env.ref('ems.role_dhos', raise_if_not_found=False)
        role_secretary = self.env.ref('ems.role_secretary', raise_if_not_found=False)
        role_director = self.env.ref('ems.role_director', raise_if_not_found=False)
        chief_departments = self.headed_department_ids.filtered(lambda department: not department.is_top_level)
        hos_departments = self.headed_department_ids.filtered(lambda department: department.top_level_role == 'hos')
        dhos_departments = self.headed_department_ids.filtered(lambda department: department.top_level_role == 'dhos')
        secretary_departments = self.headed_department_ids.filtered(lambda department: department.top_level_role == 'secretary')
        lines = []
        for role in self.role_ids:
            label = role.name
            if role_tutor and role == role_tutor and self.tutorship_ids:
                label = "%s: %s" % (label, ", ".join(self.tutorship_ids.mapped('name')))
            elif role_dchieff and role == role_dchieff and chief_departments:
                label = "%s: %s" % (label, ", ".join(chief_departments.mapped('name')))
            elif role_seminar and role == role_seminar and self.seminar_department_ids:
                label = "%s: %s" % (label, ", ".join(self.seminar_department_ids.mapped('name')))
            elif role_hos and role == role_hos and hos_departments:
                label = "%s: %s" % (label, ", ".join(hos_departments.mapped('name')))
            elif role_dhos and role == role_dhos and dhos_departments:
                label = "%s: %s" % (label, ", ".join(dhos_departments.mapped('name')))
            elif role_secretary and role == role_secretary and secretary_departments:
                label = "%s: %s" % (label, ", ".join(secretary_departments.mapped('name')))
            elif role_director and role == role_director and self.directed_company_ids:
                label = "%s: %s" % (label, ", ".join(self.directed_company_ids.mapped('name')))
            lines.append(label)
        return lines

    def _ems_coexistence_coordinators(self):
        """The Coexistence coordinators (ems.role_coexistence) under the same Head or Deputy Head
        of Studies as this employee (find_head_of_studies()): the ones in charge of their
        students. Used by the ex officio withdrawals and, through the tutor, by strikes."""
        self.ensure_one()
        return self._ems_coexistence_coordinators_under(self.sudo().find_head_of_studies())

    @api.model
    def _ems_coexistence_coordinators_under(self, heads=None):
        """The Coexistence coordinators (sudo) whose Head or Deputy Head of Studies
        (find_head_of_studies()) is one of `heads`; every coordinator when `heads` is None."""
        role = self.env.ref("ems.role_coexistence", raise_if_not_found=False)
        if not role:
            return self.env["hr.employee"]
        coordinators = self.env["hr.employee"].sudo().browse(role.sudo().employee_ids.ids).exists()
        if heads is None:
            return coordinators
        return coordinators.filtered(lambda coordinator: coordinator.find_head_of_studies().id in heads.ids)

    def find_head_of_studies(self):
        # NOTE: role_hos/role_dhos both map to the same global group_head_of_studies
        # (no per-employee hierarchy field), so this walks parent_id looking for the
        # nearest ascendant in that group; self-approves if the employee is already in it.
        self.ensure_one()
        group = "ems.group_head_of_studies"
        if self.user_id and self.user_id.has_group(group):
            return self
        # Issue #1007: with their management transferred, the other area's manager comes first.
        head = self.sudo().transferred_area_id.manager_id
        employee = head.with_env(self.env) if head else self.parent_id
        while employee:
            if employee.user_id and employee.user_id.has_group(group):
                return employee
            employee = employee.parent_id
        return self.env["hr.employee"]

    def _find_attendance_approvers(self, skip_hierarchy=False):
        """Who corrects this employee's attendance (res.users): the nearest Head or Deputy Head
        of Studies above them in the chain of command; failing that, whoever manages their area's
        attendance (attendance_manager_id); failing that, the administrators. Shared by the
        routing of an attendance correction request (ems.attendance_correction._find_approver)
        and the review of detected absences. Never the Department or Seminar Chief ('parent_id'): they
        can only read their branch's attendance, not correct it. `skip_hierarchy`: the
        administrators alone."""
        self.ensure_one()
        employee = self.sudo()
        if not skip_hierarchy:
            head_of_studies = employee.find_head_of_studies()
            if head_of_studies:
                return head_of_studies.user_id
            if employee.attendance_manager_id:
                return employee.attendance_manager_id
        return self.env["res.users"].sudo().search([("groups_id", "=", self.env.ref("ems.group_academic_admin").id)])

    def _ems_is_attendance_approver(self, user):
        """Whether `user` may decide on this employee's attendance (issue #543): a Head or Deputy
        Head of Studies of the employee's own branch - above them in the chain of command (the
        Director is above everybody), or the manager of their area's attendance -, never every
        holder of the role centre-wide. The administrator always can: they sit above the whole
        hierarchy although they appear nowhere in it. Shared by the attendance correction requests
        and the review of detected absences (issue #707)."""
        self.ensure_one()
        if any(user.has_group(xmlid) for xmlid in (
                "base.group_system", "ems.group_academic_admin", "ems.group_director")):
            return True
        if not user.has_group("ems.group_head_of_studies"):
            return False
        employee = self.sudo()
        return user in employee.tutor_scope_user_ids or employee.attendance_manager_id == user
