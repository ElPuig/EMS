# -*- coding: utf-8 -*-

import logging
import time
from datetime import timedelta

from markupsafe import Markup
from psycopg2 import OperationalError
from psycopg2.errors import UniqueViolation

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL, plaintext2html

_logger = logging.getLogger(__name__)

# The states in which the new course has not started yet: nobody may launch another transition.
STARTING_STATES = ('preparing', 'applying')
ACTIVE_STATES = (*STARTING_STATES, 'cleaning')

# Every step is a job of its own, far below the time one request may take in Odoo's default
# configuration (60 s of processor, 120 s in all), which queue jobs share. Marking is the shorter one:
# it holds rows that teachers may be writing at that moment.
MARK_SECONDS = 4
DELETE_SECONDS = 10
MARK_BATCH = 5000
DELETE_BATCH = 2000
# Behind everything else waiting in the queue (10 is Odoo's own): notices keep going out meanwhile.
JOB_PRIORITY = 50
JOB_RETRIES = 5
MAX_RESUMES = 5
# A step starts some seconds after it is queued: from here on, its screen says it is waiting.
WAITING_NOTICE = timedelta(minutes=1)


class EmsCourseTransition(models.Model):
    """One run of the course transition, in the background (issue #1100).

    1. preparing: what the run will delete is marked, by batches. Nobody notices: a mark means nothing
       until its run is applied (see ems.course_data_mixin).
    2. applying: everything else, in a single transaction. Either the new course starts whole, with last
       year's records gone for everybody, or nothing has happened.
    3. cleaning: by batches, the graduates who leave lose the portal and are archived, and the marked
       records are deleted.

    Each step is a queue job that enqueues the next one, so a restart only loses the batch under way:
    the queue launches its job again and, failing that, _cron_resume() does."""
    _name = 'ems.course_transition'
    _description = "Course transition"
    _order = 'id desc'

    source_course_id = fields.Many2one(string="Outgoing course", comodel_name='ems.course', required=True, readonly=True)
    target_course_id = fields.Many2one(string="Incoming course", comodel_name='ems.course', required=True, readonly=True)
    study_ids = fields.Many2many(string="Studies", comodel_name='ems.study', readonly=True)
    user_id = fields.Many2one(string="Launched by", comodel_name='res.users', required=True, readonly=True,
                              default=lambda self: self.env.user)
    state = fields.Selection(string="State", selection=[
        ('preparing', "Preparing"),
        ('applying', "Applying"),
        ('cleaning', "Deleting last year's records"),
        ('done', "Done"),
        ('failed', "Not applied"),
    ], default='preparing', required=True, readonly=True)
    applied = fields.Boolean(string="Applied", readonly=True, help="The records this transition deletes no longer exist for "
                                                                   "anybody.")
    course_changed = fields.Boolean(string="Current course changed", readonly=True,
                                    help="Only the run that leaves no study pending changes it.")
    record_total = fields.Integer(string="Records to delete", readonly=True)
    record_count = fields.Integer(string="Records processed", readonly=True)
    progress = fields.Float(string="Progress", compute='_compute_progress')
    progress_text = fields.Char(string="Now", compute='_compute_progress')
    applied_date = fields.Datetime(string="Applied on", readonly=True)
    end_date = fields.Datetime(string="Finished on", readonly=True)
    result_html = fields.Html(string="Result", readonly=True)
    error = fields.Text(string="Reason", readonly=True)
    warnings = fields.Text(string="To review", readonly=True)
    audit_file = fields.Binary(string="Transition log (CSV)", readonly=True)
    audit_file_name = fields.Char(readonly=True)

    # What was approved in the preview, to check it is still so when it is applied.
    preview = fields.Json(readonly=True, groups=fields.NO_ACCESS)
    # Where the current step goes: {'position': in the list of models, 'last': id}.
    cursor = fields.Json(readonly=True, groups=fields.NO_ACCESS)
    # Ids of the graduates who still have the portal and an active record.
    graduates_to_retire = fields.Json(readonly=True, groups=fields.NO_ACCESS)
    job_uuid = fields.Char(readonly=True, groups=fields.NO_ACCESS)
    resume_count = fields.Integer(readonly=True, groups=fields.NO_ACCESS)

    def init(self):
        # Two launches at the same time do not see each other's run: the database refuses the second.
        self.env.cr.execute("CREATE UNIQUE INDEX IF NOT EXISTS ems_course_transition_one_starting "
                            "ON ems_course_transition ((1)) WHERE state IN ('preparing', 'applying')")

    @api.depends('source_course_id', 'target_course_id')
    def _compute_display_name(self):
        for run in self:
            run.display_name = f"{run.source_course_id.display_name} → {run.target_course_id.display_name}"

    @api.depends('state', 'record_total', 'record_count', 'graduates_to_retire')
    def _compute_progress(self):
        for run in self:
            # Of its own step: the numbers are records, and starting the course is a single step. The preview's
            # total is an estimate: what hangs from the records it lists is found on the way.
            total, count = max(run.record_total, 1), min(run.record_count, run.record_total)
            run.progress = {'done': 100.0, 'preparing': min(99.0, 100.0 * count / total),
                            'cleaning': min(99.0, 100.0 * count / total)}.get(run.state, 0.0)
            run.progress_text = {
                'preparing': _("Looking for last year's records: %(count)s of about %(total)s.", count=count, total=run.record_total),
                'applying': _("Applying the transition. It can take a couple of minutes, and until it ends nothing has changed."),
                'cleaning': _("Deleting last year's records: %(count)s of %(total)s. Nobody sees them any more.",
                              count=count, total=run.record_total),
            }.get(run.state, False)
            retiring = run.state == 'cleaning' and run.sudo().graduates_to_retire
            if retiring:
                run.progress_text = _("Closing the portal access of the graduates who leave: %s left.", len(retiring))
            waiting_since = run._waiting_since()
            if waiting_since:
                run.progress_text = _(
                    "Waiting for its turn among the background tasks since %s. It will go on by itself; if this lasts more than a "
                    "few minutes, tell whoever manages the server.", waiting_since.strftime('%H:%M'))

    def _waiting_since(self):
        """Since when (local time) the next step has been queued without starting, if it is long enough to
        tell: another job takes the queue, or nothing is running it."""
        if self.state not in ACTIVE_STATES or not self.sudo().job_uuid:
            return False
        job = self.env['queue.job'].sudo().search(
            [('uuid', '=', self.sudo().job_uuid), ('state', 'in', ('pending', 'enqueued')),
             ('date_created', '<', fields.Datetime.now() - WAITING_NOTICE)], limit=1)
        return job and self.env['ems.datetime_utils'].utc_datetime_to_local(job.date_created)

    # --- launch ------------------------------------------------------------------------------------

    @api.model
    def _ems_starting(self):
        return self.sudo().search([('state', 'in', STARTING_STATES)], limit=1)

    @api.model
    def action_open_transition(self):
        """"Set up the next course": the wizard or, while a transition is starting, that one."""
        self.check_access('read')
        running = self._ems_starting()
        if running:
            return running.with_env(self.env)._action_form()
        return self.env['ir.actions.actions']._for_xml_id('ems.action_course_transition_wizard')

    def _action_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Course transition"), 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
        }

    @api.model
    def _launch(self, vals):
        """The run of an approved preview, already queued. sudo: only the server creates them."""
        self.env.flush_all()  # so that what fails below can only be the run
        try:
            with self.env.cr.savepoint():
                run = self.sudo().create({**vals, 'user_id': self.env.user.id})
        except UniqueViolation:
            raise UserError(_("Another course transition is already starting, so this one has not been launched. Wait for it "
                              "to finish and open \"Set up the next course\" again to see what is left.")) from None
        run._schedule()
        return run.with_env(self.env)

    def _schedule(self):
        """Queues the next step."""
        self.ensure_one()
        job = self.sudo().with_delay(
            priority=JOB_PRIORITY, max_retries=JOB_RETRIES, identity_key=f"ems_course_transition_{self.id}",
            description=_("Course transition: %s", self.display_name))._run_step()
        self.sudo().job_uuid = getattr(job, 'uuid', False)

    def _run_step(self):
        """The queue job: the next piece of the current step, and the one after it queued."""
        self.ensure_one()
        self = self._in_launcher_env().sudo()
        # Two jobs of the same run never work at once (the queue tries the second again later).
        self.env.cr.execute("SELECT id FROM ems_course_transition WHERE id = %s FOR UPDATE NOWAIT", [self.id])
        if self.state not in ACTIVE_STATES:
            return
        if self.state == 'cleaning':
            self._retire_batch() if self.graduates_to_retire else self._delete_batch()
        else:
            try:
                with self.env.cr.savepoint():
                    self._mark_batch() if self.state == 'preparing' else self._apply()
            except OperationalError:
                raise  # somebody was writing the same records: the queue tries again
            except Exception as error:  # whatever it is, the centre stays as it was and the launcher is told
                if not isinstance(error, UserError):
                    _logger.exception("Course transition %s not applied", self.id)
                self._fail(str(error))
                return
        if self.state in ACTIVE_STATES:
            self._schedule()

    def _fail(self, reason):
        untouched = _("The transition has not been applied and nothing has been changed.")
        reason = reason.removeprefix(untouched).strip()  # the wizard's own refusals start with it
        self.write({'state': 'failed', 'error': reason, 'end_date': fields.Datetime.now()})
        self._notify(_("The course transition has not been applied"), Markup("<p>%s</p>%s") % (untouched, plaintext2html(reason)))

    def _notify(self, subject, body):
        """To whoever launched it and nobody else, and at once instead of in the daily summary: they
        are waiting for it, and if it failed the centre is still in the old course. notify_author: the
        run works as them, and Odoo does not notify a user of what they do themselves."""
        partner = self.user_id.partner_id
        try:
            with self.env.cr.savepoint():
                partner.message_notify(
                    partner_ids=partner.ids, author_id=self.env.ref('base.partner_root').id, subject=subject, body=body,
                    notify_author=True, record_name=subject, email_layout_xmlid='mail.mail_notification_light')
        except OperationalError:
            raise
        except Exception:  # a notice that cannot be sent never undoes the course it announces
            _logger.exception("The notice of the course transition %s could not be sent", self.id)

    def _in_launcher_env(self):
        """This run with the rights and the language of whoever launched it, as if it were their request."""
        user = self.user_id
        return self.with_user(user).with_context(lang=user.lang)

    # --- what is deleted ---------------------------------------------------------------------------

    @api.model
    def _course_data_models(self):
        """Every model of ems.course_data_mixin, each one after those it hangs from."""
        mixin = self.pool['ems.course_data_mixin']
        pending = {name: self.env[name] for name, model in sorted(self.pool.items())
                   if issubclass(model, mixin) and not model._abstract}
        ordered = []
        while pending:
            ready = [name for name, model in pending.items()
                     if not ({comodel for _field, comodel in self._parents(model)} - {name}) & set(pending)]
            ordered += [pending.pop(name) for name in ready]
        return ordered

    @api.model
    def _parents(self, model):
        """[(field, model)] whose deletion takes the records of this one with it."""
        mixin = self.pool['ems.course_data_mixin']
        return [(field.name, field.comodel_name) for field in model._fields.values()
                if field.type == 'many2one' and field.store and field.ondelete == 'cascade'
                and issubclass(self.pool[field.comodel_name], mixin)]

    def _mark(self, model, scope, last=None, parents_only=False):
        """Marks the records of a model this run deletes: those of its scope and whatever hangs from
        one already marked. A batch after the id `last`, or all at once. Returns the ids."""
        conditions = [SQL(
            "EXISTS (SELECT 1 FROM %s parent WHERE parent.id = %s AND parent.pending_deletion_id = %s)",
            SQL.identifier(self.env[comodel]._table), SQL.identifier('t', name), self.id)
            for name, comodel in self._parents(model)]
        if model._ems_transition_scope and not parents_only:
            conditions.append(SQL("(%s)", SQL(model._ems_transition_scope, **scope)))
        if not conditions:
            return []
        batch = SQL() if last is None else SQL("AND t.id > %s ORDER BY t.id LIMIT %s", last, MARK_BATCH)
        # Of a run that failed, a mark is worth nothing and is taken over.
        self.env.cr.execute(SQL(
            "UPDATE %(table)s SET pending_deletion_id = %(run)s WHERE id IN ("
            "SELECT t.id FROM %(table)s t WHERE t.pending_deletion_id IS DISTINCT FROM %(run)s "
            "AND %(alive)s AND (%(conditions)s) %(batch)s) RETURNING id",
            table=SQL.identifier(model._table), run=self.id, alive=model._ems_not_deleted_sql('t'),
            conditions=SQL(" OR ").join(conditions), batch=batch))
        return [row[0] for row in self.env.cr.fetchall()]

    def _mark_batch(self):
        """Marks as much as fits in one job. What is created or changes group from now on is marked
        when it is applied: this is only to have nearly all of it done by then."""
        scope = self._in_launcher_env()._wizard()._deletion_scope()
        course_models = self._course_data_models()
        cursor = self.cursor or {'position': 0, 'last': 0}
        deadline, count = time.monotonic() + MARK_SECONDS, 0
        while cursor['position'] < len(course_models):
            ids = self._mark(course_models[cursor['position']], scope, last=cursor['last'])
            count += len(ids)
            if len(ids) < MARK_BATCH:
                cursor = {'position': cursor['position'] + 1, 'last': 0}
            else:
                cursor = {**cursor, 'last': max(ids)}
            if time.monotonic() > deadline:
                break
        finished = cursor['position'] >= len(course_models)
        self.write({'record_count': self.record_count + count, 'cursor': False if finished else cursor,
                    'state': 'applying' if finished else 'preparing'})

    def _hide_records(self, scope):
        """From here on, within this transaction, last year's records are gone: marks what is left to
        mark, and what the database would have emptied on deleting them is emptied now."""
        self.env.flush_all()
        course_models = self._course_data_models()
        for model in course_models:
            self._mark(model, scope)
        # A second round for what hangs from a record of its own model or from a notification that has
        # just lost its last student.
        changed = {model._name for model in course_models if model._name in {name for _field, name in self._parents(model)}}
        if self.env['ems.attendance_issue_tutor']._ems_mark_left_empty(self.id):
            changed.add('ems.attendance_issue_tutor')
        while changed:
            changed = {model._name for model in course_models
                       if changed & {name for _field, name in self._parents(model)} and self._mark(model, scope, parents_only=True)}
        self._detach(course_models)
        self.write({'applied': True, 'applied_date': fields.Datetime.now()})
        self.env.flush_all()
        self.env.invalidate_all()

    def _detach(self, course_models):
        """Nothing that stays keeps pointing at a record nobody can read any more."""
        names = {model._name for model in course_models}
        for name, model_class in self.pool.items():
            if name in names or model_class._abstract or model_class._transient or not model_class._auto:
                continue
            model = self.env[name]
            for field in model._fields.values():
                if not field.store or field.comodel_name not in names:
                    continue
                deleted = SQL("SELECT 1 FROM %s deleted WHERE deleted.pending_deletion_id = %s AND deleted.id",
                              SQL.identifier(self.env[field.comodel_name]._table), self.id)
                if field.type == 'many2one' and field.ondelete == 'set null':
                    column = SQL.identifier(field.name)
                    self.env.cr.execute(SQL("UPDATE %(table)s t SET %(column)s = NULL WHERE t.%(column)s IS NOT NULL "
                                            "AND EXISTS (%(deleted)s = t.%(column)s)",
                                            table=SQL.identifier(model._table), column=column, deleted=deleted))
                elif field.type == 'many2many':
                    self.env.cr.execute(SQL("DELETE FROM %s rel WHERE EXISTS (%s = rel.%s)",
                                            SQL.identifier(field.relation), deleted, SQL.identifier(field.column2)))
        # What reaches people's own lists: their tasks and their unread messages.
        for model in course_models:
            if not hasattr(model, 'message_post'):
                continue
            of_deleted = SQL("SELECT id FROM %s WHERE pending_deletion_id = %s", SQL.identifier(model._table), self.id)
            self.env.cr.execute(SQL("SELECT id FROM mail_activity WHERE res_model = %s AND res_id IN (%s)", model._name, of_deleted))
            self.env['mail.activity'].sudo().browse(row[0] for row in self.env.cr.fetchall()).unlink()
            self.env.cr.execute(SQL("SELECT id FROM mail_message WHERE model = %s AND res_id IN (%s)", model._name, of_deleted))
            self.env['mail.notification'].sudo().search([
                ('mail_message_id', 'in', [row[0] for row in self.env.cr.fetchall()])]).unlink()

    def _retire_batch(self):
        """Takes the portal from as many graduates who leave as fit in one job, and archives them. One
        whose access cannot be revoked is left active and told to whoever launched the transition."""
        deadline, pending, issues = time.monotonic() + DELETE_SECONDS, list(self.graduates_to_retire), []
        while pending:
            graduate = self.env['res.partner'].browse(pending.pop(0)).exists()
            # Somebody may have brought them back since the course started.
            if graduate.active and graduate.contact_type == 'alumni':
                try:
                    with self.env.cr.savepoint():
                        issues += graduate._ems_retire_graduate()
                except OperationalError:
                    raise
                except Exception as error:  # one of them never stops the rest, nor the deletion
                    _logger.exception("Graduate %s not archived by the course transition %s", graduate.id, self.id)
                    issues.append(f"{graduate.display_name}: {error}")
            if time.monotonic() > deadline:
                break
        self.graduates_to_retire = pending
        if issues:
            self.warnings = "\n".join([*(self.warnings or "").splitlines(), *issues])
        if not pending and self.warnings:
            self._notify(_("Graduates to review after the course transition"), Markup("<p>%s</p>%s") % (
                _("The transition was applied correctly, but there is something to review by hand:"), plaintext2html(self.warnings)))

    def _delete_batch(self):
        """Deletes as many marked records as fit in one job, what hangs from others first. Straight in
        the database: for everybody they have not existed since the course started, so there is nothing
        left to synchronise, notify or check."""
        deadline, count = time.monotonic() + DELETE_SECONDS, 0
        for model in reversed(self._course_data_models()):
            while True:
                self.env.cr.execute(SQL(
                    "DELETE FROM %(table)s WHERE id IN (SELECT id FROM %(table)s WHERE pending_deletion_id = %(run)s LIMIT %(limit)s) "
                    "RETURNING id", table=SQL.identifier(model._table), run=self.id, limit=DELETE_BATCH))
                ids = [row[0] for row in self.env.cr.fetchall()]
                if not ids:
                    break
                count += len(ids)
                self._delete_traces(model, ids)
                if time.monotonic() > deadline:
                    self.record_count += count
                    return
        self.write({'state': 'done', 'record_count': self.record_total, 'end_date': fields.Datetime.now(), 'error': False})

    def _delete_traces(self, model, ids):
        """The files, messages, followers and external identifiers Odoo's own unlink() takes away."""
        self.env['ir.attachment'].sudo().search([
            ('res_model', '=', model._name), ('res_id', 'in', ids), ('res_field', 'in', [False, *model._fields])]).unlink()
        self.env['ir.model.data'].sudo().search([('model', '=', model._name), ('res_id', 'in', ids)]).unlink()
        if hasattr(model, 'message_post'):
            self.env['mail.message'].sudo().search([('model', '=', model._name), ('res_id', 'in', ids)]).unlink()
            self.env['mail.followers'].sudo().search([('res_model', '=', model._name), ('res_id', 'in', ids)]).unlink()

    # --- the new course ----------------------------------------------------------------------------

    def _wizard(self):
        """The approved preview again: the wizard itself may have been vacuumed by now."""
        self.ensure_one()
        return self.env['ems.course_transition_wizard'].create({
            'source_course_id': self.source_course_id.id, 'target_course_id': self.target_course_id.id,
            'study_ids': [(6, 0, self.study_ids.ids)], 'state': 'preview',
        })

    def _apply(self):
        wizard = self._in_launcher_env()._wizard()
        approved = self.sudo().preview
        wizard.write({**approved['counts'], 'line_ids': [(0, 0, line) for line in approved['lines']]})
        changed = wizard._apply_transition(self)
        self.env.cr.execute(SQL(" UNION ALL ").join(
            SQL("SELECT count(*) FROM %s WHERE pending_deletion_id = %s", SQL.identifier(model._table), self.id)
            for model in self._course_data_models()))
        self.write({
            'state': 'cleaning', 'course_changed': changed, 'record_total': sum(row[0] for row in self.env.cr.fetchall()), 'record_count': 0,
            'resume_count': 0, 'result_html': wizard.result_html, 'audit_file': wizard.audit_file,
            'audit_file_name': wizard.audit_file_name,
        })
        course = self.target_course_id.display_name
        self._notify(_("The new course has started: %s", course) if changed else
                     _("The chosen studies are already in the new course: %s", course), wizard.result_html)

    # --- interrupted runs --------------------------------------------------------------------------

    @api.model
    def _cron_resume(self):
        """A run whose job is no longer in the queue (it failed for good, or somebody cancelled it)
        goes on where it was, or is given up if the new course could not be started."""
        for run in self.sudo().search([('state', 'in', ACTIVE_STATES)]):
            run._in_launcher_env().sudo()._resume()

    def _resume(self):
        """A method of the run, not part of the loop above: what it writes is translated into the language
        of whoever launched it, and the scheduled job has none."""
        job = self.env['queue.job'].sudo().search([('uuid', '=', self.job_uuid)], limit=1) if self.job_uuid else None
        if job and job.state in ('wait_dependencies', 'pending', 'enqueued', 'started'):
            return
        reason = job and job.exc_message or _("The server stopped while it was running.")
        self.resume_count += 1
        if self.state == 'applying' or self.state == 'preparing' and self.resume_count > MAX_RESUMES:
            self._fail(reason)
            return
        if self.state == 'cleaning' and self.resume_count == MAX_RESUMES:
            # The course goes on as normal: only the space those records take is not freed yet.
            self.error = reason
            self._notify(_("Last year's records are still to be deleted"), Markup("<p>%s</p><p>%s</p>") % (
                _("The transition was applied correctly and nobody sees last year's records, but deleting them keeps failing. "
                  "EMS goes on trying; the reason is:"), reason))
        self._schedule()
