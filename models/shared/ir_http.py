# -*- coding: utf-8 -*-

from odoo import models


class IrHttp(models.AbstractModel):
    """Hands the company's timezone to the web client (backend and portal), which shows every
    date/time in it instead of the browser's - see docs/en/developers/shared/timezones.md."""
    _inherit = 'ir.http'

    def session_info(self):
        info = dict(super().session_info(), ems_tz=self.env['ems.datetime_utils'].company_tz_name())
        if self.env.uid and not self.env.user.share and (home := self._ems_home_action(self.env.user)):
            info['home_action_id'] = home
        return info

    def _ems_home_action(self, user):
        """Every new account's home is the roll call (an ir.default), which only teachers can open:
        anybody else got an access error on logging in (the 2026-11-04 usage test for the Erasmus+
        team, issue #899 for the administration and services staff). The Erasmus+ team lands on
        their calls, everybody else on Discuss. A home chosen on purpose is never changed. A stopgap:
        issue #909 makes the default home configurable per type of user."""
        roll_call = {self.env.ref('ems.action_attendance_passlist').id,
                     self.env.ref('ems.action_attendance_session_tree').id}
        if user.action_id.id not in roll_call or user.has_group('ems.group_teacher'):
            return None
        if user.has_group('ems.group_erasmus'):
            return self.env.ref('ems.action_erasmus_call').id
        return self.env.ref('mail.action_discuss').id

    def get_frontend_session_info(self):
        return dict(super().get_frontend_session_info(), ems_tz=self.env['ems.datetime_utils'].company_tz_name())
