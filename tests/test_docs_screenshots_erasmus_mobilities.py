# -*- coding: utf-8 -*-
"""Screenshots of "Mobilities" with a course's worth of them (issue #1065). Tagged '-standard': run by
hand, see test_docs_screenshots.py. Fictitious data only, in the test's own transaction."""
from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin
from .test_docs_screenshots_erasmus_paths import in_catalan
from .test_erasmus import PDF
from .test_erasmus_configuration import ErasmusConfigurationCase
from .test_erasmus_group_mobility import create_group_mobility_fixtures
from .test_erasmus_mobility import ErasmusMobilityCase
from .test_erasmus_pocket_money import ErasmusPocketMoneyCase
from .test_erasmus_project_money import ErasmusProjectMoneyCase

NAMES = ['Marina Exemple', 'Pau Prova', 'Carla Prova', 'Gina Mostra', 'Hug Exemple', 'Ivet Prova', 'Jan Mostra',
         'Laia Mostra', 'Biel Prova', 'Aina Exemple', 'Roc Prova', 'Ona Mostra', 'Nil Exemple', 'Júlia Prova']


class ErasmusShotMixin(DocsScreenshotMixin):
    BROWSER_TIMEZONE = 'Europe/Madrid'

    def _only_the_tests_own(self):
        """The database's mobilities and groups out of the shots (rolled back)."""
        self.env.flush_all()
        self.env.cr.execute("TRUNCATE ems_erasmus_mobility, ems_erasmus_group_mobility CASCADE")
        self.env.invalidate_all()

    def _shot(self, path, name, wait_for, login, run='', **kwargs):
        """The whole window at 1440 px. Opened by its address the screen belongs to no app: say which,
        for the bar's colour."""
        menu = self.env.ref('ems.menu_erasmus').id
        self._capture(f'/odoo/action-ems.{path}', '.o_web_client', name, login=login, viewport_width=1440, padding=0,
                      wait_for=wait_for, wait_after=kwargs.pop('wait_after', '.o_ems_erasmus_bar'),
                      run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu}); {run}",
                      **{'max_height': 1000, **kwargs})


def copy_mobility(case, application, names):
    """A mobility per name, as `application`'s: a course's worth of them without a whole selection each."""
    env = case.env
    partners = env['res.partner'].create([{'name': name, 'contact_type': 'family'} for name in names])
    env.flush_all()
    Application = env['ems.erasmus.application']
    columns = ', '.join(f'"{name}"' for name, field in Application._fields.items()
                        if field.store and field.column_type and name not in ('id', 'partner_id', 'access_token'))
    for partner in partners:
        env.cr.execute(f'INSERT INTO ems_erasmus_application (partner_id, {columns}) SELECT %s, {columns} '
                       'FROM ems_erasmus_application WHERE id = %s', (partner.id, application.id))
    env.invalidate_all()
    return env['ems.erasmus.mobility']._ems_create_for(
        Application.search([('partner_id', 'in', partners.ids)], order='id'))


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusMobilities(ErasmusShotMixin, HttpCase, ErasmusMobilityCase):

    def test_capture_mobilities(self):
        self._only_the_tests_own()
        in_catalan(self.erasmus_user)
        first, second = self._accepted()
        mobilities = copy_mobility(self, first.application_id, NAMES[2:])
        first.partner_id.name, second.partner_id.name = NAMES[:2]
        everyone = first | second | mobilities
        project = self.env['ems.erasmus.project'].create({'name': '2026-VET', 'kind': 'ka121_vet'})
        for index, mobility in enumerate(everyone[:10]):
            march, dublin = index < 7, index in (0, 2, 3)
            mobility._ems_set_state(
                'preparing', project_id=project.id, grant_amount=0 if index == 1 else 1800,
                host_partner_id=self.env['res.partner'].create({'name': f'Test Host {index}'}).id,
                city='Dublín' if dublin else 'Berlín',
                country_id=self.env.ref('base.ie' if dublin else 'base.de').id,
                date_start=date(2027, 3, 8) if march else date(2027, 6, 14),
                date_end=date(2027, 3, 26) if march else date(2027, 7, 9))
        line = first.document_ids.filtered(lambda line: line.handled_by == 'participant' and line.is_required)[:1]
        first._ems_portal_upload({line.call_document_id.id: [('document.pdf', PDF)]})
        self._shot('action_erasmus_mobility', 'mobilitats-pantalla.png', '.o_ems_mob_row', self.erasmus_user.login)
        create_group_mobility_fixtures(self)
        self.mobility.write({'name': 'Grup d\'SMX2', 'city': 'Berlín', 'country_id': self.env.ref('base.de').id})
        self._shot('action_erasmus_mobility', '4a-mobilitats-grups.png', '.o_ems_mob_row', self.erasmus_user.login,
                   run="document.querySelectorAll('.o_ems_mob_fold').forEach((f) => (f.open = "
                       "['groups', 'no-dates'].includes(f.dataset.section)));")


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusGroupForm(ErasmusShotMixin, HttpCase, ErasmusPocketMoneyCase):
    """A group mobility for the coordinator, and for its leader teacher."""

    def test_capture_group(self):
        in_catalan(self.coordinator_user)
        in_catalan(self.leader_user)
        self.leader_user.name = self.leader.name = 'Montse Exemple'
        self.mobility.write({'name': "Grup d'SMX2", 'city': 'Berlín', 'country_id': self.env.ref('base.de').id})
        path = f'action_erasmus_group_mobility/{self.mobility.id}'
        ready = {'wait_for': '.o_ems_group_turns', 'wait_after': '.o_ems_rail'}
        self._ranked()
        self.mobility.with_user(self.leader_user).action_submit_proposal()
        for student, name in zip(self.students, NAMES):
            student.name = name
        self._shot(path, '4b-grup.png', login=self.coordinator_user.login, max_height=1300, **ready)
        self._approve()
        self._shot(path, '4b-grup-participants.png', login=self.coordinator_user.login, max_height=1600,
                   run="document.querySelector('.o_ems_group_participants').open = true;", **ready)
        self._shot(f'action_erasmus_my_group_mobility/{self.mobility.id}', '4b-grup-docent.png',
                   login=self.leader_user.login, max_height=1300, **ready)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusProjects(ErasmusShotMixin, HttpCase, ErasmusProjectMoneyCase):
    """"Projects" for the team and for the Head of Studies, who reads no amounts."""

    def test_capture_projects(self):
        self._closed()
        Project = self.env['ems.erasmus.project']
        (Project.search([]) - self.vet - self.hed).active = False
        self.vet.code = '2024-VET'
        self.hed.write({'code': '2025-VET', 'call_year': 2025, 'budget': 60000, 'date_end': date(2027, 5, 31),
                        'legacy_support_generated': 9000, 'legacy_support_spent': 2500, 'legacy_committed': 47000,
                        'legacy_paid': 39800})
        self.env['ems.erasmus.project.income'].create({'project_id': self.hed.id, 'amount': 48000})
        self._add_document('agreement', project=self.hed)
        for concept, amount in (('Visita preparatòria', 300), ('Cartells', 100)):
            self._support(amount, project=self.hed, paid=False, concept=concept)
        Project.create({'name': '2026-1-ES01-KA121-VET-000000001', 'budget': 30000, 'date_end': date(2027, 8, 31)})
        higher = Project.create({'name': '2026-1-ES01-KA131-HED-000000002', 'budget': 12000,
                                 'date_end': date(2028, 10, 31)})
        self.env['ems.erasmus.project.income'].create({'project_id': higher.id, 'amount': 9600})
        self._add_document('agreement', project=higher)
        for user in (self.erasmus_user, self.hos_user):
            in_catalan(user)
        self._shot('action_erasmus_project', '4c-projectes.png', '.o_ems_project_line', self.erasmus_user.login)
        self._shot('action_erasmus_project', '4c-projectes-cap-estudis.png', '.o_ems_project_now', self.hos_user.login)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusConfiguration(ErasmusShotMixin, HttpCase, ErasmusConfigurationCase):

    def test_capture_configuration(self):
        in_catalan(self.coordinator)
        self.hosts[2].write({'city': 'Berlín', 'country_id': self.env.ref('base.de').id})
        self.hosts[1].city = 'Dublín'
        self.rates.note = False
        self._shot('action_erasmus_configuration', '4e-configuracio.png', '.o_ems_mob_row', self.coordinator.login)
        self._shot('action_erasmus_configuration', 'configuracio-pantalla.png', '.o_ems_mob_row', self.coordinator.login,
                   max_height=1300,
                   run="document.querySelectorAll('.o_ems_mob_fold').forEach((fold) => (fold.open = true));")
