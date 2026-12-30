# -*- coding: utf-8 -*-
import importlib.util
import os
import re
import subprocess
import tempfile
from unittest.mock import MagicMock, patch

from odoo.modules.module import get_module_path
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user
from .test_grade_claim import build_claim_fixture

DEV_DIR = os.path.join(get_module_path('ems'), 'scripts', 'dev')
REAL_NAME = 'Marta Pons Vidal'
REAL_EMAIL = 'marta.pons.vidal@gmail.com'
REAL_DNI = '48123456Z'
REAL_PHONE = '600123456'
REAL_IBAN = 'ES9121000418450200051332'


def _load_leak_scan():
    spec = importlib.util.spec_from_file_location('ems_leak_scan', os.path.join(DEV_DIR, 'leak_scan.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestAnonymizeProduction(TransactionCase):
    """scripts/dev/anonymize.sql, run by devel.sh on a restored production backup.
    Executed here inside the test transaction (rolled back at the end), without the BEGIN/COMMIT
    the script carries for psql. What it cannot see is caught afterwards by scripts/dev/leak_scan.py,
    which searches the whole database for the original values."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'firstname': 'Marta', 'lastname': 'Pons Vidal', 'email': REAL_EMAIL})
        cls.env.cr.execute(
            "UPDATE res_partner SET phone = %s, document_id = %s, medical_id = %s, student_id = %s, birth_date = '2008-03-17', "
            "comment = 'asthma' WHERE id = %s", (REAL_PHONE, REAL_DNI, 'MED-77', '123456789', cls.partner.id))
        cls.company_partner = cls.env.company.partner_id
        cls.bank = cls.env['res.partner.bank'].create({'acc_number': REAL_IBAN, 'partner_id': cls.partner.id})
        cls.employee = cls.env['hr.employee'].create({'name': 'Joan Roca Mas', 'work_email': 'joan.roca@elpuig.example'})
        cls.env.cr.execute("UPDATE hr_employee SET identification_id = '99887766X', private_phone = '611000111' WHERE id = %s",
                           (cls.employee.id,))
        cls.user = create_role_user(cls, 'teacher', 'real.teacher@elpuig.example')
        cls.mail_server = cls.env['ir.mail_server'].create(
            {'name': 'Kept', 'smtp_host': 'smtp.example.com', 'smtp_user': 'relay-user', 'smtp_pass': 'relay-pass'})
        build_claim_fixture(cls)
        cls.grade_subject.evaluation_id.state = 'published'
        cls.claim = cls.env['ems.grade_claim'].ems_file_from_portal(
            cls.student, cls.student, f'outcome-{cls.line1.id}', f'{REAL_NAME} disagrees')
        cls.claim.head_details = f'Talked to {REAL_NAME}'
        cls.env.flush_all()
        cls.partner.message_post(body=f"Call with the family of {REAL_NAME}")
        cls.env['ir.attachment'].create({'name': 'dni.pdf', 'res_model': 'res.partner', 'res_id': cls.partner.id,
                                         'raw': b'scan of the identity card'})
        cls._anonymise()

    @classmethod
    def _anonymise(cls):
        with open(os.path.join(DEV_DIR, 'anonymize.sql'), encoding='utf-8') as script:
            sql = script.read()
        sql = re.sub(r'^(BEGIN|COMMIT);\s*$', '', sql, flags=re.MULTILINE)
        sql = sql.replace(":'dev_password_hash'", "'$pbkdf2-sha512$1000$dev'")
        cls.env.cr.execute(sql)
        cls.env.invalidate_all()

    def _row(self, table, record_id, *columns):
        self.env.cr.execute(f"SELECT {', '.join(columns)} FROM {table} WHERE id = %s", (record_id,))
        return self.env.cr.fetchone()

    def test_a_person_keeps_no_personal_datum(self):
        values = self._row('res_partner', self.partner.id, 'name', 'firstname', 'lastname', 'email', 'phone', 'document_id',
                           'medical_id', 'student_id', 'birth_date', 'comment')
        text = ' '.join(str(value) for value in values)
        for real in ('Marta', 'Pons', 'Vidal', 'gmail', REAL_PHONE, REAL_DNI, 'MED-77', '123456789', 'asthma'):
            self.assertNotIn(real, text)
        self.assertEqual(values[0], f'Nom{self.partner.id} Cognom{self.partner.id}')
        self.assertEqual(values[3], f'partner{self.partner.id}@example.com')
        self.assertEqual((values[8].year, values[8].month), (2008, 6), "a birth date keeps the year, the day is the same for everybody")
        self.assertNotEqual(values[8].day, 17)

    def test_the_centre_itself_is_not_renamed(self):
        self.assertEqual(self._row('res_partner', self.company_partner.id, 'name')[0], self.env.company.partner_id.name)

    def test_staff_and_bank_accounts(self):
        employee = self._row('hr_employee', self.employee.id, 'name', 'work_email', 'identification_id', 'private_phone')
        self.assertNotIn('Joan', ' '.join(str(value) for value in employee))
        self.assertNotIn('99887766X', employee)
        self.assertNotIn(REAL_IBAN, self._row('res_partner_bank', self.bank.id, 'acc_number', 'sanitized_acc_number'))

    def test_messages_and_attachments_are_gone(self):
        self.env.cr.execute("SELECT body FROM mail_message WHERE model = 'res.partner' AND res_id = %s", (self.partner.id,))
        self.assertTrue(all('Marta' not in str(body) for (body,) in self.env.cr.fetchall()))
        self.env.cr.execute("SELECT count(*) FROM ir_attachment WHERE res_model = 'res.partner' AND res_id = %s", (self.partner.id,))
        self.assertEqual(self.env.cr.fetchone()[0], 0)

    def test_leftovers_quoting_people_are_gone(self):
        """The live messages queue and the wizards' temporary rows."""
        self.env.cr.execute("SELECT count(*) FROM bus_bus")
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        self.env.cr.execute("SELECT count(*) FROM ems_ex_officio_withdrawal_contact_wizard")
        self.assertEqual(self.env.cr.fetchone()[0], 0)

    def test_the_free_text_of_grade_claims_is_gone(self):
        self.assertEqual(self._row('ems_grade_claim', self.claim.id, 'reason', 'head_details'),
                         ('(anonymised)', '(anonymised)'))

    def test_outgoing_mail_servers_are_kept(self):
        """So a delivery to the developer's own inbox can still be tried out (the dev mail guard stops the rest)."""
        self.assertEqual(self._row('ir_mail_server', self.mail_server.id, 'smtp_user', 'smtp_pass', 'active'),
                         ('relay-user', 'relay-pass', True))

    def test_logins(self):
        """Every user gets the development password and anonymous login, except the administrators."""
        self.assertEqual(self._row('res_users', self.user.id, 'login')[0], f'user{self.user.id}')
        self.assertEqual(self._row('res_users', self.env.ref('base.user_admin').id, 'login')[0], self.env.ref('base.user_admin').login)
        self.assertEqual(self._row('res_users', self.user.id, 'password')[0], '$pbkdf2-sha512$1000$dev')

    def test_the_logins_administrators_keep_are_not_a_leak(self):
        leak_scan = _load_leak_scan()
        admin = create_role_user(self, 'teacher', 'kept.admin@elpuig.example')
        admin.groups_id = [(4, self.env.ref('base.group_system').id)]
        self.env['hr.employee'].create({'name': 'Kept Admin', 'work_email': admin.login})
        self.env['hr.employee'].create({'name': 'Other Person', 'work_email': 'other.person@elpuig.example'})
        self.env.flush_all()
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = self.env.cr
        with patch.object(leak_scan, 'connect', return_value=connection), tempfile.NamedTemporaryFile('r') as tokens:
            leak_scan.extract('unused', tokens.name)
            values = [line.rstrip('\n').split('\t')[1] for line in tokens]
        self.assertIn('other.person@elpuig.example', values)
        self.assertNotIn(admin.login, values)

    def test_devel_sh_refuses_the_production_server(self):
        """The anonymisation cannot be undone: the script stops before doing anything."""
        with tempfile.NamedTemporaryFile('w', suffix='.conf') as conf:
            conf.write('[options]\nems_server_role = production\n')
            conf.flush()
            result = subprocess.run(
                ['bash', os.path.join(get_module_path('ems'), 'devel.sh'), 'developer', 'example.com'],
                env={**os.environ, 'EMS_ODOO_CONF': conf.name}, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn('production', result.stderr)
        self.assertNotIn('Setting up', result.stdout)

    def test_sensitive_values_are_looked_for_in_their_usual_spellings(self):
        leak_scan = _load_leak_scan()
        self.assertIn('600 123 456', set(leak_scan.variants('phone', '600 123 456')))
        self.assertIn('600123456', set(leak_scan.variants('phone', '600 123 456')))
        self.assertIn('es9121000418450200051332', set(leak_scan.variants('iban', 'ES91 2100 0418 4502 0005 1332')))
        self.assertTrue(leak_scan.IBAN.match('es9121000418450200051332'))
        self.assertFalse(leak_scan.IBAN.match('8.000000'), "a number in an IBAN column is not an IBAN")
