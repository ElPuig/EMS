# -*- coding: utf-8 -*-
"""Regenerates the screenshots of a former student's access to their grades (issue #1102): the page, for
the families' manual, and the portal access wizard, for the secretary's office.

Same contract as tests/test_docs_screenshots.py - read its module docstring first. Run it with:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable \
        --test-tags='*/ems:TestDocsScreenshotsFormerStudent' --stop-after-init -c /etc/odoo/odoo.conf"

and copy the PNGs from /tmp/ems_doc_screenshots into docs/assets/families/ and docs/assets/secretary/."""
from datetime import date
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_level_study_group, create_role_employee, create_role_user, \
    mock_outgoing_email, next_student_id


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsFormerStudent(DocsScreenshotMixin, HttpCase):
    allow_end_on_form = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
        cls.env.company.current_course_id = cls.env['ems.course'].search([('start', '=', 2026)], limit=1) \
            or cls.env['ems.course'].create({'start': 2026, 'end': 2027})
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'DOCF', study={'code': 'DOCFSMX', 'acronym': 'SMX', 'name': 'Sistemes microinformàtics i xarxes'},
            group={'name': 'SMX1Z'})
        secretary = create_role_user(cls, 'secretary', 'doc_shot_former_secretary', lang='ca_ES', name='Secretaria')
        create_role_employee(cls, secretary, employee_type='asp', name='0000 Secretaria')
        Partner = cls.env['res.partner']
        cls.student = Partner.create({
            'name': 'Mireia Exemple Ventura', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'email': 'mireia.exemple@example.com', 'lang': 'ca_ES',
            'birth_date': date.today() - relativedelta(years=17)})
        family = Partner.create({
            'name': 'Marc Exemple Vidal', 'contact_type': 'family', 'email': 'marc.exemple@example.com', 'lang': 'ca_ES'})
        cls.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': cls.env.ref('ems.relation_type_father').id,
            'right_partner_id': cls.student.id})
        subjects = [cls._subject(*values) for values in (
            ('DOCF1', 'Muntatge i manteniment d\'equips', 2), ('DOCF2', 'Xarxes locals', 3),
            ('DOCF3', 'Aplicacions ofimàtiques', 3))]
        cls._round(subjects, '1', [[7], [4], [6, 8]])
        cls._round(subjects, '2', [[7, 8], [6, 5], [6, 8, 9]])
        cls.student._ems_register_exit('withdrawal', date.today(), 'Canvi de domicili')
        user = cls.student.with_context(active_test=False).user_ids
        user.write({'password': user.login})

    @classmethod
    def _subject(cls, code, name, outcomes):
        subject = cls.env['ems.subject'].create({
            'code': code, 'acronym': code, 'name': name, 'study_ids': [(4, cls.study.id)]})
        outcomes = cls.env['ems.outcome'].create([{
            'code': f'{code}_0{number}RA', 'acronym': f'RA{number}', 'name': f'Resultat {number}',
            'subject_id': subject.id} for number in range(1, outcomes + 1)])
        cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': subject.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [(0, 0, {
                'outcome_id': outcome.id, 'ponderation': 100.0 / len(outcomes)}) for outcome in outcomes]})
        cls.env['ems.enrollment'].create({
            'student_id': cls.student.id, 'group_id': cls.group.id, 'subject_id': subject.id})
        return subject

    @classmethod
    def _round(cls, subjects, round_key, scores):
        for subject, subject_scores in zip(subjects, scores):
            session = cls.env['ems.grade_subject'].create({
                'group_id': cls.group.id, 'subject_id': subject.id, 'round': round_key})
            session.fill_students()
            lines = session.grade_outcome_line_ids.sorted(lambda line: line.outcome_id.code)
            for line, score in zip(lines, subject_scores):
                if not (line.is_scored and line.score == score):
                    line.write({'score': score, 'is_scored': True})
            session.evaluation_id.state = 'final'

    def test_capture_page(self):
        # The test client signs in as an external API does, which these accounts are refused.
        self.startPatcher(patch.object(type(self.env['res.users']), '_ems_rpc_refused', return_value=False))
        self._capture('/my', '#wrapwrap', 'antic-alumnat-notes.png', login=self.student.email,
                      wait_for='#former_grades_content', max_height=1100, viewport_width=1200)

    def test_capture_access_wizard(self):
        self._capture(
            f'/odoo/action-ems.action_student_form/{self.student.id}', '.modal-content',
            'antic-alumnat-acces.png', login='doc_shot_former_secretary', wait_for='.o_form_view',
            click=['.o_form_statusbar .o_ems_actions_toggle', ".o_ems_actions_menu button[name='action_portal_access_bulk']"],
            wait_after=[".o_ems_actions_menu button[name='action_portal_access_bulk']", '.modal-content .o_data_row'])
