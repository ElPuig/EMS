# -*- coding: utf-8 -*-
"""Issue #1002 - the records on a mobility's path: a change of any of them syncs the tasks of its
current step at once (ems.erasmus.step.source, steps.py). Loaded after every model it extends."""

from odoo import models


class EmsErasmusApplicationDocument(models.Model):
    _name = 'ems.erasmus.application.document'
    _inherit = ['ems.erasmus.application.document', 'ems.erasmus.step.source']


class EmsErasmusDocumentSignature(models.Model):
    _name = 'ems.erasmus.document.signature'
    _inherit = ['ems.erasmus.document.signature', 'ems.erasmus.step.source']

    def _ems_step_owners(self):
        return self.line_id._ems_step_owners()


class EmsErasmusMobilityTask(models.Model):
    _name = 'ems.erasmus.mobility.task'
    _inherit = ['ems.erasmus.mobility.task', 'ems.erasmus.step.source']


class EmsErasmusPayment(models.Model):
    _name = 'ems.erasmus.payment'
    _inherit = ['ems.erasmus.payment', 'ems.erasmus.step.source']


class EmsErasmusProvision(models.Model):
    _name = 'ems.erasmus.provision'
    _inherit = ['ems.erasmus.provision', 'ems.erasmus.step.source']


class EmsErasmusSatisfaction(models.Model):
    _name = 'ems.erasmus.satisfaction'
    _inherit = ['ems.erasmus.satisfaction', 'ems.erasmus.step.source']
