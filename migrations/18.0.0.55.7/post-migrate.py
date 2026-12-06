# -*- coding: utf-8 -*-

from dateutil.relativedelta import relativedelta

from odoo import SUPERUSER_ID, api


def _drop_pending_share_forms_of_minors(env):
    """Issue #525: 'Share with Family' forms are only asked of adult students. The ones still
    waiting for an answer on a minor's open enrollment go; answered ones, and the ones of an
    adult, are never touched."""
    pending = env["ems.authorization"].search([
        ("template_id.auth_type", "=", "share"), ("status", "=", "pending"),
        ("enrollment_id.state", "in", ["draft", "sent"])])
    pending.filtered(lambda authorization: not authorization.partner_id.is_adult).unlink()


def _revoke_share_answers_given_as_minors(env):
    """Issue #525: a student who turned 18 since their family answered 'Share with Family' keeps
    giving the family access. The answer goes back to pending, silently: only the students
    turning 18 from now on are emailed. Only the courses live in the portal, and only the answers
    given before the 18th birthday (an answer the student gave themselves stays)."""
    courses = env["ems.course"].search(["|", ("is_current", "=", True), ("is_enrollment_default", "=", True)])
    answers = env["ems.authorization"].search([
        ("template_id.auth_type", "=", "share"), ("status", "=", "yes"), ("response_date", "!=", False),
        ("course_id", "in", courses.ids), ("partner_id.birth_date", "!=", False)])
    given_as_minor = answers.filtered(lambda authorization: authorization.partner_id.is_adult and (
        authorization.response_date.date() < authorization.partner_id.birth_date + relativedelta(years=18)))
    # Clearing the document clears who answered and when (ems.authorization.write()).
    given_as_minor.write({"status": "pending", "signed_document": False})
    given_as_minor.response_field_ids.unlink()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _drop_pending_share_forms_of_minors(env)
    _revoke_share_answers_given_as_minors(env)
