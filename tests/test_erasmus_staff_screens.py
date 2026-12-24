from datetime import date, timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged
from odoo.tools.safe_eval import safe_eval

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


@tagged('post_install', '-at_install')
class TestErasmusStaffFollowUp(ErasmusStaffScreensCase):
    """The application's follow-up: the path, one sentence with what comes now, and its buttons."""

    def _own(self, application, index=0):
        self.env.flush_all()
        self.env.invalidate_all()
        return self._as(index)['ems.erasmus.application'].browse(application.id)

    def _now(self, application):
        """(step of the path, title) as the applicant reads them."""
        own = self._own(application)
        here = etree.fromstring(own.staff_rail_html).xpath("//li[@data-state='now']/@data-block")
        return here and here[0], own.staff_now_title

    def _buttons(self, application):
        """The actions in the blue block for this application, by their own conditions."""
        own = self._own(application)
        form = etree.fromstring(self.env.ref('ems.view_erasmus_application_staff_form').arch_db)
        values = {name: own[name] for name in ('state', 'staff_editable', 'staff_can_submit', 'staff_claimable',
                                               'staff_offer_id', 'staff_mobility_id')}
        return [(button.get('name'), 'o_ems_path_primary' in button.get('class'))
                for button in form.xpath("//div[hasclass('o_ems_path_now')]//button")
                if not safe_eval(button.get('invisible'), dict(values))]

    def test_until_it_is_admitted(self):
        application = self._draft(proposal_a='Half a proposal')
        self.assertEqual(self._now(application), ('application', "Finish your application"))
        self.assertEqual(self._buttons(application), [('action_staff_edit', True)])
        application = self._apply(0)
        self.assertEqual(self._now(application), ('review', "Your application is submitted"))
        self.assertEqual(self._buttons(application), [('action_staff_edit', False)], "It can still be changed.")
        own = self._own(application)
        self.assertIn(self.staff_call._ems_local_format(self.staff_call.date_close), own.staff_now_text)
        self.assertFalse(own.staff_result_text)
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        self.assertEqual(self._now(application), ('rating', "Your application is admitted"))

    def test_corrections_are_submitted_from_the_blue_block(self):
        application = self._apply(0)
        self.staff_call.action_close()
        line = application.document_ids.filtered(lambda line: line.call_document_id == self.id_document)
        line.write({'review_state': 'needs_change', 'review_comment': 'Test comment'})
        self.staff_call.sudo().subsanation_deadline = fields.Datetime.now() + timedelta(days=3)
        application._ems_request_subsanation()
        self.assertEqual(self._now(application), ('review', "Correct your documents"))
        self.assertEqual(self._buttons(application), [('action_staff_submit', True)])
        own = self._own(application)
        self.assertEqual((own.staff_documents_todo, own.staff_documents_text), (1, "1 to hand in"))
        self.assertIn(self.staff_call._ems_local_format(self.staff_call.subsanation_deadline), own.staff_now_text)

    def test_the_place_is_accepted_or_renounced_in_view(self):
        mobility = self._accepted_staff()
        accepted, second = mobility.application_id, self.staff_call.application_ids.filtered(
            lambda application: application.partner_id == self.staff_users[1].partner_id)
        self.assertEqual(self._now(accepted), ('mobility', "The place is yours"))
        self.assertEqual(self._buttons(accepted), [('action_staff_open_mobility', True)])
        offer = second.offer_ids
        self.assertEqual(offer.state, 'pending')
        own = self._own(second, index=1)
        self.assertEqual(own.staff_now_title, "You have a place! Do you accept it?")
        self.assertIn(self.staff_call._ems_local_format(offer.deadline), own.staff_now_text)
        self.assertIn("data-block='place' data-state='now'", own.staff_rail_html)
        form = etree.fromstring(self.env.ref('ems.view_erasmus_application_staff_form').arch_db)
        answers = form.xpath("//div[hasclass('o_ems_path_now')]//button[@invisible='not staff_offer_id']")
        self.assertEqual([(button.get('name'), bool(button.get('confirm'))) for button in answers],
                         [('action_staff_accept_offer', True), ('action_staff_renounce_offer', False)],
                         "The same questions as ever: accepting asks, renouncing opens its dialog.")
        offer.action_renounce(False)
        own = self._own(second, index=1)
        self.assertEqual((own.staff_now_title, own.staff_now_text), ("You have renounced the place", False))

    def test_the_result_is_only_their_own(self):
        application = self._accepted_staff().application_id
        own = self._own(application)
        line = own.resolution_line_ids.filtered(lambda line: line.kind == 'definitive')
        self.assertTrue(line.rank)
        self.assertEqual(own.staff_result_text, f"Position {line.rank}, with {line.score_total:g} points")
        # Another teacher reads nothing of it, not even by asking for the fields.
        with self.assertRaises(AccessError):
            self._own(application, index=1).read(['staff_result_text'])
        other = self._own(application, index=1)
        self.assertEqual((other.staff_result_text, other.staff_now_title, other.staff_rail_html),
                         (False, False, False))
        team = self.env(user=self.erasmus_user)['ems.erasmus.application'].browse(application.id)
        self.assertEqual((team.staff_now_title, team.staff_rail_html, team.staff_result_text), (False, False, False))
