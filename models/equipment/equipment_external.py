# -*- coding: utf-8 -*-

import unicodedata

from markupsafe import Markup

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError, UserError

SOURCES = [('indic', "INDIC"), ('glpi', "GLPI")]
# How INDIC says that something is not at the centre any more. Only the first guess for a state never
# seen before: whoever manages the equipment corrects it in the configuration.
GONE_WORDS = ('desaparegu', 'robat', 'perdu', 'baixa', 'retira', 'substitu', 'sustitu', 'robad', 'extravia', 'donat de b')
# What tells a laptop, and not its trolley, in INDIC's subcategory or in GLPI's type or place.
LAPTOP_WORDS = ('portatil', 'laptop', 'notebook')
NOT_LAPTOP_WORDS = ('carro', 'carret', 'armari', 'projector', 'proyector')
# Days before EMS warns, counted up to the last data received and not up to today: with an old file,
# everything would look unseen.
INDIC_WAIT, GLPI_INSTALL_WAIT, GLPI_UNSEEN = 90, 7, 30
# Seen in these last days, what INDIC gives as disappeared is somewhere.
GLPI_RECENT = 90


def plain(text):
    """In lower case and without accents, to compare what each inventory writes in its own way."""
    return unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower().strip()


class EmsEquipmentExternalWord(models.AbstractModel):
    """A value as another inventory writes it, and what it means for EMS: guessed the first time it
    appears in a file, and corrected by whoever manages the equipment."""
    _name = 'ems.equipment.external_word'
    _description = "Value of another inventory"
    _order = 'name'
    _sql_constraints = [('unique_name', 'unique(name)', "This value already exists.")]

    name = fields.Char(string="Name", required=True, readonly=True)

    @api.model
    def _ems_guess(self, name):
        """The values of a new one, by how it is written."""
        return {}

    @api.model
    def _ems_get(self, names):
        """The records with these names, by name; those never seen before are created."""
        records = {record.name: record for record in self.search([('name', 'in', list(names))])}
        missing = [name for name in names if name not in records]
        created = self.create([{'name': name, **self._ems_guess(name)} for name in missing])
        return {**records, **dict(zip(missing, created))}


class EmsEquipmentExternalType(models.Model):
    """INDIC and GLPI also have monitors, robots and the computers of the classrooms: of those EMS does
    not keep, nobody has to be told that they are not registered."""
    _name = 'ems.equipment.external_type'
    _description = "Type of equipment in INDIC or GLPI"
    _inherit = ['ems.equipment.external_word']

    followed = fields.Boolean(
        string="Kept in EMS", help="EMS warns about the equipment of this type that is not registered.")

    @api.model
    def _ems_guess(self, name):
        words = plain(name)
        return {'followed': any(word in words for word in LAPTOP_WORDS) and not any(word in words for word in NOT_LAPTOP_WORDS)}


class EmsEquipmentExternalState(models.Model):
    """A state as INDIC writes it, and whether it means that the equipment is not at the centre."""
    _name = 'ems.equipment.external_state'
    _description = "State of equipment in INDIC"
    _inherit = ['ems.equipment.external_word']

    name = fields.Char(string="State in INDIC")
    gone = fields.Boolean(
        string="Not at the centre any more", help="Equipment retired in EMS is right in INDIC when its state is one of these.")

    @api.model
    def _ems_guess(self, name):
        return {'gone': any(word in plain(name) for word in GONE_WORDS)}


class EmsEquipmentExternal(models.Model):
    """What another inventory says of a serial number: INDIC, the Generalitat's, and GLPI, what has
    been seen on the network. Only information: it never changes a loan nor retires anything. See
    docs/en/developers/equipment/external_inventories.md."""
    _name = 'ems.equipment.external'
    _description = "Equipment in INDIC or GLPI"
    _order = 'source, serial'
    _rec_name = 'serial'
    _sql_constraints = [('unique_source_serial', 'unique(source, serial)', "Each serial number is once in each inventory.")]

    source = fields.Selection(selection=SOURCES, string="Inventory", required=True, readonly=True)
    serial = fields.Char(string="Serial number", required=True, readonly=True, index=True)
    raw_serial = fields.Char(string="Serial number as written there", readonly=True, index=True)
    model = fields.Char(string="Model", readonly=True)
    sace = fields.Char(string="SACE code", readonly=True)
    type_id = fields.Many2one(
        string="Type", comodel_name='ems.equipment.external_type', readonly=True, ondelete='restrict', index='btree_not_null')
    state_id = fields.Many2one(
        string="State there", comodel_name='ems.equipment.external_state', readonly=True, ondelete='restrict', index='btree_not_null')
    last_seen = fields.Date(string="Seen on the network", readonly=True)
    import_date = fields.Date(string="Last file", required=True, readonly=True, help="The last file it was in.")
    listed = fields.Boolean(string="In the last file", default=True, readonly=True)
    equipment_id = fields.Many2one(
        string="Equipment", comodel_name='ems.equipment', readonly=True, index=True, ondelete='set null')
    ignored = fields.Boolean(
        string="Without warnings", readonly=True, help="Somebody has said that EMS does not have to warn about it.")

    # --- import --------------------------------------------------------------------------------

    @api.model
    def _ems_import(self, source, rows):
        """Updates an inventory from `rows`: dictionaries with raw_serial and, as far as the file has
        them, model, sace, type, state and last_seen. Returns how many of each thing."""
        Equipment = self.env['ems.equipment']
        today = self.env['ems.datetime_utils'].get_local_today()
        candidates = {row['raw_serial']: Equipment._ems_label_candidates(row['raw_serial']) for row in rows}
        by_serial = {equipment.serial: equipment for equipment in Equipment.search(
            [('serial', 'in', [serial for some in candidates.values() for serial in some])])}
        states = self.env['ems.equipment.external_state']._ems_get({row['state'] for row in rows if row.get('state')})
        types = self.env['ems.equipment.external_type']._ems_get({row['type'] for row in rows if row.get('type')})
        values = {}
        for row in rows:
            equipment = next((by_serial[serial] for serial in candidates[row['raw_serial']] if serial in by_serial), Equipment)
            serial = equipment.serial or Equipment._ems_suggested_serial(row['raw_serial'])
            vals = {
                'raw_serial': row['raw_serial'], 'equipment_id': equipment.id, 'listed': True, 'import_date': today,
                **{name: row[name] for name in ('model', 'sace', 'last_seen') if row.get(name)}}
            if row.get('state'):
                vals['state_id'] = states[row['state']].id
            if row.get('type'):
                vals['type_id'] = types[row['type']].id
            # The same one twice (reinstalled in GLPI): the last time it was seen counts.
            if serial not in values or (vals.get('last_seen') or today.min) >= (values[serial].get('last_seen') or today.min):
                values[serial] = vals
        known = {external.serial: external for external in self.search([('source', '=', source)])}
        stolen = self.browse()
        for serial, vals in values.items():
            external = known.get(serial)
            if not external:
                continue
            if external.last_seen and vals.get('last_seen') and vals['last_seen'] <= external.last_seen:
                del vals['last_seen']
            elif vals.get('last_seen'):
                stolen |= external
            changed = {name: value for name, value in vals.items() if external._fields[name].convert_to_write(
                external[name], external) != value}
            if changed:
                external.write(changed)
        created = self.create([{'source': source, 'serial': serial, **vals} for serial, vals in values.items() if serial not in known])
        gone = self.browse()
        if source == 'indic':
            # Each file is INDIC's whole list; GLPI's age is told by the date each one was seen.
            gone = self.concat(*(external for serial, external in known.items() if serial not in values and external.listed))
            gone.listed = False
        filled = (self.browse([known[serial].id for serial in values if serial in known]) | created)._ems_fill_sace()
        (stolen | created)._ems_warn_stolen()
        return {'read': len(values), 'created': len(created), 'gone': len(gone), 'sace': filled}

    def _ems_fill_sace(self):
        """INDIC is where a SACE code comes from: it is copied to what still has none. A different
        one, or one that another piece of equipment already has, is left as a warning."""
        pending = self.filtered(lambda external: external.sace and external.equipment_id and not external.equipment_id.sace)
        taken = set(self.env['ems.equipment'].search([('sace', 'in', pending.mapped('sace'))]).mapped('sace'))
        filled = 0
        for external in pending:
            if external.sace not in taken:
                taken.add(external.sace)
                external.equipment_id.sace = external.sace
                filled += 1
        return filled

    def _ems_warn_stolen(self):
        """A stolen laptop on the network is the only warning that cannot wait for the daily summary:
        it may still be somewhere it can be recovered from."""
        seen = self.filtered(lambda external: external.source == 'glpi' and external.last_seen
                             and external.equipment_id.retire_reason in ('stolen', 'lost')
                             and external.last_seen > external.equipment_id.retire_date)
        partners = seen and self.env['ems.equipment.loan']._ems_recover_users().partner_id
        for external in seen:
            equipment = external.equipment_id
            day = external.last_seen.strftime('%d/%m/%Y')
            equipment.sudo().message_notify(
                partner_ids=partners.ids, subject=_("%(laptop)s, stolen or lost, has been seen on the network", laptop=equipment.display_name),
                body=Markup("<p>%s</p>") % _(
                    "GLPI saw it on %(day)s, after it was retired. Do not release its VPN address: it may help to find it.", day=day))

    @api.model
    def _ems_link(self, equipments):
        """Links what the other inventories already said of some equipment just registered."""
        by_serial = {equipment.serial: equipment for equipment in equipments if equipment.serial}
        externals = self.search([
            ('equipment_id', '=', False), '|', ('serial', 'in', list(by_serial)), ('raw_serial', 'in', list(by_serial))])
        for external in externals:
            external.equipment_id = by_serial.get(external.raw_serial) or by_serial[external.serial]
        externals._ems_fill_sace()

    # --- actions -------------------------------------------------------------------------------

    def _ems_set_ignored(self, ignored):
        if not self.env['ems.equipment'].has_access('write'):
            raise AccessError(_("Only whoever manages the equipment can do this."))
        # sudo: nobody may change by hand what the other inventories say.
        self.sudo().ignored = ignored

    def action_ignore(self):
        self._ems_set_ignored(True)

    def action_follow(self):
        self._ems_set_ignored(False)


class EmsEquipmentWarning(models.Model):
    """Where EMS, INDIC and GLPI do not agree, and what to do in each case. An SQL view: a warning
    disappears by itself as soon as its cause does."""
    _name = 'ems.equipment.warning'
    _description = "Warning about equipment"
    _auto = False
    _order = 'kind_order, date desc, id'
    _rec_name = 'serial'
    _depends = {
        'ems.equipment': ['serial', 'model', 'sace', 'state', 'retire_reason', 'retire_date', 'replacement_id', 'current_loan_id'],
        'ems.equipment.external': ['source', 'serial', 'model', 'sace', 'type_id', 'state_id', 'last_seen', 'import_date', 'listed',
                                   'equipment_id', 'ignored'],
        'ems.equipment.external_state': ['gone'],
        'ems.equipment.external_type': ['followed'],
        'ems.equipment.loan': ['state', 'prepared_date', 'delivery_date'],
        'ems.equipment.delivery': ['origin', 'receive_date'],
        'ems.equipment.delivery.line': ['delivery_id', 'equipment_id'],
    }

    # In this order in the list: the most urgent first, and last those that may be hundreds.
    kind = fields.Selection(string="Situation", readonly=True, selection=[
        ('stolen_seen', "Stolen or lost, but seen on the network"),
        ('retired_active', "Retired in EMS, but not in INDIC"),
        ('gone_seen', "Disappeared in INDIC, but seen on the network"),
        ('sace', "The SACE code does not match"),
        ('indic_pending', "INDIC does not have it yet"),
        ('replacement', "Replaced, but not by which one"),
        ('not_installed', "Prepared, but never seen on the network"),
        ('unseen', "Lent, but not seen on the network for weeks"),
        ('unregistered_indic', "In INDIC, but not in EMS"),
        ('unregistered_glpi', "Seen on the network, but not in EMS"),
    ])
    kind_order = fields.Integer(string="Order", readonly=True)
    advice = fields.Char(string="What to do", compute='_compute_advice')
    serial = fields.Char(string="Serial number", readonly=True)
    model = fields.Char(string="Model", readonly=True)
    date = fields.Date(string="Since", readonly=True)
    equipment_id = fields.Many2one(string="Equipment", comodel_name='ems.equipment', readonly=True)
    external_id = fields.Many2one(string="In the other inventory", comodel_name='ems.equipment.external', readonly=True)
    loan_id = fields.Many2one(string="Loan", comodel_name='ems.equipment.loan', readonly=True)
    borrower_name = fields.Char(related='loan_id.borrower_name')

    @api.depends('kind')
    def _compute_advice(self):
        advice = {
            'stolen_seen': _("Tell whoever follows the police report"),
            'unregistered_indic': _("Look for it at the centre"),
            'unregistered_glpi': _("Register it"),
            'retired_active': _("Ask for the correction in INDIC"),
            'gone_seen': _("Look for it and ask for the correction in INDIC"),
            'sace': _("Check it on its label"),
            'indic_pending': _("Claim it: it was received months ago"),
            'replacement': _("Say which one was received in its place"),
            'not_installed': _("Check its installation"),
            'unseen': _("Ask whoever has it"),
        }
        for warning in self:
            warning.advice = advice.get(warning.kind)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        order = {kind: position for position, (kind, _label) in enumerate(self._fields['kind'].selection)}

        def select(kind, record, date, source, equipment='equipment.id', external='external.id', loan='NULL::integer'):
            side = 'equipment' if equipment == 'equipment.id' else 'external'
            return f"""
                SELECT {record}.id * 16 + {order[kind]} AS id, '{kind}' AS kind, {order[kind]} AS kind_order,
                       {side}.serial, {side}.model, ({date})::date AS date,
                       {equipment} AS equipment_id, {external} AS external_id, {loan} AS loan_id
                  FROM {source}"""

        joined = """ems_equipment_external external
                  JOIN ems_equipment equipment ON equipment.id = external.equipment_id
                  LEFT JOIN ems_equipment_external_state state ON state.id = external.state_id"""
        alone = """ems_equipment_external external
                  LEFT JOIN ems_equipment_external_state state ON state.id = external.state_id
                  LEFT JOIN ems_equipment_external_type type ON type.id = external.type_id"""
        lent = """ems_equipment equipment
                  JOIN ems_equipment_loan loan ON loan.id = equipment.current_loan_id
                  CROSS JOIN last
                  LEFT JOIN ems_equipment_external external ON external.equipment_id = equipment.id AND external.source = 'glpi'"""
        selects = [
            select('stolen_seen', 'external', 'external.last_seen', f"""{joined}
                 WHERE external.source = 'glpi' AND external.ignored IS NOT TRUE AND equipment.state = 'retired'
                   AND equipment.retire_reason IN ('stolen', 'lost') AND external.last_seen > equipment.retire_date"""),
            select('unregistered_indic', 'external', 'external.create_date', f"""{alone}
                 WHERE external.source = 'indic' AND external.equipment_id IS NULL AND external.listed
                   AND external.ignored IS NOT TRUE AND state.gone IS NOT TRUE AND type.followed IS NOT FALSE""", equipment='NULL::integer'),
            select('unregistered_glpi', 'external', 'external.last_seen', f"""{alone}
                 WHERE external.source = 'glpi' AND external.equipment_id IS NULL AND external.ignored IS NOT TRUE
                   AND type.followed IS NOT FALSE""", equipment='NULL::integer'),
            select('gone_seen', 'external', 'seen.last_seen', f"""{alone}
                  CROSS JOIN last
                  JOIN ems_equipment_external seen ON seen.serial = external.serial AND seen.source = 'glpi'
                  LEFT JOIN ems_equipment equipment ON equipment.id = external.equipment_id
                 WHERE external.source = 'indic' AND external.listed AND external.ignored IS NOT TRUE AND state.gone
                   AND seen.last_seen >= last.glpi - {GLPI_RECENT}
                   AND equipment.state IS DISTINCT FROM 'retired'""", equipment='external.equipment_id'),
            select('retired_active', 'external', 'equipment.retire_date', f"""{joined}
                 WHERE external.source = 'indic' AND external.listed AND external.ignored IS NOT TRUE
                   AND equipment.state = 'retired' AND state.gone IS NOT TRUE"""),
            select('sace', 'external', 'external.import_date', f"""{joined}
                 WHERE external.source = 'indic' AND external.listed AND external.ignored IS NOT TRUE AND external.sace IS NOT NULL
                   AND external.sace IS DISTINCT FROM equipment.sace AND equipment.state != 'retired'"""),
            select('indic_pending', 'equipment', 'delivery.receive_date', f"""ems_equipment equipment
                  CROSS JOIN last
                  JOIN LATERAL (SELECT MIN(delivery.receive_date) AS receive_date
                                  FROM ems_equipment_delivery_line line
                                  JOIN ems_equipment_delivery delivery ON delivery.id = line.delivery_id
                                 WHERE line.equipment_id = equipment.id AND delivery.origin = 'generalitat'
                       ) delivery ON delivery.receive_date < last.indic - {INDIC_WAIT}
                 WHERE equipment.state != 'retired' AND NOT EXISTS (
                       SELECT 1 FROM ems_equipment_external external
                        WHERE external.equipment_id = equipment.id AND external.source = 'indic' AND external.listed)""",
                   external='NULL::integer'),
            select('replacement', 'equipment', 'equipment.retire_date', """ems_equipment equipment
                 WHERE equipment.retire_reason = 'replaced' AND equipment.replacement_id IS NULL""", external='NULL::integer'),
            select('not_installed', 'equipment', 'loan.prepared_date', f"""{lent}
                 WHERE loan.state IN ('prepared', 'delivered') AND external.id IS NULL
                   AND loan.prepared_date < last.glpi - {GLPI_INSTALL_WAIT}""",
                   external='NULL::integer', loan='loan.id'),
            select('unseen', 'equipment', 'external.last_seen', f"""{lent}
                 WHERE loan.state = 'delivered' AND external.last_seen < last.glpi - {GLPI_UNSEEN}
                   AND COALESCE(loan.delivery_date, loan.assign_date) < last.glpi - {GLPI_UNSEEN}""", external='NULL::integer', loan='loan.id'),
        ]
        self.env.cr.execute(f"""
            CREATE VIEW {self._table} AS (
                WITH last AS (SELECT MAX(import_date) FILTER (WHERE source = 'indic') AS indic,
                                     MAX(last_seen) FILTER (WHERE source = 'glpi') AS glpi
                                FROM ems_equipment_external)
                {' UNION ALL '.join(selects)}
            )""")

    def action_open(self):
        """Its form or, for what is not in EMS, the form of a new one with what the other inventory says."""
        self.ensure_one()
        if self.loan_id:
            return {'type': 'ir.actions.act_window', 'res_model': 'ems.equipment.loan', 'res_id': self.loan_id.id,
                    'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
        if self.equipment_id:
            return self.equipment_id._ems_open_form()
        action = self.env['ems.equipment']._ems_register_action(self.serial)
        # Nobody has it in their hands yet: it stays unchecked until its label is read.
        action['context'].update({'default_last_check_date': False, 'default_model': self.model, 'default_sace': self.external_id.sace})
        return action

    def action_ignore(self):
        if self.filtered(lambda warning: not warning.external_id):
            raise UserError(_("This warning goes away by itself when what it says is solved."))
        self.external_id.action_ignore()
