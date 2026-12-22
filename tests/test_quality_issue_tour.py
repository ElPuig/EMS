# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import HttpCase

from .common import create_role_employee, create_role_user, mock_outgoing_email


@tagged('post_install', '-at_install')
class TestQualityIssueTour(HttpCase):
    """Browser coverage of the quality records (issue #889), each screen with the least-privileged
    role it is meant for: a teacher for "My proposals", quality coordination for Quality > Records."""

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
