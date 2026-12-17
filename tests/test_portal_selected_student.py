import ast
import os

from lxml import etree

from odoo.addons.website.tools import MockRequest
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import mock_outgoing_email
from .test_student_walkout import create_walkout_fixtures, open_walkout

MODULE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Every place allowed to read all of a family's children (res.partner._ems_portal_all_students), with
# the reason. Anything else reads get_portal_students(), which on a family's portal is only the
# selected child. A new caller fails test_only_the_listed_callers_see_every_child: add it here only
# when it is about the family as a whole, never to show a child's data.
ALL_STUDENTS_CALLERS = {
    # The definition of the rule itself and of the selection.
    ('models/contacts/portal.py', 'get_portal_students'),
    ('models/contacts/portal.py', 'get_portal_student'),
    ('models/contacts/portal.py', '_ems_portal_select_student'),
    # Rights: whether this family may act for a child, whichever is selected.
    ('models/contacts/portal.py', '_ems_portal_can_act_for'),
    ('models/contacts/portal.py', '_ems_can_file_requests_for'),
    # Backend: the portal access wizard's login conflict.
    ('models/contacts/portal.py', '_ems_portal_login_conflict'),
    # The contact data answer offers the family's new contacts to the other children too.
    ('models/contacts/contact_data_request.py', '_ems_portal_siblings'),
    # Rights: the portal's record rule on authorizations (cached per user, so never on the selection).
    ('security/rules/portal.xml', None),
    # The header's selector, and the home's notice for a family with no child left to see.
    ('views/portal/portal_header.xml', None),
    ('views/portal/portal_main.xml', None),
}


def _python_callers(path):
    """(path, enclosing function) of every call to _ems_portal_all_students in a Python file."""
    tree = ast.parse(open(os.path.join(MODULE_DIR, path), encoding='utf-8').read())
    found = set()
    for function in ast.walk(tree):
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and node.attr == '_ems_portal_all_students':
                    found.add((path, function.name))
    return found


def _xml_callers(path):
    """(path, None) when an XML file calls it: a QWeb expression, a record rule's domain (an
    attribute or an element's text, never a comment)."""
    tree = etree.parse(os.path.join(MODULE_DIR, path))
    for element in tree.iter():
        if not isinstance(element.tag, str):
            continue
        if any('_ems_portal_all_students' in value for value in element.attrib.values()) \
                or '_ems_portal_all_students' in (element.text or ''):
            return {(path, None)}
    return set()


@tagged('post_install', '-at_install')
class TestPortalSelectedStudent(TransactionCase):
    """Issue #1036: a family with several children sees on its portal only the child selected in the
    header (res.partner.get_portal_students), on every page, also the ones written later; the backend,
    scheduled jobs and the rights keep seeing every child. See docs/en/developers/contacts/portal_selected_student.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        # A family with two minors in the same group (the sub-delegate and a classmate), both with a
        # line to ratify in a walkout.
        create_walkout_fixtures(cls, 'PSS')
        cls.walkout = open_walkout(cls)
        cls.walkout._ems_portal_vote(cls.delegate, 'yes')
        cls.walkout._ems_portal_vote(cls.subdelegate, 'yes')
        for child in (cls.subdelegate, cls.classmate):
            cls.walkout._ems_portal_join(child, True)
        cls.lines = {line.student_id: line for line in cls.walkout.line_ids}
        cls.env.flush_all()

    def _on_the_portal(self, user=None):
        """A request of `user` (the family by default) browsing its portal."""
        return MockRequest(self.env(user=user or self.family_user))

    def _select(self, child):
        self.family.selected_student_id = child

    def test_the_family_sees_only_the_selected_child(self):
        self._select(self.classmate)
        with self._on_the_portal():
            self.assertEqual(self.family.get_portal_students(), self.classmate)
            self.assertEqual(self.family._ems_walkout_family_lines(), self.lines[self.classmate])
            self._select(self.subdelegate)
            self.assertEqual(self.family._ems_walkout_family_lines(), self.lines[self.subdelegate])

    def test_with_none_chosen_it_is_the_first_child(self):
        self._select(False)
        with self._on_the_portal():
            self.assertEqual(self.family.get_portal_students(), self.subdelegate)

    def test_outside_its_own_portal_it_is_every_child(self):
        """The backend and scheduled jobs (no request), and anybody else's request: every child."""
        self._select(self.classmate)
        both = self.subdelegate | self.classmate
        self.assertEqual(self.family.get_portal_students(), both)
        self.assertEqual(self.family._ems_walkout_family_lines(),
                         self.lines[self.subdelegate] | self.lines[self.classmate])
        with self._on_the_portal(self.delegate.user_ids):
            self.assertEqual(self.family.get_portal_students(), both)
        with self._on_the_portal(self.env.ref('base.user_admin')):
            self.assertEqual(self.family.get_portal_students(), both)

    def test_rights_and_selection_still_cover_every_child(self):
        self._select(self.subdelegate)
        with self._on_the_portal():
            self.assertTrue(self.family._ems_portal_can_act_for(self.classmate))
            self.assertEqual(self.family.get_portal_student(student_id=self.classmate.id), self.classmate)
            self.assertEqual(self.family._ems_portal_all_students(), self.subdelegate | self.classmate)

    def test_the_record_rule_covers_every_child(self):
        """rule_ems_authorization_portal is a right, and Odoo caches a rule's domain per user: it must
        not follow the selection, or switching child would keep the first one's domain."""
        self._select(self.subdelegate)
        self.env.registry.clear_cache()
        with self._on_the_portal():
            domain = self.env['ir.rule'].with_user(self.family_user)._compute_domain('ems.authorization', 'read')
        partner_ids = next(leaf[2] for leaf in domain if isinstance(leaf, (list, tuple)) and leaf[0] == 'partner_id')
        self.assertTrue({self.subdelegate.id, self.classmate.id} <= set(partner_ids))

    def test_only_its_own_children_can_be_selected(self):
        self._select(self.subdelegate)
        self.assertFalse(self.family._ems_portal_select_student(self.delegate.id), "Not its child.")
        self.assertFalse(self.classmate._ems_portal_select_student(self.classmate.id), "Not a family.")
        self.assertEqual(self.family.selected_student_id, self.subdelegate)
        self.assertTrue(self.family._ems_portal_select_student(self.classmate.id))
        self.assertEqual(self.family.selected_student_id, self.classmate)

    def test_an_email_link_carries_the_student(self):
        self.assertEqual(self.classmate._ems_portal_url('/my/vagues'),
                         f"{self.classmate.get_base_url()}/my/vagues?ems_student={self.classmate.id}")
        line = self.lines[self.classmate]
        body = self.env.ref('ems.email_template_student_walkout_ratify')._render_field('body_html', line.ids)[line.id]
        self.assertIn(f"/my/vagues?ems_student={self.classmate.id}", body)

    def test_only_the_listed_callers_see_every_child(self):
        """The safeguard for new pages: reading every child is the exception, listed above with its
        reason; whatever else a page reads goes through get_portal_students()."""
        found = set()
        for root, dirs, files in os.walk(MODULE_DIR):
            relative_root = os.path.relpath(root, MODULE_DIR)
            dirs[:] = [d for d in dirs if d not in ('tests', 'migrations', '__pycache__', 'docs', 'i18n', 'static')]
            for name in files:
                path = os.path.normpath(os.path.join(relative_root, name))
                if name.endswith('.py'):
                    found |= _python_callers(path)
                elif name.endswith('.xml'):
                    found |= _xml_callers(path)
        self.assertEqual(found, ALL_STUDENTS_CALLERS,
                         "A new caller of _ems_portal_all_students: a page must read get_portal_students(), "
                         "which shows only the selected child (issue #1036).")


@tagged('post_install', '-at_install')
class TestPortalSelectedStudentLink(HttpCase):
    """Issue #1036: opening a portal link with ?ems_student=<id> (the emails) selects that child."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_walkout_fixtures(cls, 'PSL')

    def test_the_link_selects_its_child(self):
        self.family.selected_student_id = self.subdelegate
        self.authenticate(self.family_user.login, self.family_user.login)
        self.url_open(f'/my/home?ems_student={self.classmate.id}')
        self.family.invalidate_recordset()
        self.assertEqual(self.family.selected_student_id, self.classmate)
        self.url_open(f'/my/home?ems_student={self.delegate.id}')
        self.family.invalidate_recordset()
        self.assertEqual(self.family.selected_student_id, self.classmate, "Not its child: ignored.")
