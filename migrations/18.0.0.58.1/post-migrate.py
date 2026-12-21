# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _mark_sent_attendance_notifications(cr)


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
