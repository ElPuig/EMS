# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import HttpCase

from .common import create_role_employee, create_role_user, mock_outgoing_email
from .test_quality_issue_import import OM_HEADERS, UNKNOWN, registry_attachment


@tagged('post_install', '-at_install')
class TestQualityIssueTour(HttpCase):
    """Browser coverage of the quality records (issue #889), each screen with the least-privileged
    role it is meant for: a teacher for "My proposals", quality coordination for Quality > Records and the import of the registries."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.teacher = create_role_user(cls, 'teacher', 'qissue.tour.teacher@example.com', name='QIssue Tour Teacher')
        create_role_employee(cls, cls.teacher)
        cls.coordination = create_role_user(cls, 'quality_admin', 'qissue.tour.coordination@example.com', name='QIssue Tour Coordination')
        create_role_employee(cls, cls.coordination, employee_type='asp')
        cls.env['ems.quality.issue'].with_user(cls.teacher).create({
            'type': 'om', 'description': 'Tour proposal to analyse: the syllabuses are hard to find'})

    def test_a_teacher_proposes_an_improvement(self):
        self.start_tour("/odoo", "ems_quality_proposal", login="qissue.tour.teacher@example.com")

    def test_quality_coordination_analyses_a_proposal(self):
        self.start_tour("/odoo", "ems_quality_records", login="qissue.tour.coordination@example.com")

    def test_quality_coordination_imports_the_registries(self):
        """Opened as the binding opens it, in a dialog: a form shows its footer buttons only there."""
        attachment = registry_attachment(self.env['ir.attachment'].with_user(self.coordination), '08.02 tour.xlsx', {'PC2': (
            OM_HEADERS, [[1, '15/10/2025', 'Tour import: the syllabuses are hard to find', 'OM', 'Altres', 5, 3, '', '',
                          'Publish them', UNKNOWN]])})
        wizard = self.env['ems.quality.issue.import'].with_user(self.coordination).create({'file_ids': [(6, 0, attachment.ids)]})
        wizard.action_analyse()
        action = self.env['ir.actions.act_window'].create({
            'name': 'Tour import', 'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new'})
        self.start_tour(f"/odoo/action-{action.id}", "ems_quality_issue_import", login="qissue.tour.coordination@example.com")
        self.assertTrue(self.env['ems.quality.issue'].search([('legacy_ref', '=', '08.02 PC2 #1')]))
