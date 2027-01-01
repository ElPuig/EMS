# -*- coding: utf-8 -*-

import base64
import io
from datetime import timedelta

import xlsxwriter

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import Form, TransactionCase, tagged

from .common import create_role_employee, create_role_user, mock_outgoing_email

INDIC = """Inventari del centre;;;;;;
Núm. sèrie;Codi SACE;Model;Estat;Assignat a;DNI;Clau BitLocker
STEX0AA1;900000000001;300w Gen 5;Actiu;Persona Inventada;00000000T;111111-222222
STEX0AAA1;900000000002;300w Gen 5;Actiu;Persona Inventada;00000000T;111111-222222
STEX0AAA9;900000000009;300w Gen 5;Actiu;;;
TEX0AAA2;900000000003;300w Gen 5;Desaparegut;;;
;;;;;;
Total;4;;;;;
"""


def upload(env, source, text, **choice):
    """As the screen does: the file fills the columns, some may be changed, and it is confirmed."""
    with Form(env['ems.equipment.import_wizard'].with_context(default_source=source)) as form:
        form.file = base64.b64encode(text if isinstance(text, bytes) else text.encode())
        for index in range(len(form.column_ids)):
            with form.column_ids.edit(index) as column:
                if column.name in choice:
                    column.target = choice[column.name]
    wizard = form.record
    wizard.action_confirm()
    return wizard


@tagged('post_install', '-at_install')
class TestEquipmentExternal(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.transport = mock_outgoing_email(cls)
        cls.manager = create_role_user(cls, 'tac_admin', 'test_external_manager', email='manager@example.com')
        create_role_employee(cls, cls.manager)
        cls.env['ems.equipment.external'].search([]).unlink()
        cls.managed = cls.env(user=cls.manager.id)
        cls.Equipment = cls.managed['ems.equipment']
        cls.External = cls.env['ems.equipment.external']
        cls.today = cls.env['ems.datetime_utils'].get_local_today()
        cls.one, cls.two = cls.Equipment.create([{'serial': 'TEX0AAA1', 'model': 'Mine'}, {'serial': 'TEX0AAA2'}])
        # Ready to be lent, whoever it is for.
        cls.env.ref('ems.equipment_category_laptop').network_required = False

    def _warnings(self, *equipments, **only):
        """{kind} of the warnings about these pieces of equipment, or about a serial number."""
        domain = [(name, '=', value) for name, value in only.items()]
        if equipments:
            domain.append(('equipment_id', 'in', [equipment.id for equipment in equipments]))
        return set(self.managed['ems.equipment.warning'].search(domain).mapped('kind'))

    def _glpi(self, *rows):
        return upload(self.managed, 'glpi', "Número de sèrie;Últim inventari\n" + "\n".join(f'{serial};{day}' for serial, day in rows))

    def _days(self, days):
        return self.today - timedelta(days=days)

    # --- the file --------------------------------------------------------------------------

    def test_indic_file(self):
        wizard = upload(self.managed, 'indic', INDIC)
        self.assertEqual((wizard.read_count, wizard.created_count, wizard.skipped_count, wizard.sace_count), (4, 4, 1, 2))
        self.assertEqual((self.one.sace, self.two.sace), ('900000000002', '900000000003'))
        external = self.one.external_ids
        self.assertEqual((external.serial, external.raw_serial, external.state_id.name), ('TEX0AAA1', 'STEX0AAA1', 'Actiu'))
        self.assertEqual(self.one.model, 'Mine')
        self.assertTrue(self.two.external_ids.state_id.gone)
        self.assertEqual(self._warnings(serial='TEX0AAA9'), {'unregistered_indic'})

    def test_no_personal_data_is_kept(self):
        wizard = Form(self.managed['ems.equipment.import_wizard'])
        wizard.file = base64.b64encode(INDIC.encode())
        record = wizard.save()
        self.env.flush_all()
        for table in ('ems_equipment_import_wizard', 'ems_equipment_import_wizard_column', 'ems_equipment_external', 'ir_config_parameter'):
            self.env.cr.execute(f'SELECT count(*) FROM {table} t WHERE t::text ~* %s', ('Persona Inventada|00000000T|111111',))
            self.assertEqual(self.env.cr.fetchone()[0], 0, table)
        self.assertFalse(self.env['ir.attachment'].search([('res_model', '=', record._name), ('res_id', '=', record.id)]))
        record.action_confirm()
        self.assertFalse(record.rows)

    def test_excel_and_columns_chosen_by_hand_are_remembered(self):
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer)
        sheet = book.add_worksheet()
        for number, row in enumerate([('Identificador', 'Codi intern'), ('STEX0AAA1', 900000000002)]):
            sheet.write_row(number, 0, row)
        book.close()
        with self.assertRaises(UserError):
            upload(self.managed, 'indic', buffer.getvalue())
        upload(self.managed, 'indic', buffer.getvalue(), **{'Identificador': 'serial', 'Codi intern': 'sace'})
        self.assertEqual(self.one.sace, '900000000002')
        self.assertEqual(upload(self.managed, 'indic', buffer.getvalue()).read_count, 1)

    def test_wrong_choices(self):
        for choice in ({'Estat': 'serial'}, {'Estat': 'last_seen'}, {'Núm. sèrie': False}):
            with self.subTest(choice=choice), self.assertRaises(UserError):
                upload(self.managed, 'indic', INDIC, **choice)
        with self.assertRaises(UserError):
            self.managed['ems.equipment.import_wizard'].create({}).action_confirm()

    def test_dates(self):
        day = self.managed['ems.equipment.import_wizard']._ems_day
        for text, expected in (('2026-10-05 12:30:01', '2026-10-05'), ('05/10/2026', '2026-10-05'), ('5-10-2026 08:00', '2026-10-05'),
                               ('31/02/2026', None), ('', None), ('yesterday', None)):
            with self.subTest(text=text):
                self.assertEqual(day(text) and day(text).isoformat(), expected)

    def test_another_file_updates_and_drops_what_is_gone(self):
        upload(self.managed, 'indic', INDIC)
        wizard = upload(self.managed, 'indic', "Serial;Estat\nSTEX0AAA1;Baixa\n")
        self.assertEqual((wizard.created_count, wizard.gone_count), (0, 3))
        self.assertEqual((self.one.external_ids.state_id.name, self.one.external_ids.sace), ('Baixa', '900000000002'))
        self.assertFalse(self._warnings(serial='TEX0AAA9'))

    def test_a_used_sace_code_is_not_copied(self):
        self.Equipment.create({'serial': 'TEX0BBB1', 'sace': '900000000002'})
        upload(self.managed, 'indic', INDIC)
        self.assertFalse(self.one.sace)
        self.assertEqual(self._warnings(self.one), {'sace'})

    def test_registered_afterwards(self):
        upload(self.managed, 'indic', INDIC)
        laptop = self.Equipment.create({'serial': 'TEX0AAA9'})
        self.assertEqual(laptop.sace, '900000000009')
        self.assertFalse(self._warnings(serial='TEX0AAA9'))
        laptop.serial = 'TEX0CCC1'
        self.assertFalse(laptop.external_ids)

    # --- warnings --------------------------------------------------------------------------

    def test_retired_but_active_in_indic(self):
        (self.one | self.two)._ems_retire('withdrawn', self.today)
        upload(self.managed, 'indic', INDIC)
        self.assertEqual(self._warnings(self.one), {'retired_active'})
        self.assertFalse(self._warnings(self.two), "INDIC already knows")

    def test_received_months_ago_and_not_in_indic(self):
        upload(self.managed, 'indic', "Serial\nTEX0ZZZ1\n")
        for days, origin, expected in ((100, 'generalitat', {'indic_pending'}), (30, 'generalitat', set()), (100, 'purchase', set())):
            with self.subTest(days=days, origin=origin):
                laptop = self.Equipment.create({'serial': f'TEX{days}{origin[:2]}'})
                delivery = self.managed['ems.equipment.delivery'].create(
                    {'number': f'{days}{origin}', 'origin': origin, 'receive_date': self._days(days)})
                self.managed['ems.equipment.delivery_wizard'].create({'delivery_id': delivery.id, 'serials': laptop.serial}).action_confirm()
                self.assertEqual(self._warnings(laptop), expected)

    def test_replaced_without_saying_by_which(self):
        self.one._ems_retire('replaced', self.today)
        self.assertEqual(self._warnings(self.one), {'replacement'})
        self.one.replacement_id = self.two
        self.assertFalse(self._warnings(self.one))
        with self.assertRaises(ValidationError):
            self.two.replacement_id = self.one

    def test_stolen_and_seen_warns_at_once_and_once_per_sighting(self):
        self.one._ems_retire('stolen', self._days(10))
        self._glpi(('TEX0AAA1', self._days(12)))
        self.assertFalse(self._warnings(self.one))
        self.transport.reset_mock()
        self._glpi(('TEX0AAA1', self._days(3)))
        self.assertEqual(self._warnings(self.one), {'stolen_seen'})
        mails = self.env['mail.message'].search([('model', '=', 'ems.equipment'), ('res_id', '=', self.one.id), ('message_type', '=', 'user_notification')])
        self.assertEqual(len(mails), 1)
        self._glpi(('TEX0AAA1', self._days(3)))
        self.assertEqual(len(mails.search([('model', '=', 'ems.equipment'), ('res_id', '=', self.one.id), ('message_type', '=', 'user_notification')])), 1)

    def test_glpi_keeps_the_last_time_seen(self):
        self._glpi(('TEX0AAA1', self._days(20)), ('TEX0AAA1', self._days(5)), ('TEX0AAA1', self._days(9)))
        self.assertEqual(self.one.external_ids.last_seen, self._days(5))
        self._glpi(('TEX0AAA1', self._days(8)))
        self.assertEqual(self.one.external_ids.last_seen, self._days(5))

    def test_lent_and_not_seen(self):
        """Counted up to the last data of GLPI, not up to today."""
        employee = create_role_employee(self, create_role_user(self, 'teacher', 'test_external_teacher'), name='Tex Teacher')
        loan = self.managed['ems.equipment.loan'].create({
            'equipment_id': self.one.id, 'borrower_type': 'staff', 'employee_id': employee.id, 'already_delivered': True,
            'assign_date': self._days(90), 'delivery_date': self._days(90)})
        self._glpi(('TEX0AAA1', self._days(50)))
        self.assertFalse(self._warnings(self.one))
        self._glpi(('TEX0ZZZ1', self._days(1)))
        self.assertEqual(self._warnings(self.one), {'unseen'})
        warning = self.managed['ems.equipment.warning'].search([('equipment_id', '=', self.one.id)])
        self.assertEqual((warning.loan_id, warning.borrower_name, warning.action_open()['res_id']), (loan, 'Tex Teacher', loan.id))
        self.assertTrue(warning.advice)
        with self.assertRaises(UserError):
            warning.action_ignore()

    def test_prepared_and_never_seen(self):
        employee = create_role_employee(self, create_role_user(self, 'teacher', 'test_external_teacher'))
        loan = self.managed['ems.equipment.loan'].create({'equipment_id': self.one.id, 'borrower_type': 'staff', 'employee_id': employee.id})
        loan.sudo().write({'state': 'prepared', 'prepared_date': self._days(10)})
        self._glpi(('TEX0ZZZ1', self._days(1)))
        self.assertEqual(self._warnings(self.one), {'not_installed'})

    def test_gone_in_indic_but_seen(self):
        """INDIC gives it as disappeared and GLPI has just seen it: whether or not it is in EMS."""
        upload(self.managed, 'indic', "Serial;Estat\nSTEX0AAA1;Desaparegut\nSTEX0AAA9;Desaparegut\nSTEX0AAA2;Entregat\n")
        self._glpi(('TEX0AAA1', self._days(1)), ('TEX0AAA9', self._days(40)), ('TEX0AAA2', self._days(1)))
        self.assertEqual(self._warnings(self.one), {'gone_seen'})
        self.assertFalse(self._warnings(self.two))
        self.assertEqual(self._warnings(serial='TEX0AAA9'), {'gone_seen', 'unregistered_glpi'})
        self._glpi(('TEX0ZZZ1', self.today + timedelta(days=100)))
        self.assertFalse(self._warnings(self.one) | self._warnings(serial='TEX0AAA9') - {'unregistered_glpi'}, "not seen lately")

    def test_retired_and_gone_in_indic_is_right(self):
        self.two._ems_retire('lost', self._days(10))
        upload(self.managed, 'indic', INDIC)
        self._glpi(('TEX0AAA2', self._days(20)))
        self.assertFalse(self._warnings(self.two))
        self._glpi(('TEX0AAA2', self._days(2)))
        self.assertEqual(self._warnings(self.two), {'stolen_seen'})

    # --- types -----------------------------------------------------------------------------

    def test_titles_of_the_real_files(self):
        Wizard = self.managed['ems.equipment.import_wizard']
        self.env['ir.config_parameter'].search([('key', 'like', 'ems.equipment_import_columns.')]).unlink()
        indic = ['Codi centre', 'Subcategoria', 'Model', 'Núm. sèrie', 'SACE', 'Abonat', 'Estat', 'Maqueta', 'Identificador', 'Usuari/ària',
                 'Persona', 'Perfil', 'Etapa', 'Curs', 'Estat usuari/ària', 'Espai lliure (GB)', 'Clau Bitlocker', 'Sist. Op.',
                 "Tipus d'usuari", 'Darrer accés']
        self.assertEqual(Wizard._ems_guess('indic', indic), {
            'Núm. sèrie': 'serial', 'SACE': 'sace', 'Model': 'model', 'Estat': 'state', 'Subcategoria': 'type'})
        glpi = ['Nombre', 'Entidad', 'Ubicaciones', 'Estado', 'Fabricantes', 'Número de serie', 'Modelo', 'Sistema operativo - Nombre',
                'Componentes - Procesadores', 'Componentes - Memoria', 'Red - IP', 'Última actualización', 'Última fecha de arranque', 'ID']
        expected = {'Número de serie': 'serial', 'Modelo': 'model', 'Última actualización': 'last_seen', 'Ubicaciones': 'type'}
        self.assertEqual(Wizard._ems_guess('glpi', glpi), expected)
        # GLPI's own type is better than the place, when the file has it.
        self.assertEqual(Wizard._ems_guess('glpi', glpi + ['Tipo'])['Tipo'], 'type')

    def test_only_the_types_ems_keeps_are_asked_to_be_registered(self):
        upload(self.managed, 'indic', "Serial;Subcategoria\nTYP0001;Portàtil\nTYP0002;Monitor 24\nTYP0003;Carro portàtils\nTYP0004;\n")
        upload(self.managed, 'glpi', "Serial;Ubicaciones\nTYP0005;2.10 Ada\nTYP0006;Portatil alumne\n")
        warned = {serial for serial in ('TYP0001', 'TYP0002', 'TYP0003', 'TYP0004', 'TYP0005', 'TYP0006') if self._warnings(serial=serial)}
        self.assertEqual(warned, {'TYP0001', 'TYP0004', 'TYP0006'})
        self.managed['ems.equipment.external_type'].search([('name', '=', 'Monitor 24')]).followed = True
        self.assertEqual(self._warnings(serial='TYP0002'), {'unregistered_indic'})
        # A file without that column does not forget it.
        upload(self.managed, 'indic', "Serial\nTYP0003\n")
        self.assertFalse(self._warnings(serial='TYP0003'))

    # --- following up ----------------------------------------------------------------------

    def test_unregistered_is_opened_with_what_is_known_and_can_be_ignored(self):
        upload(self.managed, 'indic', INDIC)
        self._glpi(('PCROOM001', self._days(1)))
        Warning_ = self.managed['ems.equipment.warning']
        context = Warning_.search([('serial', '=', 'TEX0AAA9')]).action_open()['context']
        self.assertEqual((context['default_serial'], context['default_model'], context['default_sace'], context['default_last_check_date']),
                         ('TEX0AAA9', '300w Gen 5', '900000000009', False))
        Warning_.search([('serial', '=', 'PCROOM001')]).action_ignore()
        self.assertFalse(self._warnings(serial='PCROOM001'))
        self.External.with_user(self.manager).search([('serial', '=', 'PCROOM001')]).action_follow()
        self.assertEqual(self._warnings(serial='PCROOM001'), {'unregistered_glpi'})

    def test_secretary_only_looks(self):
        upload(self.managed, 'indic', INDIC)
        secretary = self.env(user=create_role_user(self, 'secretary', 'test_external_secretary').id)
        warning = secretary['ems.equipment.warning'].search([('serial', '=', 'TEX0AAA9')])
        self.assertEqual(warning.kind, 'unregistered_indic')
        with self.assertRaises(AccessError):
            warning.action_ignore()
        with self.assertRaises(AccessError):
            self.External.with_user(self.manager).search([], limit=1).write({'serial': 'X'})
