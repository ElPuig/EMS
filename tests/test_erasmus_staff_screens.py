from datetime import date, timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged

from ..models.erasmus.application import (FIRST_STAFF_MOBILITY_SCORES, SENIORITY_SCORES, STAFF_LANGUAGE_SCORES)
from ..models.erasmus.plan_rating import PLAN_MAX_SCORE
from .test_erasmus import PDF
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


@tagged('post_install', '-at_install')
class TestErasmusStaffApplicationForm(ErasmusStaffScreensCase):
    """The application in three steps: a temporary form over the application, which keeps every answer."""

    def _open(self, index=0):
        """The form as the call's button opens it."""
        action = self._call(index).action_staff_apply()
        self.assertEqual((action['res_model'], action['target']), ('ems.erasmus.staff.application.wizard', 'current'),
                         "A page, not a dialog.")
        return self._as(index)[action['res_model']].browse(action['res_id'])

    def test_what_is_written_comes_back_as_it_was(self):
        form = self._open()
        self.assertEqual((form.step, form.display_name), ('plan', "My application"))
        form.write({'proposal_a': 'Half a proposal'})  # leaving the page or closing the tab saves just this
        application = form.application_id
        self.assertEqual((application.proposal_a, application.state), ('Half a proposal', 'draft'))
        again = self._open()
        self.assertNotEqual(again, form)
        self.assertEqual((again.proposal_a, again.proposal_b), ('Half a proposal', False))
        again.write({'declared_centre_start_date': date(2015, 9, 17), 'declared_language_level': 'c1',
                     'image_consent': True, 'support_needs': 'Test need', 'applicant_notes': 'Test note'})
        last = self._open()
        self.assertEqual((last.proposal_a, last.declared_centre_start_date, last.declared_language_level,
                          last.image_consent, last.support_needs, last.applicant_notes),
                         ('Half a proposal', date(2015, 9, 1), 'c1', True, 'Test need', 'Test note'))

    def test_the_steps_only_move_the_form(self):
        self._draft(**STAFF_PLAN)
        form = self._open()
        for action, step in (('action_go_about', 'about'), ('action_go_review', 'review'), ('action_go_about', 'about'),
                             ('action_go_plan', 'plan')):
            self.assertFalse(getattr(form, action)())
            self.assertEqual(form.step, step)
            self.assertIn(f"data-block='{step}' data-state='now'", form.rail_html)
        application = form.application_id
        self.assertEqual((application.state, application.proposal_a), ('draft', STAFF_PLAN['proposal_a']))
        # Moving never writes back what the form was opened with.
        application.sudo().proposal_a = 'Changed in another tab'
        form.action_go_about()
        self.assertEqual(application.proposal_a, 'Changed in another tab')

    def test_what_is_missing_is_what_submitting_asks_for(self):
        self.staff_employees[0].identification_id = False
        form = self._open()
        for expected, values in ((5, {}), (4, {'proposal_a': STAFF_PLAN['proposal_a']}),
                                 (3, {'proposal_b': STAFF_PLAN['proposal_b']}),
                                 (2, {'declared_centre_start_date': date(2015, 9, 1)})):
            form.write(values)
            form.invalidate_recordset()
            self.assertEqual(form.missing_html.count('<li>'), expected)
            with self.assertRaises(UserError):
                form.action_save_submit()
        form.application_id.sudo()._ems_portal_save({}, {self.id_document.id: [('id.pdf', PDF)]})
        form.invalidate_recordset()
        self.assertEqual(form.missing_html.count('<li>'), 1, "Only the identity document, which goes in My Profile.")
        self.staff_employees[0].identification_id = '33333333P'
        self.env.invalidate_all()
        self.assertFalse(form.missing_html)
        form.action_save_submit()
        self.assertEqual(form.application_id.state, 'submitted')

    def test_the_form_is_only_for_its_own_application(self):
        other, form = self._draft(1), self._open()
        with self.assertRaises(AccessError):
            form.write({'application_id': other.id, 'proposal_a': 'Written by another teacher'})
        self.assertFalse(other.sudo().proposal_a)

    def test_the_examples_name_the_entity_and_the_dates(self):
        """The committee gives a point for a specific entity and dates: the example shows both, in every language."""
        view = self.env.ref('ems.view_erasmus_staff_application_wizard_form')
        for lang in ('en_US', 'ca_ES', 'es_ES'):
            form = etree.fromstring(view.with_context(lang=lang).arch_db)
            for name, entity, days in (('proposal_a', 'Escola Profissional Exemplo', ('14', '18')),
                                       ('proposal_b', 'Accademia Esempio', ('5', '9'))):
                example = form.xpath(f"//field[@name='{name}'][@placeholder]")[0].get('placeholder')
                for part in (entity, *days):
                    self.assertIn(part, example, f"{lang}, {name}")
