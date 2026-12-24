# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import HttpCase

from .common import create_role_employee, create_role_user, mock_outgoing_email
from .test_quality_issue_import import filled_template


@tagged('post_install', '-at_install')
class TestQualityIssueTour(HttpCase):
    """Browser coverage of the quality records (issue #889), each screen with the least-privileged
    role it is meant for: a teacher for "My proposals", quality coordination for Quality > Records and importing records from the template."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.teacher = create_role_user(cls, 'teacher', 'qissue.tour.teacher@example.com', name='QIssue Tour Teacher')
        create_role_employee(cls, cls.teacher)
        cls.coordination = create_role_user(cls, 'quality_admin', 'qissue.tour.coordination@example.com', name='QIssue Tour Coordination')
        create_role_employee(cls, cls.coordination, employee_type='asp')
        proposal = cls.env['ems.quality.issue'].with_user(cls.teacher).create({
            'type': 'om', 'description': 'Tour proposal to analyse: the syllabuses are hard to find'})
        # The rest of what its phases need is filled in by the tour.
        proposal.sudo().write({
            'origin_id': cls.env['ems.quality.origin'].create({'name': 'Tour source'}).id, 'proposal_date': '2026-01-10',
            'completion_criteria': 'Once published', 'efficacy_criteria': 'Nobody asks for them'})

    def test_a_teacher_proposes_an_improvement(self):
        self.start_tour("/odoo", "ems_quality_proposal", login="qissue.tour.teacher@example.com")

    def test_quality_coordination_analyses_a_proposal(self):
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
