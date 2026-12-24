# -*- coding: utf-8 -*-

from markupsafe import Markup
from pytz import UTC

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.tools import format_date

# Where each step is explained, in the reader's language (the user manual of the Erasmus+ team).
MANUAL_URL = 'https://docs.ems.elpuig.xeill.net/{lang}/erasmus/{page}.html#step-{key}'
MANUAL_LANGS = {'ca': 'ca', 'es': 'es'}
# The states a step shows once resolved (_ems_resolve_steps).
STEP_STATES = [('done', "Done"), ('now', "Now"), ('todo', "To do"), ('late', "Late"),
               ('blocked', "Waiting for others"), ('optional', "Optional"), ('skip', "Not applicable")]
# Issue #1056: the cards' two groups, in this order (Odoo sorts a selection's groups by their key).
CARD_GROUPS = [('active', "Under way"), ('finished', "Finished")]
# Who reads a record's path (the view shows it to them only): counts over applications others
# must not read by RPC either.
PATH_READERS = 'ems.group_erasmus,ems.group_academic_admin,ems.group_head_of_studies,ems.group_secretary'
# The turns (_ems_step_turn) that are the reader's: something for them to do now.
MY_TURNS = ('mine', 'late')
STEP_ICONS = {'done': 'fa-check text-success', 'now': 'fa-arrow-right text-primary',
              'todo': 'fa-circle-o text-muted', 'late': 'fa-exclamation-circle text-danger',
              'blocked': 'fa-clock-o text-warning', 'optional': 'fa-circle-o text-muted'}


class EmsErasmusStepsMixin(models.AbstractModel):
    """Issue #1000 - a record's path: the steps of its process in blocks, where it is now and what
    comes next, with one button, for whoever runs it (the applicants already have theirs on the
    portal, application._ems_portal_progress).

    Why not native: Odoo 18 has no per-record steps with counts and deadlines. The status bar shows
    the phases only (one value of a selection) and the onboarding panels are per company, not per
    record. So the model lists its steps (`_ems_steps_by_record`) and this mixin resolves their
    states and renders them as plain HTML, with no JavaScript; the button is the view's own native
    button of the current step's action. See docs/en/developers/erasmus/erasmus.md, "The call's path".

    A step is a dict: key, block, label, state ('done', 'pending' or 'skip'), text (what to do
    now), count, total and count_text, deadline (a stored UTC datetime or False), by (who else has
    to act, or False), optional (it is never the current step: the process goes on without it),
    action (the method of its button, or False), role (who of the staff does it, for a path shared by
    several: `_ems_step_users`), parallel (it can be done now, whatever the order says), reminder (issue
    #1045: a parallel step the process never waits for: it is the current one only while the process
    waits for somebody else, and it keeps its own task and its own row in "Inici" meanwhile) and link
    ((url, text) of what it is about, or False)."""
    _name = 'ems.erasmus.steps.mixin'
    _description = 'Erasmus+ steps of a process'
    # The manual of the Erasmus+ team with an anchor per step (step-<key>).
    _ems_steps_manual_page = 'process-and-deadlines'
    # The cards' finished group starts folded.
    _ems_fold_finished = True

    card_group = fields.Selection(string="Situation", selection=CARD_GROUPS, compute='_compute_card_group', store=True,
                                  index=True, help="Whether it is under way: the finished ones are folded at the end of "
                                                   "the cards.")
    step_key = fields.Char(string="Current step key", compute='_compute_steps', groups=PATH_READERS)
    step_label = fields.Char(string="Next step", compute='_compute_steps', groups=PATH_READERS)
    step_title = fields.Char(string="Next step with its count", compute='_compute_steps', groups=PATH_READERS)
    step_state = fields.Selection(string="Current step state", selection=STEP_STATES, compute='_compute_steps', groups=PATH_READERS)
    step_text = fields.Char(string="What to do now", compute='_compute_steps', groups=PATH_READERS)
    step_deadline = fields.Datetime(string="Step deadline", compute='_compute_steps', groups=PATH_READERS)
    step_action = fields.Char(string="Step action", compute='_compute_steps',
                              help="The method of the current step's button, for whoever can take it.", groups=PATH_READERS)
    steps_html = fields.Html(string="Steps", compute='_compute_steps', sanitize=False, groups=PATH_READERS)
    steps_rail_html = fields.Html(string="Path", compute='_compute_steps', sanitize=False, groups=PATH_READERS,
                                  help="The blocks of the path in a row: the past ones ticked, the "
                                       "current one highlighted.")
    steps_card_html = fields.Html(string="Current step and path", compute='_compute_steps', sanitize=False,
                                  groups=PATH_READERS,
                                  help="What a record's card shows: what comes next, its date and the path as a thin bar.")

    @api.depends_context('uid', 'lang', 'ems_step_key')
    def _compute_steps(self):
        can_act = self._ems_steps_can_act()
        # Issue #1065: "Inici" opens a form naming a step (a task asks for it before the process's
        # order does): the card is that step's, while the reader can take it.
        asked = can_act and len(self) == 1 and self.env.context.get('ems_step_key')
        for record, (steps, current) in self._ems_current_steps().items():
            # The rail shows where the process is, the card what the reader has to do.
            process = next((step for step in steps if step.get('process')), current)
            named = asked and next((step for step in steps if step['key'] == asked and self._ems_step_is_open(step)), None)
            if named:
                current = {**named, 'state': 'late' if named['state'] == 'late' else 'now'}
            record.update({
                'step_key': current and current['key'],
                'step_label': current and current['label'] or _("Every step is done"),
                'step_title': record._ems_step_title(current),
                'step_state': current and current['state'],
                'step_text': current and record._ems_step_text(current),
                'step_deadline': current and current['deadline'],
                'step_action': can_act and current and current['state'] != 'blocked' and current['action'],
                'steps_html': record._ems_render_steps(steps),
                'steps_rail_html': record._ems_render_rail(steps, process),
                'steps_card_html': record._ems_render_card_steps(steps, current, process),
            })

    @api.model
    def web_read_group(self, domain, fields, groupby, limit=None, offset=0, orderby=False, lazy=True):
        """The cards' finished group starts folded. Odoo only lets the records of a relation say so
        (`_fold_name`), never a selection's value."""
        result = super().web_read_group(domain, fields, groupby, limit=limit, offset=offset, orderby=orderby, lazy=lazy)
        if groupby and groupby[0] == 'card_group':
            for group in result['groups']:
                group['__fold'] = self._ems_fold_finished and group['card_group'] == 'finished'
        return result

    # --- to implement -------------------------------------------------------------------------

    def _compute_card_group(self):
        """Each model says when it is finished, with its own dependencies."""
        self.card_group = 'active'

    def _ems_steps_by_record(self):
        """{record: [step]} for every record of self, in the order of the process."""
        return {}

    def _ems_step_blocks(self):
        """[(block key, label)], in the order of the process."""
        return []

    @api.model
    def _ems_step(self, key, block, label, done, text, skip=False, count_text=None, deadline=False, by=False,
                  action=False, role=False, parallel=False):
        """One step of `_ems_steps_by_record`, with everything a step carries."""
        return {'key': key, 'block': block, 'label': label, 'text': text,
                'state': 'skip' if skip else 'done' if done else 'pending', 'count': None, 'total': None,
                'count_text': count_text, 'deadline': deadline or False, 'by': by or False,
                'action': action or False, 'optional': False, 'role': role, 'parallel': parallel}

    def _ems_steps_can_act(self):
        """Whether the current user takes the steps (else they only read them, with no button)."""
        return False

    # --- shared -------------------------------------------------------------------------------

    def _ems_steps_now(self):
        return fields.Datetime.now()

    def _ems_current_steps(self):
        """{record: (its resolved steps, the current one or None)}: the path's form and the
        "Pendent" screen (issue #1001, a step that waits for somebody else) read the same."""
        by_record = self._ems_steps_by_record()
        result = {}
        for record in self:
            steps = record._ems_resolve_steps(by_record.get(record, []))
            current = next((step for step in steps if step['state'] in ('now', 'late', 'blocked')
                            and not step.get('reminder')), None)
            if current and current['state'] == 'blocked':
                # Meanwhile, what the reader can already do (issue #1002: e.g. the leader teacher answers
                # the EU Survey while the Erasmus team waits for a document).
                own = next((step for step in steps if step.get('parallel') and not step['by']
                            and step['state'] in ('todo', 'late')), None)
                if own:
                    current['process'] = True
                    own['state'] = 'now' if own['state'] == 'todo' else 'late'
                    current = own
            result[record] = (steps, current)
        return result

    @api.model
    def _ems_step_is_open(self, step):
        """Whether a resolved step can be taken now by the staff, in its turn or not."""
        return not step['by'] and step['state'] in ('now', 'late', 'todo')

    def _ems_resolve_steps(self, steps):
        """The first pending step is the current one: 'blocked' when it waits for somebody else,
        'late' when its deadline has passed, 'now' otherwise. The later pending ones are 'todo', or
        'late' when their deadline has passed, but never take the button: the process's order does.
        An optional pending step stays 'optional' and is never the current one; a reminder takes no
        turn either: 'blocked', 'late' or 'todo' by itself."""
        now = self._ems_steps_now()
        resolved, current_found = [], False
        for step in steps:
            state = step['state']
            late = bool(step.get('deadline')) and step['deadline'] < now
            if state == 'pending' and step.get('optional'):
                state = 'optional'
            elif state == 'pending' and step.get('reminder'):
                state = 'blocked' if step.get('by') else 'late' if late else 'todo'
            elif state == 'pending':
                if not current_found:
                    current_found = True
                    state = 'blocked' if step.get('by') else 'late' if late else 'now'
                else:
                    state = 'late' if late else 'todo'
            resolved.append({**step, 'state': state})
        return resolved

    def _ems_end_of_day(self, date):
        """The last moment of `date`, a step's deadline."""
        return date and self.env['ems.datetime_utils'].time_float_to_utc_datetime(date, 23.99).replace(tzinfo=None)

    def _ems_date_range(self, start, end):
        """"29/03/2027 – 12/04/2027", in one piece: a card never splits it in two lines. The word joiner
        is needed too: a line may break after a dash, even before a no-break space."""
        return start and end and (f"{format_date(self.env, start)}\N{NO-BREAK SPACE}–\N{WORD JOINER}\N{NO-BREAK SPACE}"
                                  f"{format_date(self.env, end)}")

    def _ems_progress(self, done, every):
        """"5 of 7", a step's count. A method, not a function inside the one listing the steps: `_`
        finds the reader's language through `self`."""
        return _("%(count)s of %(total)s", count=len(done), total=len(every))

    def _ems_step_text(self, step):
        if step['state'] == 'blocked' and step.get('by'):
            return _("%(text)s Waiting for: %(by)s.", text=step['text'], by=step['by'])
        return step['text']

    @api.model
    def _ems_step_manual_url(self, key):
        lang = MANUAL_LANGS.get((self.env.lang or 'en_US').split('_')[0], 'en')
        return MANUAL_URL.format(lang=lang, page=self._ems_steps_manual_page, key=key)

    def _ems_render_steps(self, steps):
        """The steps in blocks (<details>): done blocks folded with a tick, the current one open,
        the later ones greyed. Skipped steps are left out, and a block with none left too. Each
        step carries data-step and data-state, for the tours."""
        format_dt = self.env['ems.datetime_utils'].format_local_datetime
        # Red is late and up to you; blue waits for somebody else (the legend under the blocks).
        tooltips = {'late': _("Late: it is up to you"), 'blocked': _("Waiting for somebody else")}
        blocks = []
        for block, label in self._ems_step_blocks():
            shown = [step for step in steps if step['block'] == block and step['state'] != 'skip']
            if not shown:
                continue
            states = {step['state'] for step in shown}
            is_done = states == {'done'}
            is_current = bool(states & {'now', 'blocked'}) or (
                not is_done and 'todo' not in states and 'late' in states) or any(
                step.get('reminder') and step['state'] == 'todo' for step in shown)
            rows = []
            for step in shown:
                state = step['state']
                count = Markup(" <span class='badge text-bg-light border'>{}</span>").format(step['count_text']) \
                    if step.get('count_text') else ''
                deadline = ''
                if step.get('deadline') and state != 'done':
                    css = 'text-danger' if state == 'late' else 'text-muted'
                    deadline = Markup(" <small class='{css}' title='{title}'>{text}</small>").format(
                        css=css, title=tooltips['late'] if state == 'late' else '',
                        text=_("until %s", format_dt(step['deadline'])))
                by = Markup(" <small class='text-warning' title='{title}'>{text}</small>").format(
                    title=tooltips['blocked'], text=_("waiting for %s", step['by'])) \
                    if state == 'blocked' and step.get('by') else ''
                help_link = Markup(" <a href='{url}' target='_blank' title='{title}' class='text-muted'>"
                                   "<i class='fa fa-question-circle'></i></a>").format(
                    url=self._ems_step_manual_url(step['key']), title=_("How this step works"))
                link = Markup(" <a href='{}'>{}</a>").format(*step['link']) if step.get('link') else ''
                optional = Markup(" <small class='text-muted fst-italic'>({})</small>").format(_("optional")) \
                    if state == 'optional' else ''
                css = 'fw-bold' if state in ('now', 'blocked') or (state == 'late' and is_current) else \
                    'text-muted' if state in ('todo', 'optional') else ''
                rows.append(Markup(
                    "<li class='{css} py-1' data-step='{key}' data-state='{state}'>"
                    "<i class='fa fa-fw {icon}' title='{title}'></i> {label}{optional}{count}{link}{deadline}{by}{help}</li>"
                ).format(css=css, key=step['key'], state=state, icon=STEP_ICONS[state],
                         title=tooltips.get(state) or dict(STEP_STATES)[state], label=step['label'],
                         optional=optional, count=count, link=link, deadline=deadline, by=by, help=help_link))
            mark = Markup("<i class='fa fa-check text-success'></i> ") if is_done else ''
            summary_css = 'text-muted' if not is_done and not is_current else ''
            blocks.append(Markup(
                "<details class='mb-1' data-block='{block}'{open}><summary class='fw-bold {css}'>{mark}{label}</summary>"
                "<ul class='list-unstyled ms-3 mb-1'>{rows}</ul></details>").format(
                block=block, open=Markup(" open='open'") if is_current else '', css=summary_css, mark=mark,
                label=label, rows=Markup('').join(rows)))
        if not blocks:
            return False
        legend = Markup(
            "<p class='small text-muted mt-2 mb-0 o_ems_steps_legend'>"
            "<i class='fa fa-exclamation-circle text-danger'></i> {late} &#160; "
            "<i class='fa fa-clock-o text-warning'></i> {blocked}</p>").format(
            late=_("Red: late, and it is up to you."), blocked=_("Blue: waiting for somebody else."))
        return Markup("<div class='o_ems_steps'>{}{}</div>").format(Markup('').join(blocks), legend)

    def _ems_render_rail(self, steps, current):
        """Issue #1002: the blocks in a row, as the V13 prototype's mobility (Destinació, Estada...):
        the ones before the current step's ticked, its own highlighted (aria-current), the later ones
        numbered. With no current step every block is ticked, except one with no step that applies
        (e.g. the stay of a cancelled mobility), which never happened. Each block carries data-block
        and data-state ('past', 'now', 'next' or 'skip'), for the tours."""
        return self._ems_rail_html(self._ems_block_states(steps, current))

    @api.model
    def _ems_rail_html(self, blocks, here=None):
        """The row of [(key, label, state)] as HTML. `here`: the key of the one on screen when it isn't
        the 'now' one (a list already published, issue #1065)."""
        items = []
        for position, (key, label, state) in enumerate(blocks):
            mark = Markup("<i class='fa fa-check'></i>") if state == 'past' else \
                Markup("<i class='fa fa-minus' title='{}'></i>").format(_("Not applicable")) if state == 'skip' \
                else position + 1
            current = key == here if here else state == 'now'
            items.append(Markup(
                "<li class='o_ems_rail_{state}' data-block='{key}' data-state='{state}'{current}>"
                "<span class='o_ems_rail_mark'>{mark}</span><span class='o_ems_rail_label'>{label}</span></li>").format(
                state=state, key=key, current=Markup(" aria-current='step'") if current else '', mark=mark,
                label=label))
        return Markup("<ol class='o_ems_rail'>{}</ol>").format(Markup('').join(items)) if items else False

    def _ems_block_states(self, steps, current):
        """[(block key, label, 'past', 'now', 'next' or 'skip')]: where the process is, for the rail of
        the forms and the thin bar of the cards and "Inici"."""
        blocks = self._ems_step_blocks()
        keys = [key for key, _label in blocks]
        index = keys.index(current['block']) if current and current['block'] in keys else len(keys)
        applies = {step['block'] for step in steps if step['state'] != 'skip'}
        return [(key, label, 'now' if position == index else 'skip' if key not in applies else
                 'past' if position < index else 'next') for position, (key, label) in enumerate(blocks)]

    def _ems_path_bar(self, steps, current):
        """The bar (_ems_bar) of this record's path, the current block with whose turn it is."""
        turn = self._ems_step_turn(current)[0]
        process = next((step for step in steps if step.get('process')), current)
        return self._ems_bar([{'key': key, 'label': label, 'state': turn if state == 'now' else state}
                              for key, label, state in self._ems_block_states(steps, process)])

    @api.model
    def _ems_bar(self, blocks):
        """A path's bar as the cards and "Inici" draw it. `blocks`: [{'key', 'label', 'state'}], the current
        one with whose turn it is as its state. Each gets its state in `words` (colours alone say
        nothing), with the current one's name (`phase`) and number (`position`)."""
        words = {'past': _("Done"), 'done': _("Done"), 'mine': _("Your turn"), 'late': _("Late: your turn"),
                 'waiting': _("Waiting for somebody else"), 'next': _("Not started yet"),
                 'skip': _("Not applicable")}
        here = next((index for index, block in enumerate(blocks) if block['state'] in (*MY_TURNS, 'waiting')), None)
        return {
            'blocks': [{**block, 'words': words[block['state']]} for block in blocks],
            'phase': _("Done") if here is None else blocks[here]['label'],
            'position': _("Step %(step)s of %(total)s", step=len(blocks) if here is None else here + 1,
                          total=len(blocks))}

    def _ems_step_title(self, step):
        """What comes next, with its count: "Interviews: 18 of 34"."""
        if not step:
            return _("Every step is done")
        return _("%(step)s: %(count)s", step=step['label'], count=step['count_text']) if step.get('count_text') \
            else step['label']

    def _ems_step_turn(self, step):
        """(whose turn it is: 'mine', 'late' (mine too, its date passed), 'waiting' or 'done', in words)."""
        if not step:
            return 'done', _("Done")
        if step['state'] == 'blocked':
            return 'waiting', _("Waiting for %s", step['by'])
        # Whoever only reads the path has no turn: it is the team's.
        if not self._ems_steps_can_act():
            return 'waiting', _("Waiting for %s", _("the Erasmus+ team"))
        return ('late' if step['state'] == 'late' else 'mine'), _("Your turn")

    def _ems_step_is_late(self, step):
        """Its date has passed, whoever it waits for."""
        return bool(step and step['deadline'] and step['deadline'] < self._ems_steps_now())

    def _ems_render_card_steps(self, steps, current, process):
        """Issue #1056: the inside of a record's card, the same for the four paths: what comes next, its
        date and the blocks as a thin bar, with where it is and whose turn it is in words too."""
        turn, words = self._ems_step_turn(current)
        blocks = self._ems_block_states(steps, process)
        if not blocks:
            return False
        date = ''
        if current and current['deadline']:
            late = self._ems_step_is_late(current)
            day = self.env['ems.datetime_utils'].utc_datetime_to_local(current['deadline'].replace(tzinfo=UTC)).date()
            date = Markup("<div class='{css}'>{text}</div>").format(
                css='o_ems_card_late' if late else 'o_ems_card_muted',
                text=(_("It was due on %s") if late else _("Until %s")) % format_date(self.env, day))
        position = next((index for index, block in enumerate(blocks) if block[2] == 'now'), None)
        where = _("Step %(step)s of %(total)s · %(block)s", step=position + 1, total=len(blocks),
                  block=blocks[position][1]) if position is not None else ''
        return Markup(
            "<div class='o_ems_card_steps' data-turn='{turn}'><div class='o_ems_card_next'><div class='o_ems_card_title'>"
            "{title}</div>{date}</div><div class='o_ems_bar' aria-hidden='true'>{bar}</div>"
            "<div class='o_ems_card_foot'><span>{where}</span><span class='o_ems_turn o_ems_turn_{turn}'>{words}</span></div>"
            "</div>").format(
                turn=turn, title=self._ems_step_title(current), date=date, where=where, words=words,
                bar=Markup('').join(Markup("<span class='o_ems_bar_{}' data-block='{}'></span>").format(
                    turn if state == 'now' else state, key) for key, _label, state in blocks))

    def _ems_step_activities(self, key):
        """The open tasks that already ask somebody for the step `key` (e.g. the Secretary's, to
        transfer a payment): the step gives no task of its own, nor a second row in "Pendent"."""
        return self.env['mail.activity']

    def _ems_step_users(self, step):
        """Who gets the task of `step` while it is the staff's to take: the Erasmus team, unless the
        path is shared by several roles (a group mobility's)."""
        return self.env['ems.erasmus.call']._ems_erasmus_team()

    def _ems_sync_step_tasks(self, activity_type):
        """One task per user (_ems_step_users) for the current step while it is the staff's to take
        (now or late), and for the ones that can be done meanwhile (`parallel`): due on its deadline
        (today without one), named after it; done when it is not, or when the step has its own task
        already (_ems_step_activities)."""
        utils = self.env['ems.datetime_utils']
        today = utils.get_local_today()
        for record, (steps, current) in self.sudo()._ems_current_steps().items():
            to_give = {}
            for step in steps:
                if step['by'] or not (step is current or (step.get('parallel') and step['state'] in ('now', 'todo', 'late'))) \
                        or record._ems_step_activities(step['key']):
                    continue
                to_give[_("Erasmus+: %(record)s: %(step)s", record=record.display_name, step=step['label'])] = step
            record.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type
                                         and activity.summary not in to_give).action_feedback()
            for summary, step in to_give.items():
                deadline = step['deadline'] and utils.utc_datetime_to_local(
                    step['deadline'].replace(tzinfo=UTC)).date() or today
                tasks = record.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type
                                                     and activity.summary == summary)
                # Postponed from "Inici" (issue #1056): the sync does not bring it back before its day.
                postponed = tasks.filtered(lambda task: task.ems_postponed_until and task.ems_postponed_until > today)[:1]
                values = {'ems_step_key': step['key'], 'ems_undated': not step['deadline'],
                          **{name: postponed[name] for name in ('ems_postponed_until', 'ems_postponed_reason') if postponed}}
                record._ems_sync_user_tasks(activity_type, record._ems_step_users(step),
                                            postponed.ems_postponed_until or deadline, summary=summary)
                record.activity_ids.filtered(
                    lambda activity: activity.activity_type_id == activity_type and activity.summary == summary
                    and any(activity[name] != value for name, value in values.items())).write(values)

    # --- the tasks follow the step at once (issue #1002) ----------------------------------------

    def _ems_sync_path_tasks(self):
        """The tasks of the current step of `self`, whose path follows its changes at once
        (ems.erasmus.step.source), as it is now: a path has no stored dependencies."""
        self.invalidate_recordset()

    def _ems_queue_path_sync(self):
        """Something on the path changed: its tasks are synced once, when the transaction ends (as
        Odoo does with its tracking messages), whatever number of writes it makes."""
        if not self.ids:
            return
        precommit, key = self.env.cr.precommit, f'ems.erasmus.steps.{self._name}'
        if key not in precommit.data:
            precommit.data[key] = set()
            precommit.add(self.browse()._ems_run_path_sync)
        precommit.data[key].update(self.ids)

    def _ems_run_path_sync(self):
        """By OdooBot in the centre's language, whoever made the change: the path closes and opens
        its tasks by itself, as in the hourly crons."""
        ids = self.env.cr.precommit.data.pop(f'ems.erasmus.steps.{self._name}', ())
        env = self.env(user=SUPERUSER_ID, context={})
        env['res.company']._ems_centre_env()[self._name].browse(sorted(ids)).exists()._ems_sync_path_tasks()


class EmsErasmusStepSource(models.AbstractModel):
    """Issue #1002 - a record whose changes may move a path to another step (the mobility itself, its
    documents, signatures, payments, checklist, a project's expenses...): each change syncs the path's
    tasks at once, so "Pendent" never shows the step before. The hourly cron only handles what the dates
    change."""
    _name = 'ems.erasmus.step.source'
    _description = 'Erasmus+ record on a path'

    def _ems_step_owners(self):
        """The recordsets whose path these records are on."""
        return [self[name] for name in ('mobility_id', 'group_mobility_id', 'project_id') if name in self._fields]

    def _ems_sync_owners(self):
        for owners in self.sudo()._ems_step_owners():
            if hasattr(owners, '_ems_queue_path_sync'):
                owners._ems_queue_path_sync()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._ems_sync_owners()
        return records

    def write(self, vals):
        result = super().write(vals)
        self._ems_sync_owners()
        return result

    def unlink(self):
        self._ems_sync_owners()
        return super().unlink()
