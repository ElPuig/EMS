# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def _drop_pending_share_forms_of_minors(env):
    """Issue #525: 'Share with Family' forms are only asked of adult students. The ones still
    waiting for an answer on a minor's open enrollment go; answered ones, and the ones of an
    adult, are never touched."""
    pending = env["ems.authorization"].search([
        ("template_id.auth_type", "=", "share"), ("status", "=", "pending"),
        ("enrollment_id.state", "in", ["draft", "sent"])])
    pending.filtered(lambda authorization: not authorization.partner_id.is_adult).unlink()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _drop_pending_share_forms_of_minors(env)
