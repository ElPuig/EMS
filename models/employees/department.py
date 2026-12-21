# -*- coding: utf-8 -*-

import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression


class ems_department(models.Model):
    _name = "hr.department"
    _inherit = ["hr.department", "ems.hex_color_mixin", "ems.mine_first_mixin"]

    # A change to any of these re-runs '_cascade_department_heads()' (see write()).
    _EMS_HEAD_CASCADE_FIELDS = (
        'manager_id', 'seminar_chief_id', 'parent_id', 'is_top_level', 'top_level_role',
        'shares_manager_with_parent',
    )

    job_id = fields.Many2one(
        string="Job Position", comodel_name="hr.job", domain="[('employee_type', '=', 'asp')]",
        # The job carries a security group that every member gets: only who already manages
        # employees may set it.
        groups="hr.group_hr_user,ems.group_academic_admin",
        help="The job position of the ASP staff of this department: every member takes it, so it "
             "is not chosen on each employee's form.")
    is_asp_area = fields.Boolean(
        string="ASP area", compute="_compute_is_asp_area", recursive=True,
        help="Whether this department belongs to the ASP area (its top-level department is ASP).")
    effective_manager_id = fields.Many2one(
        string="Applicable Manager", comodel_name="hr.employee", compute="_compute_effective_manager_id",
        help="The Manager that applies to this department: its own, or the one of the parent "
             "department when it shares it.")
    google_group_ids = fields.Many2many(
        string="Google groups", comodel_name="ems.google_group", relation="hr_department_ems_google_group_rel",
        column1="department_id", column2="group_id",
        # Membership of these groups follows this field.
        groups="hr.group_hr_user,ems.group_academic_admin",
        help="The Google groups of this department's staff, of whoever teaches for it and of the departments "
             "below it. Applied to the corporate accounts EMS creates.")
    custom_color = fields.Char(
        string="Color", default="#3A8DDE",
        help="Free-pick display color for this department (not Odoo's native, fixed-palette "
             "'Color' field, which the kanban view still uses internally).")
    manager_id = fields.Many2one(
        domain="['&', '|', ('company_id', '=', False), ('company_id', 'in', allowed_company_ids), "
               "('employee_type', 'in', ('teacher', 'asp'))]")
    seminar_chief_id = fields.Many2one(
        string="Seminar Chief", comodel_name="hr.employee",
        domain="[('employee_type', 'in', ('teacher', 'asp'))]",
        help="Every other member of this department (the Department Chief excluded) will have "
             "their Manager set to this employee; the Seminar Chief's own Manager is set to the "
             "Department Chief.")
    is_top_level = fields.Boolean(
        string="Top-level Department",
        help="A top-level department has no parent department and no Seminar Chief. Its Manager is "
             "labelled 'Area Manager' and automatically holds the role selected below (Head of "
             "Studies, Deputy Head of Studies or Secretary) instead of Department Chief.")
    top_level_area = fields.Selection(
        string="Area", selection=[('academic', 'Academic'), ('asp', 'ASP')],
        help="Only applies when this is a Top-level Department: which staff population this area "
             "covers - determines which Role is valid below (Academic -> Head of Studies/Deputy; "
             "ASP -> Secretary).")
    top_level_role = fields.Selection(
        string="Role",
        selection=[('hos', 'Head of studies'), ('dhos', 'Deputy head of studies'), ('secretary', 'Secretary')],
        help="Only applies when this is a Top-level Department: which position its Manager holds.")
    shares_manager_with_parent = fields.Boolean(
        string="Shares Manager with Parent",
        help="If set, this department has no Manager of its own - every member (and, if this "
             "department itself has children, their own Chief's Manager too) uses the nearest "
             "ancestor department's Manager instead, walking up the hierarchy until one is found.")

    @api.depends('is_top_level', 'top_level_area', 'parent_id.is_asp_area')
    def _compute_is_asp_area(self):
        for department in self:
            if department.parent_id and not department.is_top_level:
                department.is_asp_area = department.parent_id.is_asp_area
            else:
                department.is_asp_area = department.top_level_area == 'asp'

    @api.depends('manager_id', 'shares_manager_with_parent', 'is_top_level', 'parent_id.manager_id',
                 'parent_id.shares_manager_with_parent', 'company_id.director_id')
    def _compute_effective_manager_id(self):
        for department in self:
            department.effective_manager_id = department._effective_manager()

    @api.depends('name', 'parent_id')
    @api.depends_context('hierarchical_naming', 'lang')
    def _compute_display_name(self):
        """The path from the top department, in the reader's language. The native one shows the
        stored complete_name, which is not translatable: it keeps the language of whoever last
        changed the department, so a dropdown mixed Catalan, Spanish and English."""
        if not self.env.context.get('hierarchical_naming', True):
            return super()._compute_display_name()
        for department in self:
            names = []
            current = department
            while current:
                names.append(current.name or '')
                current = current.parent_id
            department.display_name = " / ".join(reversed(names))

    @api.model
    def _search_display_name(self, operator, value):
        """Typing a department's name in the reader's language finds it and the departments under
        it ("FP" offers every VET department), not only the stored complete_name."""
        domain = super()._search_display_name(operator, value)
        if operator in ('ilike', 'like', '=ilike', '=like') and isinstance(value, str) and value.strip():
            matching = self.search([('name', operator, value)])
            if matching:
                domain = expression.OR([domain, [('id', 'child_of', matching.ids)]])
        return domain

    @api.model
    def _ems_name_search(self, name, args, operator, limit):
        """A dropdown lists the departments by their path as the reader reads it, so each stage's
        departments go together under it. There are few of them: they are sorted here."""
        results = super()._ems_name_search(name, args, operator, None)

        def sort_key(result):
            decomposed = unicodedata.normalize('NFKD', result[1] or '')
            return ''.join(char for char in decomposed if not unicodedata.combining(char)).casefold()

        return sorted(results, key=sort_key)[:limit]

    @api.model
    def _ems_my_ids(self):
        """The departments the user belongs to or heads, as a Department or Seminar Chief."""
        uid = self.env.uid
        return self.sudo().search(['|', '|',
                                   ('member_ids.user_id', '=', uid),
                                   ('manager_id.user_id', '=', uid),
                                   ('seminar_chief_id.user_id', '=', uid)]).ids

    @api.model
    def _ems_near_ids(self, first_ids):
        """The other departments of the same area: everything under the top department of each
        of the first ones (a VET Computer Science teacher gets the other VET departments next)."""
        Department = self.sudo()
        roots = {path.split('/')[0] for path in Department.browse(first_ids).mapped('parent_path') if path}
        if not roots:
            return []
        return Department.search(expression.OR([[('parent_path', '=like', f'{root}/%')] for root in roots])).ids

    @api.onchange('is_top_level')
    def _onchange_is_top_level(self):
        for department in self:
            if department.is_top_level:
                department.parent_id = False
                department.seminar_chief_id = False
                department.shares_manager_with_parent = False
            else:
                department.top_level_role = False
                department.top_level_area = False

    @api.onchange('shares_manager_with_parent')
    def _onchange_shares_manager_with_parent(self):
        for department in self:
            if department.shares_manager_with_parent:
                department.manager_id = False
                department.seminar_chief_id = False

    @api.constrains(
        'is_top_level', 'parent_id', 'seminar_chief_id', 'top_level_role', 'top_level_area',
        'shares_manager_with_parent', 'manager_id')
    def _check_top_level_fields(self):
        for department in self:
            if department.is_top_level:
                if department.parent_id:
                    raise ValidationError(_("A top-level department cannot have a parent department."))
                if department.seminar_chief_id:
                    raise ValidationError(_("A top-level department cannot have a Seminar Chief."))
                if department.shares_manager_with_parent:
                    raise ValidationError(_("A top-level department cannot share its Manager with a parent department."))
                if department.top_level_role in ('hos', 'dhos') and department.top_level_area != 'academic':
                    raise ValidationError(_("Head of Studies / Deputy Head of Studies can only be selected for an Academic top-level department."))
                if department.top_level_role == 'secretary' and department.top_level_area != 'asp':
                    raise ValidationError(_("Secretary can only be selected for an ASP top-level department."))
            else:
                if department.top_level_role:
                    raise ValidationError(_("Only a top-level department can have a Role selected."))
                if department.top_level_area:
                    raise ValidationError(_("Only a top-level department can have an Area selected."))
                if department.shares_manager_with_parent:
                    if not department.parent_id:
                        raise ValidationError(_("A department can only share its Manager with a parent department if it has one."))
                    if department.manager_id:
                        raise ValidationError(_("A department cannot have its own Manager and also share its Manager with its parent department."))

    @api.constrains("custom_color")
    def _check_custom_color_format(self):
        self._check_hex_color('custom_color')

    @api.constrains('manager_id', 'seminar_chief_id')
    def _check_head_employee_type(self):
        for department in self:
            for head in (department.manager_id, department.seminar_chief_id):
                if head and head.employee_type not in ('teacher', 'asp'):
                    raise ValidationError(_(
                        "%(head)s cannot head a department: only teachers and administrative and "
                        "services personnel can be a Department Chief, Seminar Chief or Area Manager.",
                        head=head.name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._sanitize_top_level_vals(vals)
        departments = super().create(vals_list)
        for department in departments:
            department._cascade_department_heads(self.env['hr.employee'], self.env['hr.employee'])
        return departments

    def write(self, vals):
        self._sanitize_top_level_vals(vals)
        # Only a real change re-runs the cascade: every EMS upgrade reloads
        # data/custom/hr.department.csv, rewriting parent_id/is_top_level with the values they
        # already have, and re-syncing every head's roles on each upgrade is pointless at best
        # (issue #510).
        cascade_fields = [field for field in self._EMS_HEAD_CASCADE_FIELDS if field in vals]
        old_heads = {department: (department.manager_id, department.seminar_chief_id) for department in self}
        old_values = {department: [department[field] for field in cascade_fields] for department in self}
        group_fields = [field for field in ('parent_id', 'google_group_ids') if field in vals]
        old_group_values = [[department.sudo()[field] for field in group_fields] for department in self]
        res = super().write(vals)
        if old_group_values != [[department.sudo()[field] for field in group_fields] for department in self]:
            self.env['hr.employee']._gw_enqueue_group_changes(
                ['|', '|', ('department_id', 'child_of', self.ids), ('transferred_area_id', 'in', self.ids),
                 ('google_ws_taught_department_ids', 'child_of', self.ids)])
        for department in self:
            if old_values[department] != [department[field] for field in cascade_fields]:
                department._cascade_department_heads(*old_heads[department])
        if vals.get('job_id'):
            self._apply_job_to_members()
        return res

    def _apply_job_to_members(self):
        """Gives the ASP staff of these departments the department's job position. Written through
        the employee's own write(), which re-syncs the security groups the job carries."""
        # sudo only to read the job (a field restricted to employee managers): the members are
        # written with the acting user's own rights.
        for department in self.sudo().filtered('job_id'):
            members = self.env['hr.employee'].search([
                ('department_id', '=', department.id), ('employee_type', '=', 'asp'),
                ('job_id', '!=', department.job_id.id)])
            members.write({'job_id': department.job_id.id})

    def _sanitize_top_level_vals(self, vals):
        if vals.get('is_top_level'):
            vals.setdefault('parent_id', False)
            vals.setdefault('seminar_chief_id', False)
            vals.setdefault('shares_manager_with_parent', False)
        elif vals.get('is_top_level') is False:
            vals.setdefault('top_level_role', False)
            vals.setdefault('top_level_area', False)
        if vals.get('shares_manager_with_parent'):
            vals.setdefault('manager_id', False)

    def _effective_manager(self):
        """Walks up the parent chain while shares_manager_with_parent is set, to find the actual
        Manager to use: the nearest ancestor's own manager_id, or the company's Director once a
        top-level department (which has no parent by definition) is reached with none of its own.
        Returns an empty recordset if a department along the way has neither its own Manager nor
        shares_manager_with_parent set (nothing to infer - left for an admin to configure).
        The 'seen' guard is defensive only: Odoo's own parent_id recursion constrain already
        prevents a genuine parent_id cycle through normal writes."""
        self.ensure_one()
        department = self
        seen = self.browse()
        while department and department.id not in seen.ids:
            seen |= department
            if department.manager_id:
                return department.manager_id
            if department.is_top_level:
                return department.company_id.director_id
            if not department.shares_manager_with_parent:
                return self.env['hr.employee']
            department = department.parent_id
        return self.env['hr.employee']

    @api.model
    def _headed_by(self, users):
        """The departments these users chief, as Department Chief or Seminar Chief (sudo). Their
        sub-departments are not included: callers widen with 'child_of' when the scope should
        cover a whole area (an area's manager is the Head of Studies of that area)."""
        chiefs = self.env['hr.employee'].sudo().search([('user_id', 'in', users.ids)])
        if not chiefs:
            return self.sudo().browse()
        return self.sudo().search(['|', ('manager_id', 'in', chiefs.ids), ('seminar_chief_id', 'in', chiefs.ids)])

    def _chief_users(self):
        """The users who chief these departments or one they hang from: each one's Department
        Chief and Seminar Chief, walking up the parent chain to the area's manager."""
        users = self.env['res.users']
        departments, seen = self, self.browse()
        while departments - seen:
            seen |= departments
            users |= departments.manager_id.user_id | departments.seminar_chief_id.user_id
            departments = departments.parent_id
        return users

    def _ems_with_ancestors(self):
        """These departments and every one above them (one read of 'parent_path')."""
        ids = {int(part) for path in self.sudo().mapped('parent_path') if path for part in path.split('/') if part}
        return self.browse(sorted(ids))

    def _top_level_department(self):
        """The is_top_level ancestor of this department (itself, if it already is one), or an
        empty recordset when the chain reaches the root without finding one. Deliberately
        separate from '_effective_manager()', which stops at the first department that has a
        Manager of its own: absences are always approved by the Area Manager of the whole area,
        never by an intermediate Department Chief. The 'seen' guard is defensive only, same as
        '_effective_manager''s."""
        if not self:
            return self
        self.ensure_one()
        department = self
        seen = self.browse()
        while department and department.id not in seen.ids:
            seen |= department
            if department.is_top_level:
                return department
            department = department.parent_id
        return self.browse()

    def _cascade_department_heads(self, old_manager, old_seminar_chief):
        self.ensure_one()
        departments = self.search([('id', 'child_of', self.id)])
        # Archived employees too: one left pointing at its old approver keeps handing that
        # person hr_holidays' approver group back on every write (hr_employee_base.write grants
        # it from 'leave_manager_id'), while res.users._ems_sync_time_off_groups only counts
        # active employees when deciding who is entitled to it.
        employees = self.env['hr.employee'].with_context(active_test=False).search([
            '|', '|',
            ('department_id', 'in', departments.ids),
            ('headed_department_ids', 'in', departments.ids),
            ('seminar_department_ids', 'in', departments.ids),
        ])
        # Issue #1007: those this area manages from another one follow its manager too.
        employees |= employees.search([('transferred_area_id', 'in', departments.ids)])
        (employees | self.manager_id)._compute_parent_id()
        (employees | self.manager_id)._compute_leave_manager()
        # Writing 'parent_id' makes hr_holidays hand its approver group to whoever that field
        # names (hr_employee_base.write), which here is the Department or Seminar Chief - and it
        # does so before '_compute_leave_manager' above has said who really approves, so the
        # Chief is left holding a group they never earned and that nothing else takes back.
        # Odoo's own cleanup does exactly that: it removes the group from anyone who is no
        # longer some employee's 'leave_manager_id'.
        responsibles = employees.parent_id.user_id | old_manager.user_id | self.manager_id.user_id
        responsibles.sudo()._clean_leave_responsible_users()
        (old_manager | self.manager_id).update_department_head_role()
        (old_manager | self.manager_id).update_area_manager_role()
        (old_seminar_chief | self.seminar_chief_id).update_seminar_chief_role()
