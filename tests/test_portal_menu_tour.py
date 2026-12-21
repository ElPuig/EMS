from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from .common import next_student_id


class PortalMenuTourMixin:
    """A family with a minor child (selected) and an adult child who shares with it (issue #1037,
    static/tests/tours/portal_menu_tour.js). A student's own account: TestPortalViewOnlyTour."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.minor, cls.grown, cls.family = cls.env['res.partner'].create([{
            'name': 'Menu Tour Minor', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=15),
        }, {
            'name': 'Menu Tour Grown Child', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=19),
        }, {
            'name': 'Menu Tour Family', 'contact_type': 'family',
        }])
        cls.env['res.partner.relation'].create([{
            'left_partner_id': cls.family.id, 'type_id': cls.env.ref('ems.relation_type_father').id,
            'right_partner_id': child.id,
        } for child in (cls.minor, cls.grown)])
        # auth_share is a stored compute: set it directly, as test_portal_view_only_tour.py does.
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE res_partner SET auth_share = TRUE WHERE id = %s", (cls.grown.id,))
        cls.grown.invalidate_recordset(['auth_share'])
        cls.family.selected_student_id = cls.minor
        cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': cls.family.name, 'login': 'test_menu_tour_family', 'password': 'test_menu_tour_family',
            'partner_id': cls.family.id, 'lang': 'en_US',
            'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })


@tagged('post_install', '-at_install')
class TestPortalMenuTour(PortalMenuTourMixin, HttpCase):

    def test_family_menu_follows_the_selected_child(self):
        self.start_tour("/my/home", "ems_portal_menu_family", login="test_menu_tour_family")


@tagged('post_install', '-at_install')
class TestPortalMenuMobileTour(PortalMenuTourMixin, HttpCase):
    browser_size = '390x844'

    def test_mobile_menu(self):
        self.start_tour("/my/home", "ems_portal_menu_mobile", login="test_menu_tour_family")
