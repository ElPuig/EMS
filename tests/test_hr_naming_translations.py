# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase, tagged

# Issue #904: Odoo's own translation names hr.job and hr.work.location the same in Catalan
# ("Llocs de treball"), so EMS gives each one its own name, on its screens and on Odoo's.
EXPECTED = {
    'ca_ES': {
        'job': 'Categoria professional', 'jobs': 'Categories professionals',
        'location': 'Ubicació', 'locations': 'Ubicacions', 'schedules': 'Horaris',
        'placeholder': 'p. ex. Professor/a',
        'old': ('Lloc de treball', 'Llocs de treball', 'Ubicació de la feina'),
    },
    'es_ES': {
        'job': 'Categoría profesional', 'jobs': 'Categorías profesionales',
        'location': 'Ubicación', 'locations': 'Ubicaciones', 'schedules': 'Horarios',
        'placeholder': 'p. ej. Profesor/a',
        'old': ('Puesto de trabajo', 'Puestos de trabajo', 'Ubicación de trabajo', 'Lugares de trabajo'),
    },
}

FIELDS = {
    'job': [('hr.employee', 'job_id'), ('hr.employee.public', 'job_id'), ('hr.department', 'job_id'),
            ('hr.leave.report.calendar', 'job_id'), ('hr.job', 'name')],
    'location': [('hr.employee', 'work_location_id'), ('hr.employee.public', 'work_location_id'),
                 ('res.users', 'work_location_id'), ('ems.space', 'work_location_id'),
                 ('hr.work.location', 'name')],
}

RECORDS = {
    'jobs': ['ems.menu_job', 'ems.action_job_tree', 'hr.menu_view_hr_job', 'hr.action_hr_job'],
    'locations': ['ems.menu_hr_work_locations', 'ems.action_work_location_tree',
                  'hr.menu_hr_work_location_tree', 'hr.hr_work_location_action'],
    'schedules': ['ems.menu_community_config_schedules'],
}

VIEWS = ['hr.view_employee_form', 'hr.view_employee_tree', 'hr.view_employee_filter',
         'hr.hr_employee_public_view_form', 'hr.res_users_view_form_profile', 'hr.view_hr_job_form',
         'hr.view_hr_job_tree', 'hr.view_job_filter', 'hr.hr_work_location_form_view',
         'hr.hr_work_location_tree_view']


@tagged('post_install', '-at_install')
class TestHrNamingTranslations(TransactionCase):

    def _installed_languages(self):
        languages = [lang for lang in EXPECTED if self.env['res.lang']._lang_get(lang)]
        self.assertIn('ca_ES', languages, "Catalan is not installed - nothing was checked.")
        return languages

    def test_field_labels(self):
        for lang in self._installed_languages():
            for key, fields in FIELDS.items():
                for model, name in fields:
                    with self.subTest(lang=lang, field=f'{model}.{name}'):
                        labels = self.env[model].with_context(lang=lang).fields_get([name], ['string'])
                        self.assertEqual(labels[name]['string'], EXPECTED[lang][key])

    def test_menus_and_actions(self):
        for lang in self._installed_languages():
            for key, xmlids in RECORDS.items():
                for xmlid in xmlids:
                    with self.subTest(lang=lang, record=xmlid):
                        self.assertEqual(self.env.ref(xmlid).with_context(lang=lang).name, EXPECTED[lang][key])

    def test_view_texts(self):
        for lang in self._installed_languages():
            for xmlid in VIEWS:
                with self.subTest(lang=lang, view=xmlid):
                    arch = self.env.ref(xmlid).with_context(lang=lang).arch_db
                    for old in EXPECTED[lang]['old']:
                        self.assertNotIn(old, arch)

    def test_job_example(self):
        # The empty field's example: Odoo's own ("a sales manager") is no category of a school.
        for lang in self._installed_languages():
            for xmlid in ('hr.view_employee_form', 'hr.view_hr_job_form'):
                with self.subTest(lang=lang, view=xmlid):
                    arch = self.env.ref(xmlid).with_context(lang=lang).arch_db
                    self.assertIn(f'placeholder="{EXPECTED[lang]["placeholder"]}"', arch)
