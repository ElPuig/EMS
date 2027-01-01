# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from unittest.mock import patch

from odoo.models import BaseModel
from odoo.tests.common import TransactionCase, tagged

from .test_attendance_reports import AttendanceReportCommon

# One2many fields whose column has no index on purpose: lists the centre writes by hand once and that
# do not grow with the courses (a few dozen rows, which PostgreSQL reads whole anyway).
# A new One2many needs index= on its Many2one; a list like these goes here. See
# docs/en/developers/shared/data_growth.md.
SMALL_LISTS = {
    'ems.authorization.field.template_id',
    'ems.content.content_id',
    'ems.criteria.outcome_id',
    'ems.group.tutor_id',
    'ems.minute.type.section.type_id',
    'ems.quality.document.procedure_id',
    'ems.quality.document.process_id',
    'ems.quality.procedure.process_id',
    'ems.study.level_id',
    'ems.subject.product_id',
    'hr.department.manager_id',
    'hr.department.seminar_chief_id',
    'hr.employee.job_id',
    'res.company.director_id',
}
# Rows Odoo or EMS deletes by the thousand on its own: finished jobs after 30 days, messages, and what
# the course transition clears of every student once the course is in their academic record.
PURGED_MODELS = {
    'queue.job', 'mail.message', 'ems.attendance_session_line', 'ems.attendance_issue_status',
    'ems.attendance_issue_student', 'ems.attendance_issue_tutor', 'ems.enrollment', 'ems.grade_outcome_line',
    'ems.grade_subject', 'ems.grade_subject_line',
}


@tagged('post_install', '-at_install')
class TestHistoryIndexes(TransactionCase):
    """Issue #1101: reading a record's lines, or deleting what they point at, must not read the whole
    table. Checked on the declaration (or a unique constraint starting with the column), not on the
    database's indexes: Odoo never drops one, so a used database may keep some nobody declares."""

    def setUp(self):
        super().setUp()
        self.env.cr.execute("""
            SELECT tbl.relname, att.attname
              FROM pg_index idx
              JOIN pg_class tbl ON tbl.oid = idx.indrelid
              JOIN pg_attribute att ON att.attrelid = idx.indrelid AND att.attnum = idx.indkey[0]
             WHERE idx.indisunique AND idx.indpred IS NULL""")
        self.unique_columns = set(self.env.cr.fetchall())

    def _stored_ems_columns(self):
        """Every stored Many2one EMS adds to a table that keeps its rows."""
        for model in self.env.values():
            if model._abstract or model._transient or not model._auto:
                continue
            for field in model._fields.values():
                if field.type == 'many2one' and field.store and (
                        model._name.startswith('ems.') or 'ems' in (field._modules or ())):
                    yield model, field

    def _is_indexed(self, model, field):
        return bool(field.index) or (model._table, field.name) in self.unique_columns

    def test_every_one2many_is_read_by_an_index(self):
        inverses = {(field.comodel_name, field.inverse_name)
                    for model in self.env.values() for field in model._fields.values()
                    if field.type == 'one2many' and field.inverse_name}
        missing = {f'{model._name}.{field.name}' for model, field in self._stored_ems_columns()
                   if (model._name, field.name) in inverses and not self._is_indexed(model, field)}
        self.assertEqual(missing - SMALL_LISTS, set(), "Add index= to these fields")
        self.assertEqual(SMALL_LISTS - missing, set(), "Take these out of SMALL_LISTS")

    def test_what_points_at_purged_rows_is_indexed(self):
        """PostgreSQL looks for the rows pointing at each deleted one."""
        missing = [f'{model._name}.{field.name}' for model, field in self._stored_ems_columns()
                   if field.comodel_name in PURGED_MODELS and not self._is_indexed(model, field)]
        self.assertEqual(missing, [], "Add index= to these fields")


@tagged('post_install', '-at_install')
class TestSubjectRename(AttendanceReportCommon):
    """Issue #1101: every upgrade writes the official subjects again. Recomputing the label of their
    roll-call lines one by one in Python ran out of memory with some 2 million of them."""

    def _write(self, subjects, vals):
        """Writes `vals`; returns whether the lines were labelled again. Never by the compute."""
        Line = type(self.env['ems.attendance_session_line'])
        self.env.flush_all()
        with patch.object(Line, '_compute_subject_label', autospec=True) as compute, \
                patch.object(Line, '_ems_relabel_subjects', autospec=True,
                             side_effect=Line._ems_relabel_subjects) as relabel:
            subjects.write(vals)
            self.env.flush_all()
        self.assertFalse(compute.called)
        return relabel.called

    def _labels(self, subjects):
        """(label stored, label the compute gives) of every line, archived ones included."""
        lines = self.env['ems.attendance_session_line'].with_context(active_test=False).search(
            [('subject_id', 'in', subjects.ids)])
        self.assertTrue(lines)
        return lines.mapped('subject_label'), [line.subject_id._label_with_topic(line.topic) for line in lines]

    def test_same_name_leaves_the_roll_calls_alone(self):
        same = {'name': self.subject_a.name, 'acronym': self.subject_a.acronym}
        self.assertFalse(self._write(self.subject_a, same))

    def test_new_name_reaches_the_roll_calls_and_the_product(self):
        """With a topic, without one and archived: the same text as the compute."""
        line = self.line_recent
        self.env.flush_all()
        others = self.env['ems.attendance_session_line'].search(
            [('subject_id', '=', self.subject_a.id), ('id', '!=', line.id)])
        self.assertTrue(others)
        # Straight in the database: the topic belongs to the template, and is not what is tested.
        self.env.cr.execute("UPDATE ems_attendance_session_line SET topic = '100%% Topic' WHERE id = %s", [line.id])
        self.env.cr.execute("UPDATE ems_attendance_session_line SET active = FALSE WHERE id = %s", [others[0].id])
        self.env.invalidate_all()
        self.assertTrue(self._write(self.subject_a, {'name': 'Renamed 50% - Subject', 'acronym': 'RNM'}))
        stored, computed = self._labels(self.subject_a)
        self.assertEqual(stored, computed)
        self.assertEqual(line.subject_label, 'RNM: Renamed 50% - Subject - 100% Topic')
        self.assertEqual(self.subject_a.product_id.name, 'Renamed 50% - Subject')

    def test_several_subjects_at_once(self):
        subjects = self.subject_a + self.subject_b
        self.assertTrue(self._write(subjects, {'name': self.subject_a.name}))
        stored, computed = self._labels(subjects)
        self.assertEqual(stored, computed)


@tagged('post_install', '-at_install')
class TestReloadedData(TransactionCase):
    """ems.reloaded_data_mixin (issue #1101): an upgrade recomputed the hours of every absence of every
    course, and the lines of every enrolment, for writing the same catalogue again."""

    def _computed(self, record, model, method, vals, **context):
        Model = type(self.env[model])
        self.env.flush_all()
        with patch.object(Model, method, autospec=True, side_effect=getattr(Model, method)) as compute:
            record.with_context(**context).write(vals)
            self.env.flush_all()
        return compute.called

    def test_reloading_an_absence_type_leaves_the_absences_alone(self):
        leave_type = self.env['hr.leave.type'].create({'name': 'Growth Type', 'requires_allocation': 'no', 'request_unit': 'hour'})
        employee = self.env['hr.employee'].create({'name': 'Growth Employee', 'employee_type': 'teacher'})
        today = self.env['ems.datetime_utils'].get_local_today()
        monday = today + timedelta(days=28 - today.weekday())
        self.env['hr.leave'].with_context(mail_activity_quick_update=True, tracking_disable=True).create({
            'name': 'Growth', 'employee_id': employee.id, 'holiday_status_id': leave_type.id,
            'request_date_from': monday, 'request_date_to': monday})
        reload = {'request_unit': 'hour', 'ems_counts_health_allowance': False}
        args = (leave_type, 'hr.leave', '_compute_duration')
        self.assertFalse(self._computed(*args, reload, install_mode=True))
        self.assertTrue(self._computed(*args, {'request_unit': 'day'}, install_mode=True), "A real change does")
        self.assertEqual(leave_type.request_unit, 'day')
        self.assertTrue(self._computed(*args, {'request_unit': 'day'}), "Outside an upgrade, as Odoo does")

    def test_what_is_different_is_written(self):
        """Same and changed values together, a many2one by id and a translated name."""
        category = self.env['product.category'].create({'name': 'Growth Category'})
        product = self.env['product.template'].create({'name': 'Growth Product', 'type': 'service', 'categ_id': category.id})
        product.with_context(install_mode=True).write(
            {'name': 'Growth Renamed', 'type': 'service', 'categ_id': category.id, 'list_price': 12.5})
        self.assertRecordValues(product, [
            {'name': 'Growth Renamed', 'type': 'service', 'categ_id': category.id, 'list_price': 12.5}])
        other = self.env['product.template'].create({'name': 'Growth Other', 'list_price': 3.0})
        (product + other).with_context(install_mode=True).write({'list_price': 3.0})
        self.assertEqual(product.list_price, 3.0)


@tagged('post_install', '-at_install')
class TestGroupFormat(TransactionCase):
    """ems.group_format_mixin: what Odoo returns, formatting each distinct value once."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employees = cls.env['hr.employee'].create([
            {'name': f'Group Format {number}', 'employee_type': 'teacher'} for number in range(3)])
        first = datetime(2020, 10, 19, 8)  # the clocks go back on the 25th
        cls.attendances = cls.env['hr.attendance'].create([
            {'employee_id': employee.id, 'check_in': first + timedelta(days=day),
             'check_out': first + timedelta(days=day, hours=5)}
            for employee in cls.employees for day in range(0, 28, 3)])
        cls.domain = [('id', 'in', cls.attendances.ids)]

    def _groups(self, groupby, lazy, lang):
        self.env.invalidate_all()
        return self.env['hr.attendance'].with_context(tz='Europe/Madrid', lang=lang).read_group(
            self.domain, ['worked_hours:sum'], groupby, lazy=lazy)

    def test_same_result_as_odoo(self):
        Attendance = type(self.env['hr.attendance'])
        for lang in ('en_US', 'ca_ES'):
            for groupby, lazy in (
                    (['employee_id', 'check_in:week'], False), (['check_in:month', 'employee_id'], False),
                    (['check_in:day'], True), (['employee_id', 'check_in:week'], True),
                    (['department_id', 'in_mode', 'check_in:quarter'], False),
                    (['check_in:hour_number', 'check_in:year'], False)):
                with self.subTest(lang=lang, groupby=groupby, lazy=lazy):
                    groups = self._groups(groupby, lazy, lang)
                    with patch.object(Attendance, '_read_group_format_result', BaseModel._read_group_format_result):
                        native = self._groups(groupby, lazy, lang)
                    self.assertTrue(native)
                    self.assertEqual(groups, native)

    def test_each_value_is_formatted_once(self):
        with patch.object(BaseModel, '_read_group_format_result', autospec=True,
                          side_effect=BaseModel._read_group_format_result) as native:
            groups = self._groups(['employee_id', 'check_in:week'], False, 'en_US')
        weeks = {group['check_in:week'] for group in groups}
        self.assertEqual(len(groups), len(self.employees) * len(weeks))
        self.assertEqual([len(call.args[1]) for call in native.call_args_list], [len(self.employees), len(weeks)])
