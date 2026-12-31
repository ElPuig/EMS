from lxml import etree

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase

from .common import create_level_study_group, create_role_user


class TestTeaching(TransactionCase):
    """_sync_from_schedule() is already covered by test_ems_teaching_sync.py — this file
    covers the model's own CRUD/constraint/access behaviour."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.teacher = cls.env['hr.employee'].create({
            'name': 'Test Teaching Teacher', 'employee_type': 'teacher',
        })
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TST_TCH_SUBJ', 'acronym': 'TTS', 'name': 'Test Subject for Teaching',
        })
        cls.level, cls.study, cls.group = create_level_study_group(cls, 'TSTT', level={'name': 'Test Level (Teaching)'}, study={
            'code': 'TSTT01', 'name': 'Test Study (Teaching)',
        }, group={'acronym': 'TT1'})
        cls.test_teaching = cls.env['ems.teaching'].create({
            'teacher_id': cls.teacher.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id,
        })

    def test_duplicate_active_triple_blocked(self):
        with self.assertRaises(ValidationError):
            self.env['ems.teaching'].create({
                'teacher_id': self.teacher.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
            })

    def test_archived_duplicate_allowed(self):
        self.test_teaching.active = False
        teaching = self.env['ems.teaching'].create({
            'teacher_id': self.teacher.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
        })
        self.assertTrue(teaching.id)

    def test_display_name_is_subject_display_name(self):
        self.assertEqual(self.test_teaching.display_name, self.subject.display_name)

    def test_inuse_group_ids_excludes_other_subjects(self):
        other_subject = self.env['ems.subject'].create({
            'code': 'TST_TCH_SUBJ2', 'acronym': 'TTS2', 'name': 'Other Subject',
        })
        teaching = self.env['ems.teaching'].new({
            'teacher_id': self.teacher.id, 'subject_id': other_subject.id,
        })
        self.assertNotIn(self.group.id, teaching.inuse_group_ids.ids)

    # --- unlink() clearing a stale ems.group.tutor_id (2026-09-01) ---------------------------
    # See plans/course_transition_stale_teacher_assignments.md - a group's tutoring is itself
    # recorded as an ordinary ems.teaching row on the group's own tutoring subject
    # (subject_id.is_tutorship); losing that row must not leave tutor_id pointing at a teacher
    # who no longer actually holds the tutorship.

    def test_unlink_tutorship_teaching_clears_group_tutor(self):
        tutorship_subject = self.env['ems.subject'].create({
            'code': 'TST_TCH_TUT', 'acronym': 'TUTT', 'name': 'Test Tutorship Subject', 'is_tutorship': True,
        })
        group = self.env['ems.group'].create({
            'course': 5, 'acronym': 'TT9', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': self.teacher.id,
        })
        teaching = self.env['ems.teaching'].create({
            'teacher_id': self.teacher.id, 'group_id': group.id, 'subject_id': tutorship_subject.id,
        })

        teaching.unlink()

        self.assertFalse(group.tutor_id)

    def test_unlink_non_tutorship_teaching_leaves_tutor_untouched(self):
        group = self.env['ems.group'].create({
            'course': 6, 'acronym': 'TT10', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': self.teacher.id,
        })
        teaching = self.env['ems.teaching'].create({
            'teacher_id': self.teacher.id, 'group_id': group.id, 'subject_id': self.subject.id,
        })

        teaching.unlink()

        self.assertEqual(group.tutor_id, self.teacher)

    def test_unlink_tutorship_teaching_leaves_a_different_current_tutor_untouched(self):
        # A manual reassignment in between must never be clobbered by a stale unlink - the
        # cleanup only ever fires while 'tutor_id' still matches the teacher losing the row.
        tutorship_subject = self.env['ems.subject'].create({
            'code': 'TST_TCH_TUT2', 'acronym': 'TUTT2', 'name': 'Test Tutorship Subject 2', 'is_tutorship': True,
        })
        other_teacher = self.env['hr.employee'].create({
            'name': 'Test Teaching Teacher Other', 'employee_type': 'teacher',
        })
        group = self.env['ems.group'].create({
            'course': 7, 'acronym': 'TT11', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': self.teacher.id,
        })
        teaching = self.env['ems.teaching'].create({
            'teacher_id': self.teacher.id, 'group_id': group.id, 'subject_id': tutorship_subject.id,
        })
        group.tutor_id = other_teacher.id

        teaching.unlink()

        self.assertEqual(group.tutor_id, other_teacher)

    # --- Issue #891: only the administrator edits it by hand -----------------------------------

    def _offered_operations(self, user, view_type):
        """What the screen offers `user`: New, Edit and Delete, as the web client reads them."""
        action = self.env.ref('ems.action_teaching_tree')
        arch = etree.fromstring(self.env['ems.teaching'].with_user(user).get_views(
            [(view.id, kind) for view, kind in ((self.env.ref('ems.view_teaching_list'), 'list'),
                                                (self.env.ref('ems.view_teaching_form'), 'form'))],
            {'action_id': action.id})['views'][view_type]['arch'])
        return {name for name in ('create', 'edit', 'delete') if arch.get(name, 'True').lower() not in ('false', '0')}

    def test_screen_only_offers_editing_to_the_administrator(self):
        for role, expected in (('head_of_studies', set()), ('director', set()),
                               ('academic_admin', {'create', 'edit', 'delete'})):
            user = create_role_user(self, role, f'test_teaching_screen_{role}')
            for view_type in ('list', 'form'):
                with self.subTest(role=role, view_type=view_type):
                    self.assertEqual(self._offered_operations(user, view_type), expected)
            # The web client offers Archive whenever 'active' isn't readonly.
            active = self.env['ems.teaching'].with_user(user).fields_get(['active'], ['readonly'])['active']
            self.assertEqual(active['readonly'], not expected, role)

    def test_studies_management_cannot_edit_through_the_employee(self):
        # They do write employees, so the one2many must not be a way round the model's own rights.
        for role in ('head_of_studies', 'director'):
            teacher = self.teacher.with_user(create_role_user(self, role, f'test_teaching_employee_{role}'))
            teacher.check_access('write')
            for command in (
                (0, 0, {'group_id': self.group.id, 'subject_id': self.env['ems.subject'].create({
                    'code': f'TST_TCH_{role}', 'acronym': f'T{role[:3]}', 'name': f'Test Subject {role}'}).id}),
                (1, self.test_teaching.id, {'active': False}),
                (2, self.test_teaching.id),
            ):
                with self.subTest(role=role, command=command[0]), self.assertRaises(AccessError):
                    teacher.write({'teaching_ids': [command]})
