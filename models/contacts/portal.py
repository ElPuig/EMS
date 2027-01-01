# -*- coding: utf-8 -*-

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import email_normalize

from .google_workspace_integration import EX_STUDENT_TYPES

# Contact types that are (or were) a student: the only ones with family contacts.
STUDENT_LIKE_TYPES = ('student', 'applicant', 'alumni', 'withdrawal', 'expelled')

# The portal header's entries, in display order (issue #1037): key, URL, other paths that mark it
# active, and its group (None: in the open). res.partner._ems_portal_menu_keys() decides which ones
# a user sees; a group takes the place of its first entry.
PORTAL_MENU = (
    ('home', '/my/home', (), None),
    ('schedule', '/my/asistencia', (), 'attendance'),
    ('walkouts', '/my/vagues', (), 'attendance'),
    ('grades', '/my/calificaciones', (), None),
    # The one page of a former student's account (issue #1102), which then has no other entry.
    ('former_grades', '/my/calificaciones/historial', (), None),
    ('communications', '/my/comunicaciones', (), None),
    # The native quotation and order pages are part of the family's enrollment.
    ('enrollment', '/my/gestion-matriculas', ('/my/quotes', '/my/orders'), 'paperwork'),
    ('documentation', '/my/documentacion', (), 'paperwork'),
    ('convalidations', '/my/convalidaciones', (), 'paperwork'),
    ('certificates', '/my/certificats', (), 'paperwork'),
    ('erasmus', '/my/erasmus', (), None),
)


class ems_contact_portal(models.Model):
    _inherit = 'res.partner'

    # Issue #833: drives the warning at the top of the student form. Non-stored, like the form's
    # other banners (enrollment_slot_broken_count): it reads the family's emails and logins.
    portal_email_shared_with_family = fields.Boolean(
        string="Main email shared with the family",
        compute='_compute_portal_email_shared_with_family')

    @api.depends('email', 'contact_type', 'relation_all_ids')
    def _compute_portal_email_shared_with_family(self):
        for partner in self:
            partner.portal_email_shared_with_family = partner._ems_email_shared_with_family()

    def get_portal_students(self):
        """The students this partner's portal pages show, the one point every page and every
        helper reads them from (issue #1036): a family browsing its own portal sees only the child
        chosen in the header's selector (get_portal_student), so no page mixes two siblings' data,
        including the ones written after this rule. Anywhere else (the backend, a scheduled job,
        another partner's request) it is every child, _ems_portal_all_students().

        - A student (or anybody who is not a family) gets self as a single-element recordset.

        Usage in controllers and in the helpers they call:
            students = request.env.user.partner_id.get_portal_students()
        """
        self.ensure_one()
        students = self._ems_portal_all_students()
        if len(students) > 1 and self == self._ems_portal_viewer():
            return self._ems_portal_selected_student(students)
        return students

    def _ems_portal_all_students(self):
        """Every student this family contact may see on the portal, whichever is selected: its
        related students (partner_multi_relation) except the adult ones that have not authorized
        sharing with the family (auth_share). A family loses its child from the portal the day he
        turns 18, and gets him back, only to consult (_ems_portal_can_act_for), once he authorizes
        it. Anybody who is not a family gets self.

        Only for what is about the family as a whole, never to show data: the header's selector,
        the selection itself, and the rights (whether this family may act for a child). A page
        reads get_portal_students(). tests/test_portal_selected_student.py lists every caller
        allowed to use it.

        Uses sudo() because portal users don't have direct access to
        res.partner.relation.all via record rules.
        """
        self.ensure_one()
        if self.contact_type == 'family':
            relations = self.env['res.partner.relation.all'].sudo().search([
                ('this_partner_id', '=', self.id),
                ('other_partner_id.contact_type', '=', 'student'),
            ])
            return relations.mapped('other_partner_id').filtered(
                lambda student: not student.is_adult or student.auth_share).sorted('id')
        return self

    @api.model
    def _ems_portal_viewer(self):
        """The partner browsing the portal in the current HTTP request, or an empty recordset (no
        request, as in a scheduled job or a queue job, an internal user, the public user). Like
        website.get_current_website(), it reads the request, so that the selection only ever
        narrows what a family sees on its own portal, never what the backend works with."""
        user = request.env.user if request and getattr(request, 'env', None) is not None else None
        if not user or not user.share or user._is_public():
            return self.browse()
        return user.partner_id

    def _ems_portal_selected_student(self, students):
        """The student of `students` (this family's) chosen in the selector, or the first one
        when none is chosen or the chosen one is no longer among them."""
        if self.selected_student_id and self.selected_student_id in students:
            return self.selected_student_id
        return students[:1]

    @api.model
    def _ems_portal_viewer_selects(self, student_id):
        """The family browsing the portal now chooses `student_id`: the header's selector, a link
        carrying ?ems_student=<id> (_ems_portal_url) and the page of a record of one child (a
        certificate). Ignored for anybody else. Returns whether it is now the selected one."""
        viewer = self._ems_portal_viewer()
        return bool(viewer) and viewer._ems_portal_select_student(student_id)

    def _ems_portal_select_student(self, student_id):
        """Choose the child this family sees on the portal. Ignored unless it is one of its
        children. Returns whether it is now the selected one."""
        self.ensure_one()
        if self.contact_type != 'family':
            return False
        match = self._ems_portal_all_students().filtered(lambda student: student.id == student_id)
        if not match:
            return False
        if self.selected_student_id != match:
            self.sudo().selected_student_id = match
        return True

    def _ems_portal_url(self, path):
        """Absolute URL of the portal page `path` for this student, for an email: it carries
        ?ems_student=<id>, so a family with several children lands on this one (ir.http,
        _frontend_pre_dispatch). Harmless for whoever is not this student's family."""
        self.ensure_one()
        return f"{self.get_base_url()}{path}?ems_student={self.id}"

    def _ems_revoke_student_portal(self):
        """Revoke portal access for this student/ex-student and its family.

        A family member keeps its access if it still has another enrolled child
        (sibling check), or if it may consult the grades of a child who left
        (_ems_portal_former_students, issue #1102), and then only those; otherwise its
        access is revoked too. Reuses the sudo revoke path of ems.portal.access.wizard. Returns a summary dict
        {'revoked': [...], 'skipped': [...], 'issues': [...]} for the caller log.
        """
        self.ensure_one()
        summary = {'revoked': [], 'skipped': [], 'issues': []}

        def _revoke(partner):
            partner.filtered(lambda p: p._has_active_portal_user())._ems_apply_portal_access(
                'revoke', summary)

        # 1. The student/ex-student's own portal user (typically adult students).
        _revoke(self)

        # 2. Family contacts: revoke only if they have no other still-enrolled child.
        Relation = self.env['res.partner.relation.all'].sudo()
        families = Relation.search([
            ('this_partner_id', '=', self.id),
            ('other_partner_id.contact_type', '=', 'family'),
        ]).mapped('other_partner_id')
        for member in families:
            other_students = Relation.search([
                ('this_partner_id', '=', member.id),
                ('other_partner_id.contact_type', '=', 'student'),
                ('other_partner_id.active', '=', True),
                ('other_partner_id', '!=', self.id),
            ])
            if other_students:
                summary['skipped'].append(member.display_name)
                continue
            if member._ems_portal_former_students():
                member._ems_sync_former_group()
                continue
            _revoke(member)
        return summary

    def _ems_retire_graduate(self, **options):
        """Revoke the portal of this graduate, archive it and give it access to its grades
        (_ems_close_portal_and_archive, with its `options`). Returns the issues to report."""
        return self._ems_close_portal_and_archive(**options)['issues']

    def _ems_grant_student_portal(self):
        """Grant the portal to whoever gets it when this student is enrolled: the student, plus
        the family while a minor (_ems_portal_access_recipients, the portal access wizard's own
        rule). Used when a withdrawal registered by mistake is undone (issue #592). Returns a
        summary dict {'granted': [...], 'issues': [...]} for the caller's notification."""
        self.ensure_one()
        summary = {'granted': [], 'issues': []}
        recipients = self._ems_portal_access_recipients()
        for recipient in recipients.filtered(lambda r: not r.email):
            summary['issues'].append(_("%(student)s: recipient %(name)s has no email") % {
                'student': self.name, 'name': recipient.name})
        recipients.filtered('email')._ems_apply_portal_access('grant', summary)
        return summary

    def _ems_apply_portal_access(self, mode, summary):
        """Grant or revoke ('grant'/'revoke') the portal of every partner in self through the
        sudo path of ems.portal.access.wizard. Each partner it acts on is listed under
        summary['granted'] or summary['revoked']; a failure goes to summary['issues'] instead of
        raising, so one contact's problem does not abort the caller's whole batch."""
        wizard = self.env['ems.portal.access.wizard'].sudo().new({'mode': mode})
        done = 'granted' if mode == 'grant' else 'revoked'
        for partner in self:
            try:
                # A savepoint per contact: a failure must not leave half of its writes behind.
                with self.env.cr.savepoint():
                    result = wizard._apply_one(partner)
                if result == done:
                    summary[done].append(partner.display_name)
            except Exception as e:
                msg = e.args[0] if getattr(e, 'args', None) else str(e)
                summary['issues'].append('%s: %s' % (partner.display_name, msg))

    def _ems_family_contacts(self):
        """Family contacts related to this student, empty if none is on file.

        sudo() because res.partner.relation.all is not readable by the portal users that
        reach this through get_portal_inner_circle_ids(), and because a tutor granting
        access to their own students has no rights on it either.
        """
        self.ensure_one()
        return self.env['res.partner.relation.all'].sudo().search([
            ('this_partner_id', '=', self.id),
            ('other_partner_id.contact_type', '=', 'family'),
        ]).mapped('other_partner_id')

    def _ems_notification_recipients(self):
        """Partners that should be contacted on this student's behalf - portal credentials,
        an authorization sent during the course, anything addressed to "the student" that a
        minor's family must receive instead.

        - Adult (student or applicant) -> himself (uses his main `email`).
        - Minor with family contacts -> those family contacts, whether he is a
          student or an applicant. An ex-student coming back is an applicant of the
          study he is heading to (sale.order._ems_offer_to_ex_student), and his family
          relations survived the withdrawal, so the family is known and is who must
          be contacted, exactly as for any other minor.
        - Minor applicant with no family contact -> himself. This is the applicant
          straight from a GEDAC preinscription: the family contacts are genuinely not
          known yet, so his personal `email` is the only address available.
        - Minor student with no family contact -> nobody; the callers
          (ems.portal.access.wizard, ems.authorization.send.wizard) report it as an issue.

        Lives here rather than on either wizard because both need the identical rule -
        see docs/en/developers/contacts/portal_access_wizard.md.
        """
        self.ensure_one()
        if self.is_adult:
            return self
        family = self._ems_family_contacts()
        if family or self.contact_type != 'applicant':
            return family
        return self

    def _ems_portal_access_recipients(self):
        """Partners that get a portal account for this student: whoever acts on his behalf
        (_ems_notification_recipients) plus the student himself. A minor gets an account of his
        own too, to look at his schedule and the messages addressed to him, while his family
        keeps managing everything else (_ems_portal_is_view_only)."""
        self.ensure_one()
        return self._ems_notification_recipients() | self

    def _ems_portal_is_view_only(self):
        """Whether this portal partner may only consult the student he is looking at
        (get_portal_student) rather than act for him (_ems_portal_can_act_for): a minor on his
        own account, a family looking at an adult child who authorized sharing with it, or a
        family with no child left to see. Enrollment, authorizations, convalidations and
        documentation are hidden and refused to him (controllers/portal_view_only.py)."""
        self.ensure_one()
        return not self._ems_portal_can_act_for(self.get_portal_student())

    def _ems_portal_can_act_for(self, student):
        """Whether this portal partner may act on the student's behalf: whoever the centre
        contacts on his behalf (_ems_notification_recipients) - the student himself when adult,
        or the minor applicant with no family on file; the family while he is a minor.
        A student with no birth date counts as a minor. A family never acts for itself, which
        is what get_portal_student() returns when it has no child left to see."""
        self.ensure_one()
        if not student:
            return False
        if student == self:
            if self.contact_type == 'family':
                return False
            return self.contact_type not in ('student', 'applicant') \
                or self in self._ems_notification_recipients()
        return student in self._ems_portal_all_students() \
            and self in student._ems_notification_recipients()

    def _ems_can_file_requests_for(self, student):
        """Whether this portal partner may file (and follow up) requests for the student -
        convalidations and certificates (issue #835) - a rule of its own, narrower and wider than
        _ems_portal_can_act_for (issue #529):

        - a minor never files them himself, only his family; a minor with no family contact on
          file cannot have any filed until someone fills that contact in;
        - an adult files them himself, and so does his family when he authorized sharing with
          it (auth_share), which is exactly when _ems_portal_all_students() includes him."""
        self.ensure_one()
        if not student or student.contact_type not in ('student', 'applicant'):
            return False
        if student.is_adult:
            return self == student or (self.contact_type == 'family' and student in self._ems_portal_all_students())
        return self != student and self in student._ems_family_contacts()

    def _ems_can_file_grade_claims_for(self, student):
        """Whether this portal partner may file (and follow up) grade claims for the student: the
        convalidations' rule (_ems_can_file_requests_for) plus the student himself even when he
        is a minor (developer, 2026-12-18), since a claim only asks a teacher to review a grade.
        His family keeps filing them as before."""
        self.ensure_one()
        if student and self == student and student.contact_type in ('student', 'applicant'):
            return True
        return self._ems_can_file_requests_for(student)

    def _ems_convalidation_portal_visible(self):
        """Whether the portal shows this partner the Convalidations page for the student he is
        looking at: whoever may request them, and the student himself, who at least reads his
        own requests (and is told why he cannot file one when he is a minor)."""
        self.ensure_one()
        student = self.get_portal_student()
        return student.contact_type in ('student', 'applicant') \
            and (student == self or self._ems_can_file_requests_for(student))

    def _ems_informed_recipients(self):
        """Whoever is kept informed about this student (convalidations, issue #529; Erasmus+
        results and place offers; ex officio withdrawal, issue #726): the student always, and his
        family too while he is a minor or when he authorized sharing with it (auth_share).
        Informing only: acting or signing for him is _ems_notification_recipients' rule."""
        self.ensure_one()
        if self.is_adult and not self.auth_share:
            return self
        return self | self._ems_family_contacts()

    def get_portal_student(self, student_id=None):
        """Returns the student partner for this partner.

        - If student_id is provided, validates it belongs to this family
          contact before returning it. Falls back to the first student
          if not valid.
        - If this partner is not a family contact, returns self.

        Usage in controllers:
            student = request.env.user.partner_id.get_portal_student()
            student = request.env.user.partner_id.get_portal_student(student_id=78)
        """
        self.ensure_one()
        if self.contact_type == 'family':
            students = self._ems_portal_all_students()
            if not students:
                return self
            if student_id:
                try:
                    sid = int(student_id)
                except (TypeError, ValueError):
                    sid = None
                if sid:
                    match = students.filtered(lambda s: s.id == sid)
                    if match:
                        return match[0]
            # Fall back to the persisted selection, then first student
            return self._ems_portal_selected_student(students)
        return self

    def _ems_portal_student_sudo(self):
        """The student this portal partner is looking at (get_portal_student), in sudo for the
        pages that read his data (schedule, issue #453; grades, issue #878), or an empty
        recordset when it is not a student (an applicant, a family without children)."""
        student = self.get_portal_student().sudo()
        return student if student.contact_type == 'student' else student.browse()

    # ------------------------------------------------------------------
    # The portal header's menu (issue #1037)
    # ------------------------------------------------------------------
    def _ems_portal_menu_keys(self):
        """The keys of the PORTAL_MENU entries this portal partner sees, for the student he is
        looking at now (get_portal_student): the one rule the header, the home cards and the
        header's cache key share. See docs/en/developers/contacts/portal_menu.md."""
        self.ensure_one()
        if self._ems_is_former_only():
            return ('former_grades',)
        managing = not self._ems_portal_is_view_only()
        visible = {
            'former_grades': False,
            'enrollment': managing,
            'documentation': managing,
            'convalidations': self._ems_convalidation_portal_visible(),
            'certificates': self._ems_certificate_portal_visible(),
            'erasmus': self._ems_erasmus_portal_visible(),
            'walkouts': self._ems_walkout_portal_visible(),
        }
        return tuple(key for key, __, __, __ in PORTAL_MENU if visible.get(key, True))

    def _ems_portal_menu(self, path):
        """The portal header's menu for the page at `path`: a list of items, each a dict with
        key, label, url, active and children (empty for a link). A group with several visible
        entries is a dropdown, with only one it is that entry, and with none it is left out.
        Attendance keeps its own name with the schedule alone, as its home card does."""
        self.ensure_one()
        labels = {
            'home': _("Home"),
            'schedule': _("Schedule"),
            'walkouts': _("Student walkouts"),
            'grades': _("Grades"),
            'former_grades': _("Grades"),
            'communications': _("Communications"),
            'enrollment': _("Enrollment and authorizations"),
            'documentation': _("Documentation"),
            'convalidations': _("Convalidations"),
            'certificates': _("Certificates"),
            'erasmus': _("Erasmus+"),
            'attendance': _("Attendance"),
            'paperwork': _("Paperwork"),
        }
        path = (path or '').rstrip('/') or '/my'
        keys = self._ems_portal_menu_keys()
        items, groups = [], {}
        for key, url, other_paths, group in PORTAL_MENU:
            if key not in keys:
                continue
            if key == 'home':
                active = path in ('/my', '/my/home')
            else:
                active = any(path == prefix or path.startswith(f'{prefix}/') for prefix in (url, *other_paths))
            entry = {'key': key, 'label': labels[key], 'url': url, 'active': active, 'children': []}
            if not group:
                items.append(entry)
            elif group in groups:
                groups[group]['children'].append(entry)
            else:
                groups[group] = {'key': group, 'label': labels[group], 'url': '#', 'active': False,
                                 'children': [entry]}
                items.append(groups[group])
        for index, item in enumerate(items):
            if item['key'] in groups:
                if len(item['children']) == 1:
                    items[index] = item['children'][0]
                    if item['key'] == 'attendance':
                        items[index]['label'] = item['label']
                else:
                    item['active'] = any(child['active'] for child in item['children'])
        return items

    # ------------------------------------------------------------------
    # A student sharing the main email with the family (issue #833)
    # ------------------------------------------------------------------
    def _ems_email_shared_with_family(self):
        """Whether this student's main email is also a family member's (their email, or their
        portal user's login): at enrolment the centre often gets a single address for the whole
        family. A portal login is unique, and the one with that email is the family's; the
        student signs in with the corporate account instead (_ems_portal_login)."""
        self.ensure_one()
        email = email_normalize(self.email)
        if not email or self.contact_type not in STUDENT_LIKE_TYPES or not self._origin.id:
            return False
        family = self._origin._ems_family_contacts()
        addresses = set(family.mapped('email_normalized'))
        addresses.update(map(email_normalize, family.with_context(active_test=False).sudo().user_ids.mapped('login')))
        return email in addresses

    def _ems_portal_login(self, email=None):
        """Login of this partner's portal user: their main email (or `email`, the one typed in
        Odoo's own portal wizard), except for a student sharing it with the family, who gets the
        corporate email; False while that student has none yet. A former student only ever signs
        in with an email of their own (_ems_personal_login, issue #1102)."""
        self.ensure_one()
        if self._ems_has_former_access():
            return self._ems_personal_login(email)
        if self._ems_email_shared_with_family():
            return email_normalize(self.student_email) or False
        return email_normalize(email or self.email) or False

    def _ems_check_portal_login(self):
        """Refuse, with a message saying why, a portal user for a student sharing the email with
        the family while the corporate account that gives them their own login doesn't exist, or
        for a former student without an email of their own."""
        self.ensure_one()
        if self._ems_has_former_access():
            if not self._ems_portal_login():
                raise UserError(self._ems_former_access_problems()[self.id])
            return
        if not self._ems_portal_login() and self._ems_email_shared_with_family():
            raise UserError(_(
                "%s has the same main email as their family, so that login is the family's. They "
                "will get portal access with their corporate email when their Google account is "
                "created.") % self.name)

    def _ems_sync_portal_login(self):
        """Realign each partner's portal user's login with _ems_portal_login(), unless another
        user already holds it. Revoking access archives the user with its old login, and Odoo
        reactivates it without refreshing the login, so a changed email (or a student who must
        hand the shared email back to the family) would never take effect otherwise."""
        Users = self.env['res.users'].sudo().with_context(active_test=False)
        for partner in self:
            user = partner.sudo().with_context(active_test=False).user_ids.filtered('share')[:1]
            login = partner._ems_portal_login()
            if not user or not login or email_normalize(user.login) == login:
                continue
            if not Users.search_count([('login', '=', login), ('id', '!=', user.id)]):
                user.write({'login': login})

    # ------------------------------------------------------------------
    # Changing the main email of a contact with (or without) portal access (issue #842)
    # ------------------------------------------------------------------
    def _ems_is_family_email_clash(self, other):
        """Whether this partner and `other` are a student (or ex-student) and a family contact
        holding the same email, which is never allowed (issue #842)."""
        self.ensure_one()
        return bool(
            self.email_normalized and self.email_normalized == other.email_normalized
            and (self.contact_type == 'family') != (other.contact_type == 'family')
            and {self.contact_type, other.contact_type} & set(STUDENT_LIKE_TYPES))

    def _ems_portal_grantable(self):
        """The partners of self that could be given portal access with their email: an active
        student, applicant or family contact (one with a student) the current user may manage,
        that has no active portal user, or a former student who may consult their grades."""
        wizard = self.env['ems.portal.access.wizard']
        grantable = self.browse()
        for partner in self:
            former = partner._ems_has_former_access()
            if not (partner.active or former) or partner._has_active_portal_user():
                continue
            if former or partner.contact_type in ('student', 'applicant'):
                students = partner
            elif partner.contact_type == 'family':
                students = self.env['res.partner.relation.all'].sudo().search([
                    ('this_partner_id', '=', partner.id),
                    ('other_partner_id.contact_type', 'in', ('student', 'applicant')),
                ]).mapped('other_partner_id')
            else:
                continue
            if any(wizard._user_can_manage(student) for student in students):
                grantable |= partner
        return grantable

    @api.model
    def get_portal_email_question(self, partner_id, new_email):
        """What the contact form asks before saving a new main email (issue #842), or False when
        there is nothing to decide: {'title', 'message', 'confirm', 'cancel'}. A contact with
        portal access can have it moved to the new email; one without (or with it revoked) can be
        given it, and the user decides each time. The answer comes back in `portal_email_decision`."""
        partner = self.browse(partner_id).exists()
        new_email = email_normalize(new_email)
        if not partner or not new_email or new_email == email_normalize(partner.email):
            return False
        if partner._ems_portal_follows_email() and partner._has_active_portal_user():
            return {
                'title': _("Update the portal access?"),
                'message': _(
                    "%(name)s has portal access with the email %(old)s, and you are changing it "
                    "to %(new)s.\n\n"
                    "Update the portal access: the access of the old email is revoked and an "
                    "invitation to set the password is sent to %(new)s.\n\n"
                    "Don't change the access: nothing is revoked or sent, and %(old)s keeps being "
                    "the login.", name=partner.name, old=partner.email, new=new_email),
                'confirm': _("Update the portal access"),
                'cancel': _("Don't change the access"),
            }
        if not partner._ems_portal_grantable():
            return False
        revoked = bool(partner.sudo().with_context(active_test=False).user_ids.filtered('share'))
        return {
            'title': _("Give portal access?"),
            'message': (_(
                "The portal access of %(name)s was revoked.\n\n", name=partner.name) if revoked else _(
                "%(name)s has no portal access.\n\n", name=partner.name)) + _(
                "Give portal access: an invitation to set the password is sent to %(new)s.\n\n"
                "Not now: the email is saved and the access stays as it is; it can be given later "
                "from Actions > Portal access.", new=new_email),
            'confirm': _("Give portal access"),
            'cancel': _("Not now"),
        }

    def _ems_portal_follows_email(self):
        """Whether the portal access of this contact moves to its new main email when it changes."""
        self.ensure_one()
        return self.contact_type in ('student', 'family') or self._ems_has_former_access()

    def _ems_grant_portal_after_email_change(self):
        """Give each partner the portal access the user chose when changing its email. Raises
        (PortalLoginTaken, with who holds the login) instead of reporting: the save fails and the
        email is not changed, so nothing is left half done."""
        wizard = self.env['ems.portal.access.wizard'].sudo().new({'mode': 'grant'})
        for partner in self:
            wizard._apply_one(partner)

    def _ems_portal_login_conflict(self, students=None):
        """Details of the contact that already holds the portal login this partner needs (issue
        #842), or None when it is free: a portal login is unique, so this partner can never get
        one while another contact has it (an archived user keeps its login too). `students`:
        the students access is being granted for (default: the partner itself if it is one, else
        its related students); whether the holder is related to them decides the advice."""
        self.ensure_one()
        login = self._ems_portal_login()
        if not login:
            return None
        user = self.env['res.users'].sudo().with_context(active_test=False).search([
            ('login', '=', login), ('partner_id', '!=', self.id)], limit=1)
        if not user:
            return None
        holder = user.partner_id
        if students is None:
            students = self if self.contact_type in STUDENT_LIKE_TYPES else self._ems_portal_all_students()
        related = bool(self.env['res.partner.relation.all'].sudo().search_count([
            ('this_partner_id', '=', holder.id), ('other_partner_id', 'in', students.ids)]))
        holder_type = dict(holder._fields['contact_type']._description_selection(self.env)).get(
            holder.contact_type) or _("Staff")
        if related:
            advice = _(
                "%(holder)s is also assigned to this student, and two contacts cannot share a "
                "portal login. Give one of them a different email.", holder=holder.name)
        else:
            advice = _(
                "%(holder)s is not assigned to this student: it is probably a duplicate or a "
                "stray contact. Merge or archive it, or give one of the two a different email.",
                holder=holder.name)
        return {
            'contact_id': self.id, 'login': login, 'holder_id': holder.id,
            'holder_type': holder_type, 'holder_active': holder.active and user.active,
            'related': related, 'advice': advice,
            'message': _(
                "The contact \"%(contact)s\" cannot get portal access: %(login)s is already the "
                "login of %(holder)s (%(type)s, %(state)s, %(related)s). %(advice)s",
                contact=self.name, login=login, holder=holder.name, type=holder_type,
                state=_("active") if holder.active and user.active else _("archived"),
                related=_("assigned to this student") if related else _("not assigned to this student"),
                advice=advice),
        }

    def _ems_students_sharing_email(self):
        """For a family member: the related students whose main email is this family member's
        too (each of them signs in with the corporate email, never with this one)."""
        self.ensure_one()
        email = email_normalize(self.email)
        if not email or self.contact_type != 'family':
            return self.browse()
        return self.env['res.partner.relation.all'].sudo().search([
            ('this_partner_id', '=', self.id),
            ('other_partner_id.contact_type', 'in', STUDENT_LIKE_TYPES),
            ('other_partner_id.email_normalized', '=', email),
        ]).mapped('other_partner_id')

    def _ems_grant_portal_with_corporate_email(self):
        """Grant the portal to a student left without it because their main email is the
        family's, now that the corporate email gives them a login of their own. Only when the
        family already has portal access, which is how the centre granted it for this student;
        never to one with a user already (an archived one means access was revoked). Returns
        the summary of _ems_apply_portal_access, or None when there was nothing to do."""
        self.ensure_one()
        if self.sudo().with_context(active_test=False).user_ids \
                or not self._ems_email_shared_with_family() \
                or not any(member._has_active_portal_user() for member in self._ems_family_contacts()):
            return None
        summary = {'granted': [], 'issues': []}
        self._ems_apply_portal_access('grant', summary)
        return summary

    @api.model
    def _ems_students_sharing_email_with_family(self):
        """Every student (or ex-student) whose main email is also a family member's, for the
        migration that fixes the existing portals (18.0.0.49.3)."""
        family_emails = self.with_context(active_test=False).search([
            ('contact_type', '=', 'family'), ('email_normalized', '!=', False),
        ]).mapped('email_normalized')
        candidates = self.with_context(active_test=False).search([
            ('contact_type', 'in', STUDENT_LIKE_TYPES),
            ('email_normalized', 'in', family_emails),
        ])
        return candidates.filtered(lambda student: student._ems_email_shared_with_family())

    def _ems_fix_shared_email_portals(self):
        """Bring the portals of these students sharing the email with the family to the issue
        #833 rule, for installations that granted them before it: a student holding the shared
        login moves to the corporate one and the family members they kept out are granted; a
        student left without a user gets one with the corporate login. Returns the summary
        {'granted': [...], 'issues': [...]} for the migration's log."""
        summary = {'granted': [], 'issues': []}
        for student in self.filtered(lambda partner: partner._ems_email_shared_with_family()):
            student._ems_sync_portal_login()
            if student._has_active_portal_user():
                family = (student._ems_notification_recipients() - student).filtered(
                    lambda member: member.email
                    and not member.sudo().with_context(active_test=False).user_ids)
                family._ems_apply_portal_access('grant', summary)
            else:
                result = student._ems_grant_portal_with_corporate_email()
                if result:
                    summary['granted'] += result['granted']
                    summary['issues'] += result['issues']
        return summary

    @api.model
    def _ems_rearchive_ex_students_with_portal(self):
        """Issue #1013: the 18.0.0.49.3 migration (#833) also gave a portal user to archived
        ex-students whose main email was the family's, and creating a user reactivates its
        contact, so they came back active, without their "Withdrawal"/"Alumni" ribbon. An
        ex-student only keeps an active portal for an open Erasmus+ mobility (whoever comes back
        is an applicant again), so every other active one with it gets the usual exit again: portal revoked (family included, see
        _ems_revoke_student_portal) and archived, which also schedules again the Google
        suspension the reactivation called off. Returns (archived contacts, issues) for the
        migration's log."""
        # A graduate kept active for an open Erasmus+ mobility keeps the portal (issue #687). These left
        # before issue #1102, so they get no access to their grades.
        ex_students = self.search([
            ('contact_type', 'in', EX_STUDENT_TYPES),
            ('id', 'not in', self._ems_erasmus_open_mobility_partners().ids),
        ]).filtered(lambda partner: partner._has_active_portal_user())
        issues = []
        for ex_student in ex_students:
            issues += ex_student._ems_retire_graduate(former_access=False)
        return ex_students.filtered(lambda partner: not partner.active), issues

    def get_portal_inner_circle_ids(self):
        """Returns partner IDs considered 'own side' in portal chats:
        the student itself plus any related family contacts.

        Caller must ensure self is a student partner (typically obtained
        via get_portal_student()).
        """
        self.ensure_one()
        return [self.id] + self._ems_family_contacts().ids

    def get_portal_authorizations(self):
        """Every authorization addressed to this student for the courses that are live for
        them - the one being taught and the one being enrolled into - whether it came through
        an enrollment or was sent on its own during the school year (issue #443).

        Read from partner_id rather than from the enrollment precisely because the second
        kind has no enrollment: the running course's enrollment is confirmed and closed by
        the time those are sent, which is why they exist at all.

        sudo() for the same reason as every other helper here: a family's portal user does
        not own its child's records.

        Usage in controllers:
            authorizations = student.get_portal_authorizations()
        """
        self.ensure_one()
        Course = self.env['ems.course']
        courses = Course.search(['|', ('is_current', '=', True),
                                 ('is_enrollment_default', '=', True)])
        return self.env['ems.authorization'].sudo().search([
            ('partner_id', '=', self.id),
            ('course_id', 'in', courses.ids),
        ], order='course_id desc, id')

    def get_portal_enrollment_ids(self):
        """Returns all sale order IDs for this student in the portal context.

        Uses sudo() because family members need access to the student's sale orders.
        The caller is responsible for ensuring self is a valid student partner
        (typically obtained via get_portal_student()).

        Usage in controllers:
            sale_order_ids = student.get_portal_enrollment_ids()
        """
        self.ensure_one()
        return self.env['sale.order'].sudo().search(
            [('partner_id', '=', self.id)],
            limit=100,
        ).ids

    def _ems_portal_birth_date(self, value):
        """The birth date typed on the portal when confirming an enrollment (issue #640), or
        False when it is missing or not a plausible one: a day in the past, and no more than
        100 years ago (a typo in the year, not a real student)."""
        try:
            birth_date = fields.Date.to_date(value) if value else False
        except ValueError:
            return False
        today = self.env['ems.datetime_utils'].get_local_today()
        if not birth_date or not today - relativedelta(years=100) < birth_date < today:
            return False
        return birth_date

    def get_portal_enrollment(self, course):
        """Returns the active enrollment for this student in the portal context.

        Uses sudo() because family members (contact_type='family') need access
        to the student's sale orders, which are not owned by their portal user.
        The caller is responsible for ensuring self is a valid student partner
        (typically obtained via get_portal_student()).

        Usage in controllers:
            enrollment = student.get_portal_enrollment(current_course)
        """
        self.ensure_one()
        return self.env['sale.order'].sudo().search([
            ('partner_id', '=', self.id),
            ('state', 'in', ['sent', 'sale']),
            ('ems_course_id', '=', course.id if course else False),
        ], limit=1)
