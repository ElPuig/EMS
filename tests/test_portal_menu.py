from datetime import date
from unittest.mock import patch

from dateutil.relativedelta import relativedelta
from lxml import html

from odoo.tests.common import HttpCase, tagged

from odoo.addons.ems.models.contacts.portal import PORTAL_MENU

from .common import mock_outgoing_email, next_student_id

ALWAYS = ('home', 'schedule', 'grades', 'communications')


@tagged('post_install', '-at_install')
class TestPortalMenu(HttpCase):
    """Issue #1037: the portal header shows the daily entries in the open and groups the rest by
    topic, only with what applies to the user and the selected child (res.partner._ems_portal_menu).
    See docs/en/developers/contacts/portal_menu.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        Partner = cls.env['res.partner']
        cls.minor, cls.grown, cls.adult, cls.family = Partner.create([{
            'name': 'Menu Minor', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=15),
        }, {
            'name': 'Menu Grown Child', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=19),
        }, {
            'name': 'Menu Adult', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=20),
        }, {
            'name': 'Menu Family', 'contact_type': 'family',
        }])
        cls.env['res.partner.relation'].create([{
            'left_partner_id': cls.family.id, 'type_id': cls.env.ref('ems.relation_type_father').id,
            'right_partner_id': child.id,
        } for child in (cls.minor, cls.grown)])
        # The grown child authorized sharing with his family (auth_share, a stored compute read
        # from the accepted 'share' authorization): set directly, as test_portal_view_only_tour.py.
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE res_partner SET auth_share = TRUE WHERE id = %s", (cls.grown.id,))
        cls.grown.invalidate_recordset(['auth_share'])
        cls.minor_user, cls.family_user, cls.adult_user = cls.env['res.users'].with_context(
            no_reset_password=True).create([{
                'name': partner.name, 'login': login, 'password': login, 'partner_id': partner.id,
                'lang': 'en_US', 'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
            } for partner, login in ((cls.minor, 'test_menu_minor'), (cls.family, 'test_menu_family'),
                                     (cls.adult, 'test_menu_adult'))])

    def _menu_with_keys(self, keys, path='/my/home'):
        """The menu built from the given visible keys, to check the grouping rule apart from who sees what."""
        with patch.object(type(self.env['res.partner']), '_ems_portal_menu_keys', return_value=tuple(keys)):
            return self.family._ems_portal_menu(path)

    @staticmethod
    def _shape(menu):
        """Each item as its key, with a group's children: ('paperwork', ('enrollment', ...))."""
        return [(item['key'], tuple(child['key'] for child in item['children'])) if item['children']
                else item['key'] for item in menu]

    # ------------------------------------------------------------------
    # Who sees what
    # ------------------------------------------------------------------
    def test_family_acting_for_its_minor_child(self):
        self.family.selected_student_id = self.minor
        self.assertEqual(self.family._ems_portal_menu_keys(),
                         ALWAYS + ('enrollment', 'documentation', 'convalidations'))

    def test_family_follows_the_selected_child(self):
        """Its adult child shares with it: the family only consults him, convalidations aside."""
        self.family.selected_student_id = self.grown
        self.assertEqual(self.family._ems_portal_menu_keys(), ALWAYS + ('convalidations',))

    def test_minor_on_his_own_account(self):
        self.assertEqual(self.minor._ems_portal_menu_keys(), ALWAYS + ('convalidations',))

    def test_adult_student(self):
        self.assertEqual(self.adult._ems_portal_menu_keys(),
                         ALWAYS + ('enrollment', 'documentation', 'convalidations'))

    # ------------------------------------------------------------------
    # The grouping rule
    # ------------------------------------------------------------------
    def test_a_group_with_several_entries_is_a_dropdown(self):
        menu = self._menu_with_keys(ALWAYS + ('walkouts', 'enrollment', 'documentation', 'erasmus'))
        self.assertEqual(self._shape(menu), [
            'home', ('attendance', ('schedule', 'walkouts')), 'grades', 'communications',
            ('paperwork', ('enrollment', 'documentation')), 'erasmus'])
        self.assertEqual([item['label'] for item in menu],
                         ['Home', 'Attendance', 'Grades', 'Communications', 'Paperwork', 'Erasmus+'])
        self.assertEqual([child['label'] for child in menu[1]['children']], ['Schedule', 'Student walkouts'])

    def test_a_group_with_one_entry_is_that_entry(self):
        menu = self._menu_with_keys(ALWAYS + ('certificates',))
        self.assertEqual(self._shape(menu), list(ALWAYS) + ['certificates'])
        self.assertEqual((menu[-1]['label'], menu[-1]['url']), ('Certificates', '/my/certificats'))

    def test_attendance_keeps_its_name_with_the_schedule_alone(self):
        """Without walkouts (most students), Attendance is a link to the schedule, named as its home card."""
        attendance = self._menu_with_keys(ALWAYS, '/my/asistencia')[1]
        self.assertEqual((attendance['label'], attendance['url'], attendance['active'], attendance['children']),
                         ('Attendance', '/my/asistencia', True, []))

    def test_an_empty_group_is_left_out(self):
        self.assertEqual(self._shape(self._menu_with_keys(ALWAYS)), list(ALWAYS))

    def test_the_active_entry(self):
        def active(path):
            menu = self._menu_with_keys(ALWAYS + ('walkouts', 'enrollment', 'documentation'), path)
            return [item['key'] for item in menu if item['active']], [
                child['key'] for item in menu for child in item['children'] if child['active']]

        self.assertEqual(active('/my'), (['home'], []))
        self.assertEqual(active('/my/home'), (['home'], []))
        self.assertEqual(active('/my/asistencia'), (['attendance'], ['schedule']))
        self.assertEqual(active('/my/vagues/7'), (['attendance'], ['walkouts']))
        self.assertEqual(active('/my/documentacion/upload'), (['paperwork'], ['documentation']))
        # The native quotation and order pages belong to Enrollment and authorizations.
        self.assertEqual(active('/my/orders/7'), (['paperwork'], ['enrollment']))
        self.assertEqual(active('/my/account'), ([], []))

    def test_every_entry_opens_exactly_when_shown(self):
        """The menu is presentation; each page refuses on its own whoever it is hidden from
        (controllers/portal_view_only.py and each page's own visibility check). Both must agree:
        an entry shown opens, an entry hidden sends back home."""
        cases = [(self.minor_user, self.minor, None), (self.adult_user, self.adult, None),
                 (self.family_user, self.family, self.minor), (self.family_user, self.family, self.grown)]
        for user, partner, child in cases:
            if child:
                partner.selected_student_id = child
            shown = partner._ems_portal_menu_keys()
            self.env.flush_all()
            self.authenticate(user.login, user.login)
            for key, url, __, __ in PORTAL_MENU:
                with self.subTest(user=user.login, child=child and child.name, entry=key):
                    response = self.url_open(url)
                    self.assertEqual(response.status_code, 200)
                    landed = response.url.split('?')[0].rstrip('/')
                    self.assertEqual(landed.endswith(url), key in shown, f'{url} -> {response.url}')

    # ------------------------------------------------------------------
    # The rendered header
    # ------------------------------------------------------------------
    def _header(self, user):
        self.env.flush_all()
        self.authenticate(user.login, user.login)
        return html.fromstring(self.url_open('/my/home').text).xpath('//header')[0]

    def test_header_desktop_and_mobile_offer_the_same_entries(self):
        self.family.selected_student_id = self.minor
        header = self._header(self.family_user)
        desktop = header.xpath("//ul[contains(@class, 'ems-custom-navbar')]//a[@href != '#']/@href")
        mobile = header.xpath("//li[contains(@class, 'ems-portal-menu-mobile')]//a/@href")
        self.assertEqual(desktop, ['/my/home', '/my/asistencia', '/my/calificaciones', '/my/comunicaciones',
                                   '/my/gestion-matriculas', '/my/documentacion', '/my/convalidaciones'])
        self.assertEqual(mobile[1:], desktop, "The mobile toggle first, then the same entries.")
        self.assertEqual(header.xpath("//*[@data-ems-menu]/@data-ems-menu"), ['paperwork'])
        self.assertEqual(header.xpath("//li[contains(@class, 'ems-portal-menu-mobile')]"
                                      "//*[contains(@class, 'dropdown-header')]/text()"), ['Paperwork'])

    def test_header_groups_walkouts_under_attendance(self):
        with patch.object(type(self.env['res.partner']), '_ems_walkout_portal_visible', return_value=True):
            header = self._header(self.adult_user)
        group = "//a[@data-ems-menu='attendance']/following-sibling::ul//a/@href"
        self.assertEqual(header.xpath(group), ['/my/asistencia', '/my/vagues'])
        self.assertEqual(header.xpath("//li[contains(@class, 'ems-portal-menu-mobile')]"
                                      "//*[contains(@class, 'dropdown-header')]/text()"), ['Attendance', 'Paperwork'])

    def test_profile_moves_to_the_user_menu(self):
        header = self._header(self.adult_user)
        self.assertFalse(header.xpath("//ul[contains(@class, 'ems-custom-navbar')]//a[@href='/my/account']"))
        user_menu = header.xpath("//div[contains(@class, 'js_usermenu')]//a/@href")
        self.assertIn('/my/account', user_menu)
        self.assertNotIn('/my/home', user_menu, "Native 'My Account' led to the home, like Home does.")

    def test_selector_only_for_a_family_with_several_children(self):
        self.family.selected_student_id = self.minor
        selector = self._header(self.family_user).xpath("//li[contains(@class, 'ems-portal-student-selector')]")
        self.assertEqual(len(selector), 1)
        self.assertEqual(selector[0].xpath(".//a[contains(@class, 'dropdown-toggle')]")[0].text_content().strip(),
                         'Menu Minor')
        self.assertFalse(self._header(self.adult_user).xpath("//li[contains(@class, 'ems-portal-student-selector')]"))

    def test_cached_header_follows_the_selected_child(self):
        """The header is cached: switching child must render the other child's menu."""
        self.family.selected_student_id = self.minor
        self.assertTrue(self._header(self.family_user).xpath("//*[@data-ems-menu='paperwork']"))
        self.family.selected_student_id = self.grown
        header = self._header(self.family_user)
        self.assertFalse(header.xpath("//*[@data-ems-menu]"))
        self.assertEqual(header.xpath("//ul[contains(@class, 'ems-custom-navbar')]/li/a/@href")[-1],
                         '/my/convalidaciones')
