# -*- coding: utf-8 -*-
import json
import logging
import re

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _keep_the_bands_of_published_calls(cr)
    _title_the_merits(cr)
    _seed_phone_storage(cr)
    _portal_links_with_student(cr)


def _seed_phone_storage(cr):
    """Issue #463: the levels that store their phones (ESO and CFGM) and the strike reason of a
    student caught using a phone start as the centre asked; the same as post_init_hook does on a new
    installation. From then on the centre sets them in Settings and on the reason's form. Not done
    from the data files: the reasons' file is applied again on every upgrade and would give back the
    flag the centre may have changed. The 'phone' authorization form is a new row of data/custom,
    which the upgrade creates by itself."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company']._ems_seed_phone_storage_levels()
    env['ems.strike.reason']._ems_seed_notify_family_now()
    # The form was created by the data load, before the levels were chosen, so it reached no open
    # enrollment: attach it now to those of the levels that store their phones.
    declaration = env.ref('__import__.auth_template_phone', raise_if_not_found=False)
    if declaration:
        declaration.action_apply_to_open_enrollments()
    _logger.info("Migration #463: phone storage levels and strike reason seeded.")


# Issue #1036: every email linking to the portal now carries the student it is about
# (res.partner._ems_portal_url, ?ems_student=<id>), so a family with several children lands on that
# child. The source (en_US) is reloaded from the XML, but the catalan and spanish values of each body
# keep the old link: on a deploy, a value already in the database wins over the .po (measured on this
# change, as for email_template_grade_claim_answered in migrations/18.0.0.57.1). They are repaired
# here, in place, keeping their wording: only the link changes. The template's student, per model.
TEMPLATE_STUDENT = {
    'email_template_student_walkout_call': 'object.student_id',
    'email_template_student_walkout_result': 'object.student_id',
    'email_template_student_walkout_join': 'object.student_id',
    'email_template_student_walkout_join_closed': 'object.student_id',
    'email_template_student_walkout_ratify': 'object.student_id',
    'email_template_convalidation_info_request': 'object.student_id',
    'email_template_convalidation_resolved': 'object.student_id',
    'email_template_enrollment_send': 'object.partner_id',
    'email_template_authorization_send': 'object',
    'email_template_contact_data_request': 'object',
    'email_template_erasmus_group_result': 'object.partner_id',
    'email_template_erasmus_group_commitment_guardian': 'object.partner_id',
    'email_template_erasmus_choice_turn': 'object.partner_id',
    'email_template_erasmus_proposal_rejected': 'object.partner_id',
    'email_template_erasmus_commitment_guardian': 'object.partner_id',
}
OLD_LINK = re.compile(r'\{\{ object\.get_base_url\(\) \}\}(/(?:ca/|es/)?my/[a-z_-]+)(/\{\{ object\.walkout_id\.id \}\})?')


def _portal_link(student, value):
    """`value` (an email body) with every old portal link carrying the template's student."""
    def new_link(match):
        if match.group(2):
            return "{{ %s._ems_portal_url('%s/%%s' %% object.walkout_id.id) }}" % (student, match.group(1))
        return "{{ %s._ems_portal_url('%s') }}" % (student, match.group(1))
    return OLD_LINK.sub(new_link, value)


def _portal_links_with_student(cr):
    cr.execute(
        """
        SELECT t.id, d.name, t.body_html
          FROM mail_template t
          JOIN ir_model_data d ON d.res_id = t.id AND d.module = 'ems' AND d.model = 'mail.template'
         WHERE d.name IN %s
        """, [tuple(TEMPLATE_STUDENT)])
    for template_id, name, body in cr.fetchall():
        fixed = {lang: _portal_link(TEMPLATE_STUDENT[name], value) for lang, value in (body or {}).items()}
        if fixed != body:
            cr.execute("UPDATE mail_template SET body_html = %s WHERE id = %s", [json.dumps(fixed), template_id])


# Issue #1003. Plain SQL: nothing is recomputed, so no score already published changes.




def _keep_the_bands_of_published_calls(cr):
    """Criterion 2 is yes or no from now on; a staff call people already applied to keeps scoring
    when the last mobility was, as its published rules say."""
    cr.execute("UPDATE ems_erasmus_call SET mobility_bands = TRUE WHERE audience = 'staff' AND state != 'draft'")


def _title_the_merits(cr):
    """A merit's justification said which project it was: that is its title now."""
    cr.execute("""
        UPDATE ems_erasmus_application_merit SET name = description, description = NULL
         WHERE name IS NULL AND description IS NOT NULL
    """)
