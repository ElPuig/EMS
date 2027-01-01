# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class EmsSubject(models.Model):
    _name = "ems.subject"
    _inherit = ["ems.in_use_guard.mixin"]
    _description = "Subject: The main item for a student's subject."
    _rec_names_search = ['name', 'acronym']
    _order = "code asc"

    active = fields.Boolean(default=True)
    code = fields.Char(string="Code", required=True)
    acronym = fields.Char(string="Acronym", required=True)
    name = fields.Char(string="Name", required=True)
    ects = fields.Integer(string="ECTS Credits") 
    is_tutorship = fields.Boolean(string="Tutorship", default=False)

    internal_hours = fields.Integer(string="Internal hours") 
    external_hours = fields.Integer(string="External hours")       
    total_hours = fields.Integer(string="Total hours", compute='_compute_total_hours')

    product_id = fields.Many2one(
        comodel_name='product.product', 
        string="Service Product", 
        ondelete='set null',
        delegate=False,
        help="Field to link the subject with the technical product used in enrolments (Sale Orders)"
    )
            
    outcome_ids = fields.One2many(string="Learning Outcome", comodel_name="ems.outcome", inverse_name="subject_id")
    content_ids = fields.One2many(string="Content", comodel_name="ems.content", inverse_name="subject_id")        
    study_ids = fields.Many2many(string="Studies", comodel_name="ems.study")       

    # Issue #924: a transversal subject's results are analysed by the department that teaches it.
    analysis_department_id = fields.Many2one(
        string="Analysed by the department", comodel_name="hr.department", ondelete="set null",
        help="The department whose Department Chief and Seminar Chief analyse this subject's results in every study. If left blank, the "
             "department that manages each study does. Meant for the transversal subjects (languages, "
             "training and labour guidance).")

    notes = fields.Text("Notes")

    @api.constrains('code', 'study_ids')
    def _check_code_unique_per_study(self):
        """The same official code can legitimately be reused by two different subjects when
        each belongs to a different curriculum (e.g. MP 3003 has different learning outcomes
        and hours in a CFGB and in a PFI) - a plain global 'unique(code)' would force a fake
        code suffix on one of them, breaking any external import/convalidation that matches by
        the real code. So a duplicate code is only a real conflict when the two subjects could
        actually be confused for one another: either one of them has no study at all (nothing
        to disambiguate by, so treated as a genuine duplicate, preserving the original
        behaviour for subjects not yet assigned to a study), or they share at least one study.
        Declared on 'study_ids' (not just 'code') so adding/removing a study - from either this
        subject's own form or the study's own 'Subjects' tab, which write the same many2many
        relation from its other side - re-validates it too.

        Skipped while data files load ('install_mode=True', the context Odoo's own data-file
        loader always applies, odoo/models.py::_load_records): 'ems.subject.csv' sets each
        subject's 'study_ids' itself, but two subjects sharing a code may sit in different files,
        so the check would see a transient state. Never skipped for a real UI edit."""
        if self.env.context.get("install_mode"):
            return
        for subject in self:
            others = self.search([('code', '=', subject.code), ('id', '!=', subject.id)])
            if not others:
                continue
            if not subject.study_ids or any(
                not other.study_ids or (other.study_ids & subject.study_ids) for other in others
            ):
                raise ValidationError(_("duplicated code!"))

    def _ems_analysis_department(self, study):
        """The department that analyses this subject's results in `study` (issue #924)."""
        self.ensure_one()
        return self.analysis_department_id or study.managing_department_id

    @api.model
    def _backfill_analysis_department(self):
        """One-off (post_init_hook and migration): a subject mostly taught by a department that
        manages no study is a transversal one, analysed by that department."""
        managing = self.env['ems.study'].search([]).managing_department_id
        taught = defaultdict(lambda: defaultdict(int))
        for subject, teacher, count in self.env['ems.teaching']._read_group(
                [('subject_id.analysis_department_id', '=', False)], ['subject_id', 'teacher_id'], ['__count']):
            taught[subject][teacher.department_id] += count
        for subject, departments in taught.items():
            department = max(departments, key=departments.get)
            if department and department not in managing and departments[department] * 2 > sum(departments.values()):
                subject.analysis_department_id = department

    def _ems_product_vals(self, name, code):
        """The service product a subject is enrolled through (sale orders)."""
        vals = {
            'name': name,
            'default_code': code,
            'type': 'service',
            'invoice_policy': 'order',
            'list_price': 0.0,
            'sale_ok': True,
            'purchase_ok': False,
            'ems_is_tutoria': code.startswith(('T1_', 'T2_')),
        }
        category = self.env.ref('ems.ems_category_academic', raise_if_not_found=False)
        if category:
            vals['categ_id'] = category.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        products = self.env['product.product'].create([
            self._ems_product_vals(vals.get('name', 'New Subject'), vals.get('code', '')) for vals in vals_list])
        for vals, product in zip(vals_list, products):
            vals['product_id'] = product.id
        return super().create(vals_list)

    def write(self, vals):
        # Every upgrade writes the official subjects again (data/cat), nearly always with the same name.
        # The label of each roll-call line is stored and depends on it, so writing it back recomputed
        # every line of every course kept: an upgrade ran out of memory with some 2 million (issue #1101).
        same = {field for field in ('name', 'acronym')
                if field in vals and all(subject[field] == vals[field] for subject in self)}
        result = super().write({field: value for field, value in vals.items() if field not in same})
        for subject in self:
            # A) Self-healing: create the linked product if it's missing.
            if not subject.product_id:
                subject.product_id = self.env['product.product'].create(
                    self._ems_product_vals(subject.name, subject.code))

            # B) Sync: keep the product in step with name/code changes.
            elif 'name' in vals or 'code' in vals:
                update_vals = {}
                if 'name' in vals:
                    update_vals['name'] = subject.name
                if 'code' in vals:
                    update_vals['default_code'] = subject.code
                    update_vals['ems_is_tutoria'] = subject.code.startswith(('T1_', 'T2_'))
                subject.product_id.write(update_vals)

        if vals.keys() & {'name', 'acronym'}:
            self.env['ems.group']._mark_public_schedule_dirty_for_blocks([('subject_id', 'in', self.ids)])
        return result

    @api.depends('internal_hours', 'external_hours')
    def _compute_total_hours(self):
        for subject in self:
            subject.total_hours = subject.internal_hours + subject.external_hours

    @api.depends('acronym', 'name')
    def _compute_display_name(self):
        for subject in self:
            subject.display_name = "%s: %s" % (subject.acronym, subject.name)

    def _label_with_topic(self, topic):
        """'subject [- topic]' (issue #428): a subject split into topics taught apart, as the
        schedules, the attendance templates and the attendance reports show it. The topic is free
        text typed by the teacher, appended as is."""
        self.ensure_one()
        return "%s - %s" % (self.display_name, topic) if topic else self.display_name
