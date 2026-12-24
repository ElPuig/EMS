from odoo.exceptions import AccessError
from odoo.tools.misc import formatLang
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user


class ErasmusConfigurationCase(TransactionCase):
    """Issue #1065 - "Configuration", one screen, with only the test's own records in it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.cr.execute("UPDATE res_partner SET is_erasmus_host = FALSE; DELETE FROM ems_erasmus_support_rate; "
                           "DELETE FROM ems_erasmus_quality_history")
        cls.env.invalidate_all()
        cls.technician = create_role_user(cls, 'erasmus', 'test_config_technician', lang='en_US')
        cls.coordinator = create_role_user(cls, 'erasmus_coordinator', 'test_config_coordinator', lang='en_US')
        cls.hosts = cls.env['res.partner'].create([
            {'name': name, 'is_company': True, 'is_erasmus_host': True, 'city': city, 'country_id': country and cls.env.ref(country).id}
            for name, city, country in (('Prova College', 'Limassol', 'base.cy'), ('Exemple Training', 'Dublin', 'base.ie'),
                                        ('Mostra GmbH', False, False))])
        cls.rates = cls.env['ems.erasmus.support.rate'].create([
            {'call_year': 2026, 'kind': 'ka121_vet', 'mobility_type': 'student_short', 'band_to': 100, 'amount': 350},
            {'call_year': 2026, 'kind': 'ka121_vet', 'mobility_type': 'student_short', 'band_from': 101, 'amount': 200.5},
            {'call_year': 2026, 'kind': 'ka131_hed', 'mobility_type': 'staff_job', 'amount': 400, 'min_days': 2, 'note': 'Test note'},
            {'call_year': 2025, 'kind': 'ka121_vet', 'mobility_type': 'student_short', 'amount': 111}])
        cls.courses = cls.env['ems.erasmus.quality.history'].create([
            {'course_name': '2022-2023', 'student_applicants': 23, 'student_target': 381, 'satisfaction': 9.25,
             'satisfaction_count': 20, 'source': 'Test'},
            {'course_name': '2023-2024', 'student_applicants': 30, 'student_target': 436, 'source': 'Test'}])

    def _sections(self, user):
        sections = self.env['ems.erasmus.configuration'].with_user(user).with_context(lang='en_US').get_configuration()
        return {section['key']: section for section in sections}


@tagged('post_install', '-at_install')
class TestErasmusConfiguration(ErasmusConfigurationCase):

    def test_the_three_on_one_screen(self):
        sections = self._sections(self.technician)
        self.assertEqual([(section['title'], section['summary']) for section in sections.values()], [
            ('Host entities', '3 host entities'), ('Organisational support rates', 'Call year 2026'),
            ('Earlier course indicators', 'Since 2022-2023')])
        self.assertEqual([(row['name'], row['detail']) for row in sections['hosts']['rows']], [
            ('Exemple Training', 'Dublin, Ireland'), ('Mostra GmbH', ''), ('Prova College', 'Limassol, Cyprus')])
        # In the company's own currency, whatever it is (a clean install's is not the euro).
        money = lambda amount: formatLang(self.env(context={'lang': 'en_US'}), amount, currency_obj=self.env.company.currency_id)
        self.assertEqual([(row['heading'], row['detail'], row['value']) for row in sections['rates']['rows']], [
            ('KA121-VET', 'Participants 1 to 100', money(350)), ('KA121-VET', 'From participant 101 on', money(200.5)),
            ('KA131-HED', 'Every participant · 2 days or more · Test note', money(400))])
        self.assertEqual([(row['name'], row['detail']) for row in sections['history']['rows']], [
            ('2023-2024', 'Student interest: 6,9 % · Satisfaction: -'),
            ('2022-2023', 'Student interest: 6,0 % · Satisfaction: 9,3')])

    def test_every_list_and_form_is_still_reached(self):
        """The entries the menu had: their list (search, archived, views) and the short forms."""
        sections = self._sections(self.coordinator)
        self.assertEqual([section['list'] for section in sections.values()], [
            'ems.action_erasmus_host_entity', 'ems.action_erasmus_support_rate', 'ems.action_erasmus_quality_history'])
        self.assertEqual(sections['hosts']['form']['views'], [(self.env.ref('ems.view_partner_erasmus_host_form').id, 'form')])
        self.assertIn('default_is_erasmus_host', sections['hosts']['form']['context'])
        self.assertFalse(sections['rates']['form'], "The rates are changed in their list, line by line.")

    def test_new_only_for_whoever_may(self):
        """The earlier courses are the coordinator's; the team reads them (ir.model.access)."""
        self.assertEqual([self._sections(user)[key]['new'] for user in (self.technician, self.coordinator)
                          for key in ('hosts', 'history')], ['New entity', False, 'New entity', 'New course'])

    def test_only_the_team_and_the_administrator(self):
        self.assertTrue(self._sections(create_role_user(self, 'academic_admin', 'test_config_admin')))
        for role in ('teacher', 'head_of_studies', 'director', 'secretary'):
            with self.subTest(role=role), self.assertRaises(AccessError):
                self._sections(create_role_user(self, role, f'test_config_{role}'))

    def test_with_nothing_yet(self):
        self.hosts.is_erasmus_host = False
        (self.rates.unlink(), self.courses.unlink())
        sections = self._sections(self.technician).values()
        self.assertEqual([section['summary'] for section in sections], ['0 host entities', 'None yet', 'None yet'])
        self.assertTrue(all(section['empty'] and not section['rows'] for section in sections))

    def test_no_query_per_row(self):
        Configuration = self.env['ems.erasmus.configuration'].with_user(self.technician)

        def queries():
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            Configuration.get_configuration()
            return self.env.cr.sql_log_count - before
        queries()  # what the first call of the test loads once
        few = queries()
        self.env['res.partner'].create([{'name': f'Host {index}', 'is_erasmus_host': True, 'city': 'Lyon',
                                         'country_id': self.env.ref('base.fr').id} for index in range(40)])
        self.assertLessEqual(queries(), few + 1)


@tagged('post_install', '-at_install')
class TestErasmusConfigurationTour(HttpCase, ErasmusConfigurationCase):

    def test_the_technician_reads_and_adds_an_entity(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_configuration', login=self.technician.login)
        self.assertTrue(self.env['res.partner'].search([('name', '=', 'Tour New Host')]).is_erasmus_host)

    def test_the_coordinator_adds_an_earlier_course(self):
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_configuration_course', login=self.coordinator.login)
        self.assertEqual(self.env['ems.erasmus.quality.history'].search([('course_name', '=', '2021-2022')]).student_target, 300)
