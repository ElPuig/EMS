# -*- coding: utf-8 -*-
"""Screenshots of the quality screen (issue #1044) for the Erasmus+ team's manual
(docs/{en,ca,es}/erasmus/quality.md; shots in docs/assets/erasmus/). Same mechanism and rules as
`test_docs_screenshots.py`: tagged '-standard', every record made up inside the test's rolled-back
transaction, and no real page read. Run it with the service stopped:

    scripts/testing/as_odoo.sh bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmusQuality' --stop-after-init -c /etc/odoo/odoo.conf"
"""

from datetime import date, datetime
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user
from .test_erasmus_quality import NEWS, ErasmusQualityCase, create_quality_fixtures

SCORES = (10, 9, 9, 10, 8, 9, 10, 6, 9, 10, 9, 10, 5, 9, 10, 10, 9, 10)
MENU = "[data-menu-xmlid='ems.menu_erasmus_section_quality']"
SCREEN = '.o_ems_erasmus_quality .o_form_sheet'


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusQuality(DocsScreenshotMixin, HttpCase, ErasmusQualityCase):
    allow_end_on_form = True

    TECHNICIAN = 'doc_shot_quality_technician'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, lang='ca_ES'))
        # Only made-up records in the shots: the database's own are left out (rolled back).
        cls.env.cr.execute("DELETE FROM ems_erasmus_satisfaction; DELETE FROM ems_erasmus_diffusion")
        cls.env.cr.execute("UPDATE ems_erasmus_call SET state = 'draft'")
        cls.env.cr.execute("UPDATE ems_erasmus_group_registration SET applied_level_id = NULL")
        cls.env.invalidate_all()
        create_quality_fixtures(cls, start=2026)
        create_role_user(cls, 'erasmus', cls.TECHNICIAN, lang='ca_ES', tz='Europe/Madrid', name='Laia Exemple')
        cls.env.company.current_course_id = cls.course
        cls.quality_call.name = "Pràctiques a Europa 2026-2027"
        cls.group_mobility.name = "Berlín, grup de desembre"
        students = cls._pupils('CFGM', 53)
        for index, student in enumerate(students):
            student.name = f"{('Marina', 'Pau', 'Aina', 'Biel', 'Carla', 'Emma')[index % 6]} Exemple {index + 1}"
        cls._apply(cls, students[:34])
        cls._enrol(cls, students[31:])
        # The day the first definitive resolution was published.
        cls.course.write({'erasmus_target_count': 548, 'erasmus_target_date': fields.Datetime.now()})
        Satisfaction = cls.env['ems.erasmus.satisfaction']
        for index, score in enumerate(SCORES + (None, None)):
            Satisfaction.create({
                'partner_id': students[31 + index].id, 'kind': 'group', 'participant_type': 'student_gm',
                'course_id': cls.course.id, 'group_mobility_id': cls.group_mobility.id,
                **({'state': 'answered', 'score': score} if score else {})})
        Diffusion = cls.env['ems.erasmus.diffusion']
        Diffusion.create({
            'name': f"Avís de convocatòria oberta: {cls.quality_call.name}", 'channel': 'ems_email', 'is_automatic': True,
            'is_opening': True, 'call_id': cls.quality_call.id, 'course_id': cls.course.id, 'date': date(2026, 10, 1)})
        for name, channel, day in (
                ("Sessió informativa per a l'alumnat", 'session', 6), ("ErasmusDays 2026 al Puig", 'web', 16),
                ("Obrim la convocatòria de pràctiques", 'social', 20)):
            Diffusion.create({'name': name, 'channel': channel, 'date': date(2026, 10, day), 'course_id': cls.course.id,
                              'url': f'https://news.example.com/{day}' if channel != 'session' else False})

    def _shot(self, filename, selector=SCREEN, unfold=None, width=1366, **kwargs):
        clicks, waits = [MENU], ['.o_ems_erasmus_quality canvas']
        if unfold:
            clicks.append(f'details.o_ems_quality_{unfold} > summary')
            waits.append(f'details.o_ems_quality_{unfold}[open]')
        clicks += kwargs.pop('then', [])
        waits += kwargs.pop('then_wait', [])
        self._capture('/odoo/erasmus-pending', selector, filename, login=self.TECHNICIAN, wait_for=MENU, click=clicks,
                      wait_after=waits, viewport_width=width, padding=0, **kwargs)

    def test_capture_screen(self):
        self._shot('qualitat-pantalla.png')

    def test_capture_whole_window(self):
        """The review's shot of issue #1065."""
        self._shot('4d-qualitat.png', '.o_web_client', width=1440)

    def test_capture_table(self):
        self._shot('qualitat-taula.png', 'details.o_ems_quality_table', unfold='table')

    def test_capture_surveys(self):
        self._shot('qualitat-enquestes.png', 'details.o_ems_quality_surveys', unfold='surveys')

    def test_capture_diffusion(self):
        self._shot('qualitat-difusio.png', 'details.o_ems_quality_diffusion', unfold='diffusion')

    def test_capture_breakdown(self):
        # Without the charts above, or its last tables fall below the browser's window.
        self._capture(
            '/odoo/erasmus-pending', 'details.o_ems_quality_breakdown', 'qualitat-desglossament.png',
            login=self.TECHNICIAN, wait_for=MENU, viewport_width=1366, padding=0,
            run=[f'document.querySelector("{MENU}").click()',
                 "document.querySelector('.o_ems_quality_cards').style.display = 'none'",
                 "document.querySelector('details.o_ems_quality_breakdown > summary').click()"],
            wait_after=['.o_ems_erasmus_quality canvas', '.o_ems_quality_cards[style]',
                        'details.o_ems_quality_breakdown[open]'])

    def test_capture_add_news(self):
        with patch('odoo.addons.ems.models.erasmus.quality.read_public_page',
                   return_value={'title': "L'alumnat torna de Berlín", 'date': datetime(2026, 12, 14, 12)}):
            self._capture(
                '/odoo/erasmus-pending', '.modal-content', 'qualitat-afegir-noticia.png', login=self.TECHNICIAN,
                wait_for=MENU, viewport_width=1366, padding=0,
                run=[f'document.querySelector("{MENU}").click()',
                     "document.querySelector('details.o_ems_quality_diffusion > summary').click()",
                     "(() => { const i = document.querySelector('.o_ems_quality_diffusion [name=news_url] input');"
                     f" i.value = '{NEWS}'; i.dispatchEvent(new Event('input', {{bubbles: true}}));"
                     " i.dispatchEvent(new Event('change', {bubbles: true})); })()",
                     "document.querySelector('.o_ems_quality_diffusion button[name=action_add_news]').click()"],
                wait_after=['.o_ems_erasmus_quality canvas', 'details.o_ems_quality_diffusion[open]',
                            '.o_ems_quality_diffusion button[name=action_add_news]', '.modal .o_field_widget[name=name]'])
