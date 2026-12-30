# -*- coding: utf-8 -*-

from odoo import _, models


class EmsEquipmentScanMixin(models.AbstractModel):
    """What a screen with the label reader (static/src/js/backend/equipment_scan.js) offers for a
    photo: the browser takes every code out of it and this says which one is the serial number. The
    model has its own ems_scan(code). Each answer is an action to open or a message, that may bring
    `options` to choose from ({label, method, args}; `several` when more than one may be chosen),
    `photo_for`, the equipment the photo is kept with, and `values`, to write on a form not saved yet."""
    _name = 'ems.equipment.scan_mixin'
    _description = "Reading an equipment label from a photo"

    # The screen is about one single laptop.
    _ems_one_label = False

    def ems_scan_photo(self, codes):
        """The answers to the labels of one photo, in a list."""
        labels, others = self.env['ems.equipment']._ems_photo_labels(codes, self._ems_known_labels)
        choice = [{'label': code, 'method': 'ems_scan', 'args': [code]} for code in others]
        if not labels and others:
            return [{'type': 'warning', 'options': choice, 'several': not self._ems_one_label, 'message': _("The photo has several codes. Choose the serial number:")}]
        if not labels:
            return [{'type': 'warning', 'message': _(
                "No serial number was found in the photo. Take it closer, with the codes in focus, or type the number.")}]
        if self._ems_one_label and len(labels) > 1:
            return [{'type': 'warning', 'message': _(
                "There are several laptops in the photo (%(serials)s): take one of a single label.",
                serials=", ".join(label['serial'] for label in labels))}]
        answers = [self._ems_scan_label(label) for label in labels]
        if others and not self._ems_one_label:
            answers.append({'type': 'info', 'options': choice, 'several': True, 'message': _(
                "The photo has other codes. If any of them is a serial number too, choose it:")})
        return answers

    def _ems_scan_label(self, label):
        """`label`: its 'serial' and, when the photo has them, 'mac' and 'machine'."""
        return self.ems_scan(label['serial'])

    def _ems_known_labels(self, codes):
        """Those of `codes` this screen expects, to tell a serial number from the other codes of a box."""
        Equipment = self.env['ems.equipment']
        return [code for code in codes if Equipment._ems_find_by_label(code)]
