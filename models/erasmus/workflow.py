# -*- coding: utf-8 -*-
"""What the Erasmus+ workflow sets by itself (states, decisions, signatures, frozen values) and what
a record keeps as evidence, and the action of a dialog. Plain helpers, called from the models;
see docs/en/developers/erasmus/erasmus.md, "Workflow fields and evidence".

Audit 2026-10-25 (R-25): `readonly=True` only hides a field in the views; the ORM still accepts it
from anyone with write access, which is what an RPC call does. And a context key is no proof that
the workflow is writing: a client sends any context it likes with call_kw. So the actions write
these fields as superuser (after their own checks), and only a superuser write gets through."""

from odoo import _, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

NOT_WORKFLOW = set(models.MAGIC_COLUMNS) | {'display_name'}


def workflow_fields(model, extra=('state',)):
    """The fields only the workflow writes: every stored field the model declares read-only (not a
    computed nor a related one), and `extra` (the state, shown read-only by its status bar)."""
    return {name for name, field in model._fields.items()
            if field.store and field.readonly and not field.compute and not field.related
            and name not in NOT_WORKFLOW} | {name for name in extra if name in model._fields}


def _refuse(model, names):
    labels = ", ".join(sorted(model._fields[name]._description_string(model.env) for name in names))
    raise AccessError(_("These fields of %(model)s are set by its actions, never by hand: %(fields)s.",
                        model=model._description, fields=labels))


def check_workflow_write(records, vals, extra=('state',)):
    if not records.env.su and (names := workflow_fields(records, extra) & set(vals)):
        _refuse(records, names)


def check_applicant_action(records):
    """An applicant's own step (submit, answer a place offer, choose a destination, sign the
    commitment letter, renounce): the portal and the staff screens call it as superuser once they
    have checked the record is the user's own, and nobody else calls it. Reading a record is no
    proof of owning it: the Head of Studies reads every application (audit 2026-11-04)."""
    if not records.env.su:
        raise AccessError(_("Only the applicant does this, from their own Erasmus+ page."))


def _declared_default(model, name):
    """The default of the field `name` as the model declares it, as `create()` would write it."""
    field = model._fields[name]
    if not field.default:
        return False
    return field.convert_to_write(field.convert_to_cache(field.default(model), model, validate=False), model)


def check_workflow_create(model, vals_list, extra=('state',)):
    """A new record starts as the workflow starts it: a workflow field is only accepted with its
    default value (a form sends the status bar's initial state). The one the model declares: a
    `default_` in the context, which the client chooses, or a default the user saved is one more value
    sent (issue #1071)."""
    if model.env.su:
        return
    names = workflow_fields(model, extra)
    filled_in = model.default_get(list(names))
    declared = {name: _declared_default(model, name) for name in names}
    for vals in vals_list:
        given = {**filled_in, **{name: vals[name] for name in names & set(vals)}}
        if wrong := {name for name, value in given.items() if (value or False) != (declared[name] or False)}:
            _refuse(model, wrong)


def check_kept(records, held):
    """Never delete `held` (the part of `records` that holds evidence of a record: a file, a valid
    document, a signature, a draw, a submitted evaluation...), not even as superuser: the database
    cascade from a parent would skip the children's own guards. Only uninstalling the module does."""
    if held and not records.env.context.get(MODULE_UNINSTALL_FLAG):
        raise UserError(_("These records keep evidence of an Erasmus+ record and cannot be deleted (cancel "
                          "or withdraw them instead): %(records)s.", records=", ".join(held.mapped('display_name'))))


def staff_wizard(env, model, name, /, **defaults):
    """A wizard (`model`) in a dialog, with its defaults (staff screens and the team's dialogs)."""
    return {'type': 'ir.actions.act_window', 'res_model': model, 'name': name, 'view_mode': 'form',
            'target': 'new', 'context': {f'default_{key}': value for key, value in defaults.items()}}
