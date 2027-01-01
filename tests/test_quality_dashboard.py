# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email


class TestQualityDashboard(TransactionCase):
    """Issue #889: what Quality > Records > Dashboard counts. Every figure is read on an origin of its
    own, so the records already in the database do not count."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.director = create_role_user(cls, 'director', 'qidash.director@example.com', name='QIDash Director')
        employee = create_role_employee(cls, cls.director)
        cls.teacher = create_role_user(cls, 'teacher', 'qidash.teacher@example.com', name='QIDash Teacher')
        post = cls.env['ems.role'].create({'name': 'QIDash post', 'employee_type': 'teacher', 'employee_ids': [(6, 0, employee.ids)]})
        Process = cls.env['ems.quality.process']
        cls.owned = Process.create({'code': 'ZD1', 'name': 'Owned', 'kind': 'key', 'owner_role_id': post.id})
        cls.other = Process.create({'code': 'ZD2', 'name': 'Other', 'kind': 'key'})
        cls.origin = cls.env['ems.quality.origin'].create({'name': 'QIDash origin'})
        today = cls.env['ems.datetime_utils'].get_local_today()

        def issue(kind, process, state=None, late=False, **vals):
            record = cls.env['ems.quality.issue'].create({
                'type': kind, 'process_id': process.id, 'origin_id': cls.origin.id, 'description': f'QIDash {kind} {state}', **vals})
            if late:
                cls.env['ems.quality.action'].create({'issue_id': record.id, 'type': 'corrective', 'name': 'Late',
                                                      'deadline_date': today - timedelta(days=1)})
            if state:
                cls.env['ems.quality.followup'].create({'issue_id': record.id, 'state': state, 'date': today, 'description': state})
            return record

        issue('nc', cls.owned, impact=9)
        issue('nc', cls.other, 'in_progress', impact=2, late=True)
        issue('nc', cls.other, 'closed', impact=9, late=True)
        issue('om', cls.owned, 'review')
        issue('om', Process, impact=5, opportunity=8)

    def _dashboard(self, user=None, **filters):
        data = self.env['ems.quality.issue'].with_user(user or self.director).get_dashboard(
            **{'my_processes': False, 'origin_id': self.origin.id, **filters})
        return data, {card['key']: card for card in data['types']}

    def test_counts_by_type_and_state(self):
        data, cards = self._dashboard()
        self.assertEqual([card['key'] for card in data['types']], ['risk', 'nc', 'om', 'obs', 'change'], "also the types with no record")
        nc = cards['nc']
        self.assertEqual((nc['open'], nc['closed'], nc['high']), (2, 1, 1), "a closed one is not a high one to deal with")
        self.assertEqual(nc['states'], {'new': 1, 'analysed': 0, 'in_progress': 1, 'review': 0})
        self.assertEqual(data['totals'], {'open': 4, 'new': 2, 'review': 1, 'high': 1, 'late': 1})

    def test_open_records_by_process(self):
        data, _cards = self._dashboard()
        rows = {row['id']: (row['open'], row['types']) for row in data['processes']}
        self.assertEqual(rows, {self.owned.id: (2, {'nc': 1, 'om': 1}), self.other.id: (1, {'nc': 1}), False: (1, {'om': 1})})
        self.assertEqual(data['processes'][0]['name'], 'ZD1 Owned', "the one with most, first")

    def test_filters(self):
        self.assertEqual(self._dashboard(my_processes=True)[0]['totals']['open'], 2)
        for rating, count in (('high', 1), ('medium', 1), ('low', 1), ('none', 1)):
            self.assertEqual(self._dashboard(rating=rating)[0]['totals']['open'], count, rating)
        self.assertIn(self.origin.id, [origin['id'] for origin in self._dashboard(origin_id=False)[0]['origins']])

    def test_it_counts_only_what_the_user_may_read(self):
        self.assertEqual(self._dashboard(self.teacher)[0]['totals']['open'], 0)

    def test_clicking_quality_opens_it(self):
        menus = self.env['ir.ui.menu'].with_user(self.director).load_web_menus(False)
        menu = menus[self.env.ref('ems.menu_quality').id]
        self.assertEqual(menu['actionID'], self.env.ref('ems.action_quality_dashboard').id)

    def test_menu_order(self):
        menus = self.env['ir.ui.menu'].with_user(self.env.ref('base.user_admin')).load_menus(False)
        self.assertEqual(
            [menus[child]['xmlid'] for child in menus[self.env.ref('ems.menu_quality').id]['children']],
            ['ems.menu_quality_documentation', 'ems.menu_quality_records', 'ems.menu_quality_actions',
             'ems.menu_quality_origins'])
