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
# Rows Odoo or EMS deletes by the hundred on its own (finished jobs after 30 days, messages).
PURGED_MODELS = {'queue.job', 'mail.message'}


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
class TestSubjectLabelRecompute(AttendanceReportCommon):
    """Issue #1101: every upgrade writes the official subjects again. That recomputed the label of
    every roll-call line kept, and ran out of memory with some 2 million of them."""

    def _recomputed(self, vals):
        Line = type(self.env['ems.attendance_session_line'])
        self.env.flush_all()
        with patch.object(Line, '_compute_subject_label', autospec=True,
                          side_effect=Line._compute_subject_label) as compute:
            self.subject_a.write(vals)
            self.env.flush_all()
        return compute.called

    def test_same_name_leaves_the_roll_calls_alone(self):
        same = {'name': self.subject_a.name, 'acronym': self.subject_a.acronym}
        self.assertFalse(self._recomputed(same))

    def test_new_name_reaches_the_roll_calls_and_the_product(self):
        self.assertTrue(self._recomputed({'name': 'Renamed Subject (Growth)', 'acronym': self.subject_a.acronym}))
        self.assertIn('Renamed Subject (Growth)', self.line_recent.subject_label)
        self.assertEqual(self.subject_a.product_id.name, 'Renamed Subject (Growth)')

    def test_several_subjects_keep_their_own_name_when_it_is_not_the_written_one(self):
        (self.subject_a + self.subject_b).write({'name': self.subject_a.name})
        self.assertEqual(self.subject_b.name, self.subject_a.name)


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
