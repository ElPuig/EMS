# -*- coding: utf-8 -*-
"""Issue #1065 - "Configuration", one screen: the host entities, the organisational support rates and the
earlier courses' indicators, each folded in one line. See docs/en/developers/erasmus/erasmus.md,
"Configuration, one screen"."""

from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.tools.misc import formatLang


class EmsErasmusConfiguration(models.AbstractModel):
    """What the screen shows (static/src/js/backend/erasmus_configuration.js), read as the user when it
    opens; it keeps nothing. Not native: a view shows one model, and these are three. Everything is still
    done in their own native lists and forms, which the screen opens."""
    _name = 'ems.erasmus.configuration'
    _description = 'Erasmus+ configuration'

    @api.model
    def get_configuration(self):
        """[{'key', 'title', 'summary', 'rows': [{'id', 'heading', 'name', 'detail', 'value'}], 'empty',
        'form': the action opening a row or, with `new`, another one (False: the rows only read), 'new': its
        button or False, 'list': the full list's action and 'list_label'}], one per section."""
        if not self.env.user.has_groups('ems.group_erasmus,ems.group_academic_admin'):
            raise AccessError(_("Only the Erasmus+ team sees its configuration."))
        return [self._ems_host_section(), self._ems_rate_section(), self._ems_history_section()]

    @api.model
    def _ems_section(self, key, title, summary, rows, action, list_label, form_view=None, new=False, empty=''):
        form = False
        if form_view:
            window = self.env['ir.actions.act_window']._for_xml_id(action)
            form = {'type': 'ir.actions.act_window', 'res_model': window['res_model'], 'context': window['context'],
                    'views': [(self.env.ref(form_view).id, 'form')]}
            new = self.env[window['res_model']].has_access('create') and new
        return {'key': key, 'title': title, 'summary': summary, 'rows': rows, 'empty': empty, 'form': form,
                'new': new, 'list': action, 'list_label': list_label}

    @api.model
    def _ems_host_section(self):
        hosts = self.env['res.partner'].search([('is_erasmus_host', '=', True)], order='name, id')
        return self._ems_section(
            'hosts', _("Host entities"), _("1 host entity") if len(hosts) == 1 else _("%s host entities", len(hosts)),
            [{'id': host.id, 'name': host.name, 'detail': ", ".join(filter(None, (host.city, host.country_id.name)))}
             for host in hosts],
            'ems.action_erasmus_host_entity', _("See the full list"), 'ems.view_partner_erasmus_host_form',
            _("New entity"), _("No host entity yet."))

    @api.model
    def _ems_rate_section(self):
        """The rates of the last call year; the earlier ones, in the list, where they are all changed."""
        Rate = self.env['ems.erasmus.support.rate']
        year = Rate.search([], order='call_year desc', limit=1).call_year
        rates = Rate.search([('call_year', '=', year)]) if year else Rate
        kinds, types = (dict(Rate._fields[name]._description_selection(self.env)) for name in ('kind', 'mobility_type'))
        return self._ems_section(
            'rates', _("Organisational support rates"), _("Call year %s", year) if year else _("None yet"),
            [{'id': rate.id, 'heading': kinds[rate.kind], 'name': types[rate.mobility_type],
              'detail': self._ems_rate_conditions(rate), 'value': formatLang(self.env, rate.amount, currency_obj=rate.currency_id)}
             for rate in rates],
            'ems.action_erasmus_support_rate', _("See and change the rates of every year"), empty=_("No rate yet."))

    @api.model
    def _ems_rate_conditions(self, rate):
        """Which participants the rate is for, in words."""
        if rate.band_to:
            band = _("Participants %(start)s to %(end)s", start=rate.band_from, end=rate.band_to)
        elif rate.band_from > 1:
            band = _("From participant %s on", rate.band_from)
        else:
            band = _("Every participant")
        return " · ".join(filter(None, (band, rate.min_days and _("%s days or more", rate.min_days), rate.note)))

    @api.model
    def _ems_history_section(self):
        courses = self.env['ems.erasmus.quality.history'].search([])
        Panel = self.env['ems.erasmus.quality.panel']
        return self._ems_section(
            'history', _("Earlier course indicators"),
            _("Since %s", min(courses.mapped('course_name'))) if courses else _("None yet"),
            [{'id': course.id, 'name': course.course_name, 'detail': _(
                "Student interest: %(interest)s · Satisfaction: %(satisfaction)s",
                interest=Panel._ems_number(Panel._ems_rate(course.student_applicants, course.student_target), '%'),
                satisfaction=Panel._ems_number(course.satisfaction or None))} for course in courses],
            'ems.action_erasmus_quality_history', _("See the full list"), 'ems.view_erasmus_quality_history_form',
            _("New course"), _("No earlier course yet."))
