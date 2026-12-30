# -*- coding: utf-8 -*-
"""Regenerates the screenshots of the department analyses' manual (issue #924).

Tagged '-standard' on purpose, see test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsDepartmentAnalysis' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots; copy them into docs/assets/department_chiefs/ afterwards.
"""
import random

from odoo.tests.common import HttpCase, tagged

from .common import (DocsScreenshotMixin, create_level_study, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id, previous_course)

TEXT = {
    '0221': "El RA3 (portàtils) ha costat més del previst: només hi ha sis equips per a tot el grup i cal fer torns. Els suspesos són d'alumnat que no ha lliurat les memòries de pràctiques. La resta avança segons el previst.",
    '0222': "Bons resultats en general. Els suspesos coincideixen amb l'alumnat que falta més a classe.",
    '0223': "És el mòdul amb més suspesos: costa la part de bases de dades ofimàtiques."}


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsDepartmentAnalysis(DocsScreenshotMixin, HttpCase):
    def test_capture_department_analysis(self):
        env = self.env
        mock_outgoing_email(self)
        rnd = random.Random(5)
        old = previous_course(env, env.company.current_course_id)
        chief = create_role_employee(self, create_role_user(self, 'department_chief', 'da_shot', name='Laia Exemple', lang='ca_ES'), name='Laia Exemple')
        teachers = [create_role_employee(self, create_role_user(self, 'teacher', f'da_t{i}', name=n), name=n)
                    for i, n in enumerate(('Marc Inventat', 'Núria Fictícia', 'Pol Mostra'))]
        department = env['hr.department'].create({'name': 'Informàtica (exemple)', 'manager_id': chief.id})
        level, study = create_level_study(self, 'XMP', level={'name': 'Nivell exemple'}, study={
            'code': 'XMPSTD', 'acronym': 'XMP', 'name': 'Sistemes microinformàtics (exemple)'})
        study.managing_department_id = department
        groups = env['ems.group'].create([{'course': 1, 'acronym': a, 'level_id': level.id, 'study_id': study.id, 'tutor_id': teachers[0].id} for a in 'AB'])
        subjects = env['ems.subject']
        for code, name in (('0221', "Muntatge i manteniment d'equips"), ('0222', 'Sistemes operatius monolloc'), ('0223', 'Aplicacions ofimàtiques')):
            subject = env['ems.subject'].create({'code': f'XMP{code}', 'acronym': f'MP {code}', 'name': name, 'study_ids': [(4, study.id)]})
            outcome = env['ems.outcome'].create({'code': f'XMP{code}_01RA', 'acronym': 'RA1', 'name': 'RA', 'subject_id': subject.id})
            env['ems.planning'].create({'study_id': study.id, 'subject_id': subject.id, 'internal_ponderation': 100.0, 'external_ponderation': 0.0,
                                        'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 100.0})]})
            subjects |= subject
        env['ems.teaching'].create([{'group_id': g.id, 'subject_id': m.id, 'teacher_id': teachers[k].id} for g in groups for k, m in enumerate(subjects)])
        for group in groups:
            students = env['res.partner'].create([{'name': f'Alumne {group.acronym}{i}', 'contact_type': 'student', 'student_id': next_student_id(),
                                                   'main_group_id': group.id} for i in range(18)])
            env['ems.enrollment'].create([{'student_id': s.id, 'group_id': group.id, 'subject_id': m.id} for s in students for m in subjects])
            for i in range(16):
                past = env['res.partner'].create({'name': f'Antic {group.acronym}{i}', 'contact_type': 'student', 'student_id': next_student_id()})
                env['ems.student.year_record'].create({'student_id': past.id, 'course_id': old.id, 'study_id': study.id, 'group_name': group.name,
                    'subject_record_ids': [(0, 0, {'subject_id': m.id, 'internal_grade': rnd.randint(3, 9)}) for m in subjects]})
        for number in ('1', '2'):
            sessions = env['ems.grade_subject'].create([{'group_id': g.id, 'subject_id': m.id, 'round': number, 'teacher_id': teachers[k].id}
                                                        for g in groups for k, m in enumerate(subjects)])
            sessions.fill_students()
            for session in sessions:
                for i, line in enumerate(session.grade_outcome_line_ids):
                    if not line.is_locked and i != 4:
                        line.write({'score': rnd.randint(3, 9), 'is_scored': True})
                session.grade_subject_line_ids[:1].write({'is_convalidated': True, 'convalidation_grade': 7})
                if session.subject_id == subjects[1]:
                    session.grade_subject_line_ids[1].with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
                session.write({'analysis_results': TEXT[session.subject_id.code[3:]], 'analysis_improvements': 'Més pràctiques guiades i repàs dels RA pendents.',
                               'analysis_planning': 'Es compleix la programació.'})
            sessions.evaluation_id.state = 'ready'
        found = env['ems.grade_department_analysis'].search([('study_id', '=', study.id)])
        first, second = found.filtered(lambda a: a.round == '1'), found.filtered(lambda a: a.round == '2')
        first.write({'results_analysis': "Resultats semblants als del curs anterior.", 'improvement_proposals': "Coordinar les pràctiques dels dos grups."})
        second.write({'results_analysis': "Millora general respecte de la 1a avaluació. Aplicacions ofimàtiques continua sent el mòdul amb més suspesos."})
        view, ready = '/odoo/action-ems.action_grade_department_analysis', '.o_ems_department_analysis tfoot'
        self._capture(f'{view}/{second.id}', '.o_form_sheet_bg', 'evaluation-results-02-form.png', login='da_shot', wait_for=ready,
                      run=["document.querySelector('[data-unfold]').click()"], wait_after=['.o_ems_department_analysis tr:not(.d-none) .o_ems_teacher_texts'])
        self._capture(view, '.o_content', 'evaluation-results-01-list.png', login='da_shot', wait_for='.o_group_header', max_height=420,
                      run=["document.querySelector('.o_group_header .o_group_name').click()",
                           "document.querySelectorAll('.o_group_header .o_group_name')[1].click()",
                           "[...document.querySelectorAll('.o_group_header .o_group_name')].at(-1).click()"],
                      wait_after=['.o_group_header ~ .o_group_header', '.o_data_row', '.o_data_row'])
