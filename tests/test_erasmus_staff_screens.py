from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.tests.common import tagged

from ..models.erasmus.application import (FIRST_STAFF_MOBILITY_SCORES, SENIORITY_SCORES, STAFF_LANGUAGE_SCORES)
from ..models.erasmus.plan_rating import PLAN_MAX_SCORE
from .test_erasmus_mobility import ErasmusStaffMobilityCase
from .test_erasmus_staff import STAFF_PLAN


class ErasmusStaffScreensCase(ErasmusStaffMobilityCase):
    """Issue #1065, part 3: what a teacher who applies reads on each screen. Always as the teacher."""

    def _as(self, index=0):
        return self.env(user=self.staff_users[index], context={'lang': 'en_US'})

    def _call(self, index=0):
        self.env.flush_all()
        self.env.invalidate_all()
        return self._as(index)['ems.erasmus.call'].browse(self.staff_call.id)

    def _draft(self, index=0, **answers):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[index].partner_id)
        if answers:
            application._ems_portal_save(answers, {})
        return self._as(index)['ems.erasmus.application'].browse(application.id)


@tagged('post_install', '-at_install')
class TestErasmusStaffCallScreen(ErasmusStaffScreensCase):

    def test_what_the_call_offers_now(self):
        close = self.staff_call._ems_local_format(self.staff_call.date_close)
        call = self._call()
        self.assertEqual((call.staff_now_action, call.staff_now_title), ('start', "Submit your application"))
        self.assertIn(close, call.staff_now_text, "The deadline, with its hour.")
        self._draft()
        call = self._call()
        self.assertEqual((call.staff_now_action, call.staff_now_title), ('continue', "Finish your application"))
        self.assertIn(close, call.staff_now_text)
        self._apply(0)
        call = self._call()
        self.assertEqual((call.staff_now_action, call.staff_now_title), ('open', "Your application"))
        self.assertIn('reviewing your application', call.staff_now_text)
        self.assertEqual(self._call(1).staff_now_action, 'start', "Another teacher's screen says nothing about it.")

    def test_a_call_not_open_has_no_button(self):
        now = fields.Datetime.now()
        self.staff_call.sudo().write({'date_open': now + timedelta(days=2)})
        call = self._call()
        self.assertEqual((call.staff_now_action, call.staff_now_title), (False, "It is not open yet"))
        self.staff_call.sudo().write({'date_open': now - timedelta(days=9), 'date_close': now - timedelta(days=1)})
        call = self._call()
        self.assertEqual((call.staff_now_action, call.staff_now_title),
                         (False, "It no longer takes applications"))

    def test_the_points_said_are_the_real_ones(self):
        """The call's screen says in words what the code scores."""
        form = etree.fromstring(self.env.ref('ems.view_erasmus_call_staff_form').with_context(lang='en_US').arch_db)
        said = " ".join(form.xpath("//details[hasclass('o_ems_fold_points')]")[0].itertext())
        for text in (f"Up to {PLAN_MAX_SCORE} points", f"{FIRST_STAFF_MOBILITY_SCORES['yes']:.0f} point",
                     *(f"{level.upper()}, {points:g}" for level, points in STAFF_LANGUAGE_SCORES.items()),
                     f"Up to {max(SENIORITY_SCORES.values()):.0f} points"):
            self.assertIn(text, said)
