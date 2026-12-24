import html
import re
from datetime import timedelta
from pathlib import Path

from odoo import fields
from odoo.http import Request
from odoo.tests.common import HttpCase, tagged

from .common import mock_outgoing_email
from .test_erasmus import PDF
from .test_portal_erasmus import create_portal_erasmus_fixtures

ROOT = Path(__file__).resolve().parents[1]
SCSS = ROOT / 'static/src/scss/frontend/erasmus_portal.scss'
INTERVIEW_JS = ROOT / 'static/src/js/backend/erasmus_interview.js'
CRITERIA = ('motivation', 'maturity', 'difficulties', 'money_management', 'comprehension', 'fluency', 'accuracy')


@tagged('post_install', '-at_install')
class TestPortalErasmusForm(HttpCase):
    """Issue #1066 - the portal's Erasmus+ application form: what is required, what gives points,
    what is still missing, and the cycle's name in English."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.cv.write({'upload_kind': 'pdf', 'help_url': 'https://europass.europa.eu/en/create-europass-cv'})
        cls.evidence.requirement = 'fewer_opportunities'
        cls.video = cls.env['ems.erasmus.call.document'].create({
            'call_id': cls.call.id, 'name': 'Presentation video', 'requirement': 'required', 'upload_kind': 'link',
            'sequence': 2, 'description': 'Share it with the whole school.'})

    def _login(self):
        self.authenticate(self.student_user.login, self.student_user.login)

    def _page(self):
        return self.url_open(f'/my/erasmus/call/{self.call.id}').text

    def _save(self, cv=False, submit=False, **data):
        data['csrf_token'] = Request.csrf_token(self)
        if submit:
            data['submit'] = '1'
        files = [(f'document_{self.cv.id}', ('cv.pdf', PDF, 'application/pdf'))] if cv else []
        return self.url_open(f'/my/erasmus/call/{self.call.id}/save', data=data, files=files or {'none': ('', b'')})

    def _application(self):
        return self.env['ems.erasmus.application'].search([
            ('call_id', '=', self.call.id), ('partner_id', '=', self.student.id)])

    def test_the_cycle_is_named_in_english(self):
        self.study.name_en = 'Technician in Test Systems'
        self._login()
        page = self._page()
        self.assertIn('o_ems_ep_cycle', page)
        self.assertIn('Technician in Test Systems', page)

    def test_a_cycle_without_english_name_keeps_the_advice_only(self):
        self.study.name_en = False
        self._login()
        page = self._page()
        self.assertNotIn('o_ems_ep_cycle', page)
        self.assertIn('What you study now', page)

    def test_count_and_what_is_missing(self):
        self._login()
        page = self._page()
        self.assertIn('Required: <span class="o_ems_ep_done_count">0</span> of 2 done', page)
        self.assertIn('Several missing: the CV and the video', page)
        self._save(cv=True)
        page = self._page()
        self.assertIn('Required: <span class="o_ems_ep_done_count">1</span> of 2 done', page)
        self.assertIn('Missing: the video', page)

    def test_an_answer_that_asks_for_a_document_adds_it_to_what_is_missing(self):
        self.env['ems.erasmus.call.document'].create({
            'call_id': self.call.id, 'name': 'Language certificate', 'requirement': 'language_declared',
            'sequence': 3})
        self._login()
        self.assertIn('Several missing: the CV and the video', self._page())
        self._save(cv=True, declared_language_level='b2', fewer_opportunities='1')
        page = self._page()
        self.assertIn('Several missing: the video', page)
        self.assertIn('the document', page)
        self.assertIn('the certificate', page)
        self.assertIn('Required: <span class="o_ems_ep_done_count">1</span> of 2 done', page,
                      "What an answer asks for is not counted among the required ones.")

    def test_it_cannot_be_sent_without_the_video(self):
        self._login()
        response = self._save(cv=True, submit=True)
        self.assertIn('error=1', response.url)
        self.assertEqual(self._application().state, 'draft')
        response = self._save(submit=True, **{f'link_{self.video.id}': 'https://drive.google.com/file/d/x/view'})
        self.assertIn('submitted=1', response.url)
        self.assertEqual(self._application().state, 'submitted')

    def test_fewer_opportunities_yes_and_no_are_both_saved(self):
        self._login()
        self._save(fewer_opportunities='1')
        self.assertTrue(self._application().fewer_opportunities)
        self._save(fewer_opportunities='')
        self.assertFalse(self._application().fewer_opportunities)

    def test_the_drive_permission_is_explained_beside_the_link_only(self):
        self._login()
        page = self._page()
        self.assertEqual(page.count('class="o_ems_ep_permission"'), 1, "Only the video is handed in as a link.")
        self.assertIn('<span>Choose Institut Puig Castellar</span>', page)
        self.video.upload_kind = 'file'
        self.assertNotIn('o_ems_ep_permission', self._page())

    def test_each_language_level_shows_its_points(self):
        self._login()
        page = self._page()
        for points in ('2.5 points', '5 points', '7.5 points', '10 points'):
            self.assertIn(points, page)

    def test_the_styles_stay_inside_the_erasmus_pages(self):
        source = re.sub(r'//[^\n]*|/\*.*?\*/', '', SCSS.read_text(), flags=re.S)
        depth, selector, outside = 0, '', []
        for char in re.sub(r'#\{[^}]*\}', '', source):
            if char == '{':
                if not depth and not selector.strip().startswith(('.o_ems_portal_erasmus', '@')):
                    outside.append(selector.strip())
                depth, selector = depth + 1, ''
            elif char == '}':
                depth, selector = depth - 1, ''
            elif char == ';':
                selector = ''
            else:
                selector += char
        self.assertFalse(outside, "Every rule of the file is under the Erasmus+ pages' class.")
        self._login()
        self.assertIn('o_ems_portal_erasmus', self._page())
        self.assertNotIn('o_ems_portal_erasmus', self.url_open('/my/home').text)


@tagged('post_install', '-at_install')
class TestPortalErasmusFollowUp(HttpCase):
    """Issue #1066 - the page once the application is sent: what comes now in the hero (the interview
    above all), the rest as folded lines with their state in words."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)

    def _application(self, state='admitted'):
        self.authenticate(self.student_user.login, self.student_user.login)
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        application._ems_portal_save({}, {self.cv.id: [('cv.pdf', PDF)]}, {})
        application.action_submit()
        application._ems_set_state(state)
        return application

    def _page(self):
        return html.unescape(self.url_open(f'/my/erasmus/call/{self.call.id}').text)

    def _call_to_interview(self, application, days=3, place='Room E12'):
        application.write({'interview_date': fields.Datetime.now() + timedelta(days=days), 'interview_place': place})
        application.action_send_interview_call()

    def test_the_interview_is_first_with_its_topics_and_no_question(self):
        application = self._application()
        self._call_to_interview(application)
        page = self._page()
        self.assertIn('o_ems_ep_date', page)
        self.assertEqual(page.count('class="o_ems_ep_chip"'), 2, "The time and the room.")
        self.assertIn('Room E12', page)
        self.assertIn('Arrive 15 minutes early', page)
        for topic in ('Motivation', 'Organisation', 'The unexpected', 'In English'):
            self.assertIn(f'<strong>{topic}</strong>', page)
        texts = re.findall(r'_t\("(.+?)"\)', INTERVIEW_JS.read_text().split('const QUESTIONS')[1].split('};')[0])
        self.assertEqual(len(texts), 4, "The rubric's questions are read from the evaluators' screen.")
        interview = self.env['ems.erasmus.interview']
        for lang in ('en_US', 'ca_ES', 'es_ES'):
            fields_get = interview.with_context(lang=lang).fields_get(CRITERIA, ['help'])
            texts += [fields_get[name]['help'] for name in CRITERIA]
        for text in texts:
            self.assertNotIn(text, page)

    def test_an_interview_without_room_or_already_held(self):
        application = self._application()
        self._call_to_interview(application, place=False)
        self.assertEqual(self._page().count('class="o_ems_ep_chip"'), 1, "Only the time.")
        application.interview_date = fields.Datetime.now() - timedelta(hours=1)
        page = self._page()
        self.assertNotIn('o_ems_ep_date', page)
        self.assertNotIn('o_ems_ep_topics', page)
        self.assertIn('Your interview is done', page)

    def test_the_folded_lines_say_their_state(self):
        application = self._application()
        page = self._page()
        self.assertRegex(page, r'o_ems_erasmus_application_state[^>]*>\s*Admitted')
        self.assertIn('o_ems_ep_upcoming', page)
        self.assertNotIn('o_ems_ep_fewer_line', page, "Only for who said yes.")
        application.sudo().fewer_opportunities = True
        self.assertRegex(self._page(), r'(?s)o_ems_ep_fewer_line.*?Pending')
        application.sudo().fewer_opportunities_check = 'yes'
        self.assertRegex(self._page(), r'(?s)o_ems_ep_fewer_line.*?Accredited')

    def test_a_video_that_cannot_change_has_no_drive_steps(self):
        video = self.env['ems.erasmus.call.document'].create({
            'call_id': self.call.id, 'name': 'Presentation video', 'requirement': 'required', 'upload_kind': 'link'})
        self.authenticate(self.student_user.login, self.student_user.login)
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        application._ems_portal_save({}, {self.cv.id: [('cv.pdf', PDF)]},
                                     {video.id: 'https://drive.google.com/file/d/x/view'})
        application.action_submit()
        self.call.action_close()
        application.document_ids.filtered(lambda line: line.call_document_id == self.cv).action_mark_needs_change()
        application.action_request_subsanation()
        page = self._page()
        self.assertNotIn('o_ems_ep_permission', page)
        self.assertNotIn('With your school account', page)
