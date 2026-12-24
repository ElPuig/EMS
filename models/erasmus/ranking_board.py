# -*- coding: utf-8 -*-
"""Issue #1065 - a call's ranking: one tab per modality, one line per application and the places line.
It only shows what `rank` and `ranking_result` (the resolution's own rules) already say. See
docs/en/developers/erasmus/erasmus.md."""

from odoo import _, api, fields, models

from .application import RANKED_STATES


class EmsErasmusApplication(models.Model):
    _inherit = 'ems.erasmus.application'

    ranking_group = fields.Char(string="Group", compute='_compute_ranking_line')
    ranking_line_result = fields.Char(string="Ranking result", compute='_compute_ranking_line')
    ranking_line_in = fields.Boolean(string="Has a place", compute='_compute_ranking_line')
    ranking_places_line = fields.Char(string="End of the places", compute='_compute_ranking_line')

    @api.depends_context('lang')
    @api.depends('state', 'rank', 'needs_draw', 'score_complete', 'ranking_result', 'partner_id.main_group_id')
    def _compute_ranking_line(self):
        """Before the decision an admitted application is within the places or a reserve only when
        the ranking is complete, without a tie and the places are set: otherwise it says why not."""
        states = dict(self._fields['state']._description_selection(self.env))
        results = {'selected': _("Among the places"), 'reserve': _("Reserve"),
                   'not_selected': _("Below the minimum score")}
        for application in self:
            call = application.call_id
            places = call._ems_places(application.audience == 'student' and application.modality_id)
            result, has_place = states.get(application.state), application.state in ('selected', 'accepted')
            if application.state == 'admitted':
                if not application.score_complete:
                    result = _("Score incomplete")
                elif application.needs_draw:
                    result = _("Tie")
                elif application.rank and places:
                    result = results[application.ranking_result]
                    has_place = application.ranking_result == 'selected'
            line = False
            # A tie across the last place leaves no line: who is above it is not known yet.
            if places and application.rank == places and not application.needs_draw:
                line = _("Up to here, the only place") if places == 1 else _("Up to here, the %s places", places)
            application.ranking_group = application.audience == 'student' \
                and application.partner_id.main_group_id.name
            application.ranking_line_result = result
            application.ranking_line_in = has_place
            application.ranking_places_line = line

    @api.model
    def ems_ranking_board(self, call_id):
        """The tabs of a call's ranking (none for a staff call or a single modality) and whether
        this user can prepare the provisional resolution now, the call's own next step."""
        call = self.env['ems.erasmus.call'].browse(call_id)
        tabs = []
        if call.audience == 'student':
            groups = self._read_group([('call_id', '=', call_id), ('state', 'in', RANKED_STATES)],
                                      ['modality_id'], ['__count'])
            tabs = [{'id': modality.id, 'name': modality.name, 'count': count}
                    for modality, count in sorted(groups, key=lambda group: (group[0].sequence, group[0].id))]
        return {
            'tabs': tabs if len(tabs) > 1 else [],
            'can_prepare': self._ems_can_manage() and call.step_action == 'action_ems_open_provisional',
        }
