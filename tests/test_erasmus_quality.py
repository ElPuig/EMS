import io
import socket
import zipfile
from datetime import date, datetime, timedelta
from unittest.mock import patch

from lxml import etree
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import BaseCase, TransactionCase, tagged
from odoo.tools import mute_logger

from odoo.addons.ems.models.erasmus import public_page

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus_group_mobility import ErasmusGroupMobilityCase
from .test_erasmus_satisfaction import ErasmusSatisfactionCase

NEWS = 'https://news.example.com/erasmusdays'


def create_quality_fixtures(cls, start=2093):
    """A course of its own with a students' call and a group mobility, and CFGM, CFGS, EFPS and ESO
    groups: `cls.pupils[level]` are their students."""
    cls.course, cls.next_course = (cls.env['ems.course'].search([('start', '=', year)]) or cls.env['ems.course'].create(
        {'start': year, 'end': year + 1}) for year in (start, start + 1))
    cls.levels = {acronym: cls.env.ref(f'ems.level_{acronym.lower()}') for acronym in ('CFGM', 'CFGS', 'EFPS', 'ESO')}
    cls.groups = {acronym: cls.env['ems.group'].create({
        'course': 1, 'acronym': 'Q', 'level_id': level.id,
        'study_id': cls.env['ems.study'].search([('level_id', '=', level.id)], limit=1).id})
        for acronym, level in cls.levels.items()}
    cls.pupils = {acronym: cls._pupils(acronym, 4) for acronym in cls.levels}
    now = fields.Datetime.now()
    cls.quality_call = cls._student_call('Quality call')
    cls.project = cls.env['ems.erasmus.project'].create({'name': 'TEST-QUALITY-VET', 'kind': 'ka121_vet'})
    cls.group_mobility = cls.env['ems.erasmus.group.mobility'].create({
        'name': 'Quality group', 'project_id': cls.project.id, 'course_id': cls.course.id,
        'group_ids': [(6, 0, [group.id for group in cls.groups.values()])],
        'enrolment_open': now - timedelta(days=1), 'enrolment_close': now + timedelta(days=5)})


@tagged('post_install', '-at_install')
class ErasmusQualityCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_quality_fixtures(cls)
        cls.technician = create_role_user(cls, 'erasmus', 'test_quality_technician')
        cls.Panel = cls.env['ems.erasmus.quality.panel'].with_user(cls.technician).with_context(lang='en_US')

    @classmethod
    def _pupils(cls, acronym, count):
        return cls.env['res.partner'].create([{
            'name': f'Quality {acronym} {index}', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.groups[acronym].id} for index in range(count)])

    @classmethod
    def _student_call(cls, name, **vals):
        now = fields.Datetime.now()
        call = cls.env['ems.erasmus.call'].create({
            'name': name, 'course_id': cls.course.id, 'date_open': now - timedelta(days=1),
            'date_close': now + timedelta(days=10), 'modality_ids': [
                (0, 0, {'name': 'VET', 'level_ids': [(6, 0, (cls.levels['CFGM'] | cls.levels['ESO']).ids)], 'project': 'ka121_vet', 'places': 6}),
                (0, 0, {'name': 'HED', 'level_ids': [(6, 0, (cls.levels['CFGS'] | cls.levels['EFPS']).ids)], 'project': 'ka131_hed', 'places': 6})],
            **vals})
        call.state = 'published'
        return call

    def _apply(self, partners, call=None, state='submitted'):
        call = call or self.quality_call
        return self.env['ems.erasmus.application'].create([{
            'call_id': call.id, 'partner_id': partner.id, 'state': state,
            'modality_id': call._ems_modality_for(partner).id} for partner in partners])

    def _enrol(self, partners, mobility=None, state='enrolled'):
        return self.env['ems.erasmus.group.registration'].create([{
            'group_mobility_id': (mobility or self.group_mobility).id, 'partner_id': partner.id, 'state': state}
            for partner in partners])

    def _interest(self, course=None):
        self.env.flush_all()
        return self.env['ems.course']._ems_erasmus_student_interest.__func__(course or self.course).get(course or self.course)

    def _panel(self, course=None):
        return self.Panel.create({'course_id': (course or self.course).id})


@tagged('post_install', '-at_install')
class TestErasmusStudentInterest(ErasmusQualityCase):
    """Issue #1044 - who applied, by person, out of every student of the target levels."""

    def test_each_student_once_across_calls_and_groups(self):
        gm, gs = self.pupils['CFGM'], self.pupils['CFGS']
        self._apply(gm[:3] | gs[:1])
        self._apply(gm[:1], self._student_call('Second call'))
        other_group = self.group_mobility.copy({'name': 'Second group'})
        self._enrol(gm[2:4])
        self._enrol(gm[3:4], other_group)
        figures = self._interest()
        self.assertEqual((figures['applicants'], figures['individual'], figures['group'], figures['both']), (5, 4, 2, 1))
        self.assertEqual(figures['target'], self.env['res.partner'].search_count([
            ('contact_type', '=', 'student'), ('main_group_id.level_id', 'in', [
                self.levels[acronym].id for acronym in ('CFGM', 'CFGS', 'EFPS')])]),
            "Two calls of the course never double the target population.")

    def test_the_card_of_the_issue(self):
        """34 to a call and 22 to groups, 3 in both, out of 548: 53, not 56, and 9.7 %."""
        self._pupils('CFGM', 49)
        students = self.pupils['CFGM'] | self.env['res.partner'].search([('main_group_id', '=', self.groups['CFGM'].id)])
        self._apply(students[:34])
        self._enrol(students[31:53])
        with patch.object(type(self.env['ems.course']), '_ems_erasmus_target_count', return_value=548):
            card = self.Panel.create({'course_id': self.course.id})._ems_cards(self.Panel._ems_course_figures())[0]
        self.assertEqual((card['number'], card['met']), ('9,7 %', True))
        self.assertEqual(card['source'], "53 of 548 students: 34 individual and 22 group (3 in both).")

    def test_other_levels_are_in_neither_count(self):
        target = self.env['ems.course']._ems_erasmus_target_count()
        self._pupils('ESO', 2)
        self.assertEqual(self.env['ems.course']._ems_erasmus_target_count(), target)
        self._pupils('EFPS', 2)
        self.assertEqual(self.env['ems.course']._ems_erasmus_target_count(), target + 2)
        self._apply(self.pupils['ESO'][:2])
        self._enrol(self.pupils['ESO'][2:])
        self.assertIsNone(self._interest())
        self._enrol(self.pupils['EFPS'][:1])
        self.assertEqual(self._interest()['applicants'], 1)

    def test_who_withdraws_still_counts_and_a_draft_or_a_hand_added_participant_does_not(self):
        gm = self.pupils['CFGM']
        self._apply(gm[:1], state='renounced')
        self._apply(gm[1:2], state='draft')
        self._apply(gm[2:3], state='not_submitted')
        self._enrol(self.pupils['CFGS'][:1], state='withdrawn')
        self.env['ems.erasmus.group.participant'].create({
            'group_mobility_id': self.group_mobility.id, 'partner_id': gm[3].id, 'role': 'student'})
        figures = self._interest()
        self.assertEqual((figures['applicants'], figures['individual'], figures['group']), (2, 1, 1))

    def test_moving_on_never_changes_the_history(self):
        gm = self.pupils['CFGM']
        self._apply(gm[:1])
        self._enrol(gm[1:2])
        self.env.flush_all()
        gm[:1].main_group_id = False
        gm[1:2].main_group_id = self.groups['ESO']
        self.assertEqual(self._interest()['applicants'], 2, "They were CFGM students when they applied.")

    def test_the_target_is_frozen_once(self):
        self._apply(self.pupils['CFGM'][:1])
        self.course._ems_freeze_erasmus_target()
        frozen, when = self._interest()['target'], self.course.erasmus_target_date
        self._pupils('CFGM', 3)
        self.course._ems_freeze_erasmus_target()
        self.assertEqual(self._interest()['target'], frozen)
        self.assertEqual(self.course.erasmus_target_date, when, "The first definitive resolution's.")
        self._apply(self.pupils['CFGM'][:1], self._student_call('Next', course_id=self.next_course.id))
        self.assertEqual(self._interest(self.next_course)['target'], frozen + 3, "Another course counts live.")

    def test_no_query_per_call_nor_per_group_mobility(self):
        def queries():
            self.env.flush_all()
            self.Panel._ems_course_figures()  # Odoo's own caches, emptied by the records just created.
            self.env.invalidate_all()
            before = self.cr.sql_log_count
            self.Panel._ems_course_figures()
            return self.cr.sql_log_count - before

        def staff_call(name):
            now = fields.Datetime.now()
            call = self.env['ems.erasmus.call'].create({
                'name': name, 'audience': 'staff', 'course_id': self.course.id, 'date_open': now - timedelta(days=1),
                'date_close': now + timedelta(days=10), 'staff_level_ids': [(6, 0, self.levels['CFGM'].ids)]})
            call.state = 'published'

        def grow(*indexes):
            for index in indexes:
                self._apply(self.pupils['CFGM'], self._student_call(f'Call {index}'))
                self._enrol(self.pupils['CFGS'], self.group_mobility.copy({'name': f'Group {index}'}))
                staff_call(f'Staff {index}')

        grow(0, 1)
        few = queries()
        grow(2, 3, 4, 5, 6, 7)
        self.assertLessEqual(queries(), few)


@tagged('post_install', '-at_install')
class TestErasmusTargetFrozenByCall(ErasmusSatisfactionCase):

    def test_a_calls_definitive_list_freezes_the_course_and_its_own_counts_stay(self):
        # A course may already have it frozen in the database the tests run on.
        self.call.course_id.sudo().erasmus_target_date = False
        self._accepted()
        self.assertTrue(self.call.course_id.erasmus_target_date)
        self.assertTrue(self.call.interest_date, "The call's own, for its filter.")

    def test_the_staff_target_is_whoever_could_apply(self):
        now = fields.Datetime.now()
        staff_call = self.env['ems.erasmus.call'].create({
            'name': 'Quality staff call', 'audience': 'staff', 'date_open': now, 'date_close': now + timedelta(days=9),
            'staff_level_ids': [(6, 0, self.env.ref('ems.level_cfgm').ids)], 'validator_ids': [(6, 0, self.hos_user.ids)]})
        for call in self.call | staff_call:
            self.assertEqual((self.call | staff_call)._ems_interest_by_call()[call][1],
                             len(call._ems_eligible_partners()), call.name)


@tagged('post_install', '-at_install')
class TestErasmusTargetFrozenByGroup(ErasmusGroupMobilityCase):

    def test_a_groups_definitive_list_freezes_the_course(self):
        course = self.mobility.course_id
        course.sudo().erasmus_target_date = False
        self._ranked()
        self.mobility.with_user(self.leader_user).action_submit_proposal()
        self._publish_provisional()
        self.assertFalse(course.erasmus_target_date, "Not the provisional one.")
        self._claims_over()
        self.mobility.with_user(self.coordinator_user).action_approve_selection()
        self.assertTrue(course.erasmus_target_date)


@tagged('post_install', '-at_install')
class TestErasmusQualityScreen(ErasmusQualityCase):
    """Issue #1044 - one figure for the cards, the evolution and the PDF."""

    def _survey(self, partner, score=None):
        return self.env['ems.erasmus.satisfaction'].create({
            'partner_id': partner.id, 'kind': 'group', 'participant_type': 'student_gm', 'course_id': self.course.id,
            'group_mobility_id': self.group_mobility.id, **({'state': 'answered', 'score': score} if score else {})})

    def test_opens_on_the_current_course_for_the_team_alone(self):
        self.env.company.current_course_id = self.course
        action = self.Panel.action_open_panel()
        self.assertEqual(self.Panel.browse(action['res_id']).course_id, self.course)
        with self.assertRaises(AccessError):
            self.Panel.with_user(create_role_user(self, 'teacher', 'test_quality_teacher')).action_open_panel()

    def test_a_course_with_no_data_says_so_without_a_badge(self):
        panel = self._panel()
        for card in (panel.interest_card_html, panel.satisfaction_card_html):
            self.assertEqual(card.count('No data yet'), 1)
            self.assertNotIn('o_ems_quality_badge', card)
            self.assertNotIn('0,0', card)
        self.assertFalse(panel.low_note)
        self.assertFalse(panel.survey_ids)

    def test_cards_evolution_and_pdf_give_the_same_figures(self):
        gm = self.pupils['CFGM']
        self._apply(gm[:3])
        self._enrol(gm[2:4])
        self._survey(gm[0], 9)
        self._survey(gm[1], 8)
        self._survey(gm[2])
        panel = self._panel()
        # A filter never moves the course's figures, only the breakdown.
        filtered = self.Panel.create({'course_id': self.course.id, 'participant_type': 'staff'})
        interest = self.Panel._ems_number(100.0 * 4 / self.env['ems.course']._ems_erasmus_target_count(), '%')
        for shown in (panel, filtered):
            report = shown._ems_report_values()
            self.assertEqual([row[1] for row in report['indicators']], [interest, '8,5'])
            evolution = next(row for row in report['evolution'] if row[0] == self.course.name)
            self.assertEqual((evolution[1], evolution[3], evolution[4]), (interest, '8,5', 2))
            for chart, value in ((shown.interest_chart, interest), (shown.satisfaction_chart, '8,5')):
                self.assertEqual(next(point['text'] for point in chart['points'] if point['label'] == self.course.name),
                                 value.replace(' %', '') if value not in [point['text'] for point in chart['points']] else value)
            self.assertIn(f'>{interest}<', shown.interest_card_html)
            self.assertIn('>8,5<', shown.satisfaction_card_html)
            self.assertIn(f'<td>{interest}</td>', shown.evolution_html)
            html, _type = self.env['ir.actions.report'].with_context(lang='en_US')._render_qweb_html(
                'ems.action_report_erasmus_quality', shown.ids)
            self.assertEqual(html.decode().count(interest), 2, "The indicator and its evolution.")
        self.assertIn('2 of 3 participants have answered.', panel.satisfaction_card_html)
        self.assertIn('Not met', panel.satisfaction_card_html, "8.5 is not more than 8.5.")

    def test_each_chart_is_inside_its_indicators_card(self):
        """Issue #1065: the figure, its target and its evolution together."""
        arch = etree.fromstring(self.Panel.get_view(self.env.ref('ems.view_erasmus_quality_panel_form').id, 'form')['arch'])
        cards = arch.xpath("//div[hasclass('o_ems_quality_card')]")
        self.assertEqual([card.xpath('.//field/@name') for card in cards], [
            ['interest_card_html', 'interest_chart', 'criterion_note'],
            ['satisfaction_card_html', 'satisfaction_chart']])
        # What the evolution's table says is still there, with every course and the staff's interest.
        self.assertTrue(arch.xpath("//details//field[@name='evolution_html']"))

    def test_the_low_scores_line_only_with_some_pending(self):
        gm = self.pupils['CFGM']
        self._survey(gm[0], 9)
        self.assertFalse(self._panel().low_note)
        low = self._survey(gm[1], 5) | self._survey(gm[2], 6)
        panel = self._panel()
        self.assertEqual(panel.low_note, "2 low scores without improvement")
        self.assertEqual(self.env['ems.erasmus.satisfaction'].search(panel.action_open_low_scores()['domain']), low)
        self.assertEqual(self._panel(self.next_course).low_note, False)

    def test_the_line_is_cut_where_the_criterion_changes(self):
        History = self.env['ems.erasmus.quality.history']
        History.search([]).unlink()
        earlier = History.create([{
            'course_name': f'{year}-{year + 1}', 'student_applicants': 20, 'student_target': 400, 'source': 'Test'}
            for year in (2091, 2092)])
        self._apply(self.pupils['CFGM'][:1])

        def points():
            chart = self._panel().interest_chart
            return [(point['label'], point['cut']) for point in chart['points'] if point['label'] > '2092']

        self.assertEqual(points(), [('2092-2093', False), (self.course.name, True)])
        # Without the database's own courses: EMS's always count everyone who applied.
        note = self.Panel._ems_criterion_note({
            name: row for name, row in self.Panel._ems_course_figures().items() if name > '2090'})
        self.assertIn('Up to 2092-2093', note)
        self.assertIn(f'From {self.course.name}', note)
        earlier.interest_criterion = 'applicants'
        self.assertEqual({cut for _label, cut in points()}, {False}, "Counted alike, joined again.")

    def test_an_earlier_course_shows_its_manual_load(self):
        self.env['ems.erasmus.quality.history'].create({
            'course_name': self.next_course.name, 'student_applicants': 29, 'student_target': 537, 'satisfaction': 8.6,
            'satisfaction_count': 15, 'source': 'Test'})
        cards = self._panel(self.next_course)._ems_cards(self.Panel._ems_course_figures())
        self.assertEqual([card['number'] for card in cards], ['5,4 %', '8,6'])
        self.assertEqual([card['source'] for card in cards],
                         ["29 students admitted out of 537 (manual load).", "15 answers (manual load)."])

    def test_the_pdf_and_the_zip_carry_no_name(self):
        gm = self.pupils['CFGM']
        self._apply(gm[:2])
        self._enrol(gm[2:3])
        self._survey(gm[0], 4).what_failed = 'No tasks'
        self.env['ems.erasmus.diffusion'].create([
            {'name': 'ErasmusDays at school', 'url': NEWS, 'channel': 'web', 'course_id': self.course.id},
            {'name': 'An email by hand', 'channel': 'email', 'course_id': self.course.id}])
        html, _type = self.env['ir.actions.report']._render_qweb_html('ems.action_report_erasmus_quality', self._panel().ids)
        export = self.env['ems.erasmus.export'].with_user(self.technician).create(
            {'scope': 'network', 'course_id': self.course.id})
        with export._ems_zip() as archive:
            bundle = zipfile.ZipFile(io.BytesIO(archive.read()))
        files = b''.join(bundle.read(name) for name in bundle.namelist() if not name.endswith('.pdf'))
        for pupil in gm:
            self.assertNotIn(pupil.name.encode(), html + files + ' '.join(bundle.namelist()).encode())
        self.assertIn(NEWS.encode(), files, "The list says the link.")
        self.assertNotIn(b'An email by hand', files, "Only what counts.")


@tagged('post_install', '-at_install')
class TestErasmusDiffusion(ErasmusQualityCase):
    """Issue #1044 - what counts, and the news added by its link. No test opens a real connection."""

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(socket, 'getaddrinfo', side_effect=AssertionError("No real network in the tests.")))

    def _add(self, url, page=None, **kwargs):
        panel = self._panel()
        panel.news_url = url
        with patch('odoo.addons.ems.models.erasmus.quality.read_public_page', return_value=page, **kwargs):
            return panel, panel.action_add_news()

    def _save(self, action):
        return self.env['ems.erasmus.diffusion'].with_user(self.technician).with_context(action['context']).create({})

    def test_a_calls_opening_counts_once_and_its_reminder_never(self):
        Diffusion = self.env['ems.erasmus.diffusion']
        self.pupils['CFGM'].write({'student_email': 'quality@example.com'})
        for xmlid in ('open', 'reminder', 'open'):
            self.quality_call._ems_announce(self.pupils['CFGM'], f'ems.email_template_erasmus_call_{xmlid}')
        action = Diffusion.search([('call_id', '=', self.quality_call.id)])
        self.assertEqual(len(action), 1)
        self.assertTrue(action.is_opening and action.is_counted and action.is_automatic)
        self.assertEqual((action.channel, action.recipient_count), ('ems_email', 4))
        self.assertNotIn('Quality CFGM 0', action.audience + action.name)

    def test_what_counts(self):
        Diffusion = self.env['ems.erasmus.diffusion'].with_user(self.technician)
        counted = {channel: Diffusion.create({'name': channel, 'channel': channel, 'course_id': self.course.id}).is_counted
                   for channel in ('session', 'event', 'web', 'social', 'press', 'email', 'other', 'ems_email')}
        self.assertEqual([channel for channel, counts in counted.items() if counts],
                         ['session', 'event', 'web', 'social', 'press'])
        self.assertEqual(len(self._panel().diffusion_ids), 5)
        self.assertEqual(self._panel().diffusion_note, "5 of the 10 a year the Mobilitat FP network asks for")
        with self.assertRaises(AccessError, msg="Only EMS says an email was a call's opening."):
            Diffusion.create({'name': 'Forged', 'channel': 'email', 'is_opening': True, 'course_id': self.course.id})
        with self.assertRaises(AccessError):
            Diffusion.search([('name', '=', 'email')], limit=1).write({'is_opening': True})

    def test_a_pasted_link_fills_in_title_and_date(self):
        moment = datetime.fromisoformat('2093-10-15T23:30:00+00:00')
        panel, action = self._add(f' {NEWS} ', {'title': 'ErasmusDays', 'date': moment})
        self.assertFalse(panel.news_url)
        news = self._save(action)
        self.assertEqual((news.name, news.date, news.url, news.channel, news.course_id, news.is_counted),
                         ('ErasmusDays', date(2093, 10, 16), NEWS, 'web', self.course, True), "The date in the centre.")

    def test_an_unreadable_link_is_typed_in(self):
        _panel, action = self._add(NEWS, {'title': '', 'date': False})
        self.assertFalse(action['context']['default_name'] or action['context']['default_date'])
        self.assertEqual(action['context']['default_url'], NEWS)

    def test_the_same_link_only_once_in_a_course(self):
        self._save(self._add(NEWS, {'title': 'ErasmusDays', 'date': datetime(2093, 10, 15)})[1])
        with self.assertRaises(UserError):
            self._add('http://www.news.example.com/erasmusdays/?utm_source=x#top', {'title': 'Again', 'date': False})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.cr.savepoint():
            self.env['ems.erasmus.diffusion'].create({'name': 'Again', 'url': NEWS + '/', 'course_id': self.course.id})
        self.env['ems.erasmus.diffusion'].create({'name': 'Next', 'url': NEWS, 'course_id': self.next_course.id})

    def test_an_internal_address_is_refused(self):
        for url in ('http://localhost/x', 'http://127.0.0.1/', 'https://10.0.0.8/', 'file:///etc/passwd', 'just text'):
            with self.assertRaises(UserError, msg=url):
                self._add(url, {'title': 'Never', 'date': False})
            with self.assertRaises(UserError, msg=url):
                self.env['ems.erasmus.diffusion'].create({'name': 'By hand', 'url': url, 'course_id': self.course.id})
        with self.assertRaises(UserError, msg="Also when the page redirects to one."):
            self._add(NEWS, side_effect=public_page.NotPublicAddress(NEWS))

    def test_only_the_team_makes_ems_read_a_link(self):
        panel = self._panel()
        panel.news_url = NEWS
        for role in ('teacher', 'head_of_studies', 'secretary'):
            with self.assertRaises(AccessError, msg=role), patch(
                    'odoo.addons.ems.models.erasmus.quality.read_public_page', side_effect=AssertionError(role)):
                panel.with_user(create_role_user(self, role, f'test_quality_{role}')).action_add_news()


@tagged('post_install', '-at_install')
class TestErasmusPublicPage(BaseCase):
    """Reading a page: the addresses refused and what is read of it, with no network at all."""

    PUBLIC = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]

    def test_only_public_addresses(self):
        for url in ('http://localhost', 'https://intranet/x', 'http://127.0.0.1', 'http://10.1.2.3', 'http://192.168.1.1',
                    'http://169.254.169.254/latest/meta-data', 'http://[::1]/', 'http://[fd00::1]/',
                    'http://[::ffff:10.0.0.1]/', 'http://[64:ff9b::a00:1]/', 'http://0.0.0.0/', 'http://224.0.0.1/',
                    'ftp://example.com/', 'javascript:alert(1)', 'https://user@example.com/', 'https://example.com:8069/',
                    'http://server.local/', 'https://example.com:x/', 'http://[', 'example.com/news'):
            with self.assertRaises(public_page.NotPublicAddress, msg=url):
                public_page.check_public_url(url)
        public_page.check_public_url('https://example.com/news?id=1')

    def test_a_name_that_leads_to_an_internal_address_is_never_connected_to(self):
        internal = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('10.0.0.8', 443))]
        for found in (internal, self.PUBLIC + internal):
            with patch.object(socket, 'getaddrinfo', return_value=found), patch.object(socket, 'socket') as opened:
                with self.assertRaises(public_page.NotPublicAddress):
                    public_page.read_public_page(NEWS)
                opened.assert_not_called()

    def test_the_socket_opens_to_the_address_checked(self):
        with patch.object(socket, 'getaddrinfo', return_value=self.PUBLIC) as lookup, \
                patch.object(socket, 'socket') as opened:
            public_page._public_connection(('news.example.com', 443))
        opened.return_value.connect.assert_called_once_with(('93.184.216.34', 443))
        lookup.assert_called_once()

    def test_every_redirect_is_checked(self):
        asked = []

        def answer(url):
            public_page.check_public_url(url)
            asked.append(url)
            headers = public_page.http.client.HTTPMessage()
            headers['Location'] = {NEWS: '/moved', 'https://news.example.com/moved': 'http://127.0.0.1:8069/web'}[url]
            return 302, headers, b''

        with patch.object(public_page, '_request', side_effect=answer), self.assertRaises(public_page.NotPublicAddress):
            public_page.read_public_page(NEWS)
        self.assertEqual(asked, [NEWS, 'https://news.example.com/moved'])

    def test_a_loop_of_redirects_or_a_failure_reads_nothing(self):
        headers = public_page.http.client.HTTPMessage()
        headers['Location'] = NEWS
        nothing = {'title': '', 'date': False}
        with patch.object(public_page, '_request', return_value=(301, headers, b'')) as request:
            self.assertEqual(public_page.read_public_page(NEWS), nothing)
        self.assertEqual(request.call_count, public_page.MAX_REDIRECTS + 1)
        for error in (TimeoutError(), socket.gaierror(), public_page.ssl.SSLError(),
                      public_page.http.client.BadStatusLine('x')):
            with patch.object(public_page, '_request', side_effect=error):
                self.assertEqual(public_page.read_public_page(NEWS), nothing)

    def test_title_and_date(self):
        parse = public_page._parse
        page = parse('<html><head><title>Site</title><meta property="og:title" content="L&amp;#x27;Erasmus  al Puig">'
                     '<meta property="article:published_time" content="2026-10-16T09:00:00+02:00"></head></html>'.encode())
        self.assertEqual((page['title'], page['date'].date()), ("L'Erasmus al Puig", date(2026, 10, 16)))
        # The centre's website (Plone): the news' last change, never the dates of the other news on the side.
        page = parse(b'<html><head><title>Not\xc3\xadcia</title></head><body><time class="portletItemDetails">20/12/2026</time>'
                     b'<span class="documentModified"><span>darrera</span><span class="pat-moment">2026-10-16T07:02:13+01:00'
                     b'</span></span></body></html>')
        self.assertEqual((page['title'], page['date'].date()), ('Notícia', date(2026, 10, 16)))
        page = parse(b'<html><script type="application/ld+json">{"@graph": [{"datePublished": "2026-12-02"}]}</script>'
                     b'<script type="application/ld+json">not json</script></html>', 'no-such-charset')
        self.assertEqual((page['title'], page['date']), ('', datetime(2026, 12, 2)))
        self.assertFalse(parse(b'<html><time datetime="yesterday">x</time></html>')['date'])
