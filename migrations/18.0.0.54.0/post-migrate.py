# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import ValidationError
from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _certificate_documents_by_step(cr)
    _certificate_documents_applicant(cr)
    _certificate_open_requests_documents(env)
    _certificate_other_documentation(env)
    _realign_enrollments_with_main_group(env)
    _reserve_rooms_of_upcoming_meetings(env)
    _walkout_phase_hours_to_limits(cr)
    # Issue #475: the WC type starts out not reservable; from then on it is the centre's choice.
    env['ems.space_type']._ems_seed_not_reservable()


def _column_exists(cr, table, column):
    cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
               (table, column))
    return bool(cr.fetchone())


def _table_exists(cr, table):
    cr.execute("SELECT to_regclass(%s)", (table,))
    return bool(cr.fetchone()[0])


def _certificate_documents_by_step(cr):
    """Issue #861: a type's documents are no longer all required before issuing by one checkbox
    of the type (Required attached documentation): each one says the step it is required before,
    as the details do. Every document of a type that had the checkbox ticked becomes required
    before its issuing step. The FCT agreement too, whatever the checkbox: it is the document the
    FCT certificate always required, and the checkbox was found unticked by mistake on 2026-11-25."""
    # The old column is only dropped once the upgrade ends, after this script.
    ticked = "certificate_type.requires_documents" if _column_exists(cr, 'ems_certificate_type', 'requires_documents') \
        else "FALSE"
    cr.execute(f"""
        UPDATE ems_certificate_type_document document
           SET required_step_id = step.id
          FROM ems_certificate_type certificate_type, ems_certificate_type_step step
         WHERE certificate_type.id = document.type_id
           AND step.type_id = document.type_id AND step.action = 'issue'
           AND document.required_step_id IS NULL
           AND ({ticked}
                OR document.id = (SELECT res_id FROM ir_model_data
                                   WHERE module = 'ems' AND name = 'certificate_document_fct_agreement'))
    """)
    _logger.info("Issue #861: %s certificate document(s) now required before their issuing step", cr.rowcount)


def _certificate_documents_applicant(cr):
    """Issue #861: who attaches a document is no longer chosen by positions: whoever takes part in
    the circuit always may, and Applicant says whether the applicant may too. A document with no
    position and no applicant ticked meant "anyone", the applicant included, so it keeps the
    applicant; one limited to positions keeps them out."""
    if not _table_exists(cr, 'ems_certificate_type_document_ems_role_rel'):
        return
    cr.execute("""
        UPDATE ems_certificate_type_document document
           SET applicant_uploads = TRUE
         WHERE NOT COALESCE(document.applicant_uploads, FALSE)
           AND NOT EXISTS (SELECT 1 FROM ems_certificate_type_document_ems_role_rel rel
                            WHERE rel.ems_certificate_type_document_id = document.id)
    """)
    _logger.info("Issue #861: %s certificate document(s) the applicant may attach", cr.rowcount)


def _certificate_open_requests_documents(env):
    """Issue #861: every request gets a line for each document of its type. Those of a type that
    did not require documentation had none: the open ones get them now (a closed one is kept as it
    was issued)."""
    open_requests = env['ems.certificate'].search([('state', 'in', ('draft', 'in_progress', 'documentation'))])
    open_requests._ems_sync_documents()


def _certificate_other_documentation(env):
    """Issue #861: the other documentation of a request was a list of files; now each file is a
    document of its own (its name, its files and whether it goes into the certificate: not, as
    before)."""
    if not _table_exists(env.cr, 'ems_certificate_other_attachment_rel'):
        return
    env.cr.execute("SELECT certificate_id, attachment_id FROM ems_certificate_other_attachment_rel ORDER BY attachment_id")
    rows = env.cr.fetchall()
    Attachment = env['ir.attachment']
    for certificate_id, attachment_id in rows:
        attachment = Attachment.browse(attachment_id).exists()
        if not attachment:
            continue
        line = env['ems.certificate.document'].create({
            'certificate_id': certificate_id, 'other_name': attachment.name, 'append_to_certificate': False,
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        attachment.write({'res_model': line._name, 'res_id': line.id})
    env.cr.execute("DELETE FROM ems_certificate_other_attachment_rel")
    _logger.info("Issue #861: %s other certificate document(s) moved to document lines", len(rows))


def _realign_enrollments_with_main_group(env):
    """Issue #875: students moved to another study by hand kept their enrollment on the old one,
    and the portal kept reading it (e.g. convalidations offered the old study's modules). Realigns
    those enrollments with the student's main group, see sale.order._ems_realign_study_with_group()."""
    # The chatter note it leaves is read by the centre: in the centre language (issue #746).
    env = env['res.company']._ems_centre_env()
    orders = env['sale.order']._ems_realign_study_with_group()
    _logger.info("Issue #875: %s enrollment(s) realigned with the student's main group: %s",
                 len(orders), ', '.join(orders.mapped('name')))


def _reserve_rooms_of_upcoming_meetings(env):
    """Issue #475: a meeting's room is now held through a reservation of its own. The meetings
    already scheduled in a room (in person or hybrid, from now on) get theirs, oldest first, so
    that when two of them hold the same room at once the earlier one keeps it. A meeting whose room
    is taken (by a schedule block or another meeting) is left without a reservation and logged,
    never failed: the migration must not block data that already existed. Past meetings need none.
    Needs the ORM (post-migrate), after the model's table exists."""
    minutes = env['ems.minute'].search([
        ('space_id', '!=', False),
        ('modality', 'in', ('in-person', 'hybrid')),
        ('start_datetime', '>=', fields.Datetime.now()),
        ('duration', '>', 0),
        ('space_reservation_ids', '=', False),
    ], order='start_datetime, id')
    for minute in minutes:
        try:
            with env.cr.savepoint():
                minute._ems_sync_space_reservation()
        except ValidationError as error:
            _logger.warning("Meeting %s keeps no room reservation, its room is taken: %s",
                            minute.display_name, error.args[0].replace("\n", "; "))


def _walkout_phase_hours_to_limits(cr):
    """Issue #839: the hours each phase of a student walkout lasted become the most the group vote may
    last and the least the joining lasts (the least of the vote keeps its default). The old column
    still exists at this point (Odoo drops it after the migration). A clean install, and an installation
    older than the walkouts, have none: the defaults apply."""
    if not column_exists(cr, 'res_company', 'walkout_phase_hours'):
        return
    cr.execute("""
        UPDATE res_company
           SET walkout_vote_max_hours = GREATEST(1, walkout_phase_hours),
               walkout_join_min_hours = GREATEST(1, walkout_phase_hours)
         WHERE walkout_phase_hours IS NOT NULL
    """)
    _logger.info("Migration #839: %s compan(ies) moved from the phase hours to the new limits.", cr.rowcount)
