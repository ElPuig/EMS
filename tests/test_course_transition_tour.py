from unittest.mock import patch

from odoo.tests import tagged, HttpCase

from .common import create_role_user, previous_course


@tagged('post_install', '-at_install')
class TestCourseTransitionTour(HttpCase):

    def test_course_transition_preview_tour(self):
        # The tour stops at the preview on purpose: the apply deletes the operational
        # records of the outgoing course and cannot be undone. It is covered by the
        # TransactionCase tests of tests/test_course_transition.py, which roll back.
        # To observe this tour in a real browser during development:
        #   self.start_tour("/odoo", "course_transition_preview_tour", login="admin", watch=True)
        self.start_tour("/odoo", "course_transition_preview_tour", login="admin")

    def test_course_transition_progress_tour(self):
        user = create_role_user(self, 'academic_admin', 'course_transition_progress')
        target = self.env['ems.course'].create({'start': 2097, 'end': 2098})
        Transition = self.env['ems.course_transition']
        Transition.search([]).state = 'done'
        run = Transition.create({'source_course_id': previous_course(self.env, target).id, 'target_course_id': target.id,
                                 'user_id': user.id, 'record_total': 100, 'record_count': 40})
        action = Transition.with_user(user).action_open_transition()
        self.assertEqual((action['res_model'], action['res_id']), (run._name, run.id))
        reads, web_read = [], type(run).web_read

        def read_until_it_ends(records, specification):
            values = web_read(records, specification)
            if records == run:
                reads.append(1)
                if len(reads) >= 3:  # the request that reads cannot write
                    values[0].update(state='done', applied=True, course_changed=True)
            return values
        with patch.object(type(run), 'web_read', read_until_it_ends):
            self.start_tour("/odoo", "course_transition_progress_tour", login='course_transition_progress')
        self.assertGreaterEqual(len(reads), 3)
