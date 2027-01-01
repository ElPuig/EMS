# -*- coding: utf-8 -*-

"""Issue #1102: a student who leaves the centre keeps consulting, on the portal, the grades given to
them up to that moment, and nothing else. This file holds who has that access and with which account;
models/grades/year_record_evaluation.py, which grades; models/contacts/portal_ir_http.py and the
classes at the end of this one, that there is nothing else. See
docs/en/developers/contacts/former_student_access.md."""

from collections import Counter, defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessDenied, AccessError
from odoo.tools import email_normalize

from ..shared.server_flag import SERVER_FLAG, server_flag
from .coming_of_age import ADULT_AGE
from .google_workspace_integration import EX_STUDENT_TYPES

FORMER_STUDENT_GROUP = 'ems.group_former_student'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    former_portal_access = fields.Boolean(
        string="Access to their grades after leaving", readonly=True, copy=False,
        help="The former student may consult on the portal the grades given to them before leaving. "
             "Given by every exit, and by the secretary's office to whoever left before.")

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('former_portal_access') for vals in vals_list):
            self._ems_check_former_access_write()
        return super().create(vals_list)

    def write(self, vals):
        if 'former_portal_access' in vals:
            self._ems_check_former_access_write()
        # Odoo brings an archived contact back when its user is created or activated. A former
        # student stays archived: an active one would be in every list, picker and mailing.
        if vals.get('active') and server_flag(self.env, 'ems_keep_contact_archived'):
            vals = {key: value for key, value in vals.items() if key != 'active'}
            if not vals:
                return True
        contact_type = vals.get('contact_type')
        returning = self.browse()
        if contact_type in ('student', 'applicant'):
            returning = self.filtered(lambda partner: partner.contact_type != contact_type)
        former = returning.filtered('former_portal_access')
        if former and contact_type == 'student':
            vals = dict(vals, former_portal_access=False)
        result = super().write(vals)
        if returning:
            # Back to the login and the portal of any other student, and so their families.
            former._ems_sync_portal_login()
            returning._ems_sync_former_group(with_families=True)
        return result

    def _ems_check_former_access_write(self):
        if not self.env.su:
            raise AccessError(_("The access of a former student to their grades is given or taken away "
                                "from Actions > Portal access."))

    # ------------------------------------------------------------------
    # Who
    # ------------------------------------------------------------------
    def _ems_has_former_access(self):
        """Whether this is a former student who may consult their grades."""
        self.ensure_one()
        return self.contact_type in EX_STUDENT_TYPES and self.former_portal_access

    def _ems_share_authorized(self):
        """Whether this former student, as an adult, authorized sharing their data with the family in
        the course they left. auth_share can't tell: it reads the running course, where they have no
        authorization. What the family answered for a minor doesn't count, and the day a student turns
        18 only cancels it while they are at the centre (_ems_on_coming_of_age)."""
        self.ensure_one()
        if not (self.exit_course_id and self.birth_date):
            return False
        came_of_age = self.birth_date + relativedelta(years=ADULT_AGE)
        to_local = self.env['ems.datetime_utils'].utc_datetime_to_local
        return any(
            authorization.status == 'yes' and authorization.course_id == self.exit_course_id
            and authorization.template_id.auth_type == 'share'
            and (to_local(authorization.response_date).date() if authorization.response_date
                 else self.exit_date or date.min) >= came_of_age
            for authorization in self.sudo().ems_authorization_all_ids)

    def _ems_family_may_consult(self):
        """Whether this former student's family may consult their grades: while they are a minor, and
        then only if they authorized it. Read every time, so it ends on its own at 18."""
        self.ensure_one()
        return not self.is_adult or self._ems_share_authorized()

    def _ems_related_children(self):
        """The students and former students this family contact is related to, archived included."""
        self.ensure_one()
        return self.env['res.partner.relation.all'].sudo().with_context(active_test=False).search([
            ('this_partner_id', '=', self.id),
            ('other_partner_id.contact_type', 'in', ('student', 'applicant') + EX_STUDENT_TYPES),
        ]).other_partner_id

    def _ems_portal_former_students(self):
        """The former students whose grades this portal partner may consult: themself, or the
        family's ones. The only source of a student for the former students' page."""
        self.ensure_one()
        if self.contact_type != 'family':
            return self if self._ems_has_former_access() else self.browse()
        return self._ems_related_children().filtered(
            lambda child: child._ems_has_former_access() and child._ems_family_may_consult()).sorted('id')

    def _ems_is_former_only(self):
        """Whether the portal of this partner is only the former students' page: a former student, or
        a family all whose children with access have left. A family with a child still here (or a
        graduate kept for an open Erasmus+ mobility, who is not archived) keeps its portal."""
        self.ensure_one()
        if self.contact_type != 'family':
            return self._ems_has_former_access()
        children = self._ems_related_children()
        former = children.filtered(lambda child: child._ems_has_former_access())
        return bool(former) and not any(
            child.active or child.contact_type not in EX_STUDENT_TYPES for child in children - former)

    def _ems_sync_former_group(self, with_families=False):
        """Put the portal users of these partners in the former students' group, or take them out of
        it. Called on everything that changes _ems_is_former_only()."""
        partners = self
        if with_families:
            partners |= self.env['res.partner.relation.all'].sudo().search([
                ('this_partner_id', 'in', self.ids), ('other_partner_id.contact_type', '=', 'family'),
            ]).other_partner_id
        group = self.env.ref(FORMER_STUDENT_GROUP)
        users = self.env['res.users'].sudo().with_context(active_test=False).search([
            ('partner_id', 'in', partners.ids), ('share', '=', True)])
        for user in users:
            former_only = user.partner_id._ems_is_former_only()
            if former_only != (group in user.groups_id):
                user.write({'groups_id': [(4 if former_only else 3, group.id)]})

    # ------------------------------------------------------------------
    # With which account: their own email, never the corporate one
    # ------------------------------------------------------------------
    def _ems_personal_email_problem(self, email, family_emails):
        """Why `email` (normalized) can't be this former student's login, or False."""
        self.ensure_one()
        domain = (self.env.company.sudo().google_ws_domain or '').lower()
        if not email:
            return _("%s: no access to their grades, there is no personal email on file", self.name)
        # A "+" address is never a corporate account: it is how devel.sh redirects every email to the
        # developer's own, in that same domain.
        if email == email_normalize(self.student_email) or (
                domain and email.endswith(f'@{domain}') and '+' not in email):
            return _("%s: no access to their grades, the only email on file is the corporate one", self.name)
        if email in family_emails:
            return _("%s: no access to their grades, their email is also their family's", self.name)
        return False

    def _ems_personal_login(self, email=None):
        """The login of this former student, or False (_ems_personal_email_problem says why)."""
        self.ensure_one()
        email = email_normalize(email or self.email)
        family_emails = self._ems_family_contacts().mapped('email_normalized')
        return False if self._ems_personal_email_problem(email, family_emails) else email

    def _ems_former_access_problems(self):
        """{student id: why they can't be given access to their grades}, for whoever registers the
        exit. In batch: a course transition asks for hundreds of graduates at once."""
        family_emails = defaultdict(set)
        for relation in self.env['res.partner.relation.all'].sudo().search([
                ('this_partner_id', 'in', self.ids), ('other_partner_id.contact_type', '=', 'family')]):
            family_emails[relation.this_partner_id.id].add(relation.other_partner_id.email_normalized)
        emails = {student.id: email_normalize(student.email) for student in self}
        repeated = Counter(emails.values())
        holders = {user.login: user.partner_id for user in self.env['res.users'].sudo().with_context(
            active_test=False).search([('login', 'in', [email for email in emails.values() if email])])}
        problems = {}
        for student in self:
            email = emails[student.id]
            problem = student._ems_personal_email_problem(email, family_emails[student.id])
            if not problem and (repeated[email] > 1 or holders.get(email, student) != student):
                problem = _("%s: no access to their grades, another contact already uses their email",
                            student.name)
            if problem:
                problems[student.id] = problem
        return problems

    # ------------------------------------------------------------------
    # Giving and taking it away
    # ------------------------------------------------------------------
    def _ems_close_portal_and_archive(self, former_access=True, problems=None):
        """The last steps of every exit: revoke the portal (family included), archive the contact and
        give access to the grades. `former_access`: False for whoever left before without it.
        `problems`: _ems_former_access_problems() already read for a batch.
        Returns {'revoked': int, 'skipped': int, 'former': int, 'issues': [str]}."""
        self.ensure_one()
        # Before the revoke: a family that may go on consulting these grades keeps its account.
        self.sudo().former_portal_access = former_access
        summary = self._ems_revoke_student_portal()
        issues = list(summary['issues'])
        granted = 0
        # Odoo refuses to archive a contact linked to an active user, and it is right: if the revoke
        # failed the contact stays active, instead of rolling a whole batch back.
        if self._has_active_portal_user():
            issues.append(_("%(student)s: portal access could not be revoked, kept active",
                            student=self.display_name))
            self._ems_sync_former_group()
        else:
            self.write({'active': False})
            if former_access:
                problem = (self._ems_former_access_problems() if problems is None else problems).get(self.id)
                if problem:
                    issues.append(problem)
                else:
                    granted = 1
                    # After the exit: the invitation is an email, and an exit that fails sends none.
                    self.sudo().with_delay(
                        description=_("Give a former student access to their grades"))._ems_grant_former_access()
        return {'revoked': len(summary['revoked']), 'skipped': len(summary['skipped']),
                'former': granted, 'issues': issues}

    def _ems_grant_former_access(self):
        """The account of a student who has just left, unless they are already back."""
        self.ensure_one()
        if self._ems_has_former_access():
            self.env['ems.portal.access.wizard'].sudo().new({'mode': 'grant'})._apply_one(self)

    def _ems_former_recipients(self):
        """Who can be given an account to consult this former student's grades."""
        self.ensure_one()
        return self | self._ems_family_contacts() if self._ems_family_may_consult() else self

    def _ems_former_welcome_message(self):
        """What the invitation tells a former student, in their language."""
        self.ensure_one()
        return self.with_context(lang=self.lang or self.env.lang).env._(
            "This account lets you consult the grades you were given at the centre until you left. Sign in "
            "with this email, not with the corporate one.")


class ResPartnerRelation(models.Model):
    _inherit = 'res.partner.relation'

    @api.model_create_multi
    def create(self, vals_list):
        """A child still at the centre gives a former student's family its whole portal back."""
        relations = super().create(vals_list)
        (relations.left_partner_id | relations.right_partner_id).filtered(
            lambda partner: partner.contact_type == 'family')._ems_sync_former_group()
        return relations


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _check_credentials(self, credential, env):
        if not (env or {}).get('interactive', True) and self._ems_rpc_refused():
            raise AccessDenied()
        return super()._check_credentials(credential, env)

    def _ems_rpc_refused(self):
        """No external API for the former students' accounts: they only have their page."""
        return self.env.user.has_group(FORMER_STUDENT_GROUP)


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @tools.ormcache('self.env.uid', 'mode')
    def _get_allowed_models(self, mode='read'):
        """A former student's account reads no more models than a visitor who has not signed in,
        whatever the portal group is given: their page reads the grades itself."""
        allowed = super()._get_allowed_models(mode)
        if self.env.user.has_group(FORMER_STUDENT_GROUP):
            allowed &= self.with_user(self.env.ref('base.public_user'))._get_allowed_models(mode)
        return allowed
