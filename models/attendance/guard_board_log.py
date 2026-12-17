# -*- coding: utf-8 -*-
import functools
import inspect
import json

from odoo import api, fields, models

# How long the log is kept: enough to follow what happened on a day somebody reports later, short
# enough that it never grows without bound (a few KB per action, a few dozen actions per day).
RETENTION_DAYS = 90


def _jsonable(value):
    """`value` as plain JSON data: dates as text, records as their ids."""
    return json.loads(json.dumps(value, default=lambda other: other.ids if isinstance(other, models.BaseModel) else str(other)))


def board_audited(method):
    """Decorator for a guard duty board action that changes something (issue #1027): once it
    succeeded, records who called it, with which arguments and what it returned, so a day's
    decisions can be followed afterwards. An action that fails rolls back with the rest of its
    transaction and leaves nothing to record. Apply it below `@api.model`."""
    signature = inspect.signature(method)

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        result = method(self, *args, **kwargs)
        arguments = signature.bind(self, *args, **kwargs).arguments
        arguments.pop(next(iter(arguments)))
        self.env['ems.guard_board_log']._record(method.__name__, arguments, result)
        return result
    return wrapper


class EmsGuardBoardLog(models.Model):
    """What was done on the guard duty board (issue #1027): one row per action that changed
    something. Read from a database dump or the shell, it has no screen of its own; every write
    goes through `_record`, never from a user's own rights."""
    _name = 'ems.guard_board_log'
    _description = 'Guard duty board log'
    _order = 'id desc'

    action = fields.Char(required=True, index=True, readonly=True)
    day = fields.Date(index=True, readonly=True, help="The board day the action was about.")
    arguments = fields.Json(readonly=True, help="What the board sent, including, when it applies a proposal, the steps it showed and those it sent.")
    result = fields.Json(readonly=True)

    @api.model
    def _record(self, action, arguments, result):
        arguments = _jsonable(arguments)
        day = arguments.get('day')
        self.sudo().create({
            'action': action,
            'day': fields.Date.to_date(day) if isinstance(day, str) and len(day) == 10 else False,
            'arguments': arguments,
            'result': _jsonable(result),
        })

    @api.autovacuum
    def _gc_old_records(self):
        self.sudo().search([('create_date', '<', fields.Datetime.subtract(fields.Datetime.now(), days=RETENTION_DAYS))]).unlink()
