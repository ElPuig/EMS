# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import HttpCase

from .common import create_role_employee, create_role_user, mock_outgoing_email
from .test_quality_issue_import import filled_template


@tagged('post_install', '-at_install')
class TestQualityIssueTour(HttpCase):
    """Browser coverage of the quality records (issue #889), each screen with the least-privileged
    role it is meant for: quality coordination for Quality > Records and importing records from the
    template, the committee for the dashboard, a teacher for a record whose action they answer for."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.teacher = create_role_user(cls, 'teacher', 'qissue.tour.teacher@example.com', name='QIssue Tour Teacher')
        teacher = cls.env['hr.employee.public'].browse(create_role_employee(cls, cls.teacher).id)
        cls.coordination = create_role_user(cls, 'quality_admin', 'qissue.tour.coordination@example.com', name='QIssue Tour Coordination')
        create_role_employee(cls, cls.coordination, employee_type='asp')
        # With all that an evolution entry needs: the teacher writes one.
        answered = cls.env['ems.quality.issue'].create({
            'type': 'om', 'description': 'Tour record the teacher answers for', 'impact': 5, 'opportunity': 5,
            'process_id': cls.env['ems.quality.process'].create({'code': 'ZT1', 'name': 'Tour process', 'kind': 'key'}).id,
            'origin_id': cls.env['ems.quality.origin'].create({'name': 'Tour answered origin'}).id,
            'proposal_date': '2026-01-10', 'completion_criteria': 'Once done', 'efficacy_criteria': 'Nobody asks'})
        cls.answered_action = cls.env['ems.quality.action'].create({
            'issue_id': answered.id, 'type': 'improvement', 'name': 'Tour action of the teacher', 'responsible_employee_ids': [(6, 0, teacher.ids)]})
        # With no process, as an imported one: the tour fills it in, with its rating and its action.
        cls.env['ems.quality.issue'].create({
            'type': 'om', 'description': 'Tour record to analyse: the syllabuses are hard to find',
            'origin_id': cls.env['ems.quality.origin'].create({'name': 'Tour source'}).id, 'proposal_date': '2026-01-10',
            'completion_criteria': 'Once published', 'efficacy_criteria': 'Nobody asks for them'})

    def test_a_teacher_follows_up_the_action_they_answer_for_and_reads_its_record(self):
        self.start_tour(f"/odoo/ems.quality.action/{self.answered_action.id}", "ems_quality_record_of_my_action",
                        login="qissue.tour.teacher@example.com")
        self.assertEqual(self.answered_action.issue_id.followup_ids.mapped('description'), ["The tour's follow-up: half done"])

    def test_quality_coordination_analyses_a_record(self):
        self.start_tour("/odoo", "ems_quality_records", login="qissue.tour.coordination@example.com")

    def test_the_dashboard_opens_first_and_leads_to_the_records(self):
        """Clicking Quality opens it; the committee is the least-privileged role with the menu, and
        holds no post here, so it starts on nothing of its own and takes "My processes" off."""
        committee = create_role_user(self, 'quality', 'qissue.tour.committee@example.com', name='QIssue Tour Committee')
        create_role_employee(self, committee)
        origin = self.env['ems.quality.origin'].create({'name': 'Tour origin'})
        self.env['ems.quality.issue'].create([
            {'type': 'nc', 'impact': 9, 'origin_id': origin.id, 'description': 'Tour high nonconformity'},
            {'type': 'nc', 'impact': 2, 'origin_id': origin.id, 'description': 'Tour low nonconformity'},
        ])
        self.start_tour("/odoo", "ems_quality_dashboard", login="qissue.tour.committee@example.com")

    def test_quality_coordination_imports_records_from_the_template(self):
        """Opened as the binding opens it, in a dialog: a form shows its footer buttons only there."""
        wizard = self.env['ems.quality.issue.import'].with_user(self.coordination).create({})
        wizard.file = filled_template(wizard, [{'ref': 'Z-TOUR-1', 'type': 'Improvement opportunity',
                                                'description': 'Tour import: the syllabuses are hard to find'}])
        action = self.env['ir.actions.act_window'].create({
            'name': 'Tour import', 'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new'})
        self.start_tour(f"/odoo/action-{action.id}", "ems_quality_issue_import", login="qissue.tour.coordination@example.com")
        self.assertTrue(self.env['ems.quality.issue'].search([('legacy_ref', '=', 'Z-TOUR-1')]))
