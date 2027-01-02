from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.ems.models.grades.grade_evaluation_wizard import _usage_lines
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import Form, TransactionCase

from .common import write_grade_analysis, create_head_of_studies_branch, create_level_study, create_role_employee, create_role_user, mock_outgoing_email, next_student_id, start_board

# A claims period still ahead: publishing refuses an ended one (issue #916).
NOW = datetime.now().replace(microsecond=0)
CLAIMS = {'claim_date_from': NOW + timedelta(days=30), 'claim_date_to': NOW + timedelta(days=35)}


class TestGradeSubject(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Users / employees
        cls.teacher_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Teacher (Grade)',
            'login': 'test_teacher_for_grade',
            'groups_id': [(4, cls.env.ref('base.group_user').id), (4, cls.env.ref('ems.group_teacher').id)],
        })
        cls.teacher_employee = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Grade) Employee',
            'user_id': cls.teacher_user.id,
            'employee_type': 'teacher',
        })
        cls.secretary_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Secretary (Grade)',
            'login': 'test_secretary_for_grade',
            'groups_id': [(4, cls.env.ref('base.group_user').id), (4, cls.env.ref('ems.group_secretary').id)],
        })

        # Curriculum
        cls.level, cls.study = create_level_study(cls, 'TGL', level={'name': 'Test Grade Level'}, study={
            'code': 'TGSTD1', 'acronym': 'TGS', 'name': 'Test Grade Study',
        })
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TGSUB1',
            'acronym': 'TGSU',
            'name': 'Test Grade Subject',
            'study_ids': [(4, cls.study.id)],
        })
        cls.outcome1 = cls.env['ems.outcome'].create({
            'code': 'TGSUB1_01RA', 'acronym': 'RA1', 'name': 'Outcome 1', 'subject_id': cls.subject.id,
        })
        cls.outcome2 = cls.env['ems.outcome'].create({
            'code': 'TGSUB1_02RA', 'acronym': 'RA2', 'name': 'Outcome 2', 'subject_id': cls.subject.id,
        })

        # Planning: 60 / 40, internal 90 / external 10
        cls.planning = cls.env['ems.planning'].create({
            'study_id': cls.study.id,
            'subject_id': cls.subject.id,
            'internal_ponderation': 90.0,
            'external_ponderation': 10.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': cls.outcome1.id, 'ponderation': 60.0}),
                (0, 0, {'outcome_id': cls.outcome2.id, 'ponderation': 40.0}),
            ],
        })

        # Group + students + enrollment
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id,
        })
        cls.student1 = cls.env['res.partner'].create({'name': 'Student One', 'contact_type': 'student', 'student_id': next_student_id()})
        cls.student2 = cls.env['res.partner'].create({'name': 'Student Two', 'contact_type': 'student', 'student_id': next_student_id()})
        for student in (cls.student1, cls.student2):
            cls.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id,
            })

    def _make_teacher(self, login, name):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': name,
            'login': login,
            'groups_id': [(4, self.env.ref('base.group_user').id), (4, self.env.ref('ems.group_teacher').id)],
        })
        employee = self.env['hr.employee'].create({
            'name': name + ' Employee', 'user_id': user.id, 'employee_type': 'teacher',
        })
        return user, employee

    def _new_session(self, grade_round="1", user=None, teacher=None, subject=None):
        model = self.env['ems.grade_subject']
        if user:
            model = model.with_user(user)
        return model.create({
            'group_id': self.group.id,
            'subject_id': (subject or self.subject).id,
            'round': grade_round,
            'teacher_id': (teacher or self.teacher_employee).id,
        })

    def test_create_valid(self):
        session = self._new_session()
        self.assertTrue(session.id)
        self.assertEqual(session.planning_id, self.planning)
        self.assertTrue(session.has_planning)

    def test_required_fields(self):
        with self.assertRaises(Exception):
            self.env['ems.grade_subject'].create({'subject_id': self.subject.id, 'teacher_id': self.teacher_employee.id})

    def test_display_name(self):
        session = self._new_session()
        self.assertEqual(session.display_name, "%s %s (1a)" % (self.group.name, self.subject.display_name))

    def test_unique_group_subject_round(self):
        self._new_session(grade_round="1")
        with self.assertRaises(Exception):
            self._new_session(grade_round="1")

    def test_fill_students_generates_lines(self):
        session = self._new_session()
        session.fill_students()
        # 2 students x 2 outcomes = 4 outcome lines; 2 subject lines
        self.assertEqual(len(session.grade_outcome_line_ids), 4)
        self.assertEqual(len(session.grade_subject_line_ids), 2)
        self.assertEqual(session.grade_outcome_line_ids.mapped('ponderation'), [60.0, 40.0, 60.0, 40.0])

    def test_passed_outcome_is_locked_in_later_round(self):
        # Student1 passes outcome1 (>= 5) in round 1; fails outcome2.
        session1 = self._new_session(grade_round="1")
        session1.fill_students()
        lines1 = session1.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines1.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 7, 'is_scored': True})
        lines1.filtered(lambda line: line.outcome_id == self.outcome2).write({'score': 3, 'is_scored': True})

        # Round 2: the passed outcome is locked and carried over; the failed one is carried over too (with
        # its previous score) but stays open and editable.
        session2 = self._new_session(grade_round="2")
        session2.fill_students()
        lines2 = session2.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        locked = lines2.filtered(lambda line: line.outcome_id == self.outcome1)
        reopen = lines2.filtered(lambda line: line.outcome_id == self.outcome2)
        self.assertTrue(locked.is_locked)
        self.assertEqual(locked.score, 7)
        self.assertTrue(locked.is_scored)
        self.assertFalse(reopen.is_locked)
        self.assertTrue(reopen.is_scored)
        self.assertEqual(reopen.score, 3)

    def test_locked_outcome_cannot_be_rewritten(self):
        session1 = self._new_session(grade_round="1")
        session1.fill_students()
        session1.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        ).write({'score': 8, 'is_scored': True})

        session2 = self._new_session(grade_round="2")
        session2.fill_students()
        locked = session2.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        )
        with self.assertRaises(UserError):
            locked.write({'score': 4, 'is_scored': True})

    def test_apply_grade_changes_batches_writes(self):
        # The tutor view's batch entry point writes several outcome and subject lines in one call and
        # recomputes the subject grades.
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        line1 = lines.filtered(lambda line: line.outcome_id == self.outcome1)
        line2 = lines.filtered(lambda line: line.outcome_id == self.outcome2)
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.env['ems.grade_subject'].apply_grade_changes(
            {str(line1.id): {'score': 8, 'is_scored': True}, str(line2.id): {'score': 6, 'is_scored': True}},
            {str(subject_line.id): {'external_score': 7, 'external_is_scored': True}},
        )
        self.assertEqual(line1.score, 8)
        self.assertEqual(line2.score, 6)
        self.assertEqual(subject_line.external_score, 7)
        # (8*60 + 6*40) / 100 = 7.2 -> 7 internal, complete evaluation.
        self.assertEqual(subject_line.internal_score, 7)
        self.assertTrue(subject_line.internal_is_complete)

    def test_apply_grade_changes_writes_equal_values_together(self):
        # A whole grid is saved at once: lines receiving the same values are written in one go
        # (one write per line took seconds for a session), and each line still gets its own.
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids
        scores = {line.id: 8 if line.outcome_id == self.outcome1 else 3 for line in lines}
        original = type(lines).write
        writes = []

        def spy(records, vals):
            writes.append(len(records))
            return original(records, vals)

        with patch.object(type(lines), 'write', spy):
            self.env['ems.grade_subject'].apply_grade_changes(
                {str(line_id): {'score': score, 'is_scored': True} for line_id, score in scores.items()}, {})
        self.assertEqual({line.id: line.score for line in lines}, scores)
        self.assertEqual(sorted(writes), sorted([len(lines.filtered(lambda line: line.outcome_id == outcome))
                                                 for outcome in (self.outcome1, self.outcome2)]))

    def test_apply_grade_changes_enforces_lock(self):
        session1 = self._new_session(grade_round="1")
        session1.fill_students()
        session1.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        ).write({'score': 8, 'is_scored': True})
        session2 = self._new_session(grade_round="2")
        session2.fill_students()
        locked = session2.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        )
        # The batch method still goes through the line write(), so a locked outcome is rejected.
        with self.assertRaises(UserError):
            self.env['ems.grade_subject'].apply_grade_changes(
                {str(locked.id): {'score': 3, 'is_scored': True}}, {},
            )

    def test_failed_outcome_carried_over_but_editable(self):
        # A failed outcome (< 5) does not lock the next round: its previous score is carried over as a
        # starting point, but it can still be re-evaluated.
        session1 = self._new_session(grade_round="1")
        session1.fill_students()
        session1.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        ).write({'score': 4, 'is_scored': True})

        session2 = self._new_session(grade_round="2")
        session2.fill_students()
        reopen = session2.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1
        )
        self.assertFalse(reopen.is_locked)
        self.assertTrue(reopen.is_scored)
        self.assertEqual(reopen.score, 4)  # carried over from round 1
        reopen.write({'score': 6, 'is_scored': True})  # must not raise
        self.assertEqual(reopen.score, 6)

    def test_internal_score_weighted_average(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 8, 'is_scored': True})
        lines.filtered(lambda line: line.outcome_id == self.outcome2).write({'score': 6, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        # (8*60 + 6*40) / 100 = 7.2, rounded to a whole number -> 7.
        self.assertEqual(subject_line.internal_score, 7)
        self.assertTrue(subject_line.internal_is_scored)
        # The planning has a 10% external weight not yet informed -> no computed grade.
        self.assertFalse(subject_line.computed_is_scored)

    def test_missing_score_is_renormalized(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        # Only outcome1 informed: the internal grade is the renormalized average over the evaluated
        # outcomes (8*60 / 60 = 8), a provisional grade; the pending outcome is left out, not counted as 0.
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 8, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertEqual(subject_line.internal_score, 8)
        self.assertTrue(subject_line.internal_is_scored)
        # But the evaluation is incomplete (outcome2 still pending).
        self.assertFalse(subject_line.internal_is_complete)

    def test_internal_complete_when_all_scored(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 8, 'is_scored': True})  # both outcomes evaluated
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertTrue(subject_line.internal_is_complete)

    def test_missing_score_provisional_computed(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        # outcome1 passed (10), outcome2 pending, external passed (10): the provisional internal is the
        # renormalized 10, so the provisional computed grade is 10 - but the evaluation is not complete.
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 10, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        subject_line.write({'external_score': 10, 'external_is_scored': True})
        self.assertTrue(subject_line.computed_is_scored)
        self.assertEqual(subject_line.computed_score, 10)
        self.assertFalse(subject_line.internal_is_complete)

    def test_no_final_while_incomplete(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        # Only outcome1 scored; outcome2 pending -> internal incomplete.
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 8, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        subject_line.write({'external_score': 8, 'external_is_scored': True})
        # A provisional computed grade exists, but the evaluation is incomplete -> no final (stays pending).
        self.assertTrue(subject_line.computed_is_scored)
        self.assertFalse(subject_line.internal_is_complete)
        self.assertFalse(subject_line.has_final)
        # Completing the remaining outcome brings the final in.
        lines.filtered(lambda line: line.outcome_id == self.outcome2).write({'score': 6, 'is_scored': True})
        self.assertTrue(subject_line.internal_is_complete)
        self.assertTrue(subject_line.has_final)

    def test_failed_outcome_caps_internal(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        # (8*60 + 3*40) / 100 = 6.0, but outcome2 is failed (< 5) -> internal capped at 4.
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 8, 'is_scored': True})
        lines.filtered(lambda line: line.outcome_id == self.outcome2).write({'score': 3, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertEqual(subject_line.internal_score, 4.0)

    def test_external_score_in_computed(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 8, 'is_scored': True})  # both outcomes -> internal 8
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        # Until the external grade is informed there is no computed (nor final) grade.
        self.assertFalse(subject_line.computed_is_scored)
        self.assertFalse(subject_line.has_final)
        # An informed external 0 is different from empty; but a failed external part caps computed at 4.
        subject_line.write({'external_score': 0, 'external_is_scored': True})
        self.assertTrue(subject_line.computed_is_scored)
        self.assertEqual(subject_line.computed_score, 4)
        # A passing external grade lifts the cap: 8*0.9 + 10*0.1 = 8.2 -> 8.
        subject_line.write({'external_score': 10, 'external_is_scored': True})
        self.assertEqual(subject_line.computed_score, 8)

    def test_failed_part_caps_computed(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 8, 'is_scored': True})  # internal passed (8)
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        # External failed (< 5): even though 8*0.9 + 3*0.1 = 7.5, the subject cannot be passed -> cap 4.
        subject_line.write({'external_score': 3, 'external_is_scored': True})
        self.assertEqual(subject_line.computed_score, 4)
        # Passing both parts lifts the cap: 8*0.9 + 6*0.1 = 8.4 -> 8.
        subject_line.write({'external_score': 6, 'external_is_scored': True})
        self.assertEqual(subject_line.computed_score, 8)

    def test_no_final_without_both_components(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 8, 'is_scored': True})  # internal informed, external not
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertTrue(subject_line.internal_is_scored)
        self.assertFalse(subject_line.external_is_scored)
        # No external grade (10% weight) -> no final grade.
        self.assertFalse(subject_line.has_final)
        # Overriding the internal grade does not bypass the missing external -> still no final.
        subject_line.write({'is_overridden': True, 'internal_score': 9})
        self.assertFalse(subject_line.has_final)
        # Informing the external grade brings the final in.
        subject_line.write({'external_score': 6, 'external_is_scored': True})
        self.assertTrue(subject_line.has_final)

    def test_internal_default_and_override(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 7, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertFalse(subject_line.is_overridden)
        # Internal computed from the outcomes: (7*60 + 7*40) / 100 = 7.
        self.assertEqual(subject_line.internal_score, 7)
        # Overriding is an explicit flag on the internal grade: mark it and set a manual value; it persists.
        subject_line.write({'is_overridden': True, 'internal_score': 9})
        self.assertEqual(subject_line.internal_score, 9)
        # Clearing the override reverts the internal grade to the computed one.
        subject_line.is_overridden = False
        self.assertEqual(subject_line.internal_score, 7)

    def test_score_out_of_range(self):
        session = self._new_session()
        session.fill_students()
        with self.assertRaises(ValidationError):
            session.grade_outcome_line_ids[0].write({'score': 11})

    def test_no_planning_does_not_break(self):
        other_subject = self.env['ems.subject'].create({
            'code': 'TGSUB2', 'acronym': 'TGS2', 'name': 'No Planning Subject', 'study_ids': [(4, self.study.id)],
        })
        self.env['ems.enrollment'].create({
            'student_id': self.student1.id, 'group_id': self.group.id, 'subject_id': other_subject.id,
        })
        session = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': other_subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id,
        })
        self.assertFalse(session.has_planning)
        session.fill_students()  # must not raise

    def test_planning_id_picks_the_current_course_not_a_different_ones(self):
        # Issue #503 regression: a different course's planning for the SAME study+subject, with
        # different ponderations, must never be picked up by a live grade session (which only
        # ever targets the current course).
        other_course = self.env['ems.course'].create({'start': 2090, 'end': 2091})
        self.env['ems.planning'].create({
            'study_id': self.study.id, 'subject_id': self.subject.id, 'course_id': other_course.id,
            'internal_ponderation': 50.0, 'external_ponderation': 50.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': self.outcome1.id, 'ponderation': 100.0})],
        })
        session = self._new_session()
        self.assertEqual(session.planning_id, self.planning)
        self.assertEqual(session.planning_id.internal_ponderation, 90.0)

    def test_planning_change_updates_the_sessions_not_yet_published(self):
        """Issue #926: new weights reach the grades of the evaluations still open, in the board or
        ready to publish; a published or finalised one keeps what the student has already seen."""
        sessions = {state: self._new_session(grade_round=grade_round) for state, grade_round in
                    (('open', '1'), ('board', '2'), ('ready', '3'), ('published', '4'))}
        # Latest round first: an outcome passed in an earlier one is locked in the later ones.
        for state, session in reversed(sessions.items()):
            session.fill_students()
            lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
            for outcome, score in ((self.outcome1, 8), (self.outcome2, 6)):
                lines.filtered(lambda line: line.outcome_id == outcome).write({'score': score, 'is_scored': True})
            session.grade_subject_line_ids.write({'external_score': 10, 'external_is_scored': True})
            session.evaluation_id.state = state

        def grades(session):
            line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
            weights = session.grade_outcome_line_ids.filtered(
                lambda line: line.student_id == self.student1).sorted(lambda line: line.outcome_id.acronym)
            return weights.mapped('ponderation'), line.internal_score, line.final_score

        self.assertEqual(grades(sessions['open']), ([60.0, 40.0], 7, 7))
        po1, po2 = self.planning.planning_outcome_ids.sorted(lambda po: po.outcome_id.acronym)
        self.planning.write({
            'internal_ponderation': 50.0, 'external_ponderation': 50.0,
            'planning_outcome_ids': [(1, po1.id, {'ponderation': 0.0}), (1, po2.id, {'ponderation': 100.0})],
        })
        for state in ('open', 'board', 'ready'):
            self.assertEqual(grades(sessions[state]), ([0.0, 100.0], 6, 8), state)
        self.assertEqual(grades(sessions['published']), ([60.0, 40.0], 7, 7))
        # Going back from published brings the weights up to date.
        sessions['published'].evaluation_id.state = 'ready'
        self.assertEqual(grades(sessions['published']), ([0.0, 100.0], 6, 8))

    def test_planning_created_after_the_sessions_reaches_them(self):
        """Issue #995: a planning made after the evaluation was created is picked up by the sessions
        not yet published, with its weights; a published one keeps the (empty) state it was published in."""
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB2', 'acronym': 'TGS2', 'name': 'Late planning subject', 'study_ids': [(4, self.study.id)]})
        outcomes = self.env['ems.outcome'].create([
            {'code': f'TGSUB2_0{number}RA', 'acronym': f'RA{number}', 'name': f'Outcome {number}', 'subject_id': subject.id}
            for number in (1, 2)])
        for student in (self.student1, self.student2):
            self.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        sessions = {state: self._new_session(grade_round=grade_round, subject=subject) for state, grade_round in
                    (('open', '1'), ('board', '2'), ('published', '3'))}
        for state, session in reversed(sessions.items()):
            session.fill_students()
            session.evaluation_id.state = state
            self.assertFalse(session.has_planning, state)
            self.assertEqual(set(session.grade_outcome_line_ids.mapped('ponderation')), {0.0}, state)

        # Made by a Head of Studies, who cannot read or write the sessions of every group by right.
        head_of_studies = create_role_user(self, 'head_of_studies', 'hos_late_planning')
        planning = self.env['ems.planning'].with_user(head_of_studies).create({
            'study_id': self.study.id, 'subject_id': subject.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': outcomes[0].id, 'ponderation': 30.0}),
                (0, 0, {'outcome_id': outcomes[1].id, 'ponderation': 70.0}),
            ],
        })
        for state in ('open', 'board'):
            session = sessions[state]
            self.assertEqual(session.planning_id, planning, state)
            self.assertTrue(session.has_planning, state)
            self.assertEqual(sorted(set(session.grade_outcome_line_ids.mapped('ponderation'))), [30.0, 70.0], state)
            self.assertEqual(set(session.grade_subject_line_ids.mapped('internal_ponderation')), {100.0}, state)
        self.assertFalse(sessions['published'].has_planning)
        self.assertEqual(set(sessions['published'].grade_outcome_line_ids.mapped('ponderation')), {0.0})

    def _bare_subject_sessions(self, code):
        """A subject with no outcome yet, its students enrolled, and a session per state built before
        any outcome or planning exists (issue #997)."""
        subject = self.env['ems.subject'].create({
            'code': code, 'acronym': code, 'name': f'Bare subject {code}', 'study_ids': [(4, self.study.id)]})
        for student in (self.student1, self.student2):
            self.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        sessions = {state: self._new_session(grade_round=grade_round, subject=subject) for state, grade_round in
                    (('open', '1'), ('board', '2'), ('published', '3'))}
        for state, session in reversed(sessions.items()):
            session.fill_students()
            session.evaluation_id.state = state
            self.assertEqual(len(session.grade_subject_line_ids), 2, state)
            self.assertFalse(session.grade_outcome_line_ids, state)
        return subject, sessions

    def test_outcomes_and_planning_created_after_the_sessions_give_them_their_lines(self):
        """Issue #997: the grid of a session built before its subject had outcomes stays blank unless the
        outcome lines are added when the outcomes and the planning are made, as the teaching team does
        it: outcomes first, then the planning. A published session keeps what it was published with."""
        subject, sessions = self._bare_subject_sessions('TGSUB3')
        outcomes = self.env['ems.outcome'].create([
            {'code': f'TGSUB3_0{number}RA', 'acronym': f'RA{number}', 'name': f'Outcome {number}', 'subject_id': subject.id}
            for number in (1, 2)])
        for state in ('open', 'board'):
            self.assertEqual(len(sessions[state].grade_outcome_line_ids), 4, state)
        self.assertFalse(sessions['published'].grade_outcome_line_ids)

        self.env['ems.planning'].create({
            'study_id': self.study.id, 'subject_id': subject.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': outcomes[0].id, 'ponderation': 30.0}),
                (0, 0, {'outcome_id': outcomes[1].id, 'ponderation': 70.0}),
            ],
        })
        for state in ('open', 'board'):
            session = sessions[state]
            self.assertEqual(len(session.grade_outcome_line_ids), 4, state)
            self.assertEqual(sorted(set(session.grade_outcome_line_ids.mapped('ponderation'))), [30.0, 70.0], state)
        self.assertFalse(sessions['published'].grade_outcome_line_ids)

    def test_outcome_added_to_the_planning_gets_its_lines_and_keeps_the_grades(self):
        """Issue #997: an outcome added to a planning after the session was built gets its lines; the
        grades already given are left as they are."""
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids.filtered(lambda l: l.student_id == self.student1 and l.outcome_id == self.outcome1)
        line.write({'score': 8, 'is_scored': True})
        outcome3 = self.env['ems.outcome'].create({
            'code': 'TGSUB1_03RA', 'acronym': 'RA3', 'name': 'Outcome 3', 'subject_id': self.subject.id})
        self.assertEqual(len(session.grade_outcome_line_ids), 4)  # not in the planning yet: no line
        self.planning.write({
            'planning_outcome_ids': [(1, self.planning.planning_outcome_ids[0].id, {'ponderation': 40.0}),
                                     (1, self.planning.planning_outcome_ids[1].id, {'ponderation': 20.0}),
                                     (0, 0, {'outcome_id': outcome3.id, 'ponderation': 40.0})]})
        self.assertEqual(len(session.grade_outcome_line_ids), 6)
        self.assertEqual(sorted(session.grade_outcome_line_ids.filtered(
            lambda l: l.outcome_id == outcome3).mapped('student_id').ids), sorted([self.student1.id, self.student2.id]))
        self.assertEqual((line.score, line.is_scored), (8, True))
        session._ems_sync_outcome_lines()  # idempotent
        self.assertEqual(len(session.grade_outcome_line_ids), 6)

    def test_planning_moved_to_another_course_leaves_its_sessions(self):
        """Issue #995: a planning no longer matching a session (another course) stops serving it."""
        session = self._new_session()
        session.fill_students()
        self.assertEqual(session.planning_id, self.planning)
        other_course = self.env['ems.course'].create({'start': 2092, 'end': 2093})
        self.planning.write({'course_id': other_course.id})
        self.assertFalse(session.planning_id)
        self.assertEqual(set(session.grade_outcome_line_ids.mapped('ponderation')), {0.0})
        self.planning.write({'course_id': self.env.company.current_course_id.id})
        self.assertEqual(session.planning_id, self.planning)

    def test_ondelete_cascade(self):
        session = self._new_session()
        session.fill_students()
        line_ids = session.grade_outcome_line_ids.ids
        session.unlink()
        self.assertFalse(self.env['ems.grade_outcome_line'].search([('id', 'in', line_ids)]))

    def test_teacher_cannot_create(self):
        with self.assertRaises(AccessError):
            self._new_session(user=self.teacher_user)

    def test_secretary_cannot_create(self):
        with self.assertRaises(AccessError):
            self._new_session(user=self.secretary_user)

    def test_teacher_can_write_scores(self):
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        line.with_user(self.teacher_user).write({'score': 7, 'is_scored': True})
        self.assertEqual(line.score, 7)

    def test_tutor_edits_tutored_group_lines_from_the_board_on(self):
        """Issue #973: while open only the subject's teachers; the tutor, from the board on."""
        tutor_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Tutor (Grade)',
            'login': 'test_tutor_for_grade',
            'groups_id': [(4, self.env.ref('base.group_user').id), (4, self.env.ref('ems.group_teacher').id)],
        })
        tutor_employee = self.env['hr.employee'].create({
            'name': 'Test Tutor (Grade) Employee', 'user_id': tutor_user.id, 'employee_type': 'teacher',
        })
        self.group.tutor_id = tutor_employee
        # Session taught by another teacher (not the tutor).
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        self.assertFalse(session.with_user(tutor_user).can_edit)
        with self.assertRaisesRegex(UserError, 'only the teachers of the subject'):
            line.with_user(tutor_user).with_context(lang='en_US').write({'score': 5, 'is_scored': True})
        session.evaluation_id.state = 'board'
        start_board(session)
        line.with_user(tutor_user).write({'score': 5, 'is_scored': True})
        self.assertEqual(line.score, 5)

    def test_tutor_edits_a_module_open_elsewhere_once_their_group_is_at_the_board(self):
        """Issues #878, #973: a repeater's module, still open with the other group."""
        tutor_user, tutor = self._make_teacher('test_elsewhere_tutor', 'Tutor Elsewhere')
        other_group = self._second_group()
        other_group.tutor_id = tutor
        self.student2.main_group_id = other_group
        first_year = self._new_session()
        first_year.fill_students()
        line = first_year.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student2)[:1]
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB973', 'acronym': 'TG973', 'name': 'Second year subject', 'study_ids': [(4, self.study.id)]})
        self.env['ems.enrollment'].create({'student_id': self.student2.id, 'group_id': other_group.id, 'subject_id': subject.id})
        own = self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id})
        own.fill_students()
        with self.assertRaises(UserError):
            line.with_user(tutor_user).write({'score': 5, 'is_scored': True})
        own.evaluation_id.state = 'board'
        with self.assertRaisesRegex(UserError, 'has not been started'):
            line.with_user(tutor_user).with_context(lang='en_US').write({'score': 5, 'is_scored': True})
        start_board(own)
        # With nothing cached (start_board empties it), as in a request of its own.
        line.with_user(tutor_user).write({'score': 5, 'is_scored': True})
        self.assertEqual(line.score, 5)

    def test_unrelated_teacher_cannot_edit(self):
        stranger_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Stranger (Grade)',
            'login': 'test_stranger_for_grade',
            'groups_id': [(4, self.env.ref('base.group_user').id), (4, self.env.ref('ems.group_teacher').id)],
        })
        self.env['hr.employee'].create({
            'name': 'Test Stranger (Grade) Employee', 'user_id': stranger_user.id, 'employee_type': 'teacher',
        })
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        with self.assertRaises(AccessError):
            line.with_user(stranger_user).write({'score': 5, 'is_scored': True})

    def test_line_related_fields_for_tutor_view(self):
        # The tutor view (client action) reads these related fields to group and label the grid.
        session = self._new_session()
        session.fill_students()
        outcome_line = session.grade_outcome_line_ids[0]
        self.assertEqual(outcome_line.subject_id, self.subject)
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertEqual(subject_line.subject_id, self.subject)
        self.assertEqual(subject_line.subject_name, self.subject.display_name)
        self.assertEqual(subject_line.student_firstname, self.student1.firstname)
        self.assertEqual(subject_line.student_lastname, self.student1.lastname)

    # --- state lifecycle -------------------------------------------------

    def test_teacher_cannot_edit_in_board(self):
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.state = 'board'
        line = session.grade_outcome_line_ids[0]
        with self.assertRaises(UserError):
            line.with_user(self.teacher_user).write({'score': 5, 'is_scored': True})

    # --- evaluation entry (issue #958) ------------------------------------

    def _second_subject_session(self, teacher):
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB2', 'acronym': 'TGS2', 'name': 'Test Grade Subject 2', 'study_ids': [(4, self.study.id)],
        })
        self.env['ems.outcome'].create({'code': 'TGSUB2_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create({'student_id': self.student1.id, 'group_id': self.group.id, 'subject_id': subject.id})
        session = self._new_session(teacher=teacher, subject=subject)
        session.fill_students()
        return session

    def _evaluations(self, user, group=None):
        return self.env['ems.grade_evaluation'].with_user(user).search([('group_id', '=', (group or self.group).id)])

    def test_evaluations_one_per_group_and_round(self):
        """Issues #958, #964: the subjects of a group and round hang from one evaluation and are in its
        state; it goes with its last subject."""
        _other_user, other_employee = self._make_teacher('test_eval_rows', 'Teacher Rows')
        mine = self._new_session()
        theirs = self._second_subject_session(other_employee)
        evaluation = mine.evaluation_id
        self.assertEqual((evaluation.group_id, evaluation.round, evaluation.state), (self.group, '1', 'open'))
        self.assertEqual(evaluation.grade_subject_ids, mine | theirs)
        evaluation.state = 'board'
        self.assertEqual((mine.state, theirs.state), ('board', 'board'))
        (mine | theirs).unlink()
        self.assertFalse(evaluation.exists())

    def _readiness(self, session):
        self.env.invalidate_all()
        return session.evaluation_id.board_readiness

    def test_ready_for_the_board(self):
        """Issue #958: analysis written, and the grades the round asks for."""
        session = self._new_session()
        session.fill_students()
        self.assertEqual(self._readiness(session), 'no')
        write_grade_analysis(session)
        self.assertEqual(self._readiness(session), 'no')  # no grade yet
        self.assertIn(self.subject.display_name, session.evaluation_id.board_missing)
        session.grade_outcome_line_ids[0].write({'score': 6, 'is_scored': True})
        self.assertEqual(self._readiness(session), 'yes')  # one grade is enough in the 1st round
        self.assertFalse(session.evaluation_id.board_missing)
        self.assertIn(session.evaluation_id, self.env['ems.grade_evaluation'].search([('board_readiness', '=', 'yes')]))
        session.evaluation_id.state = 'board'
        self.assertFalse(self._readiness(session))

    def test_ready_for_the_board_by_round(self):
        third = self._new_session(grade_round='3')
        third.fill_students()
        write_grade_analysis(third)
        third.grade_outcome_line_ids[0].write({'score': 6, 'is_scored': True})
        self.assertEqual(self._readiness(third), 'no')  # every outcome of every student
        third.grade_outcome_line_ids.filtered(lambda line: not line.is_scored).write({'score': 5, 'is_scored': True})
        self.assertEqual(self._readiness(third), 'yes')
        resit = self._new_session(grade_round='4')
        resit.fill_students()
        write_grade_analysis(resit)
        self.assertEqual(self._readiness(resit), 'yes')  # nobody may sit

    def test_ready_for_the_board_needs_a_grade_of_this_round(self):
        first = self._new_session()
        first.fill_students()
        first.grade_outcome_line_ids[0].write({'score': 6, 'is_scored': True})
        second = self._new_session(grade_round='2')
        second.fill_students()
        write_grade_analysis(second)
        self.assertEqual(self._readiness(second), 'no')  # only what the 1st round carried over
        second.grade_outcome_line_ids.filtered(lambda line: not line.is_scored)[0].write({'score': 7, 'is_scored': True})
        self.assertEqual(self._readiness(second), 'yes')

    def test_evaluation_conversation(self):
        """Issue #958: whoever reads the evaluation writes in it, nobody ends up following it (no
        email to the team) and its states are noted."""
        session = self._new_session()
        evaluation = session.evaluation_id
        self.teacher_user.email = 'teacher.grade@example.com'
        message = evaluation.with_user(self.teacher_user).message_post(body='Seen from home', subtype_xmlid='mail.mt_comment')
        self.assertEqual(message.author_id, self.teacher_user.partner_id)
        self.assertFalse(evaluation.message_follower_ids)
        self.assertFalse(message.notification_ids)
        self.env.cr.precommit.run()  # the evaluation's creation was its own request
        session.evaluation_id.state = 'board'
        self.env.cr.precommit.run()
        self.assertIn('state', evaluation.message_ids.tracking_value_ids.field_id.mapped('name'))

    def test_evaluations_follow_the_tutorship_and_the_grades(self):
        """Issue #958: the board of a group without subjects of its own comes and goes with the
        students it tutors and with their grades."""
        other_group = self._second_group()
        session = self._new_session()
        session.fill_students()
        Evaluation = self.env['ems.grade_evaluation']
        of_other = [('group_id', '=', other_group.id)]
        self.assertFalse(Evaluation.search(of_other))
        self.student2.main_group_id = other_group
        self.assertEqual(Evaluation.search(of_other).round, '1')
        self.student2.main_group_id = self.group
        self.assertFalse(Evaluation.search(of_other))
        self.student2.main_group_id = other_group
        session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student2).unlink()
        self.assertFalse(Evaluation.search(of_other))

    def test_evaluation_screen_by_its_address(self):
        stranger_user, _stranger = self._make_teacher('test_eval_address', 'Teacher Address')
        evaluation = self._new_session().evaluation_id
        action = evaluation.action_open()
        self.assertEqual((action['context'], action['path']), ({'active_id': evaluation.id}, 'evaluation'))
        Evaluation = self.env['ems.grade_evaluation']
        self.assertEqual(Evaluation.with_user(self.teacher_user).get_screen(evaluation.id)['group_id'], self.group.id)
        self.assertFalse(Evaluation.with_user(stranger_user).get_screen(evaluation.id))

    def test_evaluations_open_are_seen_by_whoever_has_a_subject(self):
        stranger_user, _stranger = self._make_teacher('test_eval_open', 'Teacher Open')
        self._new_session()
        self.assertEqual(len(self._evaluations(self.teacher_user)), 1)
        self.assertFalse(self._evaluations(stranger_user))

    def test_teacher_reads_the_whole_board_but_cannot_write_it(self):
        other_user, other_employee = self._make_teacher('test_eval_board', 'Teacher Board')
        mine = self._new_session()
        theirs = self._second_subject_session(other_employee)
        self.env['ems.teaching'].create({'teacher_id': self.teacher_employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        (mine | theirs).evaluation_id.write({'state': 'board'})
        lines = theirs.grade_outcome_line_ids.with_user(self.teacher_user)
        self.assertEqual(len(lines.read(['score'])), len(theirs.grade_outcome_line_ids))
        with self.assertRaises(Exception):
            lines[0].write({'score': 5, 'is_scored': True})

    def test_evaluation_view_depends_on_the_state_and_the_role(self):
        """Issues #958, #973: open -> the user's subjects one by one (the tutor may also look at their
        students); board on -> the students one by one, read only for who cannot edit."""
        other_user, other_employee = self._make_teacher('test_view_other', 'Teacher View')
        mine = self._new_session()
        theirs = self._second_subject_session(other_employee)
        View = self.env['ems.grade_evaluation'].with_user(self.teacher_user)
        view = View.get_evaluation_view(self.group.id, '1')
        self.assertEqual((view['mode'], view['tabs'], view['readonly'], [s['id'] for s in view['sessions']]),
                         ('subjects', False, False, [mine.id]))
        self.assertTrue(view['sessions'][0]['can_edit'], "The screen offers its actions (issue #961).")
        tutor_user, tutor_employee = self._make_teacher('test_view_tutor', 'Tutor View')
        self.group.tutor_id = tutor_employee
        TutorView = self.env['ems.grade_evaluation'].with_user(tutor_user)
        view = TutorView.get_evaluation_view(self.group.id, '1')
        self.assertEqual((view['mode'], view['tabs'], view['readonly'], view['editable_states'], view['sessions']),
                         ('students', False, True, [], []))
        theirs.teacher_id = tutor_employee
        self.env.invalidate_all()
        view = TutorView.get_evaluation_view(self.group.id, '1')
        self.assertEqual((view['mode'], view['tabs'], view['readonly'], view['students_readonly'], [s['id'] for s in view['sessions']]),
                         ('subjects', True, False, True, [theirs.id]))
        theirs.teacher_id = other_employee
        self.env.invalidate_all()
        (mine | theirs).evaluation_id.write({'state': 'board'})
        start_board(mine | theirs)
        self.env['ems.teaching'].create({'teacher_id': self.teacher_employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        view = View.get_evaluation_view(self.group.id, '1')
        self.assertEqual((view['mode'], view['readonly'], view['state']), ('students', True, 'board'))
        self.assertEqual({s['id'] for s in view['sessions']}, {mine.id, theirs.id})
        view = TutorView.get_evaluation_view(self.group.id, '1')
        self.assertEqual((view['mode'], view['tabs'], view['students_readonly']), ('students', False, False))

    def test_board_steps_only_once_the_whole_evaluation_left_open(self):
        """Issue #973: a minute kept from an earlier board is not offered while anything is open."""
        _other_user, other_employee = self._make_teacher('test_steps_other', 'Teacher Steps')
        mine = self._new_session()
        theirs = self._second_subject_session(other_employee)
        mine.evaluation_id.state = 'board'
        Minute = self.env['ems.minute']
        minute = mine.evaluation_id._ems_board_minutes()
        self.assertEqual(Minute.ems_board_session_data(self.group.id, '1')['id'], minute.id)
        theirs.evaluation_id.state = 'open'
        self.assertFalse(Minute.ems_board_session_data(self.group.id, '1'))

    def _view_lines(self, user, grade_round="1"):
        view = self.env['ems.grade_evaluation'].with_user(user).get_evaluation_view(self.group.id, grade_round)
        return view, self.env['ems.grade_subject_line'].with_user(user).search(view['lines_domain'])

    def test_evaluation_view_lines_of_whoever_is_above_the_tutor(self):
        """Issue #958: whoever acts as tutor without being it (here the Director) gets the group's
        students too, also in a state only they can still correct."""
        _tutor_user, tutor = self._make_teacher('test_lines_tutor', 'Tutor Lines')
        director_user, director = self._make_teacher('test_lines_director', 'Director Lines')
        director_user.groups_id = [(4, self.env.ref('ems.group_head_of_studies').id)]
        self.env.company.director_id = director
        self.group.tutor_id = tutor
        self.student1.main_group_id = self.student2.main_group_id = self.group
        session = self._new_session()
        session.fill_students()
        for state in ('open', 'board', 'ready'):
            session.evaluation_id.state = state
            _view, lines = self._view_lines(director_user)
            self.assertEqual(lines, session.grade_subject_line_ids, state)

    def test_evaluation_view_lines_are_of_the_chosen_round(self):
        tutor_user, tutor = self._make_teacher('test_lines_round', 'Tutor Round')
        self.group.tutor_id = tutor
        self.student1.main_group_id = self.student2.main_group_id = self.group
        first, second = self._new_session(), self._new_session(grade_round="2")
        (first | second).fill_students()
        for session, grade_round in ((first, "1"), (second, "2")):
            view, lines = self._view_lines(tutor_user, grade_round)
            self.assertTrue(view['students_readonly'])
            self.assertEqual(lines.grade_subject_id, session)

    def test_board_of_a_group_is_its_own_students(self):
        """Issue #958: a student tutored elsewhere is graded here but discussed at their group's board."""
        _tutor_user, tutor = self._make_teacher('test_own_tutor', 'Tutor Own')
        other_group = self._second_group()
        self.group.tutor_id = tutor
        self.student1.main_group_id = self.group
        self.student2.main_group_id = other_group
        session = self._new_session()
        session.fill_students()
        self.env['ems.teaching'].create({'teacher_id': self.teacher_employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        session.evaluation_id.state = 'board'
        view, lines = self._view_lines(self.teacher_user)
        self.assertTrue(view['readonly'])
        self.assertEqual(lines.student_id, self.student1)
        self.assertEqual(session.grade_outcome_line_ids.filtered('board_group_name').student_id, self.student2)

    def test_tutorship_group_without_sessions_has_its_evaluation(self):
        """Issue #958: its students are graded in another group's sessions; the board is theirs."""
        tutor_user, tutor = self._make_teacher('test_nosession_tutor', 'Tutor No Session')
        other_group = self._second_group()
        other_group.tutor_id = tutor
        self.student2.main_group_id = other_group
        session = self._new_session()
        session.fill_students()
        evaluation = self._evaluations(tutor_user, other_group)
        self.assertEqual((evaluation.round, evaluation.state, evaluation.grade_subject_ids), ('1', 'open', self.env['ems.grade_subject']))
        view = self.env['ems.grade_evaluation'].with_user(tutor_user).get_evaluation_view(other_group.id, '1')
        self.assertEqual((view['mode'], view['tabs'], view['readonly'], view['sessions']), ('students', False, True, []))
        lines = self.env['ems.grade_subject_line'].with_user(tutor_user).search(view['lines_domain'])
        self.assertEqual(lines.student_id, self.student2)
        # The teacher who grades the student does not get a second line for it...
        self.assertFalse(self._evaluations(self.teacher_user, other_group))
        # ...and whoever teaches that group reads its board.
        reader_user, reader = self._make_teacher('test_nosession_reader', 'Teacher No Session')
        self.env['ems.teaching'].create({'teacher_id': reader.id, 'group_id': other_group.id, 'subject_id': self.subject.id})
        session.evaluation_id.state = 'board'
        view = self.env['ems.grade_evaluation'].with_user(reader_user).get_evaluation_view(other_group.id, '1')
        self.assertTrue(view['readonly'])
        lines = self.env['ems.grade_subject_line'].with_user(reader_user).search(view['lines_domain'])
        self.assertEqual(lines.student_id, self.student2)
        # Its evaluation once that is at the board too (issue #964).
        self.assertFalse(self._evaluations(reader_user, other_group))
        evaluation.sudo().state = 'board'
        self.assertTrue(self._evaluations(reader_user, other_group))

    def test_tutor_keeps_what_another_group_has_closed(self):
        """Issue #958: a repeater's tutor keeps seeing, read only, the modules the other group has
        already closed, and the board counts a student who only takes those."""
        tutor_user, tutor = self._make_teacher('test_closed_tutor', 'Tutor Closed')
        other_group = self._second_group()
        other_group.tutor_id = tutor
        self.student1.main_group_id = self.student2.main_group_id = other_group
        first_year = self._new_session()
        first_year.fill_students()
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB958', 'acronym': 'TG958', 'name': 'Second year subject', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGSUB958_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create({'student_id': self.student1.id, 'group_id': other_group.id, 'subject_id': subject.id})
        own = self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id})
        own.fill_students()
        own.evaluation_id.state = 'board'
        start_board(own)
        first_year.evaluation_id.state = 'ready'
        view = self.env['ems.grade_evaluation'].with_user(tutor_user).get_evaluation_view(other_group.id, '1')
        self.assertEqual((view['readonly'], view['editable_states']), (False, ['open', 'board']))
        lines = self.env['ems.grade_subject_line'].with_user(tutor_user).search(view['lines_domain'])
        self.assertEqual(lines, first_year.grade_subject_line_ids | own.grade_subject_line_ids)
        minute = own.evaluation_id._ems_board_minutes()
        self.assertEqual(minute._ems_board_students_to_see().student_id, self.student1 | self.student2)

    def test_head_of_studies_corrects_a_repeater_while_their_group_is_open(self):
        """Issue #958: the grade missing in a module already ready to publish is typed from the
        repeater's own group, even while that group's evaluation is still open."""
        head_user, _head = self._make_teacher('test_head_repeater', 'Head Repeater')
        head_user.groups_id = [(4, self.env.ref('ems.group_head_of_studies').id)]
        other_group = self._second_group()
        self.student2.main_group_id = other_group
        first_year = self._new_session()
        first_year.fill_students()
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB959', 'acronym': 'TG959', 'name': 'Second year subject', 'study_ids': [(4, self.study.id)]})
        self.env['ems.enrollment'].create({'student_id': self.student2.id, 'group_id': other_group.id, 'subject_id': subject.id})
        self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id,
        }).fill_students()
        line = first_year.grade_outcome_line_ids.filtered(lambda item: item.student_id == self.student2)[0]
        # Issue: the module of the other group is graded from here whatever its state until published.
        for state, score in (('open', 5), ('board', 6), ('ready', 7)):
            first_year.evaluation_id.state = state
            view = self.env['ems.grade_evaluation'].with_user(head_user).get_evaluation_view(other_group.id, '1')
            self.assertEqual((view['state'], view['readonly'], view['students_readonly'], view['editable_states']),
                             ('open', False, False, ['open', 'board', 'ready']))
            line.with_user(head_user).write({'score': score, 'is_scored': True})
            self.assertEqual(line.score, score)

    def _repeater_with_module_elsewhere(self):
        """Student one is tutored by self.group, whose only session is `first_year`; their module of
        another group is `other` (issue #990). Returns (first_year, other, the student's outcome line in other)."""
        other_group = self._second_group()
        self.student1.main_group_id = self.group
        first_year = self._new_session()
        first_year.fill_students()
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB990', 'acronym': 'TG990', 'name': 'Module of another group', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGSUB990_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create({'student_id': self.student1.id, 'group_id': other_group.id, 'subject_id': subject.id})
        other = self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id})
        other.fill_students()
        return first_year, other, other.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)

    def test_the_work_placement_exception_and_the_other_roles_give_no_access_to_a_module_of_another_group(self):
        """Issue #990 (the Head of Studies' own states are covered by
        test_head_of_studies_corrects_any_grade_not_published): the work placement exception (a context
        key any RPC can send) gives the Head of Studies nothing in a published module of another group,
        and no other role writes there (the permission audit of the issue)."""
        hos = self._head_of_studies()
        first_year, other, line = self._repeater_with_module_elsewhere()
        first_year.evaluation_id.state = 'ready'
        other.evaluation_id.state = 'published'
        subject_line = other.grade_subject_line_ids.filtered(lambda sl: sl.student_id == self.student1)
        with self.assertRaises(UserError):
            subject_line.with_user(hos).with_context(ems_em_grading=True).write({'external_score': 5, 'external_is_scored': True})
        other.evaluation_id.state = 'open'
        for role in ('teacher', 'tutor', 'department_chief', 'secretary', 'orientation', 'coexistence', 'tac', 'quality', 'erasmus'):
            user = create_role_user(self, role, f'test_grade990_{role}')
            with self.assertRaises(Exception, msg=role):
                line.with_user(user).write({'score': 4, 'is_scored': True})

    def test_only_admin_edits_in_final(self):
        tutor_user, tutor_employee = self._make_teacher('test_tutor_final', 'Tutor Final')
        self.group.tutor_id = tutor_employee
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.state = 'final'
        line = session.grade_outcome_line_ids[0]
        with self.assertRaises(UserError):
            line.with_user(self.teacher_user).write({'score': 5, 'is_scored': True})
        with self.assertRaises(UserError):
            line.with_user(tutor_user).write({'score': 5, 'is_scored': True})
        # Admin can still edit.
        line.write({'score': 9, 'is_scored': True})
        self.assertEqual(line.score, 9)

    def test_state_change_only_admin(self):
        session = self._new_session()
        with self.assertRaises(UserError):
            session.evaluation_id.with_user(self.teacher_user).write({'state': 'board'})

    def test_archive_only_admin(self):
        session = self._new_session()
        session.evaluation_id.state = 'final'
        # A teacher cannot archive a session (not even a finalised one).
        with self.assertRaises(UserError):
            session.with_user(self.teacher_user).write({'active': False})
        with self.assertRaises(UserError):
            session.with_user(self.teacher_user).action_archive()
        # An administrator can.
        session.action_archive()
        self.assertFalse(session.active)

    def test_state_wizard_bulk_transition(self):
        session = self._new_session(grade_round='1')
        wizard = self.env['ems.grade_evaluation_state_wizard'].create({
            'mode': 'study', 'study_ids': [(6, 0, [self.study.id])], 'target_state': 'board',
        })
        self._dated(wizard).action_apply_state()
        self.assertEqual(session.state, 'board')

    def test_wizard_creates_sessions_by_study(self):
        # The claims period is asked when publishing, not months before (issue #916).
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual(wizard.line_ids.mapped('action'), ['1'])
        self._dated(wizard).action_create_sessions()
        session = self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', self.subject.id), ('round', '=', '1'),
        ])
        self.assertEqual(len(session), 1)
        self.assertFalse(session.claim_date_from or session.claim_date_to)
        # 2 students x 2 outcomes
        self.assertEqual(len(session.grade_outcome_line_ids), 4)

    def test_wizard_excludes_tutorship(self):
        tutorship = self.env['ems.subject'].create({
            'code': 'TGTUT1', 'acronym': 'TGTU', 'name': 'Tutorship test',
            'is_tutorship': True, 'study_ids': [(4, self.study.id)],
        })
        self.env['ems.enrollment'].create({
            'student_id': self.student1.id, 'group_id': self.group.id, 'subject_id': tutorship.id,
        })
        wizard = self.env['ems.grade_evaluation_wizard'].create({
            'mode': 'study', 'study_ids': [(6, 0, [self.study.id])],
        })
        self._dated(wizard).action_create_sessions()
        self.assertFalse(self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', tutorship.id),
        ]))

    def test_wizard_derives_teacher_from_teaching(self):
        self.env['ems.teaching'].create({
            'teacher_id': self.teacher_employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
        })
        wizard = self.env['ems.grade_evaluation_wizard'].create({
            'mode': 'study', 'study_ids': [(6, 0, [self.study.id])],
        })
        self._dated(wizard).action_create_sessions()
        session = self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', self.subject.id),
        ])
        self.assertEqual(session.teacher_id, self.teacher_employee)

    # ------------------------------------------------------------------
    # What the screens do not offer is refused by RPC too (issue #1069)
    # ------------------------------------------------------------------
    def test_rpc_guard_work_placement_and_convalidation_context_keys(self):
        session = self._new_session()
        session.fill_students()
        line = session.grade_subject_line_ids[0].with_user(self.teacher_user)
        for state in ('published', 'final'):
            session.evaluation_id.state = state
            with self.assertRaises(UserError):
                line.with_context(ems_em_grading=True).write({'external_score': 9, 'external_is_scored': True})
            with self.assertRaises(UserError):
                line.with_context(ems_convalidation_sync=True).write({'is_convalidated': True, 'convalidation_grade': 10})

    def test_rpc_guard_locked_outcome_context_key(self):
        first = self._new_session()
        first.fill_students()
        first.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1).write({'score': 8, 'is_scored': True})
        second = self._new_session("2")
        second.fill_students()
        line = second.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)[0]
        self.assertTrue(line.is_locked)
        with self.assertRaises(UserError):
            line.with_user(self.teacher_user).with_context(ems_grade_import_bypass_lock=True).write(
                {'score': 2, 'is_scored': True})

    def test_rpc_guard_graded_enrollment_context_key(self):
        session = self._new_session()
        session.fill_students()
        session.grade_outcome_line_ids.write({'score': 8, 'is_scored': True})
        enrollment = self.env['ems.enrollment'].search([
            ('student_id', '=', self.student1.id), ('subject_id', '=', self.subject.id)])
        with self.assertRaises(UserError):
            enrollment.with_user(self.secretary_user).with_context(ems_bypass_grade_guard=True).unlink()

    def test_rpc_guard_grade_line_fields_the_screens_never_write(self):
        session = self._new_session()
        session.fill_students()
        other = self._new_session("2")
        outcome_line = session.grade_outcome_line_ids[0].with_user(self.teacher_user)
        subject_line = session.grade_subject_line_ids[0].with_user(self.teacher_user)
        for line, vals in (
            (subject_line, {'final_score': 10}),
            (subject_line, {'computed_score': 10}),
            (subject_line, {'has_final': True}),
            (subject_line, {'internal_ponderation': 100.0}),
            (subject_line, {'is_convalidated': True}),
            (subject_line, {'convalidation_grade': 10}),
            (subject_line, {'student_id': self.student2.id}),
            (subject_line, {'grade_subject_id': other.id}),
            (outcome_line, {'ponderation': 100.0}),
            (outcome_line, {'is_lock_released': True}),
            (outcome_line, {'student_id': self.student2.id}),
            (outcome_line, {'outcome_id': self.outcome2.id}),
            (outcome_line, {'grade_subject_id': other.id}),
        ):
            with self.assertRaises(UserError, msg=vals):
                line.write(vals)

    def test_rpc_guard_session_fields_the_screens_never_write(self):
        session = self._new_session()
        _other_user, other_teacher = self._make_teacher('test_rpc_teacher1069', 'Other Teacher')
        for vals in ({'teacher_id': other_teacher.id}, {'round': '3'}, {'group_id': self.group.copy().id},
                     {'subject_id': self.subject.copy({'code': 'TGSUB1069', 'acronym': 'TG1069'}).id}):
            with self.assertRaises(UserError, msg=vals):
                session.with_user(self.teacher_user).write(vals)

    # ------------------------------------------------------------------
    # Evaluation lifecycle (issue #878)
    # ------------------------------------------------------------------
    def _head_of_studies(self):
        return (self.env['res.users'].search([('login', '=', 'test_hos_grade878')])
                or create_role_user(self, 'head_of_studies', 'test_hos_grade878'))

    def test_published_is_read_only_except_admin(self):
        tutor_user, tutor_employee = self._make_teacher('test_tutor_published', 'Tutor Published')
        self.group.tutor_id = tutor_employee
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.state = 'published'
        line = session.grade_outcome_line_ids[0]
        for user in (self.teacher_user, tutor_user):
            with self.assertRaises(UserError):
                line.with_user(user).write({'score': 5, 'is_scored': True})
        line.write({'score': 8, 'is_scored': True})
        self.assertEqual(line.score, 8)

    def test_head_of_studies_changes_state(self):
        session = self._new_session()
        session.evaluation_id.with_user(self._head_of_studies()).write({'state': 'board'})
        self.assertEqual(session.state, 'board')

    def test_claim_dates_must_be_ordered(self):
        session = self._new_session()
        with self.assertRaises(ValidationError):
            session.evaluation_id.write({'claim_date_from': '2027-01-20', 'claim_date_to': '2027-01-10'})

    # ------------------------------------------------------------------
    # By group, and the evaluation to create (issue #916)
    # ------------------------------------------------------------------
    def _second_group(self):
        group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id,
        })
        student = self.env['res.partner'].create({
            'name': 'Student Three', 'contact_type': 'student', 'student_id': next_student_id()})
        self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': group.id, 'subject_id': self.subject.id,
        })
        return group

    def _creation_wizard(self, user, **vals):
        return self.env['ems.grade_evaluation_wizard'].with_user(user).create(vals)

    def _study_wizard(self, user):
        return self._creation_wizard(user, mode='study', study_ids=[Command.set(self.study.ids)])

    def _line(self, wizard, group):
        return wizard.line_ids.filtered(lambda line: line.group_id == group)

    def _sessions_of(self, group):
        return self.env['ems.grade_subject'].with_context(active_test=False).search([('group_id', '=', group.id)])

    def test_wizard_creates_sessions_by_group(self):
        other = self._second_group()
        wizard = self._creation_wizard(self._head_of_studies(), mode='group', group_ids=[Command.set(other.ids)])
        self._dated(wizard).action_create_sessions()
        self.assertEqual(self._sessions_of(other).mapped('round'), ['1'])
        self.assertFalse(self._sessions_of(self.group))

    def test_wizard_accepts_several_groups(self):
        second, third = self._second_group(), self.env['ems.group'].create({
            'course': 1, 'acronym': 'C', 'level_id': self.level.id, 'study_id': self.study.id,
        })
        self.env['ems.enrollment'].create({
            'student_id': self.student1.id, 'group_id': third.id, 'subject_id': self.subject.id,
        })
        wizard = self._creation_wizard(self._head_of_studies(), mode='group',
                                       group_ids=[Command.set((self.group | third).ids)])
        self.assertEqual(wizard.line_ids.group_id, self.group | third)
        self._dated(wizard).action_create_sessions()
        self.assertEqual((len(self._sessions_of(self.group)), len(self._sessions_of(third))), (1, 1))
        self.assertFalse(self._sessions_of(second))

    def test_wizard_batches_of_groups_mixing_levels_and_studies(self):
        # The evaluations are opened in batches of groups, on different days, whatever their level.
        level, study = create_level_study(self, 'TGL2', study={'code': 'TGSTD2', 'acronym': 'TGS2'})
        self.subject.study_ids = [Command.link(study.id)]
        other = self.env['ems.group'].create({'course': 1, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id})
        self.env['ems.enrollment'].create({
            'student_id': self.student1.id, 'group_id': other.id, 'subject_id': self.subject.id,
        })
        later = self._second_group()
        hos = self._head_of_studies()
        self._dated(self._creation_wizard(hos, mode='group', group_ids=[Command.set((self.group | other).ids)])).action_create_sessions()
        # Next week's batch is still the 1st evaluation.
        wizard = self._creation_wizard(hos, mode='group', group_ids=[Command.set(later.ids)])
        self.assertEqual(wizard.line_ids.mapped('action'), ['1'])
        self._dated(wizard).action_create_sessions()
        self.assertEqual([self._sessions_of(group).round for group in (self.group, other, later)], ['1', '1', '1'])
        # Once finalised, the 2nd evaluation of a mixed batch is detected the same way.
        self.env['ems.grade_subject'].search([('group_id', 'in', (self.group | other).ids)]).evaluation_id.state = 'final'
        wizard = self._creation_wizard(hos, mode='group', group_ids=[Command.set((self.group | other).ids)])
        self.assertEqual(wizard.line_ids.mapped('action'), ['2', '2'])

    def test_bulk_creation_leaves_each_group_its_evaluation_with_its_subjects(self):
        other = self._second_group()
        self._dated(self._study_wizard(self._head_of_studies())).action_create_sessions()

        for group in self.group | other:
            subjects = self._sessions_of(group)
            evaluation = self.env['ems.grade_evaluation'].search([('group_id', '=', group.id), ('round', '=', '1')])
            self.assertEqual(len(evaluation), 1)
            self.assertEqual(evaluation.state, 'open')
            self.assertTrue(subjects)
            self.assertEqual(evaluation.grade_subject_ids, subjects)

    def test_wizard_proposal_leaves_out_the_groups_already_done(self):
        hos = self._head_of_studies()
        other = self._second_group()
        self._dated(self._creation_wizard(hos, mode='group', group_ids=[Command.set(self.group.ids)])).action_create_sessions()

        wizard = self._study_wizard(hos)
        done, pending = self._line(wizard, self.group), self._line(wizard, other)
        self.assertEqual((done.action, done.allowed_actions), ('skip', 'skip'))
        self.assertEqual(done.existing, '1a (Open)')
        self.assertEqual((pending.action, pending.allowed_actions, pending.existing), ('1', 'skip,1', False))
        self.assertIn(self.group.name, wizard.blocked_warning)
        self.assertNotIn(other.name, wizard.blocked_warning)
        # Nothing is created until the button.
        self.assertFalse(self._sessions_of(other))

        action = self._dated(wizard).action_create_sessions()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('Groups left out: 1', action['params']['message'])
        # The wizard reloads the screen it was opened from.
        self.assertEqual(action['params']['next']['tag'], 'soft_reload')
        self.assertEqual(len(self._sessions_of(other)), 1)
        self.assertEqual(len(self._sessions_of(self.group)), 1)

    def test_wizard_proposes_the_next_round_once_complete(self):
        self._new_session(grade_round='1').evaluation_id.state = 'final'
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual(wizard.line_ids.mapped('action'), ['2'])
        self.assertFalse(wizard.blocked_warning)
        action = self._dated(wizard).action_create_sessions()
        self.assertEqual((action['params']['type'], action['params']['next']['tag']), ('success', 'soft_reload'))
        self.assertEqual(sorted(self._sessions_of(self.group).mapped('round')), ['1', '2'])

    def test_no_evaluation_opens_before_the_previous_is_finalised(self):
        # Issue #916: published is not enough, the previous one must be finalised.
        hos = self._head_of_studies()
        session = self._new_session(grade_round='1')
        for state in ('open', 'board', 'published'):
            session.evaluation_id.state = state
            wizard = self._study_wizard(hos)
            self.assertEqual((wizard.line_ids.action, wizard.line_ids.allowed_actions), ('skip', 'skip'))
            self.assertIn(self.group.name, wizard.blocked_warning)
        wizard.line_ids.action = '2'
        with self.assertRaises(UserError):
            self._dated(wizard).action_create_sessions()
        session.evaluation_id.state = 'final'
        wizard = self._study_wizard(hos)
        self.assertEqual((wizard.line_ids.action, wizard.line_ids.allowed_actions), ('2', 'skip,2'))

    def test_wizard_group_left_behind_does_not_jump_an_evaluation(self):
        other = self._second_group()
        self._new_session(grade_round='1').evaluation_id.state = 'final'
        self._new_session(grade_round='2')
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual(self._line(wizard, self.group).action, 'skip')
        self.assertEqual(self._line(wizard, other).action, '1')

    def test_wizard_does_not_complete_a_group_that_has_the_evaluation(self):
        # Issue #916: a group has an evaluation or it does not.
        self._new_session(grade_round='1')
        subject = self.env['ems.subject'].create({
            'code': 'TGSUB2', 'acronym': 'TGS2', 'name': 'Second subject', 'study_ids': [Command.link(self.study.id)]})
        self.env['ems.enrollment'].create({'student_id': self.student1.id, 'group_id': self.group.id, 'subject_id': subject.id})
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual(wizard.line_ids.mapped('action'), ['skip'])
        wizard.line_ids.action = '1'
        with self.assertRaises(UserError):
            self._dated(wizard).action_create_sessions()
        self.assertEqual(len(self._sessions_of(self.group)), 1)

    def test_wizard_opens_the_subjects_taught_to_the_group_with_no_student(self):
        Subject = self.env['ems.subject']
        taught, tutorship, foreign = (Subject.create({
            'code': code, 'acronym': code, 'name': code, 'study_ids': [Command.link(self.study.id)] if linked else [],
            'is_tutorship': is_tutorship}) for code, is_tutorship, linked in (
                ('TGTAU', False, True), ('TGTUT2', True, True), ('TGFOR', False, False)))
        empty = self.env['ems.group'].create({'course': 1, 'acronym': 'D', 'level_id': self.level.id, 'study_id': self.study.id})
        for group in (self.group, empty):
            for subject in (taught, tutorship, foreign):
                self.env['ems.teaching'].create({
                    'teacher_id': self.teacher_employee.id, 'group_id': group.id, 'subject_id': subject.id})
        wizard = self._study_wizard(self._head_of_studies())
        # A group with no student at all gets nothing, whatever it is taught.
        self.assertEqual(wizard.line_ids.group_id, self.group)
        self._dated(wizard).action_create_sessions()
        sessions = self._sessions_of(self.group)
        self.assertEqual(sessions.subject_id, self.subject | taught)
        empty_session = sessions.filtered(lambda session: session.subject_id == taught)
        self.assertFalse(empty_session.grade_subject_line_ids)
        self.assertEqual(empty_session.teacher_id, self.teacher_employee)

    def test_wizard_keeps_what_was_chosen_by_hand(self):
        hos = self._head_of_studies()
        other = self._second_group()
        self._new_session(grade_round='1').evaluation_id.state = 'final'
        wizard = self._study_wizard(hos)
        self._line(wizard, self.group).action = '2'
        self._line(wizard, other).action = 'skip'
        self._dated(wizard).action_create_sessions()
        self.assertEqual(sorted(self._sessions_of(self.group).mapped('round')), ['1', '2'])
        self.assertFalse(self._sessions_of(other))

    def test_wizard_with_every_group_left_out(self):
        wizard = self._study_wizard(self._head_of_studies())
        wizard.line_ids.action = 'skip'
        with self.assertRaises(UserError):
            self._dated(wizard).action_create_sessions()
        self.assertFalse(self._sessions_of(self.group))

    def test_wizard_checks_the_proposal_again_before_creating(self):
        # The sessions may change between the proposal and the button.
        hos = self._head_of_studies()
        wizard = self._study_wizard(hos)
        self.assertEqual(wizard.line_ids.mapped('action'), ['1'])
        self._new_session(grade_round='1')
        with self.assertRaisesRegex(UserError, 'not finalised'):
            self._dated(wizard).action_create_sessions()
        self.assertEqual(len(self._sessions_of(self.group)), 1)

    def test_wizard_needs_a_scope_and_someone_enrolled(self):
        hos = self._head_of_studies()
        with self.assertRaisesRegex(UserError, 'at least one'):
            self._dated(self._creation_wizard(hos, mode='group')).action_create_sessions()
        empty = self.env['ems.group'].create({'course': 1, 'acronym': 'E', 'level_id': self.level.id, 'study_id': self.study.id})
        wizard = self._creation_wizard(hos, mode='group', group_ids=[Command.set(empty.ids)])
        self.assertFalse(wizard.line_ids)
        with self.assertRaisesRegex(UserError, 'No grade sessions were created'):
            self._dated(wizard).action_create_sessions()

    def test_second_sitting_blank_outcome_is_not_sat_and_fails_the_module(self):
        # Issue #934: RA1 not sat, RA2 with a 9: the module fails (4 at most) and is final, whether
        # or not the work placement is graded.
        session = self._new_session(grade_round='4')
        session.fill_students()
        session.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome2
        ).write({'score': 9, 'is_scored': True})
        sat = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertEqual((sat.internal_score, sat.internal_is_provisional, sat.final_score, sat.has_final),
                         (4, False, 4, True))
        # Nothing sat at all: no grade to compute.
        absent = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student2)
        self.assertEqual((absent.internal_is_scored, absent.has_final), (False, False))
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        report = self.env['ir.actions.report'].with_context(lang='en_US')
        for student in (self.student1, self.student2):
            html = report._render_qweb_html('ems.report_student_grades', student.ids)[0].decode()
            self.assertRegex(html, r'o_ems_grade_pending_outcome[^>]*>Did not sit<')
        self.assertEqual(self.student2._ems_portal_grade_rounds()[0]['subjects'][0]['status'], 'not_sat')

    # ------------------------------------------------------------------
    # Loss of the right to continuous assessment, PDAC (issue #934)
    # ------------------------------------------------------------------
    def _pdac_session(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        line = lines.filtered(lambda line: line.outcome_id == self.outcome1)
        self.env['ems.grade_subject'].with_user(self.teacher_user).apply_grade_changes(
            {str(line.id): {'score': 9, 'is_scored': True, 'is_pdac': True}}, {})
        return session, line

    def test_pdac_counts_as_a_one(self):
        session = self._new_session()
        session.provisional_outcome_ids = self.outcome1
        session.fill_students()
        line = session.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome1)[0]
        line.with_user(self.teacher_user).write({'is_pdac': True})
        # Whatever else was sent: a definitive 1, even in an orientative column.
        self.assertEqual((line.score, line.is_scored, line.is_provisional), (1, True, False))

    def test_pdac_is_corrected_in_its_own_evaluation(self):
        _session, line = self._pdac_session()
        self.assertFalse(line.is_pdac_carried)
        line.with_user(self.teacher_user).write({'score': 7, 'is_scored': True, 'is_pdac': False})
        self.assertEqual((line.score, line.is_pdac), (7, False))

    def test_pdac_carried_over_is_only_removed_by_the_head_of_studies(self):
        create_head_of_studies_branch(self, 'TGS934', self.teacher_employee)
        first, first_line = self._pdac_session()
        first.evaluation_id.state = 'final'
        session = self._new_session(grade_round='2')
        session.fill_students()
        line = session.grade_outcome_line_ids.filtered(
            lambda item: item.student_id == first_line.student_id and item.outcome_id == first_line.outcome_id)
        self.assertTrue(line.is_pdac_carried)
        removals = ({'score': 7, 'is_scored': True, 'is_pdac': False}, {'score': 7}, {'is_scored': False},
                    {'is_pdac': False})
        for vals in removals:
            with self.assertRaises(UserError):
                line.with_user(self.teacher_user).write(vals)
        line.with_user(self.head_of_studies).write(removals[0])
        self.assertEqual((line.score, line.is_pdac), (7, False))

    def test_pdac_is_carried_until_the_second_sitting(self):
        session, line = self._pdac_session()
        session.evaluation_id.state = 'final'

        def carried(grade_round):
            new = self._new_session(grade_round=grade_round)
            new.fill_students()
            carried_line = new.grade_outcome_line_ids.filtered(
                lambda item: item.student_id == line.student_id and item.outcome_id == line.outcome_id)
            new.evaluation_id.state = 'final'
            return carried_line.is_pdac, carried_line.is_scored, carried_line.is_locked

        self.assertEqual(carried('2'), (True, True, False))
        self.assertEqual(carried('3'), (True, True, False))
        # The second sitting is theirs to sit: blank and gradeable.
        self.assertEqual(carried('4'), (False, False, False))

    def test_pdac_is_explained_in_full_to_the_family(self):
        session, line = self._pdac_session()
        session.grade_subject_line_ids.filtered(lambda s: s.student_id == self.student1).notes = 'Come to class'
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        report = self.env['ir.actions.report'].with_context(lang='en_US')

        def subject():
            return self.student1.with_context(lang='en_US')._ems_portal_grade_rounds()[0]['subjects'][0]

        self.assertEqual(subject()['pdac_note'], 'Loss of the right to continuous assessment: RA1.')
        self.assertEqual(subject()['notes'], 'Come to class')
        html = report._render_qweb_html('ems.report_student_grades', self.student1.ids)[0].decode()
        self.assertIn('Loss of the right to continuous assessment: RA1.', html)
        self.assertRegex(html, r'>\s*PDAC\s*<')
        session.grade_outcome_line_ids.filtered(lambda item: item.student_id == self.student1).write({'is_pdac': True})
        self.assertEqual(subject()['pdac_note'], 'Loss of the right to continuous assessment: whole module.')

    def test_second_sitting_with_nothing_sat_is_np(self):
        # Issue #934: both passed RA1 before and have RA2 to sit. One sits it and fails (the sitting
        # is used up), the other does not sit at all (NP): the same centre grade, another final one.
        first = self._new_session(grade_round='3')
        first.fill_students()
        first.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome1).write(
            {'score': 7, 'is_scored': True})
        first.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome2).write(
            {'score': 3, 'is_scored': True})
        first.evaluation_id.state = 'final'
        session = self._new_session(grade_round='4')
        session.fill_students()
        session.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome2
        ).write({'score': 2, 'is_scored': True})
        sat, absent = [session.grade_subject_line_ids.filtered(lambda line: line.student_id == student)
                       for student in (self.student1, self.student2)]
        self.assertEqual((sat.is_not_sat, sat.internal_score, sat.has_final, sat.final_score), (False, 4, True, 4))
        self.assertEqual((absent.is_not_sat, absent.internal_score, absent.has_final), (True, 4, False))
        # The work placement does not turn it into a grade.
        absent.write({'external_score': 8, 'external_is_scored': True})
        self.assertEqual((absent.is_not_sat, absent.has_final), (True, False))
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        self.assertEqual(self.student2._ems_portal_grade_rounds()[0]['subjects'][0]['status'], 'not_sat')
        self.assertEqual(self.student1._ems_portal_grade_rounds()[0]['subjects'][0]['status'], 'fail')
        # The academic record keeps it: "NP" where the final grade goes.
        YearRecord = self.env['ems.student.year_record']
        sources = YearRecord._ems_year_sources(self.student2, self.env.company.current_course_id)
        values = {subject['subject_id']: subject for subject in YearRecord._subject_vals(self.student2, {}, {}, sources)}
        self.assertEqual((values[self.subject.id]['is_not_sat'], values[self.subject.id]['has_final']), (True, False))

    def test_there_is_no_pdac_in_the_second_sitting(self):
        # There an outcome is left blank (not sat) or gets the grade it deserves.
        session = self._new_session(grade_round='4')
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        with self.assertRaisesRegex(UserError, 'second sitting'):
            line.with_user(self.teacher_user).with_context(lang='en_US').write({'is_pdac': True})
        with self.assertRaisesRegex(UserError, 'second sitting'):
            self.env['ems.grade_outcome_line'].with_context(lang='en_US').create({
                'grade_subject_id': session.id, 'student_id': self.student1.id,
                'outcome_id': self.outcome1.id, 'is_pdac': True})

    def test_pdac_over_an_earlier_one_is_a_new_grade(self):
        # A real 1 in the 1st evaluation, lost in the 2nd: same number, another grade.
        first = self._new_session()
        first.fill_students()
        old = first.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1)
        old.write({'score': 1, 'is_scored': True})
        first.evaluation_id.state = 'final'
        second = self._new_session(grade_round='2')
        second.fill_students()
        new = second.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student1 and line.outcome_id == self.outcome1)
        self.assertFalse(second.evaluation_id._ems_uses())
        self.assertEqual(new._ems_unchanged_from_earlier_round(), new)
        new.with_user(self.teacher_user).write({'is_pdac': True})
        self.assertFalse(new.is_pdac_carried)
        self.assertFalse(new._ems_unchanged_from_earlier_round())
        self.assertTrue(second.evaluation_id._ems_uses())

    def test_pdac_conflict_is_told_apart_from_a_one(self):
        session, line = self._pdac_session()
        loaded = {'outcomes': {str(line.id): {'score': 0, 'is_scored': False, 'is_pdac': False}}}
        result = session.apply_grade_changes(
            {str(line.id): {'score': 1, 'is_scored': True, 'is_pdac': False}}, {}, loaded=loaded)
        self.assertEqual([(c['theirs'], c['yours']) for c in result['conflicts']], [('PDAC', '1')])

    def test_wizard_offers_no_round_after_the_second_sitting(self):
        self._new_session(grade_round='4')
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual((wizard.line_ids.action, wizard.line_ids.allowed_actions), ('skip', 'skip'))

    def test_wizard_counts_an_archived_session_as_existing(self):
        other = self._second_group()
        self._new_session(grade_round='1').action_archive()
        wizard = self._study_wizard(self._head_of_studies())
        self.assertEqual(self._line(wizard, self.group).action, 'skip')
        # Archived: it does not hold the next evaluation back.
        self.assertEqual(self._line(wizard, self.group).allowed_actions, 'skip,2')
        self._dated(wizard).action_create_sessions()
        self.assertEqual(len(self._sessions_of(other)), 1)
        self.assertEqual(len(self._sessions_of(self.group)), 1)

    def test_wizard_proposal_on_an_unsaved_form(self):
        # The proposal is computed in the open form (onchange), where records are not saved yet.
        self._new_session(grade_round='1').evaluation_id.state = 'final'
        with Form(self.env['ems.grade_evaluation_wizard'].with_user(self._head_of_studies())) as form:
            form.mode = 'group'
            form.group_ids.add(self.group)
            with form.line_ids.edit(0) as line:
                self.assertEqual((line.action, line.existing), ('2', '1a (Finalised)'))
                line.start_datetime = fields.Datetime.now() + timedelta(days=30)
        self._dated(form.record).action_create_sessions()
        self.assertEqual(sorted(self._sessions_of(self.group).mapped('round')), ['1', '2'])

    def test_state_wizard_by_group(self):
        other = self._second_group()
        session = self._new_session()
        other_session = self.env['ems.grade_subject'].create({
            'group_id': other.id, 'subject_id': self.subject.id, 'round': '1',
        })
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self._head_of_studies()).create({
            'mode': 'group', 'group_ids': [Command.set(other.ids)], 'target_state': 'board',
        })
        self._dated(wizard).action_apply_state()
        self.assertEqual((session.state, other_session.state), ('open', 'board'))

    def _sibling_session(self, **vals):
        """Another subject's session of the same group, in the same round unless told otherwise."""
        subject = self.env['ems.subject'].create({
            'code': 'TGSIB', 'acronym': 'TGSI', 'name': 'Sibling Subject', 'study_ids': [(4, self.study.id)]})
        return self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': subject.id, 'round': '1', **vals})

    def _dated(self, wizard):
        """Dates the boards still undated, which the screen asks for (issue #976)."""
        if wizard._name == 'ems.grade_evaluation_wizard':
            lines = wizard.line_ids
        else:
            lines = wizard.meeting_ids if wizard.target_state == 'board' else wizard.meeting_ids.browse()
        lines.filtered(lambda line: not line.start_datetime).write({'start_datetime': fields.Datetime.now() + timedelta(days=30)})
        return wizard

    def _state_wizard(self, **vals):
        return self.env['ems.grade_evaluation_state_wizard'].with_user(self._head_of_studies()).create({
            'mode': 'group', 'group_ids': [Command.set(self.group.ids)], **vals})

    def test_wizard_sets_provisional_grades_for_the_whole_evaluation(self):
        # Issue #917: chosen when creating, for every subject of the evaluation.
        wizard = self._study_wizard(self._head_of_studies())
        self.assertTrue(wizard.allow_provisional)
        wizard.allow_provisional = False
        self._dated(wizard).action_create_sessions()
        self.assertEqual(self._sessions_of(self.group).mapped('allow_provisional'), [False])

    def test_evaluation_settings_are_not_changed_from_one_subject(self):
        session = self._new_session()
        sibling = self._sibling_session()
        hos = self._head_of_studies()
        for vals in ({'allow_provisional': False}, CLAIMS):
            for env_session in (session.with_user(hos), session.sudo()):
                with self.assertRaisesRegex(UserError, "whole evaluation"):
                    env_session.write(vals)
            session.evaluation_id.with_user(hos).write(vals)
        self.assertFalse(sibling.allow_provisional)
        self.assertEqual(sibling.claim_date_to, CLAIMS['claim_date_to'])
        with self.assertRaisesRegex(UserError, "whole evaluation"):
            self.env['ems.grade_subject'].create(
                {'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'state': 'final'})

    def test_only_what_is_common_to_the_group_is_written_on_an_evaluation(self):
        """Issue #964: by RPC either."""
        evaluation = self._new_session().evaluation_id
        with self.assertRaisesRegex(UserError, 'cannot be changed'):
            evaluation.with_user(self._head_of_studies()).write({'round': '3'})
        # Nor its subjects or minutes through it.
        other = self.env['ems.grade_subject'].create({'group_id': self._second_group().id, 'subject_id': self.subject.id, 'round': '1'})
        other.evaluation_id.state = 'board'
        minute = other.evaluation_id._ems_board_minutes()
        self.assertTrue(minute)
        subject = evaluation.grade_subject_ids
        for commands in ({'grade_subject_ids': [Command.delete(subject.id)]}, {'grade_subject_ids': [Command.unlink(subject.id)]},
                         {'minute_ids': [Command.set(minute.ids)]}, {'active': False}):
            with self.assertRaisesRegex(UserError, 'cannot be changed', msg=commands):
                evaluation.with_user(self._head_of_studies()).write(commands)
        with self.assertRaises(Exception):
            evaluation.with_user(self.teacher_user).write({'state': 'board'})

    def test_a_subject_created_late_starts_where_its_group_is(self):
        """Issue #964."""
        session = self._new_session()
        session.evaluation_id.write(dict(CLAIMS, state='board', allow_provisional=False))
        late = self._sibling_session()
        self.assertEqual(late.evaluation_id, session.evaluation_id)
        self.assertEqual((late.state, late.claim_date_to, late.allow_provisional), ('board', CLAIMS['claim_date_to'], False))

    def test_an_archived_subject_keeps_its_evaluation(self):
        """Issue #964: out of sight with it, in the state it had, and back when it is restored."""
        session = self._new_session()
        evaluation = session.evaluation_id
        evaluation.state = 'board'
        session.action_archive()
        self.assertFalse(evaluation.active)
        self.assertEqual((session.evaluation_id, session.state), (evaluation, 'board'))
        session.active = True
        self.assertTrue(evaluation.active)

    def test_forbidding_provisional_grades_makes_them_definitive_once_confirmed(self):
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        line.write({'score': 6, 'is_scored': True, 'is_provisional': True})
        session.provisional_outcome_ids = line.outcome_id
        wizard = self._state_wizard(provisional='forbid')
        self.assertIn('1 orientative grade', wizard.provisional_warning)
        with self.assertRaisesRegex(UserError, 'become definitive'):
            self._dated(wizard).action_apply_state()
        wizard.confirm_provisional = True
        self._dated(wizard).action_apply_state()
        self.assertFalse(session.allow_provisional or line.is_provisional or session.provisional_outcome_ids)
        self.assertEqual((session.state, line.score), ('open', 6))
        # Still editable in this evaluation.
        line.with_user(self.teacher_user).write({'score': 7, 'is_scored': True})
        self.assertEqual(line.score, 7)

    def test_only_a_definitive_pass_locks_the_next_evaluation(self):
        first = self._new_session(grade_round='1')
        first.fill_students()
        definitive, provisional = first.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        definitive.write({'score': 6, 'is_scored': True})
        provisional.write({'score': 8, 'is_scored': True})
        first.provisional_outcome_ids = provisional.outcome_id
        second = self._new_session(grade_round='2')
        second.fill_students()
        carried = {line.outcome_id: line for line in second.grade_outcome_line_ids if line.student_id == self.student1}
        self.assertTrue(carried[definitive.outcome_id].is_locked)
        pending = carried[provisional.outcome_id]
        self.assertEqual((pending.is_locked, pending.score, pending.is_provisional), (False, 8, True))
        pending.with_user(self.teacher_user).write({'score': 4, 'is_scored': True, 'is_provisional': False})
        self.assertEqual(pending.score, 4)

    def test_unused_evaluation_can_be_deleted_to_take_the_previous_one_back(self):
        first = self._new_session(grade_round='1')
        first.fill_students()
        first.grade_outcome_line_ids[0].write({'score': 6, 'is_scored': True})
        first.evaluation_id.write(dict(CLAIMS, state='final'))
        second = self._new_session(grade_round='2')
        second.fill_students()
        wizard = self._state_wizard()
        # What was carried over is not a use of the evaluation.
        self.assertTrue(wizard.can_delete)
        wizard.delete_evaluation = True
        self._dated(wizard).action_apply_state()
        self.assertFalse(second.exists())
        wizard = self._state_wizard(target_state='published')
        wizard.write(CLAIMS)
        self._dated(wizard).action_apply_state()
        self.assertEqual(first.state, 'published')

    def test_only_the_first_groups_of_a_long_list_are_named(self):
        uses = [(self.env['ems.group'].new({'name': f'G{number:02}'}), 'claims', self.env['ems.subject'])
                for number in range(12)]
        lines = _usage_lines(uses).splitlines()
        self.assertEqual((len(lines), lines[0], '2' in lines[-1]), (11, 'G00: claims', True))

    def test_used_evaluation_cannot_be_deleted(self):
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        subject_line = session.grade_subject_line_ids[0]
        self.assertTrue(session.evaluation_id._ems_is_unused())
        for record, vals, undo in (
                (line, {'score': 3, 'is_scored': True}, {'score': 0, 'is_scored': False}),
                (subject_line, {'notes': 'Good'}, {'notes': False}),
                (subject_line, {'external_score': 5, 'external_is_scored': True}, {'external_is_scored': False}),
                (session, {'analysis_results': 'Fine'}, {'analysis_results': False})):
            record.write(vals)
            self.assertFalse(session.evaluation_id._ems_is_unused(), vals)
            wizard = self._state_wizard(delete_evaluation=True)
            self.assertFalse(wizard.can_delete)
            with self.assertRaisesRegex(UserError, 'already been used'):
                self._dated(wizard).action_apply_state()
            record.write(undo)
        self.assertTrue(session.evaluation_id._ems_is_unused())
        # The wizard says why (issue #917).
        subject_line.notes = 'Good'
        wizard = self._state_wizard()
        self.assertEqual(wizard.delete_blockers, f'{self.group.name}: grades or comments ({self.subject.acronym})')
        subject_line.notes = False
        # Once in the board there is a minute, even back to open.
        session.evaluation_id.with_context(ems_skip_analysis_check=True).state = 'board'
        self.assertFalse(session.evaluation_id._ems_is_unused())
        session.evaluation_id.state = 'open'
        self.assertFalse(session.evaluation_id._ems_is_unused())
        self.assertIn('board minute', self._state_wizard().delete_blockers)

    def test_wizard_with_nothing_to_change(self):
        self._new_session()
        with self.assertRaisesRegex(UserError, 'Choose what to change'):
            self._dated(self._state_wizard()).action_apply_state()

    def test_wizard_extends_the_claims_period_without_moving(self):
        session = self._new_session()
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        wizard = self._state_wizard()
        self.assertTrue(wizard.has_published)
        wizard.claim_date_to = CLAIMS['claim_date_to'] + timedelta(days=2)
        self._dated(wizard).action_apply_state()
        self.assertEqual((session.state, session.claim_date_to), ('published', CLAIMS['claim_date_to'] + timedelta(days=2)))

    def test_state_wizard_reports_groups_not_subjects(self):
        self._new_session()
        self._sibling_session()
        action = self._dated(self._state_wizard(target_state='board')).action_apply_state()
        self.assertEqual(action['params']['message'], 'Groups changed: 1.')

    def test_state_changes_for_the_whole_group(self):
        # Issue #916: no subject leaves the others of its group and evaluation behind.
        session = self._new_session()
        sibling = self._sibling_session()
        next_round = self._new_session(grade_round='2')
        hos = self._head_of_studies()
        with self.assertRaisesRegex(UserError, "whole evaluation"):
            session.with_user(hos).write({'state': 'board'})
        session.evaluation_id.with_user(hos).write({'state': 'board'})
        self.assertEqual((session.state, sibling.state, next_round.state), ('board', 'board', 'open'))
        self._dated(self._state_wizard(target_state='open')).action_apply_state()
        self.assertEqual((session.state, sibling.state), ('open', 'open'))

    def _modify_selected(self, evaluations, user=None):
        return evaluations.with_user(user or self._head_of_studies()).action_modify_selected()

    def test_selected_evaluations_open_the_wizard_with_their_groups(self):
        # Issue #1020.
        other = self._second_group()
        sessions = self._new_session() | self.env['ems.grade_subject'].create(
            {'group_id': other.id, 'subject_id': self.subject.id, 'round': '1'})
        action = self._modify_selected(sessions.evaluation_id)
        self.assertEqual(action['res_model'], 'ems.grade_evaluation_state_wizard')
        self.assertEqual(action['context']['default_mode'], 'group')
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self._head_of_studies()).with_context(
            action['context']).create({})
        self.assertEqual(wizard._target_evaluations(), sessions.evaluation_id)

    def test_selected_evaluation_must_be_the_one_in_progress(self):
        first = self._new_session(grade_round='1')
        first.evaluation_id.write(dict(CLAIMS, state='final'))
        # Everything finalised: the latest one is still in progress (its finalisation can be undone).
        self._modify_selected(first.evaluation_id)
        second = self._new_session(grade_round='2')
        with self.assertRaisesRegex(UserError, self.group.name):
            self._modify_selected(first.evaluation_id | second.evaluation_id)
        self._modify_selected(second.evaluation_id)

    def test_selected_evaluation_of_a_group_without_subjects_of_its_own(self):
        session, evaluation = self._group_without_subjects()
        tutored_group = evaluation.group_id
        action = self._modify_selected(evaluation | session.evaluation_id)
        self.assertIn(tutored_group.id, action['context']['default_group_ids'])

    def _group_without_subjects(self):
        """(the session where student two is graded, the evaluation of their own group, which has no
        subject of its own)."""
        tutored_group = self.env['ems.group'].create({'course': 2, 'acronym': 'A', 'level_id': self.level.id, 'study_id': self.study.id})
        self.student2.main_group_id = tutored_group
        session = self._new_session()
        session.fill_students()
        evaluation = self.env['ems.grade_evaluation'].search([('group_id', '=', tutored_group.id)])
        self.assertFalse(evaluation.grade_subject_ids)
        return session, evaluation

    def test_a_group_without_subjects_of_its_own_holds_its_board(self):
        """Issue #964: the Head of Studies moves it like any other, it gets its minute and its tutor
        holds the session. The subjects of the other groups stay where they are."""
        session, evaluation = self._group_without_subjects()
        tutor_user = create_role_user(self, 'tutor', 'test_tutor_no_subjects')
        evaluation.group_id.tutor_id = create_role_employee(self, tutor_user)
        scope = {'group_ids': [Command.set(evaluation.group_id.ids)]}
        self._dated(self._state_wizard(target_state='board', **scope)).action_apply_state()
        self.assertEqual((evaluation.state, session.state), ('board', 'open'))
        minute = evaluation._ems_board_minutes()
        self.assertEqual((minute.evaluation_id, minute.redactor_employee_id.id, minute.board_student_ids.student_id),
                         (evaluation, evaluation.group_id.tutor_id.id, self.student2))
        self.assertEqual(minute.board_sessions_state, 'board')
        line = session.grade_outcome_line_ids.filtered(lambda item: item.student_id == self.student2)[0]
        with self.assertRaises(UserError):
            line.with_user(tutor_user).write({'score': 6, 'is_scored': True})
        minute = minute.with_user(tutor_user)
        minute.action_board_start_session()
        self.env.invalidate_all()
        line.with_user(tutor_user).write({'score': 6, 'is_scored': True})
        minute.sudo().board_student_ids.reviewed = True
        minute.action_board_finish_session()
        self.assertEqual((evaluation.state, session.state, minute.state), ('ready', 'open', 'to_approve'))
        # The state is its own from the start: what the other groups do no longer moves it.
        session.evaluation_id.state = 'final'
        self.assertEqual(evaluation.state, 'ready')

    def test_an_evaluation_without_subjects_cannot_be_deleted(self):
        _session, evaluation = self._group_without_subjects()
        wizard = self._state_wizard(group_ids=[Command.set(evaluation.group_id.ids)])
        self.assertFalse(wizard.can_delete)
        self.assertIn('graded in other groups', wizard.delete_blockers)

    def test_an_evaluation_waiting_for_its_subjects_is_not_moved(self):
        """Issue #964: its group is enrolled in subjects of its own not opened yet, so it is not in
        progress. It keeps its place for them."""
        _session, evaluation = self._group_without_subjects()
        group = evaluation.group_id
        subject = self._sibling_session().subject_id
        self.env['ems.enrollment'].create({'student_id': self.student2.id, 'group_id': group.id, 'subject_id': subject.id})
        wizard = self._state_wizard(group_ids=[Command.set(group.ids)])
        self.assertFalse(wizard._target_evaluations())
        own = self.env['ems.grade_subject'].create({'group_id': group.id, 'subject_id': subject.id, 'round': '1'})
        self.assertEqual(own.evaluation_id, evaluation)
        self.assertEqual(wizard._target_evaluations(), evaluation)

    def test_deleting_an_evaluation_whose_students_are_also_graded_elsewhere(self):
        """Issue #964: it is there again for their grades, starting over."""
        _session, evaluation = self._group_without_subjects()
        group = evaluation.group_id
        self.env['ems.grade_subject'].create(
            {'group_id': group.id, 'subject_id': self._sibling_session().subject_id.id, 'round': '1'})
        evaluation.allow_provisional = False
        self._state_wizard(group_ids=[Command.set(group.ids)], delete_evaluation=True).action_apply_state()
        self.assertFalse(evaluation.exists())
        again = self.env['ems.grade_evaluation'].search([('group_id', '=', group.id)])
        self.assertEqual((again.state, again.allow_provisional, len(again.grade_subject_ids)), ('open', True, 0))

    def test_selected_evaluations_only_for_who_manages_them(self):
        evaluation = self._new_session().evaluation_id
        action = self.env.ref('ems.action_grade_evaluation_modify_selected')
        for user, allowed in ((self.teacher_user, False), (self._head_of_studies(), True)):
            bound = self.env['ems.grade_evaluation'].with_user(user).get_views(
                [(False, 'list')], {'toolbar': True})['views']['list']['toolbar'].get('action', [])
            self.assertEqual(action.id in [item['id'] for item in bound], allowed)
        with self.assertRaises(UserError):
            self._modify_selected(evaluation, self.teacher_user)

    def test_state_is_not_changed_from_a_session_or_a_selection(self):
        # A selection of sessions (subjects): whole evaluations are selected from their own list (#1020).
        self.assertFalse(self.env.ref('ems.action_grade_evaluation_state_wizard_selection', raise_if_not_found=False))
        # The form's own Actions (issue #961: the spreadsheet) never change the state.
        self.assertNotIn('action_open_state_wizard', self.env['ems.grade_subject'].get_view(
            self.env.ref('ems.view_grade_subject_form').id, 'form')['arch'])

    def test_state_wizard_finds_the_evaluation_in_progress(self):
        # Issue #916: it is not asked. The earliest not finalised, else the latest, per group.
        first = self._new_session(grade_round='1')
        first.evaluation_id.write(dict(CLAIMS, state='final'))
        second = self._new_session(grade_round='2')
        other = self._second_group()
        other_first = self.env['ems.grade_subject'].create({'group_id': other.id, 'subject_id': self.subject.id, 'round': '1'})
        wizard = self._state_wizard(group_ids=[Command.set((self.group | other).ids)])
        # Nothing moves unless asked (issue #917).
        self.assertEqual(wizard.target_state, 'keep')
        wizard.target_state = 'board'
        self.assertIn('2a (Open)', wizard.summary)
        self.assertIn('1a (Open)', wizard.summary)
        self._dated(wizard).action_apply_state()
        self.assertEqual((first.state, second.state, other_first.state), ('final', 'board', 'board'))
        # Everything finalised: the latest one, to undo its finalisation.
        second.evaluation_id.write(dict(CLAIMS, state='final'))
        wizard = self._state_wizard(target_state='published')
        wizard.write(CLAIMS)
        self._dated(wizard).action_apply_state()
        self.assertEqual((first.state, second.state), ('final', 'published'))

    def test_a_group_left_behind_catches_up_with_the_others(self):
        # It moves alone until it reaches them.
        session = self._new_session()
        session.evaluation_id.write(dict(CLAIMS, state='final'))
        other = self._second_group()
        late = self.env['ems.grade_subject'].create({'group_id': other.id, 'subject_id': self.subject.id, 'round': '1'})
        scope = {'group_ids': [Command.set((self.group | other).ids)]}
        wizard = self._state_wizard(**scope)
        self.assertEqual((wizard.allowed_states, wizard.target_state), ('keep,board', 'keep'))
        wizard.target_state = 'board'
        self._dated(wizard).action_apply_state()
        self.assertEqual((session.state, late.state), ('final', 'board'))
        # Still two steps behind: the late one moves alone once more.
        wizard = self._state_wizard(**scope)
        self.assertEqual(wizard.allowed_states, 'keep,ready')
        wizard.target_state = 'ready'
        self._dated(wizard).action_apply_state()
        self.assertEqual((session.state, late.state), ('final', 'ready'))
        # One step apart now: both meet in the published state.
        wizard = self._state_wizard(**scope)
        self.assertEqual(wizard.allowed_states, 'keep,published')
        wizard.target_state = 'published'
        wizard.write(CLAIMS)
        self._dated(wizard).action_apply_state()
        self.assertEqual((session.state, late.state), ('published', 'published'))

    def test_state_moves_one_step_both_ways(self):
        session = self._new_session()
        session.evaluation_id.write(CLAIMS)
        hos_session = session.evaluation_id.with_user(self._head_of_studies())
        with self.assertRaises(UserError):
            hos_session.write({'state': 'published'})
        hos_session.write({'state': 'board'})
        hos_session.write({'state': 'open'})
        hos_session.write({'state': 'board'})
        hos_session.write({'state': 'ready'})
        hos_session.write({'state': 'published'})
        self.assertEqual(session.state, 'published')

    def test_publish_requires_claim_period(self):
        session = self._new_session()
        session.evaluation_id.state = 'ready'
        with self.assertRaises(UserError):
            session.evaluation_id.with_user(self._head_of_studies()).write({'state': 'published'})

    def _publish_wizard(self, **vals):
        return self._state_wizard(target_state='published', **vals)

    def test_publishing_wizard_sets_the_claim_period(self):
        sessions = self._new_session() | self._sibling_session()
        sessions.evaluation_id.state = 'ready'
        wizard = self._publish_wizard()
        self.assertFalse(wizard.claim_date_from or wizard.claim_date_to)
        with self.assertRaises(UserError):
            self._dated(wizard).action_apply_state()
        wizard.write(CLAIMS)
        self._dated(wizard).action_apply_state()
        for session in sessions:
            self.assertEqual((session.state, session.claim_date_from, session.claim_date_to),
                             ('published', CLAIMS['claim_date_from'], CLAIMS['claim_date_to']))

    def test_publishing_wizard_prefills_a_shared_claim_period(self):
        sessions = self._new_session() | self._sibling_session()
        sessions.evaluation_id.write(dict(CLAIMS, state='ready'))
        wizard = self._publish_wizard()
        self.assertEqual((wizard.claim_date_from, wizard.claim_date_to),
                         (CLAIMS['claim_date_from'], CLAIMS['claim_date_to']))
        # Different periods: none is proposed, so none silently overwrites the other.
        other = self.env['ems.grade_subject'].create({'group_id': self._second_group().id, 'subject_id': self.subject.id, 'round': '1'})
        other.evaluation_id.write(dict(CLAIMS, state='ready', claim_date_to=CLAIMS['claim_date_to'] + timedelta(days=1)))
        wizard = self._publish_wizard(group_ids=[Command.set((self.group | other.group_id).ids)])
        self.assertFalse(wizard.claim_date_from or wizard.claim_date_to)

    def test_publish_refuses_an_ended_claim_period(self):
        now = fields.Datetime.now()
        session = self._new_session()
        session.evaluation_id.write({'state': 'ready', 'claim_date_from': now - timedelta(days=5),
                       'claim_date_to': now - timedelta(hours=1)})
        with self.assertRaises(UserError):
            session.evaluation_id.with_user(self._head_of_studies()).write({'state': 'published'})
        with self.assertRaises(UserError):
            self._dated(self._publish_wizard()).action_apply_state()
        # Ending later today (issue #1031: the time counts) is not ended.
        wizard = self._publish_wizard()
        wizard.claim_date_to = now + timedelta(hours=1)
        self._dated(wizard).action_apply_state()
        self.assertEqual(session.state, 'published')

    def test_reopening_a_finalised_session_keeps_its_ended_claim_period(self):
        # Undoing "final" must not force the claims to open again.
        now = fields.Datetime.now()
        session = self._new_session()
        session.evaluation_id.write({'state': 'final', 'claim_date_from': now - timedelta(days=5),
                       'claim_date_to': now - timedelta(days=1)})
        self._dated(self._publish_wizard()).action_apply_state()
        self.assertEqual(session.state, 'published')

    def test_publish_warning_lists_ungraded_subjects(self):
        # Issue #878: only a session with no outcome graded at all is listed (a forgotten subject),
        # not one with some outcomes still empty, the usual state of a term.
        session = self._new_session()
        session.fill_students()
        wizard = self._publish_wizard()
        self.assertIn(session.display_name, wizard.publish_warning)
        session.grade_outcome_line_ids[0].write({'score': 6, 'is_scored': True})
        wizard.invalidate_recordset(['publish_warning'])
        self.assertFalse(wizard.publish_warning)

    def test_publish_warning_leaves_out_the_groups_already_published(self):
        published = self._new_session()
        other = self._second_group()
        late = self.env['ems.grade_subject'].create(
            {'group_id': other.id, 'subject_id': self._sibling_session().subject_id.id, 'round': '1'})
        self.env['ems.outcome'].create({
            'code': 'TGSIB_01RA', 'acronym': 'RA1', 'name': 'Sibling outcome', 'subject_id': late.subject_id.id})
        self.env['ems.enrollment'].create({
            'student_id': self.student1.id, 'group_id': other.id, 'subject_id': late.subject_id.id})
        (published | late).fill_students()
        published.evaluation_id.write(dict(CLAIMS, state='published'))
        late.evaluation_id.state = 'ready'
        wizard = self._publish_wizard()
        wizard.group_ids |= other
        self.assertIn(late.display_name, wizard.publish_warning or '')
        self.assertNotIn(published.display_name, wizard.publish_warning or '')

    def test_state_wizard_needs_a_scope_with_sessions(self):
        hos = self._head_of_studies()
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(hos).create({'mode': 'group'})
        with self.assertRaisesRegex(UserError, 'at least one'):
            self._dated(wizard).action_apply_state()
        with self.assertRaisesRegex(UserError, 'No grade sessions were found'):
            self._dated(self._state_wizard()).action_apply_state()

    def test_a_single_grade_cannot_be_marked_as_provisional(self):
        # Issue #931: only the whole outcome column is marked; what a client sends is dropped.
        session = self._new_session()
        session.fill_students()
        self.assertTrue(session.allow_provisional)
        line = session.grade_outcome_line_ids[0]
        line.with_user(self.teacher_user).write({'score': 6, 'is_scored': True, 'is_provisional': True})
        self.assertFalse(line.is_provisional)
        session.with_user(self.teacher_user).write({'provisional_outcome_ids': [Command.set(line.outcome_id.ids)]})
        column = session.grade_outcome_line_ids.filtered(lambda other: other.outcome_id == line.outcome_id)
        self.assertEqual(column.mapped('is_provisional'), [True, False])  # only the graded ones
        line.with_user(self.teacher_user).write({'is_provisional': False})
        self.assertTrue(line.is_provisional)

    def test_state_wizard_offers_only_adjacent_states(self):
        # Issue #878: the dropdown lists the previous and the next state, next by default.
        session = self._new_session()
        wizard = self._state_wizard()
        self.assertEqual(wizard.allowed_states, 'keep,board')
        self.assertEqual(wizard.target_state, 'keep')
        session.evaluation_id.state = 'board'
        wizard = self._state_wizard()
        self.assertEqual(wizard.allowed_states, 'keep,open,ready')
        # Groups in different states: only what every one can reach.
        other = self.env['ems.grade_subject'].create({'group_id': self._second_group().id, 'subject_id': self.subject.id, 'round': '1'})
        other.evaluation_id.state = 'ready'
        wizard = self._state_wizard(group_ids=[Command.set((self.group | other.group_id).ids)])
        self.assertEqual(wizard.allowed_states, 'keep,board,ready')

    def test_provisional_outcome_column_marks_new_grades(self):
        # Issue #878: a ticked outcome makes every grade entered in it provisional, even typed
        # without the mark; unticked, grades are entered as typed again.
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        self.env['ems.grade_subject'].with_user(self.teacher_user).apply_grade_changes(
            {line.id: {'score': 6, 'is_scored': True, 'is_provisional': False}}, {},
            {session.id: [line.outcome_id.id]})
        self.assertEqual(session.provisional_outcome_ids, line.outcome_id)
        self.assertTrue(line.is_provisional)
        session.with_user(self.teacher_user).write({'provisional_outcome_ids': [Command.clear()]})
        line.with_user(self.teacher_user).write({'score': 7, 'is_scored': True, 'is_provisional': False})
        self.assertFalse(line.is_provisional)

    def test_provisional_outcome_column_applies_to_the_official_import_too(self):
        # Issue #931: the column rules, whoever writes the grade.
        session = self._new_session()
        session.fill_students()
        line = session.grade_outcome_line_ids[0]
        session.provisional_outcome_ids = line.outcome_id
        line.with_context(ems_grade_import_bypass_lock=True).write({'score': 7, 'is_scored': True})
        self.assertTrue(line.is_provisional)

    def test_provisional_outcome_column_refused_when_not_allowed(self):
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.allow_provisional = False
        with self.assertRaises(UserError):
            session.with_user(self.teacher_user).write(
                {'provisional_outcome_ids': [Command.set(session.grade_outcome_line_ids.outcome_id.ids)]})

    def test_portal_grade_rounds_only_published_and_final(self):
        # Issue #878 (#271): the portal shows published and final sessions, never open or board.
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.filtered(lambda line: line.outcome_id == self.outcome1).write({'score': 8, 'is_scored': True})
        session.provisional_outcome_ids = self.outcome1
        session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1).write(
            {'external_score': 6, 'external_is_scored': True})
        self.assertEqual(self.student1._ems_portal_grade_rounds(), [])
        session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1).notes = 'Keep it up'
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        rounds = self.student1._ems_portal_grade_rounds()
        self.assertEqual(rounds[0]['outcome_columns'], 2)
        self.assertEqual(rounds[0]['subjects'][0]['notes'], 'Keep it up')
        self.assertEqual([grade_round['round'] for grade_round in rounds], ['1'])
        subject = rounds[0]['subjects'][0]
        self.assertEqual(subject['code'], 'TGSUB1')
        # RA2 still pending: the internal grade, provisional, as in the grids.
        self.assertEqual(subject['status'], 'provisional')
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        self.assertEqual(subject['score'], subject_line.internal_score)
        outcomes = {outcome['acronym']: outcome for outcome in subject['outcomes']}
        self.assertEqual((outcomes['RA1']['score'], outcomes['RA1']['provisional']), (8, True))
        self.assertIsNone(outcomes['RA2']['score'])
        # Issue #934: the portal and its PDF say so, as for a module without a grade.
        report = self.env['ir.actions.report'].with_context(lang='en_US')
        html = report._render_qweb_html('ems.report_student_grades', self.student1.ids)[0].decode()
        self.assertRegex(html, r'o_ems_grade_pending_outcome[^>]*>Pending<')

    def test_announce_publication_one_email_per_student_and_round(self):
        # Issue #878: ticking "Announce the publication" queues one email per student and round,
        # whatever the number of sessions, with no grades in it.
        mock_outgoing_email(self)
        self.student1.email = 'student.one@example.com'
        self.student2.email = 'student.two@example.com'
        subject2 = self.env['ems.subject'].create({
            'code': 'TGSUB2', 'acronym': 'TGS2', 'name': 'Test Grade Subject 2', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGSUB2_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject2.id})
        sessions = self._new_session()
        for student in (self.student1, self.student2):
            self.env['ems.enrollment'].create({'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject2.id})
        sessions |= self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': subject2.id, 'round': '1', 'teacher_id': self.teacher_employee.id})
        sessions.fill_students()
        sessions.evaluation_id.write(dict(CLAIMS, state='ready'))
        wizard = self._publish_wizard(announce=True).with_context(queue_job__no_delay=True)
        self._dated(wizard).action_apply_state()
        mails = self.env['mail.mail'].search([('email_to', 'in', ['student.one@example.com', 'student.two@example.com'])])
        self.assertEqual(sorted(mails.mapped('email_to')), ['student.one@example.com', 'student.two@example.com'])
        self.assertIn('/my/calificaciones', mails[0].body_html)
        self.assertNotIn('TGSUB1', mails[0].body_html)

    def test_only_head_of_studies_sets_allow_provisional(self):
        session = self._new_session()
        with self.assertRaises(UserError):
            session.evaluation_id.with_user(self.teacher_user).write({'allow_provisional': False})
        session.evaluation_id.with_user(self._head_of_studies()).write({'allow_provisional': False})
        self.assertFalse(session.allow_provisional)

    def test_student_tutor_edits_their_student_in_another_groups_session(self):
        # Issue #878: a 2nd-year student repeating a 1st-year module is followed by their own
        # tutor, who edits that grade in the 1st-year group's session; not the other students'.
        tutor_user, tutor_employee = self._make_teacher('test_tutor_2nd_year', 'Tutor 2nd Year')
        group2 = self.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': tutor_employee.id,
        })
        repeater = self.env['res.partner'].create({
            'name': 'Student Repeater', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group2.id,
        })
        self.env['ems.enrollment'].create({
            'student_id': repeater.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
        })
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.state = 'board'
        lines = session.grade_outcome_line_ids
        repeater_line = lines.filtered(lambda line: line.student_id == repeater)[0]
        # Issue #1021: saved as the screen does, with what it loaded and nothing cached (a real
        # request), since the check for somebody else's changes names the session the tutor cannot read.
        Session = self.env['ems.grade_subject'].with_user(tutor_user)

        def save(loaded_score, score):
            self.env.invalidate_all()
            return Session.apply_grade_changes(
                {str(repeater_line.id): {'score': score, 'is_scored': True}}, {},
                loaded={'outcomes': {str(repeater_line.id): {'score': loaded_score, 'is_scored': bool(loaded_score)}}})

        self.assertIs(save(0, 7), True)
        self.assertEqual(repeater_line.score, 7)
        repeater_line.score = 8
        conflicts = save(7, 6)['conflicts']
        self.assertEqual([conflict['column'] for conflict in conflicts],
                         [f"{self.subject.acronym} {repeater_line.outcome_id.acronym}"])
        self.assertEqual(repeater_line.score, 8)
        other_line = lines.filtered(lambda line: line.student_id == self.student1)[0]
        with self.assertRaises(AccessError):
            other_line.with_user(tutor_user).write({'score': 7, 'is_scored': True})
        # The tutors' view reads the student's lines by their tutor, with the group they follow.
        subject_lines = self.env['ems.grade_subject_line'].with_user(tutor_user).search_read(
            [('student_id.tutor_id.user_id', '=', tutor_user.id), ('evaluation_state', 'in', ['open', 'board'])],
            ['student_id', 'tutorship_group_id'])
        self.assertEqual([line['student_id'][0] for line in subject_lines], [repeater.id])
        self.assertEqual(subject_lines[0]['tutorship_group_id'][0], group2.id)

    # ------------------------------------------------------------------
    # Ready to publish (issue #921)
    # ------------------------------------------------------------------
    def _ready_session(self):
        tutor_user, tutor_employee = self._make_teacher('test_tutor_ready', 'Tutor Ready')
        self.group.tutor_id = tutor_employee
        session = self._new_session()
        session.fill_students()
        session.evaluation_id.write(dict(CLAIMS, state='ready'))
        return session, tutor_user

    def test_ready_to_publish_is_between_board_and_published(self):
        session = self._new_session()
        session.evaluation_id.write(dict(CLAIMS, state='board'))
        hos_session = session.evaluation_id.with_user(self._head_of_studies())
        with self.assertRaises(UserError):
            hos_session.write({'state': 'published'})
        for state in ('ready', 'board', 'ready', 'published', 'ready'):
            hos_session.write({'state': state})
        self.assertEqual(session.state, 'ready')

    def test_ready_to_publish_teachers_and_tutor_change_nothing(self):
        session, tutor_user = self._ready_session()
        line = session.grade_outcome_line_ids[0]
        subject_line = session.grade_subject_line_ids[0]
        for user in (self.teacher_user, tutor_user):
            self.assertFalse(session.with_user(user).can_edit)
            self.assertFalse(session.with_user(user).can_edit_analysis)
            for record, vals in ((line, {'score': 5, 'is_scored': True}), (subject_line, {'notes': 'Late'}),
                                 (session, {'provisional_outcome_ids': [Command.set(self.outcome1.ids)]}),
                                 (session, {'analysis_results': 'Late'})):
                with self.assertRaises(UserError):
                    record.with_user(user).write(vals)

    def test_ready_to_publish_head_of_studies_corrects_grades(self):
        session, _tutor_user = self._ready_session()
        line = session.grade_outcome_line_ids[0]
        subject_line = session.grade_subject_line_ids.filtered(lambda s: s.student_id == line.student_id)
        director = create_role_user(self, 'director', 'test_director_ready921')
        for user, score in ((self._head_of_studies(), 6), (director, 7)):
            self.assertTrue(session.with_user(user).can_edit)
            session.with_user(user).apply_grade_changes(
                {str(line.id): {'score': score, 'is_scored': True}}, {str(subject_line.id): {'notes': 'Checked'}})
            self.assertEqual((line.score, subject_line.notes), (score, 'Checked'))

    def test_head_of_studies_corrects_any_grade_not_published(self):
        session, _tutor_user = self._ready_session()
        line = session.grade_outcome_line_ids[0]
        hos = self._head_of_studies()
        for state, score in (('open', 5), ('board', 6), ('ready', 7)):
            session.evaluation_id.state = state
            self.assertTrue(session.with_user(hos).can_edit, state)
            line.with_user(hos).write({'score': score, 'is_scored': True})
            self.assertEqual(line.score, score)
        for state in ('published', 'final'):
            session.evaluation_id.state = state
            self.assertFalse(session.with_user(hos).can_edit)
            with self.assertRaises(Exception):
                line.with_user(hos).write({'score': 5, 'is_scored': True})

    def test_ready_to_publish_is_not_in_the_portal(self):
        session, _tutor_user = self._ready_session()
        self.assertFalse(self.student1._ems_portal_grade_rounds())

    def test_only_the_head_of_studies_of_the_branch_overrides_the_centre_grade(self):
        """Issue #928: neither teachers nor tutors, and a Head of Studies only over their own branch
        and until the grades are published; the administrator always."""
        create_head_of_studies_branch(self, 'TGS928', self.teacher_employee)
        own_head, other_head = self.head_of_studies, self.other_head_of_studies
        session = self._new_session()
        session.fill_students()
        line = session.grade_subject_line_ids[0]
        vals = {'is_overridden': True, 'internal_score': 9}
        self.assertTrue(session.with_user(own_head).can_override)
        self.assertFalse(session.with_user(self.teacher_user).can_override)
        with self.assertRaises(UserError):
            line.with_user(self.teacher_user).write(vals)
        session.evaluation_id.state = 'published'
        self.assertFalse(session.with_user(own_head).can_override)
        with self.assertRaises(UserError):
            line.with_user(own_head).write(vals)
        session.evaluation_id.state = 'ready'
        self.assertFalse(session.with_user(other_head).can_override)
        with self.assertRaises(UserError):
            line.with_user(other_head).write(vals)
        for user in (own_head, create_role_user(self, 'director', 'test_director928')):
            self.env.company.director_id = self.env['hr.employee'].search([('user_id', '=', user.id)]) or \
                self.env['hr.employee'].create({'name': 'Director 928', 'user_id': user.id, 'employee_type': 'teacher'})
            self.assertTrue(session.with_user(user).can_override, user.login)
        line.with_user(own_head).write(vals)
        self.assertEqual((line.is_overridden, line.internal_score), (True, 9))
        admin = create_role_user(self, 'academic_admin', 'test_admin928')
        session.evaluation_id.state = 'open'
        line.with_user(admin).write({'is_overridden': False})
        self.assertFalse(line.is_overridden)

    def test_a_provisional_outcome_marks_the_centre_grade(self):
        """Issue #929: every outcome graded, one of them provisional: the centre and final grades are
        not definitive yet, in the grids and in the portal."""
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student1)
        lines.write({'score': 8, 'is_scored': True})
        subject_line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student1)
        subject_line.write({'external_score': 7, 'external_is_scored': True})
        self.assertFalse(subject_line.internal_is_provisional)
        session.provisional_outcome_ids = lines[0].outcome_id
        self.assertEqual((subject_line.internal_is_provisional, subject_line.has_final), (True, True))
        session.evaluation_id.write(dict(CLAIMS, state='published'))
        self.assertTrue(self.student1._ems_portal_grade_rounds()[0]['subjects'][0]['asterisk'])
        subject_line.write({'is_overridden': True, 'internal_score': 8})
        self.assertFalse(subject_line.internal_is_provisional)

    def test_portal_marks_the_grades_that_will_not_change(self):
        session = self._new_session()
        session.fill_students()
        lines = session.grade_outcome_line_ids
        for student, outcome, score in (
                (self.student1, self.outcome1, 8), (self.student1, self.outcome2, 6),
                (self.student2, self.outcome1, 3), (self.student2, self.outcome2, 7)):
            lines.filtered(lambda l: l.student_id == student and l.outcome_id == outcome).write(
                {'score': score, 'is_scored': True})

        # The module's final grade also needs its work placement.
        session.grade_subject_line_ids.write({'external_score': 7, 'external_is_scored': True})

        def locked(student):
            subject = student._ems_portal_grade_rounds()[0]['subjects'][0]
            return subject['locked'], [outcome['locked'] for outcome in subject['outcomes']]

        session.evaluation_id.write(dict(CLAIMS, state='published'))
        self.assertEqual(locked(self.student1), (False, [False, False]))
        session.evaluation_id.state = 'final'
        self.assertEqual(locked(self.student1), (True, [True, True]))
        # Not the failed outcome, nor then the module.
        self.assertEqual(locked(self.student2), (False, [False, True]))
        session.provisional_outcome_ids = self.outcome2
        # Neither the provisional column, nor the modules built on it.
        self.assertEqual(locked(self.student1), (False, [True, False]))
        self.assertEqual(locked(self.student2), (False, [False, False]))
        # The portal and the PDF share the table: a padlock per definitive grade.
        for student, padlocks in ((self.student1, 1), (self.student2, 0)):
            html = self.env['ir.actions.report']._render_qweb_html('ems.report_student_grades', student.ids)[0].decode()
            self.assertEqual(html.count('o_ems_grade_locked'), padlocks)
