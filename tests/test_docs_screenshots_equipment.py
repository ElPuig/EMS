# -*- coding: utf-8 -*-
"""Regenerates the screenshots of the equipment manuals (issues #1082 and following).

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsEquipment' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy each into
docs/assets/{admin,teachers,tutors,families}/ by hand afterwards. Made-up equipment only, in the test's rolled-back
transaction, and addresses from the ranges reserved for documentation."""
import base64

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import (DocsScreenshotMixin, create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id)
from .test_equipment_loan import activate_loan_forms

MANAGER = 'doc_shot_equipment'


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsEquipment(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.manager = create_role_user(cls, 'tac_admin', MANAGER, lang='ca_ES', name='Coordinació TAC Exemple')
        # Only the fixtures are seen, whatever the database has.
        cls.env['ems.equipment.count'].search([]).sudo().line_ids.unlink()
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.env['ems.equipment.vpn_range'].create([
            {'audience': 'student', 'ip_from': '198.51.100.10', 'ip_to': '198.51.100.250'},
            {'audience': 'staff', 'ip_from': '203.0.113.10', 'ip_to': '203.0.113.120'}])
        cls.room, cls.store = cls.env['ems.space'].create([
            {'code': 'EX-1', 'name': 'Aula Exemple'}, {'code': 'EX-2', 'name': 'Magatzem Exemple'}])
        Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        common = {'brand': 'Lenovo', 'model': '300w Gen 5', 'last_check_date': '2026-10-05'}
        cls.laptops = Equipment.create([
            {**common, 'serial': f'EX0MAV{number}{number}', 'audience': 'student', 'space_id': cls.room.id,
             'mac': f'C8:95:CE:00:00:0{number}', 'lan_ip': f'192.0.2.{number + 10}', 'vpn_ip': f'198.51.100.{number + 10}'}
            for number in range(1, 5)] + [
            {**common, 'serial': 'EX0TPB01', 'model': 'ThinkBook 14', 'audience': 'staff', 'space_id': cls.store.id,
             'vpn_ip': '203.0.113.11', 'lan_ip': '192.0.2.31'},
            {**common, 'serial': 'EX0TPB02', 'model': 'ThinkBook 14', 'audience': 'staff', 'space_id': cls.store.id,
             'last_check_date': False}])
        cls.laptops[3]._ems_retire('stolen', '2026-11-12', 'Denúncia presentada.')
        cls.count = cls.env['ems.equipment.count'].with_user(cls.manager).create({'space_id': cls.room.id})
        for code in ('EX0MAV11', 'EX0TPB01', 'EX0NEW07'):
            cls.count.ems_scan(code)
        cls.action = cls.env['ir.actions.act_window'].create({
            'name': 'Equipament', 'res_model': 'ems.equipment', 'view_mode': 'list,form',
            'domain': [('id', 'in', cls.laptops.ids)]})

    def test_capture_equipment_screenshots(self):
        self._capture(f'/odoo/action-{self.action.id}', '.o_list_renderer', 'admin-equipment-list.png', login=MANAGER,
                      wait_for='.o_list_renderer .o_data_row + .o_data_row')
        self._capture(f'/odoo/action-{self.action.id}/{self.laptops[0].id}', '.o_content', 'admin-equipment-form.png',
                      login=MANAGER, wait_for=".o_form_view .o_field_widget[name='serial']", max_height=520)
        self._capture('/odoo/action-ems.action_equipment_scan', '.modal-content', 'admin-equipment-scan.png',
                      login=MANAGER, wait_for='.modal .o_ems_equipment_scan')
        self._capture(f'/odoo/action-ems.action_equipment_count/{self.count.id}', '.o_form_sheet',
                      'admin-equipment-count.png', login=MANAGER,
                      wait_for=".o_field_widget[name='line_ids'] .o_data_row + .o_data_row")
        self._capture('/odoo/action-ems.action_equipment_vpn_range', '.o_list_renderer', 'admin-equipment-vpn.png',
                      login=MANAGER, wait_for='.o_list_renderer .o_data_row')

    def _setup_loans(self):
        activate_loan_forms(self.env)
        self.teacher_user = create_role_user(self, 'teacher', 'doc_shot_loan_teacher', lang='ca_ES', name='Docent Exemple')
        teacher = create_role_employee(self, self.teacher_user, name='Docent Exemple')
        _level, _study, group = create_level_study_group(self, 'EX1A')
        group.tutor_id = teacher
        self.students = self.env['res.partner'].create([{
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': group.id,
            'birth_date': '2007-02-03', 'email': f'{name.split()[0].lower()}@example.com'}
            for name in ('Marina Exemple', 'Pau Exemple', 'Laia Exemple', 'Biel Exemple')])
        self.spare = self.env['ems.equipment'].create([
            {'serial': f'EX0MAV{n}{n}', 'brand': 'Lenovo', 'model': '300w Gen 5', 'audience': 'student',
             'vpn_ip': f'198.51.100.{n + 10}', 'lan_ip': f'192.0.2.{n + 10}'} for n in (5, 6, 7)])
        Loan = self.env['ems.equipment.loan'].with_user(self.manager)
        self.loan, self.delivered = Loan.create([
            {'equipment_id': self.laptops[0].id, 'student_id': self.students[0].id},
            {'equipment_id': self.laptops[1].id, 'student_id': self.students[1].id}])
        (self.loan | self.delivered).action_ask_acceptance()
        for asked in (self.loan | self.delivered).sudo().acceptance_ids:
            asked.write({'status': 'yes', 'signed_document': base64.b64encode(b'%PDF-1.4'), 'signed_document_name': 'prestec.pdf'})
        (self.loan | self.delivered).action_prepare()
        self.delivered._ems_set_delivered(charger_delivered=True)
        self.staff_loan = Loan.create({'equipment_id': self.laptops[4].id, 'borrower_type': 'staff', 'employee_id': teacher.id})
        self.staff_loan.action_ask_acceptance()
        portal_loan = Loan.create({'equipment_id': self.spare[2].id, 'student_id': self.students[2].id})
        portal_loan.action_ask_acceptance()
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Laia Exemple', 'login': 'doc_shot_loan_portal', 'password': 'doc_shot_loan_portal', 'lang': 'ca_ES',
            'partner_id': self.students[2].id, 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self.group = group

    def test_capture_loan_screenshots(self):
        self._setup_loans()
        url = '/odoo/action-ems.action_equipment_loan/%d'
        self._capture(url % self.loan.id, '.o_content', 'admin-equipment-loan-form.png', login=MANAGER,
                      wait_for='.o_form_view .o_ems_actions_toggle', max_height=560)
        self._capture('/odoo/action-ems.action_equipment_loan/new', '.o_form_sheet', 'admin-equipment-loan-new.png', login=MANAGER,
                      wait_for='.o_form_view .o_ems_equipment_scan', max_height=380, run="""(async () => {
                          const input = document.querySelector('.o_ems_equipment_scan input');
                          input.value = 'EX0MAV55';
                          input.dispatchEvent(new Event('input', { bubbles: true }));
                          await new Promise((done) => setTimeout(done, 200));
                          document.querySelector('.o_ems_scan_read').click();
                      })()""", wait_after=".o_ems_equipment_scan .alert-success")
        self.loan.action_undo_prepare()
        self.students[0].student_email, self.students[3].student_email = 'marina.exemple@example.com', False
        self._capture('/odoo/action-ems.action_equipment_ansible', '.modal-content', 'admin-equipment-ansible.png', login=MANAGER,
                      wait_for='.modal .o_data_row')
        self.loan.action_prepare()
        wizards = self.env['ir.actions.act_window'].create([
            {'name': 'Lliurament del portàtil', 'res_model': 'ems.equipment.handover_wizard', 'view_mode': 'form', 'target': 'new',
             'context': {'default_loan_id': self.loan.id, 'default_kind': 'deliver'}}])
        self._capture(f'/odoo/action-{wizards.id}', '.modal-content', 'admin-equipment-loan-deliver.png', login=MANAGER,
                      wait_for='.modal .o_ems_equipment_scan')
        more = self.students[3].copy({'name': 'Nil Exemple', 'student_id': next_student_id(), 'email': 'nil@example.com'})
        wizard = self.env['ems.equipment.assign_wizard'].with_user(self.manager).create({
            'group_id': self.group.id, 'line_ids': [(0, 0, {'student_id': student.id}) for student in (self.students[3], more)]})
        wizard.ems_scan(self.spare[0].serial)
        shown = self.env['ir.actions.act_window'].create({
            'name': 'Presta a un grup', 'res_model': wizard._name, 'view_mode': 'form', 'target': 'new', 'res_id': wizard.id})
        self._capture(f'/odoo/action-{shown.id}', '.modal-content', 'admin-equipment-loan-group.png', login=MANAGER,
                      wait_for='.modal .o_data_row')
        self._capture(url % self.staff_loan.id, '.o_content', 'portatil-prestec.png', login='doc_shot_loan_teacher',
                      wait_for='.o_form_view .o_ems_actions_toggle', max_height=760)
        self._capture(f'/odoo/res.partner/{self.students[1].id}', ".o_inner_group:has([name='ems_equipment_label'])", 'tutor-portatil.png',
                      login='doc_shot_loan_teacher', wait_for=".o_field_widget[name='ems_equipment_label']")
        self._capture('/my/gestion-matriculas', '#portal_authorizations', 'portatil-prestec-portal.png',
                      login='doc_shot_loan_portal', wait_for='#portal_authorizations .ems-auth-answer')

    def spare_guest(self):
        return self.env['ems.equipment'].create({
            'serial': 'EX0MAV88', 'brand': 'Lenovo', 'model': '300w Gen 5', 'audience': 'student', 'vpn_ip': '198.51.100.18',
            'lan_ip': '192.0.2.18', 'guest_user': True})

    def _capture_wizard(self, model, name, filename, wait_for, values):
        shown = self.env['ir.actions.act_window'].create({
            'name': name, 'res_model': model, 'view_mode': 'form', 'target': 'new', 'context': {'dialog_size': 'extra-large'},
            'res_id': self.env[model].with_user(self.manager).create(values).id})
        self._capture(f'/odoo/action-{shown.id}', '.modal-content', filename, login=MANAGER, wait_for=f'.modal {wait_for}')

    def test_capture_delivery_screenshots(self):
        delivery = self.env['ems.equipment.delivery'].with_user(self.manager).create({
            'number': 'EX-2026-014', 'date': '2026-10-02', 'receive_date': '2026-10-05', 'file': base64.b64encode(b'%PDF-1.4'),
            'file_name': 'albara.pdf', 'space_id': self.store.id})
        self.env['ems.equipment.delivery_wizard'].with_user(self.manager).create({
            'delivery_id': delivery.id, 'serials': 'EX0DLV01 EX0DLV02 EX0DLV03 EX0DLV04', 'model': '300w Gen 5'}).action_confirm()
        lines = self.env['ems.equipment.delivery.line'].with_user(self.manager)
        lines.ems_scan('EX0DLV01')
        self._capture(f'/odoo/action-ems.action_equipment_delivery/{delivery.id}', '.o_content', 'admin-equipment-delivery.png',
                      login=MANAGER, wait_for=".o_field_widget[name='line_ids'] .o_data_row", max_height=640)
        # Only these ones, whatever the database has.
        lines.sudo().search([('delivery_id', '!=', delivery.id), ('state', '=', 'received')]).unlink()
        self._capture('/odoo/action-ems.action_equipment_register', '.o_content', 'admin-equipment-register.png', login=MANAGER,
                      wait_for='.o_data_row', max_height=360, run="""(async () => {
                          const input = document.querySelector('.o_ems_equipment_scan input');
                          input.value = 'EX0DLV0E';
                          input.dispatchEvent(new Event('input', { bubbles: true }));
                          await new Promise((done) => setTimeout(done, 200));
                          document.querySelector('.o_ems_scan_read').click();
                      })()""", wait_after='.o_ems_scan_option')
        lines.ems_scan('EX0DLV02')
        prepared, returned = self.env['ems.equipment'].search([('serial', 'in', ('EX0MAV11', 'EX0MAV22'))], order='serial')
        returned.to_configure = True
        prepared.guest_user = True
        prepared._ems_in_ansible_file()
        waiting = self.env['ems.equipment'].create([
            {'serial': f'EX0DLV0{n}', 'brand': 'Lenovo', 'model': '300w Gen 5'} for n in (5, 6)])
        action = self.env.ref('ems.action_equipment_configure').sudo()
        action.domain = str([('config_step', '!=', False), ('serial', 'like', 'EX0')])
        self._capture('/odoo/action-ems.action_equipment_configure', '.o_list_renderer', 'admin-equipment-configure.png', login=MANAGER,
                      wait_for='.o_data_row + .o_data_row')
        waiting |= self.env['ems.equipment'].search([('serial', 'in', ('EX0DLV01', 'EX0DLV02'))])
        self._capture_wizard('ems.equipment.address_wizard', "Assigna adreces", 'admin-equipment-addresses.png', "[name='line_ids'] .o_data_row", {
            'equipment_ids': waiting.ids, 'audience': 'student', 'first_lan': '192.0.2.40'})
        with_kea = self.laptops[:3]
        (with_kea[1] | with_kea[2])._ems_in_kea_file()
        with_kea[1].lan_ip = '192.0.2.61'
        self._capture_wizard('ems.equipment.kea_wizard', "Fitxer per a Kea", 'admin-equipment-kea.png', '.o_data_row', {
            'equipment_ids': (with_kea[0] | with_kea[1] | self.laptops[4]).ids})
        self._capture_wizard('ems.equipment.configured_wizard', "Ja està configurat", 'admin-equipment-configured.png',
                             '.o_data_row', {'equipment_ids': (prepared | self.spare_guest()).ids})
        wizard = self.env['ems.equipment.claim_wizard'].with_user(self.manager).create({'equipment_ids': self.laptops[3].ids})
        shown = self.env['ir.actions.act_window'].create({
            'name': 'Documents per a una reclamació', 'res_model': wizard._name, 'view_mode': 'form', 'target': 'new',
            'res_id': wizard.id})
        self._capture(f'/odoo/action-{shown.id}', '.modal-content', 'admin-equipment-claim.png', login=MANAGER,
                      wait_for=".modal .o_field_widget[name='equipment_ids']")

    def test_capture_external_screenshots(self):
        External = self.env['ems.equipment.external']
        External.search([]).unlink()
        self.laptops[4]._ems_retire('withdrawn', '2026-10-20')
        self.laptops[1].sace = '900000000099'
        External._ems_import('indic', [
            {'raw_serial': f'S{serial}', 'sace': f'90000000{n:04d}', 'model': '300w Gen 5', 'state': state}
            for n, (serial, state) in enumerate([('EX0MAV11', 'Actiu'), ('EX0MAV22', 'Actiu'), ('EX0TPB01', 'Actiu'),
                                                 ('EX0MAV33', 'Desaparegut'), ('EX0MAV44', 'Desaparegut'), ('EX0QQQ81', 'Actiu')])])
        External._ems_import('glpi', [
            {'raw_serial': 'EX0MAV11', 'last_seen': fields.Date.to_date('2026-12-09')},
            {'raw_serial': 'EX0MAV33', 'last_seen': fields.Date.to_date('2026-12-07')},
            {'raw_serial': 'EX0MAV44', 'last_seen': fields.Date.to_date('2026-12-03')},
            {'raw_serial': 'EX0RRR05', 'model': '300w Gen 5', 'last_seen': fields.Date.to_date('2026-12-08')}])
        self._capture('/odoo/action-ems.action_equipment_warning', '.o_list_renderer', 'admin-equipment-warnings.png', login=MANAGER,
                      wait_for='.o_list_renderer .o_data_row')
        columns = [(0, 0, {'position': n, 'name': name, 'target': target}) for n, (name, target) in enumerate([
            ('Codi SACE', 'sace'), ('Núm. sèrie', 'serial'), ('Model', 'model'), ('Tipus', 'type'), ('Estat', 'state'), ('Assignat a', False)])]
        shown = self.env['ir.actions.act_window'].create({
            'name': 'Compara amb INDIC o GLPI', 'res_model': 'ems.equipment.import_wizard', 'view_mode': 'form', 'target': 'new',
            'res_id': self.env['ems.equipment.import_wizard'].with_user(self.manager).create({'column_ids': columns}).id})
        self._capture(f'/odoo/action-{shown.id}', '.modal-content', 'admin-equipment-compare.png', login=MANAGER,
                      wait_for='.modal .o_data_row')

    def test_capture_password_screenshots(self):
        self._setup_loans()
        student, loan = self.students[1], self.delivered
        loan.sudo()._ems_ensure_password()
        loan.action_password_applied()
        loan._ems_passwords()
        self._capture(f'/odoo/action-ems.action_equipment_loan/{loan.id}', '.o_web_client', 'admin-equipment-password.png', login=MANAGER,
                      wait_for='.o_form_view .o_ems_actions_toggle', max_height=560,
                      run="""(async () => {
                          document.querySelector('.o_ems_actions_toggle').click();
                          await new Promise((done) => setTimeout(done, 500));
                          document.querySelector('.o_popover [name="action_show_password"], .dropdown-menu [name="action_show_password"]').click();
                      })()""", wait_after='.o_notification')
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': student.name, 'login': 'doc_shot_loan_password', 'password': 'doc_shot_loan_password', 'lang': 'ca_ES',
            'partner_id': student.id, 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self._capture('/my/portatil', '.o_ems_portal_laptop', 'portatil-contrasenya-portal.png', login='doc_shot_loan_password',
                      wait_for='.o_ems_laptop_show', run="document.querySelector('.o_ems_laptop_show').click()",
                      wait_after='.o_ems_laptop_password')
