# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import SQL

# Set by the server only, whoever writes the record.
COURSE_DATA_FIELDS = {'course_id', 'pending_deletion_id'}


class EmsCourseDataMixin(models.AbstractModel):
    """The records of one course that the course transition deletes, and only those (issue #1100):
    enrollments, evaluations, roll-calls, attendance issues and what hangs from them.

    - `course_id`: the course the record belongs to. It is part of every unique constraint of these
      models (or the record hangs from one that has it), so next course's record never clashes with
      the one still waiting to be deleted.
    - `pending_deletion_id`: the transition that is to delete it. From the moment that transition is
      applied (ems.course_transition.applied) the record is gone for everybody, administrators and
      sudo included, and the rows are deleted afterwards, by batches, in the background.

    Hidden means that every search, count, group, relation and read skips it: all of them go through
    _where_calc() (Odoo's search, read_group, fetch, one2many, many2many and the domains that cross a
    relation), and exists() says it does not exist. Only SQL written by hand has to add
    _ems_not_deleted_sql() itself. Not the `active` field: "Archived" filters show those, and on a
    roll-call line it means that the student was taken off the list.

    A deletion out of the transition (a withdrawal, a button) is a plain unlink(), as ever."""
    _name = 'ems.course_data_mixin'
    _description = "Data of one course, deleted by the course transition"

    # What the transition deletes of this model, as SQL over its own table with %(students)s and
    # %(groups)s; what hangs from a deleted record goes with it and needs no condition.
    _ems_transition_scope = None
    # The many2one (or several) that tells the course of a new record: another record of a course,
    # a group, a student or a teacher.
    _ems_course_from = ()

    course_id = fields.Many2one(string="Course", comodel_name='ems.course', required=True, readonly=True, copy=False,
                                ondelete='restrict')
    pending_deletion_id = fields.Many2one(string="Deleted by the transition", comodel_name='ems.course_transition', readonly=True,
                                          copy=False, ondelete='restrict', index='btree_not_null', groups=fields.NO_ACCESS)

    # --- hidden once its transition is applied -----------------------------------------------------

    @api.model
    def _ems_not_deleted_sql(self, alias):
        """The condition, on the table `alias`, every query over these records carries."""
        mark = SQL.identifier(alias, 'pending_deletion_id')
        return SQL("(%s IS NULL OR %s NOT IN (SELECT id FROM ems_course_transition WHERE applied))", mark, mark)

    def _where_calc(self, domain, active_test=True):
        query = super()._where_calc(domain, active_test)
        query.add_where(self._ems_not_deleted_sql(query.table))
        return query

    def exists(self):
        found = super().exists()
        ids = [record_id for record_id in found._ids if record_id and isinstance(record_id, int)]
        if not ids:
            return found
        table = SQL.identifier(self._table)
        hidden = {row[0] for row in self.env.execute_query(SQL(
            "SELECT id FROM %s WHERE id IN %s AND pending_deletion_id IS NOT NULL AND NOT %s",
            table, tuple(ids), self._ems_not_deleted_sql(self._table)))}
        return found.filtered(lambda record: record.id not in hidden) if hidden else found

    def _ems_unlink_or_mark(self, child_model, child_field):
        """Deletes these records, except that one whose children are still waiting to be deleted goes
        with them: the database does not let it go first."""
        children, table = SQL.identifier(self.env[child_model]._table), SQL.identifier(self._table)
        self.env.cr.execute(SQL(
            "UPDATE %(table)s SET pending_deletion_id = child.mark "
            "FROM (SELECT %(field)s AS parent, max(pending_deletion_id) AS mark FROM %(children)s AS child "
            "       WHERE %(field)s = ANY(%(ids)s) AND NOT %(alive)s GROUP BY 1) child "
            "WHERE id = child.parent RETURNING id",
            table=table, children=children, field=SQL.identifier(child_field), ids=self.ids,
            alive=self.env[child_model]._ems_not_deleted_sql('child')))
        marked = self.browse(row[0] for row in self.env.cr.fetchall())
        (self - marked).unlink()
        marked.invalidate_recordset(flush=False)

    # --- the course --------------------------------------------------------------------------------

    @api.model
    def _ems_courses_of(self, vals_list):
        """The course of each new record: the incoming one as soon as the study it is about has been
        transitioned, although the centre is still in the outgoing one."""
        Course = self.env['ems.course'].sudo()
        current = Course._ems_current()
        studies = self.env['ems.study'].sudo().search([('transition_state', '=', 'transitioned')])
        parents = [name for name in self._ems_course_from
                   if issubclass(self.pool[self._fields[name].comodel_name], self.pool['ems.course_data_mixin'])]
        if parents:
            courses = {name: {parent.id: parent.course_id for parent in self.env[self._fields[name].comodel_name].sudo().browse(
                {vals[name] for vals in vals_list if vals.get(name)})} for name in parents}
            return [next((courses[name][vals[name]] for name in parents if vals.get(name)), current) for vals in vals_list]
        if not studies:  # nearly always: only while a transition is under way by groups of studies
            return [current] * len(vals_list)
        incoming = Course._ems_incoming()
        moved = {}
        for name in self._ems_course_from:
            ids = {vals[name] for vals in vals_list if vals.get(name)}
            moved[name] = self._ems_of_studies(self.env[self._fields[name].comodel_name].sudo().browse(ids), studies)
        return [incoming if any(vals.get(name) in ids for name, ids in moved.items()) else current for vals in vals_list]

    @api.model
    def _ems_of_studies(self, records, studies):
        """The ids of these groups, students or tutors that are in one of the studies. A reinforcement
        group has no study: it is its parent groups', once all of them are."""
        if records._name == 'res.partner':
            return set(records.filtered(lambda student: student.main_group_id.study_id in studies).ids)
        if records._name == 'hr.employee':
            return {tutor.id for [tutor] in self.env['ems.group'].sudo()._read_group(
                [('tutor_id', 'in', records.ids), ('study_id', 'in', studies.ids)], ['tutor_id'])}
        return set(records.filtered(lambda group: group.study_id in studies or (
            not group.study_id and group.parent_group_ids and group.parent_group_ids.study_id <= studies)).ids)

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            vals.pop('pending_deletion_id', None)
            if not self.env.su:
                vals.pop('course_id', None)
        missing = [vals for vals in vals_list if not vals.get('course_id')]
        if missing:
            for vals, course in zip(missing, self._ems_courses_of(missing)):
                vals['course_id'] = course.id
        return super().create(vals_list)

    def write(self, vals):
        if COURSE_DATA_FIELDS & set(vals) and not self.env.su:
            raise AccessError(_("The course of a record is set by EMS and cannot be changed."))
        self._ems_refuse_deleted()
        return super().write(vals)

    def unlink(self):
        self._ems_refuse_deleted()
        return super().unlink()

    def _ems_refuse_deleted(self):
        """Nobody changes a record waiting to be deleted either: an administrator has no record rule
        that would read it first. The read raises Odoo's "record does not exist", and is not one more
        query: it brings the fields the change needs."""
        if not self.env.su:
            self.sudo().mapped('course_id')

    # --- rows that existed before the column -------------------------------------------------------

    @api.model
    def _init_column(self, column_name):
        """Fills the course of the rows an installation already had when the column is added, before
        its constraints are. Every row is of the current course, except those of the studies already
        transitioned in a centre upgraded half way."""
        if column_name != 'course_id':
            return super()._init_column(column_name)
        current = SQL("""COALESCE((SELECT current_course_id FROM res_company WHERE current_course_id IS NOT NULL ORDER BY id LIMIT 1),
                                  (SELECT id FROM ems_course WHERE is_current ORDER BY id LIMIT 1),
                                  (SELECT id FROM ems_course ORDER BY start DESC LIMIT 1))""")
        incoming = SQL("(SELECT id FROM ems_course WHERE is_enrollment_default ORDER BY id LIMIT 1)")
        self.env.cr.execute(SQL("SELECT (%s), (%s)", current, incoming))
        current_id, incoming_id = self.env.cr.fetchone()
        if not current_id:
            return None
        table = SQL.identifier(self._table)
        # As the default of a new column PostgreSQL writes no row: with UPDATE, a table with years of
        # roll-calls was rewritten whole, indexes included.
        self.env.cr.execute(SQL("ALTER TABLE %s DROP COLUMN course_id", table))
        self.env.cr.execute(SQL("ALTER TABLE %s ADD COLUMN course_id int4 DEFAULT %s", table, SQL(str(int(current_id)))))
        self.env.cr.execute(SQL("ALTER TABLE %s ALTER COLUMN course_id DROP DEFAULT", table))
        self.env.cr.execute("SELECT id FROM ems_study WHERE transition_state = 'transitioned'")
        studies = tuple(row[0] for row in self.env.cr.fetchall())
        if studies and incoming_id:
            self.env.cr.execute(SQL("UPDATE %s SET course_id = %s WHERE %s", table, incoming_id,
                                    SQL(" OR ").join(self._ems_transitioned_sql(self._table, studies))))
        return None

    @api.model
    def _ems_transitioned_sql(self, alias, studies):
        """Conditions: the record hangs from a group or a student of these studies."""
        conditions = []
        for name in self._ems_course_from:
            column, comodel = SQL.identifier(alias, name), self.env[self._fields[name].comodel_name]
            if comodel._name == 'ems.group':
                conditions.append(SQL("%s IN (SELECT id FROM ems_group WHERE study_id IN %s)", column, studies))
            elif comodel._name == 'res.partner':
                conditions.append(SQL("%s IN (SELECT partner.id FROM res_partner partner JOIN ems_group ON ems_group.id = partner.main_group_id "
                                      "WHERE ems_group.study_id IN %s)", column, studies))
            elif comodel._name == 'hr.employee':
                conditions.append(SQL("%s IN (SELECT tutor_id FROM ems_group WHERE study_id IN %s)", column, studies))
            else:
                parent = f"{name}_{len(alias)}"
                conditions.append(SQL("%s IN (SELECT %s FROM %s %s WHERE %s)", column, SQL.identifier(parent, 'id'),
                                      SQL.identifier(comodel._table), SQL.identifier(parent),
                                      SQL(" OR ").join(comodel._ems_transitioned_sql(parent, studies))))
        return conditions
