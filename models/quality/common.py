# -*- coding: utf-8 -*-

import re
import unicodedata

from odoo import _
from odoo.exceptions import AccessError

# The five stages the centre already uses in its own registries, in order. Shared by every
# model whose state is derived from its follow-up entries (actions now, records in phase 3),
# so the vocabulary cannot drift between them.
QUALITY_STATES = [
    ('new', "New (pending)"),
    ('analysed', "Analysed (planning)"),
    ('in_progress', "In progress (implementation)"),
    ('review', "Review (measuring efficacy)"),
    ('closed', "Closed"),
]

QUALITY_STATE_CLOSED = 'closed'

# An earlier date in a quality record is a typing mistake (0204 for 2024).
EARLIEST_YEAR = 2000

# Context flag of the import from a template: no notices, no history. Only server code sets it (server_flag).
IMPORT_FLAG = 'ems_quality_import'

# Who manages every quality record: analyses it, plans its actions and closes it (issue #889).
MANAGER_GROUPS = ('ems.group_quality', 'ems.group_director', 'ems.group_academic_admin')


def quality_state_selection():
    """Translatable copy of QUALITY_STATES, for use as a Selection field's own list."""
    return [(key, _(label)) for key, label in QUALITY_STATES]


_SCOPE_CODE_STOPWORDS = {'i', 'de', 'del', 'dels', 'la', 'el', 'les', 'els', 'a', 'y', 'and', 'of', 'the'}


def scope_code(record):
    """The short code a department or a workgroup gives to what is numbered under it.

    Its own `code` when the model has one; otherwise built from its name, without accents: the
    first five letters of a one-word name (Informàtica -> INFOR), and the first three of the first
    and of the last word of a longer one (Llengua Catalana -> LLECAT), which keeps two
    departments that start alike apart. Read in the centre language (res.company.ems_lang): in
    whatever language each user has, the same department would be numbered under several codes."""
    record = record.with_env(record.env['res.company']._ems_centre_env())
    code = getattr(record, 'code', False)
    if code:
        return code.upper()
    name = unicodedata.normalize('NFKD', record.name or '').encode('ascii', 'ignore').decode()
    words = [re.sub(r"^[dlDL]'", '', word) for word in re.split(r"[^A-Za-z0-9']+", name) if word]
    words = [word for word in words if word.lower() not in _SCOPE_CODE_STOPWORDS] or words
    if not words:
        return ""
    return (words[0][:5] if len(words) == 1 else words[0][:3] + words[-1][:3]).upper()


def refuse_worked_out(records, vals_list):
    """Refuses, from a user, what EMS works out by itself: the code and every stored computed field (the
    state above all, which only an entry of the evolution changes). `readonly` only hides it in the form."""
    if records.env.su:
        return
    fields = records._fields
    names = {name for vals in vals_list for name in vals if name in fields and (
        fields[name].compute and fields[name].store and fields[name].readonly and not fields[name].inverse
        or name == 'code' and (not records or any(records.mapped('code'))))}
    if names:
        labels = ', '.join(sorted(fields[name].get_description(records.env, ['string'])['string'] for name in names))
        raise AccessError(records.env._("EMS works this out by itself, it cannot be written: %(fields)s.", fields=labels))
