# -*- coding: utf-8 -*-
"""Regenerates the screenshots of the student walkout manuals (issue #800): the students' and
families' portal, the tutor's abort wizard, the Head of Studies' closed call and the calendar
settings (issue #828). Tagged
'-standard' on purpose - see the NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsStudentWalkout' --stop-after-init -c /etc/odoo/odoo.conf"

Writes the PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy them into
docs/assets/{families,tutors,head_of_studies}/ by hand afterwards. Fictitious people only.
"""

from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email
from .test_student_walkout import create_walkout_fixtures, end_phase, open_walkout


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsStudentWalkout(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_walkout_fixtures(cls, 'DOC')
        names = {cls.delegate: 'Pau Exemple Soler', cls.subdelegate: 'Laia Exemple Vidal',
                 cls.classmate: 'Nil Exemple Puig', cls.offline: 'Joana Exemple Mas',
                 cls.family: 'Marta Vidal Exemple'}
        for partner, name in names.items():
            partner.name = name
        cls.tutor.write({'name': 'Jordi Tutor Exemple', 'lang': 'ca_ES'})
        cls.group.tutor_id.name = 'Jordi Tutor Exemple'
        cls.head_of_studies.write({'name': 'Rosa Cap Exemple', 'lang': 'ca_ES'})
        students = cls.env['res.users'].search([('partner_id', 'in', [p.id for p in names])])
        students.write({'lang': 'ca_ES'})
        cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': cls.family.name, 'login': 'doc_shot_walkout_family', 'password': 'doc_shot_walkout_family',
            'lang': 'ca_ES', 'partner_id': cls.family.id,
            'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        cls.env.flush_all()
        # Three calls of the group, one per state shown: voting, joining (a minor joined, her
        # family still has to ratify it) and closed (waiting for the Head of Studies).
        notes = "Vaga general d'estudiants convocada pel Sindicat d'Estudiants."
        cls.voting = open_walkout(cls, days=9, notes=notes)
        cls.joining = open_walkout(cls, days=8, notes=notes)
        for student in (cls.delegate, cls.subdelegate):
            cls.joining._ems_portal_vote(student, 'yes')
        cls.joining._ems_portal_join(cls.subdelegate, True)
        cls.closed = open_walkout(cls, days=7, notes=notes)
        for student in (cls.delegate, cls.classmate):
            cls.closed._ems_portal_vote(student, 'yes')
        cls.closed._ems_portal_join(cls.delegate, True)
        cls.closed._ems_portal_join(cls.classmate, True)
        cls.closed._ems_portal_ratify(cls.family, cls.closed.line_ids.filtered(
            lambda line: line.student_id == cls.classmate), True)
        deadline = cls.closed.join_until
        end_phase(cls.closed)
        # end_phase() moves the end to a second ago; show the phase it really had.
        cls.closed.join_until = deadline
        # The calls above are made, whatever the advance: the screens show the default one.
        cls.env.company.walkout_max_advance_days = 10

    def _login(self, partner):
        return self.env['res.users'].search([('partner_id', '=', partner.id)]).login

    def test_capture_portal(self):
        # Issue #839: with a day chosen, so that the slider that splits the time shows.
        shown = '.o_ems_walkout_split:not(.d-none)'
        self._capture('/my/vagues/nova', '.o_ems_portal_walkout_new', 'walkout-portal-new.png',
                      login=self._login(self.delegate), wait_for='#walkout_date_picker',
                      run=["document.querySelector('#walkout_date_picker').click()",
                           "document.querySelectorAll('.o_datetime_picker .o_date_item_cell:not([disabled])')[6].click()",
                           # A shorter vote, so that the bar shows how far it can still reach.
                           "const s = document.querySelector('.o_ems_walkout_slider'); s.value = 8; "
                           "s.dispatchEvent(new Event('input', {bubbles: true}))"],
                      wait_after=['.o_datetime_picker .o_date_item_cell', shown, shown])
        self._capture(f'/my/vagues/{self.voting.id}', '.o_ems_portal_walkout', 'walkout-portal-vote.png',
                      login=self._login(self.classmate))
        self._capture(f'/my/vagues/{self.joining.id}', '.o_ems_portal_walkout', 'walkout-portal-join.png',
                      login=self._login(self.subdelegate))
        self._capture('/my/vagues', '.o_ems_portal_walkout_family', 'walkout-portal-family.png',
                      login='doc_shot_walkout_family')

    def test_capture_tutor_abort(self):
        self._capture(f'/odoo/action-ems.action_student_walkout/{self.voting.id}', '.modal-content',
                      'tutor-walkout-abort.png', login=self.tutor.login,
                      wait_for='.o_form_view .o_form_statusbar',
                      click="button[name='action_open_reject_wizard']", wait_after='.modal .alert-warning')

    def test_capture_tutor_ratify_by_hand(self):
        """Issue #840: the Students tab, with the button to ratify by hand a minor whose family has not answered."""
        self._capture(f'/odoo/action-ems.action_student_walkout/{self.joining.id}', ".o_field_widget[name='line_ids']",
                      'tutor-walkout-ratify-by-hand.png', login=self.tutor.login,
                      wait_for="button[name='action_ratify_manually']",
                      # Two columns this manual does not talk about are hidden: with them, the button's
                      # column falls off the right edge of the tab.
                      run="document.head.insertAdjacentHTML('beforeend', '<style>.o_field_widget[name=line_ids] "
                          "th[data-name=has_portal], .o_field_widget[name=line_ids] td[name=has_portal], "
                          ".o_field_widget[name=line_ids] th[data-name=voted], .o_field_widget[name=line_ids] td[name=voted] "
                          "{display: none !important}</style>')",
                      wait_after="button[name='action_ratify_manually']")

    def test_capture_head_of_studies_closed(self):
        # beyond_viewport=False: resizing the page for a taller shot would close the dropdown.
        self._capture(f'/odoo/action-ems.action_student_walkout/{self.closed.id}', '.o_action_manager',
                      'hos-walkout-closed.png', login=self.head_of_studies.login,
                      wait_for='.o_form_view .o_ems_actions_toggle',
                      click='.o_ems_actions_toggle', wait_after='.o_ems_actions_menu',
                      beyond_viewport=False, max_height=860)

    def test_capture_head_of_studies_list_actions(self):
        """Issue #1039: the proposals selected in the list and the list's Actions menu, with Validate."""
        self._capture('/odoo/action-ems.action_student_walkout', '.o_action_manager',
                      'hos-walkout-list-validate.png', login=self.head_of_studies.login,
                      wait_for='.o_list_view .o_data_row',
                      run=["document.querySelector('.o_list_view thead .o_list_record_selector input').click()",
                           "document.querySelector('.o_cp_action_menus button .fa-cog').click()"],
                      wait_after=['.o_list_view .o_data_row.o_data_row_selected', '.o-dropdown--menu'],
                      beyond_viewport=False, max_height=520)

    def test_capture_settings_calendar(self):
        """Issue #828: Settings > Student Walkout Settings: its boxes and the example of the calendar."""
        admin = create_role_user(self, 'settings_admin', 'doc_shot_walkout_settings', lang='ca_ES')
        box = '.o_settings_container:has(#walkout_phases)'
        self._capture('/odoo/action-base_setup.action_general_configuration', box,
                      'hos-walkout-calendar-settings.png', login=admin.login,
                      wait_for=".settings_tab a.tab[data-key='ems']",
                      run=["document.querySelector(\".settings_tab a.tab[data-key='ems']\").click()",
                           "document.querySelector('#walkout_phases').scrollIntoView()"],
                      wait_after='#walkout_example .o_ems_walkout_calendar_example li', beyond_viewport=False)
