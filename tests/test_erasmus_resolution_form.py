# -*- coding: utf-8 -*-
"""Issue #1065 - a resolution's form: its lists as steps, what comes now with at most one button, and
who is on it, folded by result."""
from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests.common import tagged

from .common import create_role_user
from .test_erasmus_group_mobility import ErasmusGroupMobilityCase
from .test_erasmus_resolution import ErasmusResolutionCase
from .test_erasmus_staff import ErasmusStaffCase


def read_as(resolution, user):
    resolution.invalidate_recordset()
    return resolution.with_user(user).with_context(lang='en_US')


def rail(record):
    """[(list, state)] as the steps show them, and the one on screen."""
    items = html.fromstring(str(record.rail_html)).findall('.//li')
    return ([(item.get('data-block'), item.get('data-state')) for item in items],
            [item.get('data-block') for item in items if item.get('aria-current')])


@tagged('post_install', '-at_install')
class TestErasmusResolutionForm(ErasmusResolutionCase):

    def _now(self, resolution, user=None):
        record = read_as(resolution, user or self.erasmus_user)
        return record.now_title, record.now_action

    def test_an_admission_list_from_draft_to_published(self):
        self._scored_call()
        resolution = self._resolution('admission')
        record = read_as(resolution, self.erasmus_user)
        self.assertEqual((record.title, record.header_line), ("Admission list", self.call.name))
        self.assertEqual(self._now(resolution), ("Prepare the admission list", 'prepare'))
        self.assertEqual(rail(record), ([('admission', 'now'), ('provisional', 'next'), ('definitive', 'next')],
                                        ['admission']))
        self.assertIn("Admission list: to prepare", str(record.rail_html))
        resolution.action_prepare()
        self.assertEqual(self._now(resolution), ("Publish the admission list", 'publish'))
        record = read_as(resolution, self.erasmus_user)
        self.assertIn("Admission list: to publish", str(record.rail_html))
        self.assertEqual((len(record.selected_line_ids), record.selected_summary, record.reserve_summary,
                          record.excluded_summary), (2, "2 students", "None", "None"))
        resolution.action_publish()
        title, action = self._now(resolution)
        self.assertTrue(title.startswith("Published on "))
        self.assertFalse(action)
        self.assertIn(self.erasmus_user.name, read_as(resolution, self.erasmus_user).now_text)

    def test_each_result_in_its_own_line_and_the_earlier_lists_done(self):
        first, second = self._scored_call()
        self._publish('admission')
        self.call.claims_deadline = fields.Datetime.now() + timedelta(days=7)
        resolution = self._resolution('provisional')
        resolution.action_prepare()
        record = read_as(resolution, self.erasmus_user)
        self.assertEqual(record.selected_line_ids.application_id, first)
        self.assertEqual(record.reserve_line_ids.application_id, second)
        self.assertFalse(record.excluded_line_ids or record.not_selected_line_ids)
        self.assertEqual((record.selected_summary, record.reserve_summary), ("1 student", "1 student"))
        self.assertEqual(rail(record), ([('admission', 'past'), ('provisional', 'now'), ('definitive', 'next')],
                                        ['provisional']))
        self.assertEqual(len(resolution.line_ids), 2, "The frozen lines are the same ones")

    def test_a_published_list_is_done_and_still_the_one_on_screen(self):
        self._scored_call()
        admission = self._publish('admission')
        self._resolution('provisional').action_prepare()
        self.assertEqual(rail(read_as(admission, self.erasmus_user)), (
            [('admission', 'past'), ('provisional', 'next'), ('definitive', 'next')], ['admission']))

    def test_only_whoever_can_publish_is_told_to(self):
        self._scored_call()
        technician = create_role_user(self, 'erasmus', 'test_resolution_technician')
        resolution = self._resolution('admission')
        self.assertEqual(self._now(resolution, technician)[1], 'prepare')
        self.assertEqual(self._now(resolution, self.hos_user), ("The list is not prepared yet", False))
        resolution.action_prepare()
        waiting = ("Waiting for the Erasmus coordinator", False)
        self.assertEqual(self._now(resolution, technician), waiting)
        self.assertEqual(self._now(resolution, self.hos_user), waiting)

    def test_a_rectification_is_one_more_step_and_asks_for_its_explanation(self):
        self._scored_call()
        definitive = self._publish_up_to_definitive()
        rectification = self._resolution('rectification')
        rectification.action_prepare()
        self.assertEqual(self._now(rectification), ("Explain what the rectification corrects", False))
        self.assertEqual(read_as(rectification, self.erasmus_user).notes_summary, "No notes")
        rectification.notes = 'The score of an interview'
        self.assertEqual(self._now(rectification), ("Publish the rectification", 'publish'))
        record = read_as(rectification, self.erasmus_user)
        self.assertEqual(record.notes_summary, 'The score of an interview')
        self.assertEqual(rail(record), ([('admission', 'past'), ('provisional', 'past'), ('definitive', 'past'),
                                         ('rectification', 'now')], ['rectification']))
        self.assertEqual(len(rail(read_as(definitive, self.erasmus_user))[0]), 3)

    def test_too_many_places_leaves_nothing_to_publish(self):
        first, _second = self._scored_call()
        self._publish_up_to_definitive()
        first.offer_ids.action_accept()
        rectification = self._resolution('rectification', notes='One more place')
        rectification.action_prepare()
        rectification.line_ids.sudo().write({'result': 'selected'})
        self.assertTrue(rectification.places_warning)
        self.assertEqual(self._now(rectification), ("It cannot be published yet", False))

    def test_a_new_resolution_has_no_steps_yet(self):
        new = self.env['ems.erasmus.resolution'].with_user(self.erasmus_user).with_context(lang='en_US').new({})
        self.assertEqual(new.title, "New resolution")
        self.assertFalse(new.rail_html or new.now_action)


@tagged('post_install', '-at_install')
class TestErasmusResolutionFormStaff(ErasmusStaffCase):

    def test_staff_are_people_not_students(self):
        self._admitted(0)
        self.staff_call.action_close()
        resolution = self.env['ems.erasmus.resolution'].create({'call_id': self.staff_call.id, 'kind': 'admission'})
        resolution.action_prepare()
        self.assertEqual(read_as(resolution, self.erasmus_user).selected_summary, "1 person")


@tagged('post_install', '-at_install')
class TestErasmusResolutionFormGroup(ErasmusGroupMobilityCase):

    def test_a_group_mobility_has_no_admission_list(self):
        self._ranked()
        self.mobility.with_user(self.leader_user).action_submit_proposal()
        self._publish_provisional()
        resolution = self.mobility.resolution_ids
        record = read_as(resolution, self.coordinator_user)
        self.assertEqual((record.title, record.header_line), ("Provisional resolution", self.mobility.name))
        self.assertEqual(rail(record), ([('provisional', 'past'), ('definitive', 'next')], ['provisional']))
        self.assertEqual((record.selected_summary, record.reserve_summary), ("8 students", "2 students"))
        self.assertEqual(sum(map(len, (record.selected_line_ids, record.reserve_line_ids, record.excluded_line_ids,
                                       record.not_selected_line_ids))), len(resolution.line_ids))
