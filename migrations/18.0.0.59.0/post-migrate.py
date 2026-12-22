# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _mark_sent_attendance_notifications(cr)
    env = api.Environment(cr, SUPERUSER_ID, {})
    _mark_call_openings(env)
    _freeze_erasmus_targets(env)
    _name_the_step_of_the_tasks(env)
    _leave_only_real_dates(env)


def _mark_sent_attendance_notifications(cr):
    """Issue #1053: the attendance notifications already sent to the student and family get
    family_notified, which takes over from the queue job as the record of it (queue_job deletes a
    finished job after the channel's removal interval and notification_id is then empty). Sent: its
    job is 'done', or its job is gone and the issue is older than the removal interval (a job is only
    deleted once finished, at least that long after it was queued). An issue with recipients, no job
    and younger than that was never queued (an absence restored without telling the family, #644)."""
    cr.execute("SELECT max(removal_interval) FROM queue_job_channel")
    removal_days = cr.fetchone()[0] or 30
    cr.execute("""
        UPDATE ems_attendance_issue_status status
           SET family_notified = TRUE
         WHERE COALESCE(status.send_to, '') <> ''
           AND COALESCE(status.family_notified, FALSE) = FALSE
           AND (EXISTS (SELECT 1 FROM queue_job job WHERE job.id = status.notification_id AND job.state = 'done')
                OR (status.notification_id IS NULL
                    AND status.create_date < (now() AT TIME ZONE 'UTC') - make_interval(days => %s)))
    """, (removal_days,))
    _logger.info("Issue #1053: %s attendance notifications marked as sent to the student and family.", cr.rowcount)


def _mark_call_openings(env):
    """Issue #1044: the notice of a call's opening counts as diffusion, once per call; the closing
    reminders EMS recorded until now stay in the list and stop counting. Both were recorded alike,
    told apart by their name, in the centre's language of the day."""
    Diffusion = env['ems.erasmus.diffusion']
    openings = Diffusion.search([
        ('is_automatic', '=', True), ('call_id', '!=', False), '|', '|', ('name', '=like', 'Notice of the open call:%'),
        ('name', '=like', 'Avís de convocatòria oberta:%'), ('name', '=like', 'Aviso de convocatoria abierta:%')],
        order='date, id')
    first = Diffusion.union(*(actions[:1] for actions in openings.grouped('call_id').values()))
    first.is_opening = True
    _logger.info("Migration #1044: %s openings of a call count as diffusion.", len(first))


def _freeze_erasmus_targets(env):
    """The courses with a definitive list already published keep their target students from now: the
    day it was published nobody counted them for the whole course."""
    resolutions = env['ems.erasmus.resolution'].search([('kind', '=', 'definitive'), ('state', '=', 'published')])
    calls = resolutions.call_id.filtered(lambda call: call.audience == 'student')
    courses = calls.course_id | resolutions.group_mobility_id.course_id
    courses._ems_freeze_erasmus_target()
    _logger.info("Migration #1044: Erasmus+ target students kept for %s course(s).", len(courses))


def _name_the_step_of_the_tasks(env):
    """Issue #1056: "Home" finds a process's task by its step, which the tasks given until now do not say.
    The paths write it when they sync them; the calls do it every hour, the others only on a change."""
    for model, activity_type in (('ems.erasmus.call', 'ems.mail_activity_erasmus_call_step'),
                                 ('ems.erasmus.mobility', 'ems.mail_activity_erasmus_mobility_step'),
                                 ('ems.erasmus.group.mobility', 'ems.mail_activity_erasmus_group_step'),
                                 ('ems.erasmus.project', 'ems.mail_activity_erasmus_project_step')):
        activity_type = env.ref(activity_type)
        records = env[model].browse(env['mail.activity'].search([
            ('res_model', '=', model), ('activity_type_id', '=', activity_type.id)]).mapped('res_id')).exists()
        records._ems_sync_step_tasks(activity_type)
        _logger.info("Migration #1056: the step written on the tasks of %s %s.", len(records), model)


def _leave_only_real_dates(env):
    """Issue #1056: the tasks EMS gave without a deadline have the day they were given, and "Home" would
    say they were due. The EU Survey's get its own deadline; the rest that have none, no date. A step's
    task already says it (above), and one added by hand (not `automated`) keeps the date somebody chose."""
    tasks = env['mail.activity'].search([
        ('res_model', 'in', env['ems.erasmus.pending']._ems_models()), ('automated', '=', True),
        ('ems_step_key', '=', False), ('ems_undated', '=', False)])
    documents = env.ref('ems.mail_activity_erasmus_documents')
    undated = tasks.browse()
    for task in tasks:
        record = env[task.res_model].browse(task.res_id)
        if hasattr(record, '_ems_activity_deadline'):
            deadline = record._ems_activity_deadline()
        elif task.activity_type_id == documents:
            deadline = record._ems_documents_deadline()
        else:
            deadline = False
        if not deadline:
            undated |= task
    undated.write({'ems_undated': True})
    mobilities = env['ems.erasmus.mobility'].search([('eu_survey_state', '=', 'done')])
    mobilities._ems_date_eu_survey_tasks()
    _logger.info("Migration #1056: %s tasks without a deadline, of %s; the EU Survey's of %s mobilities, by theirs.",
                 len(undated), len(tasks), len(mobilities))
