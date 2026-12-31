"""Screenshots of the evaluation board minute's manual (tutors/board-minute.md, issues #880 and
#881), with invented people and data.

Run with the raw tag (a '-standard' class does not match the bare class-name shorthand):
odoo -d ems --test-enable --test-tags='*/ems:TestDocsScreenshotsBoardMinute' --stop-after-init
PNGs land in /tmp/ems_doc_screenshots (EMS_SCREENSHOT_DIR); copy them into docs/assets/tutors/.
"""

from odoo.tests.common import HttpCase, tagged

from .common import (as_modify_evaluation, DocsScreenshotMixin, create_head_of_studies_branch, create_level_study, create_role_employee,
                     create_role_user, mock_outgoing_email, next_student_id,
                     write_grade_analysis)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsBoardMinute(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.tutor_user = create_role_user(cls, 'tutor', 'doc_shot_board_tutor', lang='ca_ES', tz='Europe/Madrid',
                                          name='Tutora Exemple')
        cls.tutor = create_role_employee(cls, cls.tutor_user, name='0000 Tutora Exemple')
        create_head_of_studies_branch(cls, 'DOCBRD', cls.tutor)
        cls.level, cls.study = create_level_study(cls, 'DOCBRD', level={'name': 'Formació professional (exemple)'}, study={
            'code': 'DOCBRD01', 'acronym': 'DAMX', 'name': "Desenvolupament d'aplicacions (exemple)"})
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id, 'tutor_id': cls.tutor.id})
        # A 2nd year exists: the 1st year's students promote instead of graduating.
        cls.env['ems.group'].create({'course': 2, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id})
        cls.subjects = cls.env['ems.subject'].create([
            {'code': 'DOCBRDS%d' % n, 'acronym': acronym, 'name': name, 'study_ids': [(4, cls.study.id)], 'internal_hours': 99}
            for n, (acronym, name) in enumerate([('BD', 'Bases de dades'), ('PR', 'Programació'), ('SI', 'Sistemes informàtics')])])
        for subject in cls.subjects:
            outcomes = cls.env['ems.outcome'].create([{
                'code': '%s_%02dRA' % (subject.code, n), 'acronym': 'RA%d' % n, 'name': "Resultat d'aprenentatge %d" % n,
                'subject_id': subject.id} for n in (1, 2, 3)])
            cls.env['ems.planning'].create({
                'study_id': cls.study.id, 'subject_id': subject.id, 'internal_ponderation': 100.0, 'external_ponderation': 0.0,
                'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 100.0 / 3}) for outcome in outcomes]})
        names = [('Anna', 'Exemple Puig'), ('Biel', 'Exemple Soler'), ('Clara', 'Exemple Vidal'), ('Dani', 'Exemple Roca')]
        cls.students = cls.env['res.partner'].create([{
            'name': f'{first} {last}', 'firstname': first, 'lastname': last, 'contact_type': 'student',
            'student_id': next_student_id(), 'birth_date': '2005-03-01', 'main_group_id': cls.group.id,
            'email': f'{first.lower()}.exemple@example.com'} for first, last in names])
        cls.env['ems.enrollment'].create([{'student_id': student.id, 'group_id': cls.group.id, 'subject_id': subject.id}
                                          for student in cls.students for subject in cls.subjects])

    def _round(self, grade_round, scores):
        """Sessions of a round, graded from `scores` ({student index: [9 scores, 3 per module]}), moved to
        the board by the Head of Studies: EMS creates its minute."""
        sessions = self.env['ems.grade_subject']
        for subject in self.subjects:
            session = sessions.create({'group_id': self.group.id, 'subject_id': subject.id, 'round': grade_round,
                                       'teacher_id': self.tutor.id})
            session.fill_students()
            sessions |= session
        for index, student in enumerate(self.students):
            for line in sessions.grade_outcome_line_ids.filtered(lambda line: line.student_id == student):
                position = self.subjects.ids.index(line.grade_subject_id.subject_id.id) * 3 + int(line.outcome_id.acronym[2]) - 1
                if not line.is_locked:
                    line.write({'score': scores[index][position], 'is_scored': True})
        write_grade_analysis(sessions)
        as_modify_evaluation(sessions.evaluation_id, self.head_of_studies).write({'state': 'board'})
        return self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', grade_round)])

    # The form scrolls inside its own container: a block below the first screen comes out blank
    # unless it is brought to the top first (as in test_docs_screenshots_minutes).
    SHOW_STUDENTS = ("(function () { var c = document.querySelector('.o-mail-Form-chatter'); if (c) { c.style.display = 'none'; } })();"
                     "document.querySelector(\"div[name='block_board_students']\").scrollIntoView({block: 'start'})")

    def _line(self, minute, index):
        return minute.board_student_ids.filtered(lambda line: line.student_id == self.students[index])

    def test_capture_board_minute(self):
        # Two students gone before the evaluation and one whose withdrawal is being processed (issue #1026).
        for name, reason in (('Emma Exemple Mas', 'Canvi de centre'), ('Ferran Exemple Riu', False)):
            self.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group.id,
            })._ems_register_exit('withdrawal', self.env['ems.datetime_utils'].get_local_today(), reason)
        self.students[2].write({'withdrawal_expected': True, 'withdrawal_expected_note': 'Ha trobat feina'})
        # 2nd evaluation: the forecasts, a student who works and one who is leaving.
        minute = self._round('2', {
            0: [7, 6, 8, 6, 7, 5, 8, 7, 6], 1: [4, 5, 3, 6, 4, 5, 7, 6, 5],
            2: [3, 2, 4, 4, 3, 5, 6, 4, 3], 3: [6, 7, 5, 8, 6, 7, 5, 6, 7]})
        minute.board_difficulty_ids.filtered(lambda line: line.area == 'a').write({'diagnosis': 'fair', 'priority': 'high'})
        minute.board_difficulty_ids.filtered(lambda line: line.area == 'c').write({'diagnosis': 'poor', 'priority': 'medium'})
        values = [
            {'decision': 'next_course', 'comments': 'Molt constant.', 'family_comment': 'Bon trimestre, continua així.'},
            {'decision': 'repeat_risk', 'works': True, 'comments': 'Treballa a la tarda: costa seguir el ritme.',
             'family_comment': "Cal reforçar Bases de dades i Programació."},
            {'decision': 'repeat_risk', 'dropout': True, 'comments': "Ha comunicat que deixarà el cicle."},
            {'decision': 'next_course', 'family_comment': 'Bona evolució.'},
        ]
        for index, vals in enumerate(values):
            self._line(minute, index).write(vals)
        url = '/odoo/action-ems.action_minute/%d' % minute.id
        self._capture(url, "div[name='block_board_difficulties']", 'acta-junta-01-dificultats.png',
                      login='doc_shot_board_tutor', wait_for="div[name='block_board_difficulties'] .o_data_row")
        self._capture(url, "div[name='block_board_students']", 'acta-junta-02-alumnes.png',
                      login='doc_shot_board_tutor', wait_for="div[name='block_board_students'] .o_data_row",
                      run=self.SHOW_STUDENTS, wait_after="div[name='block_board_students']",
                      viewport_width=1440, beyond_viewport=False)
        self._capture(url, "div[name='block_board_statistics']", 'acta-junta-06-estadistiques.png',
                      login='doc_shot_board_tutor', wait_for="div[name='board_withdrawals']",
                      run=self.SHOW_STUDENTS.replace('block_board_students', 'block_board_statistics'),
                      wait_after="div[name='block_board_statistics']", viewport_width=1440, beyond_viewport=False)
        # 3rd evaluation: EMS proposes "Promotes" to whoever passed everything; the tutor sets
        # "Repeats" for one who did not, and both get the enrollment proposal button.
        minute = self._round('3', {
            0: [7, 6, 8, 6, 7, 5, 8, 7, 6], 1: [5, 5, 6, 6, 5, 5, 7, 6, 5],
            2: [3, 2, 4, 4, 3, 5, 6, 4, 3], 3: [6, 7, 5, 8, 6, 7, 5, 6, 3]})
        self._line(minute, 2).write({'decision': 'repeat', 'dropout': True})
        self._capture('/odoo/action-ems.action_minute/%d' % minute.id, "div[name='block_board_students']",
                      'acta-junta-03-decisions.png', login='doc_shot_board_tutor',
                      wait_for="div[name='block_board_students'] button[name='action_board_enrollment_proposal']",
                      run=self.SHOW_STUDENTS, wait_after="div[name='block_board_students']",
                      viewport_width=1440, beyond_viewport=False)
        # Issue #917: the subjects' analyses in the minute, one of them still missing.
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '3')])
        sessions = self.env['ems.grade_subject'].search([('group_id', '=', self.group.id), ('round', '=', '3')])
        texts = {'analysis_results': 'Bons resultats en conjunt.', 'analysis_improvements': 'Més pràctiques guiades.',
                 'analysis_planning': "S'han fet tots els RA previstos.", 'analysis_harmonization': False}
        sessions.write(texts)
        sessions[0].analysis_planning = False
        self._capture('/odoo/action-ems.action_minute/%d' % minute.id, "div[name='block_board_analysis']", 'acta-junta-04-analisis.png',
                      login='doc_shot_board_tutor', wait_for="div[name='block_board_analysis'] .o_data_row",
                      run=self.SHOW_STUDENTS.replace('block_board_students', 'block_board_analysis'),
                      wait_after="div[name='block_board_analysis']", viewport_width=1440, beyond_viewport=False)
        # Issue #959: the tutor clicks the pending subject's line and writes its analysis. Nothing is
        # written in a board before its session is started (issue #951), whatever time it is now.
        minute.with_user(self.tutor_user).action_board_start_session()
        open_pending = ("Array.from(document.querySelectorAll(\"div[name='block_board_analysis'] td[name='subject_id']\"))"
                        ".find((cell) => cell.textContent.includes('Bases de dades')).click()")
        self._capture('/odoo/action-ems.action_minute/%d' % minute.id, '.modal-content', 'acta-junta-05-analisi-dialeg.png',
                      login='doc_shot_board_tutor', wait_for="div[name='block_board_analysis'] .o_data_row",
                      run=open_pending, wait_after=".modal [name='analysis_results'] textarea")
        # The analyses kept from past courses, as the quality committee reads them.
        sessions._ems_archive_analysis(self.env.company.current_course_id)
        action = self.env.ref('ems.action_grade_analysis_record')
        action.write({'context': '{}', 'domain': str([('group_id', '=', self.group.id)])})
        create_role_user(self, 'quality', 'doc_shot_quality', lang='ca_ES', name='Qualitat Exemple')
        self._capture('/odoo/action-ems.action_grade_analysis_record', '.o_content', 'evaluation-analyses-01.png',
                      login='doc_shot_quality', wait_for='.o_data_row', max_height=260)
