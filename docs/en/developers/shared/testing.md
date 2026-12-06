# Technical Reference: shared test utilities (`tests/common.py`)

## Overview

Extracted 2026-07-29 after the DTON rollout's own DTON pass over the test suite itself found
the same fixture/mock boilerplate hand-written identically across dozens of files —
`tests/` had grown to more lines than `models/` (17,576 vs. 14,773), and several of these
exact patterns had already independently drifted or been subtly wrong in more than one file
before being unified here. Not a test framework — just four plain functions imported where
needed (`from .common import ...`), no base class required.

## `create_level_study(cls, prefix, **overrides)` / `create_level_study_group(cls, prefix, **overrides)`

The single most duplicated fixture in the suite: a level+study(+group) triple with unique
codes, needed by nearly every test touching curriculum-adjacent data. `create_level_study`
returns `(level, study)`; `create_level_study_group` composes on top of it and additionally
returns `group`.

```python
cls.level, cls.study = create_level_study(cls, 'TAI', study={'name': 'Test Study (Attendance Issue)'})
cls.level, cls.study, cls.group = create_level_study_group(cls, 'TCF', level={'name': '...'}, study={'code': 'TCF001', ...})
```

`prefix` becomes the level's and study's `acronym` by default (`f'{prefix}-01'` for the
study's `code`); pass `level=`/`study=`/`group=` sub-dicts to override any field that doesn't
match a given file's actual fixture data — most callers need at least a `name` override, and
several need `code`/`acronym` overrides too since not every file used the same value for both.

**Why two functions, not one:** the majority of real call sites create a `subject` (or some
other record) *between* `study` and `group` — `create_level_study_group` alone didn't fit
roughly half the files this was extracted from, so `create_level_study` (level+study only) is
the primary building block; call it directly and create `group` by hand afterward whenever
something needs to happen in between.

**Not a fit for:** tests of `ems.level`/`ems.study`/`ems.group` themselves that exercise
validation edge cases (missing required fields, duplicate acronyms, etc.) — those need
deliberately incomplete/colliding data, the opposite of what a "give me a valid one" factory
provides. `tests/test_level.py` was left unmigrated for exactly this reason.

## `mock_outgoing_email(cls)`

The mechanism CLAUDE.md's "Email safety in tests" section already mandates
(`patch('...ir_mail_server.IrMailServer.send_email', return_value='test-message-id')`,
started in `setUpClass`, stopped via `addClassCleanup`), as a one-line call instead of a
copy-pasted five-line block — reduces the chance a future test forgets it, since forgetting it
means a real SMTP send to a real address (see CLAUDE.md for why this environment's mail
servers are real and credentialed).

```python
mock_outgoing_email(cls)
# or, if a test needs to assert on the mock itself (call count, reset_mock()):
cls.mail_transport = mock_outgoing_email(cls)
```

## `shift_ems_clock(case, hour=10.0, weekdays=None)`

For any test whose fixtures depend on the time of day: a slot that must be the current one
(roll-call "Current" and Guard modes, the strike flow, presence), or a weekday/date that has to
match the company's "today". Without it such a test only passes at some hours: a whole-day slot
ending at 23:00 fails in the last hour of the day, and `date.today()` (UTC in Odoo) gives the
wrong weekday between local midnight and 02:00.

It moves every clock the test can read to `hour` (company time) of the company's day and lets it
run from there:

- `ems.datetime_utils.get_local_datetime()` (and so `get_local_today()`), the server side of EMS;
- `ems.datetime_utils.get_server_epoch_ms()`, from which the web client's `serverNow()` takes its
  offset (`server_clock.js`), so a tour's browser sees the same moment;
- `datetime`/`date` inside `odoo.fields`, so `fields.Datetime.now()`, `fields.Date.today()`,
  `fields.Date.context_today()` and defaults declared as `default=fields.Datetime.now` follow too.

The shift always goes forward (to today's `hour`, or tomorrow's once it has passed), never back:
PostgreSQL's own clock (`create_date`, `cr.now()`) can't be moved, so the shifted time must never
be earlier than it, or code refusing future dates (a strike "can't be dated in the future") would
reject records stamped by the real clock. `weekdays` (a collection of `date.weekday()` numbers,
0=Monday) moves it further on to the next of those days, for a fixture that needs a school day:
the guard duty board's tour passes `range(5)`, since the board shows no weekend. Such a day is also
made a working day: the public holidays around it are removed (`make_working_day`, inside the test's
own transaction), since on a holiday nobody is expected and the screens under test show nothing
(a database with the centre's real calendar failed the tour on a Monday holiday, issue #941).

The shift is computed in UTC, so it holds across a daylight saving change: a run on a summer-time
Friday shifted to the Monday after the change lands on that Monday's `hour`, not an hour off
(between two datetimes of the same zone Python counts wall-clock time, which is what went wrong
before, found on 2026-10-23).

Call it first thing in `setUpClass` (pass `cls`, restored at the end of the class) or in the test
(pass `self`, restored after it), and take every date and weekday from what it returns:

```python
cls.today = shift_ems_clock(cls).date()
schedule = cls.env['ems.attendance_schedule'].create({
    'weekday': str(cls.today.weekday()), 'start_time': 0.0, 'end_time': 23.0, ...
})
```

A test that needs a specific instant (comparing against a cutoff) still patches
`fields.Datetime.now` itself, as described in CLAUDE.md's "Time-relative fixtures".

## Public holidays (`make_working_day`, `next_open_monday`, `course_monday`)

A fixture's dates must be working days whatever the calendar of the database it runs on holds: on a public holiday nothing is expected of anybody, the guard duty board draws no absences, an absence is worth no days, and a second holiday on the same dates is refused. Each helper removes the public holidays inside the test's own rolled-back transaction:

- `next_open_monday(env)` / `course_monday(env)`: return a Monday (the next one / one inside the current course) with its holidays removed.
- `make_working_day(case, day, until=None)`: for a day the fixture computes itself, or the whole range `day`..`until`. A tour that moves to another week, or a test that declares holidays of its own further on, passes `until`.

To check a suite against a given date, run it under `faketime` (see below) on a working week, a public holiday and a vacation.

## `make_synchronous_run_in_thread(record)`

Every LimeSurvey test that exercises `run_action()`/action methods needs `run_in_thread`
mocked to run `setup`/`compute`/`store`/`callback` synchronously against a real record instead
of spawning a real thread (see [`multithreading.md`](multithreading.md) for why real threading
can't be exercised in `TransactionCase` at all). This factory returns exactly that
`side_effect` function, closing over `record`:

```python
with patch.object(type(header), 'run_in_thread', side_effect=make_synchronous_run_in_thread(header), autospec=True):
    ...
```

**Only fits when the record already exists at patch-setup time.** One test in
`tests/test_limesurvey_recipient.py` (`test_create_manual_on_uploaded_header_triggers_upload_without_real_api`)
creates the recipient *inside* the mocked block itself (`create()`'s manual-state flow
triggers `action_upload()` synchronously) — that one keeps its own inline closure using the
actual `self_recipient` argument autospec passes at call time, since there's no pre-existing
record to close over.

## `DocsScreenshotMixin` (user-manual screenshots)

The screenshots in `docs/assets/<role>/` are regenerated by `HttpCase` classes that mix in
`DocsScreenshotMixin`: one file per role, `tests/test_docs_screenshots_<role>.py` (plus the
original `test_docs_screenshots.py` and `test_docs_screenshots_academic_history.py`). Each builds
fictitious data in its own rolled-back transaction, logs in as a fixture user of that role with
`lang='ca_ES'`, and calls `_capture()` once per image. The PNGs land in `/tmp/ems_doc_screenshots`
(`EMS_SCREENSHOT_DIR` overrides it) and are copied into `docs/assets/<role>/` by hand, since the
tests run as the `odoo` user. Read every image back before publishing it: nothing personal may
show (see CLAUDE.md).

Every class is tagged `-standard` so no normal run picks it up, which also means the bare
`./test.sh ClassName` shorthand finds 0 tests. Run one by hand:

```bash
sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsTutors' --stop-after-init -c /etc/odoo/odoo.conf"
```

A new file must be imported in `tests/__init__.py`, or it silently runs 0 tests.

### `_capture(url_path, selector, filename, login=None, ...)`

Loads `url_path` (1400px-wide viewport) as `login` (the password is the login), waits for
`wait_for` (default: `selector`), optionally performs `click` or `run` (a CSS selector / a raw JS
expression, or a list of them, each paired with its own `wait_after`), then saves a PNG clipped to
`selector` and trims the uniform background around it. `max_height` cuts a tall element short.
`login=None` renders a page before signing in (it forces `Accept-Language: ca`, which is what the
login page follows). `tour` runs a registered tour instead of the plain wait.

- **`marks=[(selector, label[, anchor]), ...]`** draws the numbered callouts a manual's text refers
  to ("click (1), then (2)") next to each element. `anchor`: `left` (default), `right`, `top`,
  `center`, or `text-right` (right after the element's own text rather than its box - for a table
  cell or group header that spans the whole row). A selector that matches nothing fails the test
  naming it.
- **`click='mouse:<selector>'`** clicks with a real (trusted) mouse event through CDP instead of
  `.click()`, for a control that ignores synthetic clicks (the apps menu dropdown).
- **`beyond_viewport=False`** for a shot of an open navbar *section* dropdown (Educational Community >
  Students): the default capture makes Chrome resize the page and Odoo closes that dropdown (the apps
  menu survives it). Open it once the view's data has loaded, since the navbar redraws then, and keep
  the clip inside the viewport (`max_height`).
- **`_union_clip_js([sel1, sel2, ...])`** (use it in `run`, then clip to `#ems-clip`) lays an
  invisible box over several blocks that share no container, so one shot can span, say, a payment
  plan and the bank-account notice below it.

### Practical rules

- **Scope what is shown to the fixtures.** Most native actions have no domain (record rules or
  groups scope them), so opening one shows real records. Create an `ir.actions.act_window` of your
  own with `domain=[('id', 'in', fixture.ids)]` and open `/odoo/action-<id>[/<res_id>]`. The same
  applies to anything a screen computes centre-wide: the course transition preview names up to 10
  students with no group whatever studies are picked, so its test patches `_orphan_students` to
  return nothing. Shipped configuration (levels, space types, statuses) can be shown as is, limited
  to the records EMS owns (`ir.model.data`, module `ems`) when a centre may have added its own.
- **A wizard record created in the fixture must be created `with_user(<login user>)`**: a
  transient record is only readable by its creator. Wizards driven by `active_ids` open through an
  own action with `target='new'` and `context={'active_ids': [...]}`.
- **`wait_for`/`click` selectors run through `document.querySelector`**: no `:contains()` (that is
  tour syntax); target `button[name='...']`, `.nav-link[name='<page name>']`, `data-*` attributes.
  To require two rows use `.o_data_row + .o_data_row`, not `:nth-of-type(2)` (a group header row
  counts as a sibling).
- **Clipping:** for a list, clip `.o_list_table` (sized to its rows) rather than
  `.o_list_renderer`/`.o_content`, which stretch to the viewport and defeat the trim - except after
  a click that expands rows, where `.o_content` is safer because the table's box is read before it
  relays out. A form's stat buttons (`button_box`) render in the control panel, outside
  `.o_form_sheet`: clip `.o_action_manager` with `max_height`. A dropdown overflows its own element
  (clip an ancestor such as `#wrapwrap` with `max_height`). A dialog: `.modal-content`.
- **Settings screen:** `<setting id="x">` renders `#x`; clip a block with
  `.o_settings_container:has(#x)`, reach the EMS tab with `click='a.tab[data-key="ems"]'`, and log
  in with a user holding `ems.group_settings_admin` (academic admin alone cannot open Settings).
- **Many2one fields:** an empty one draws no border until hovered, so a form shows its label with
  nothing beside it - that is the real look. To show one being filled, type into it with `run`
  (set `input.value`, dispatch `input` with `bubbles: true`), wait for
  `.o-autocomplete--dropdown-item a` and click it; typing a value keeps its dropdown short enough
  to stay inside a dialog.
- **Bootstrap modals** (portal): `click` the `button[data-bs-target='#modal-x']`, wait for
  `#modal-x.show`, clip `#modal-x .modal-content`. Native file and date inputs render in headless
  Chrome's own language (English): browser chrome, not EMS text.
- **A list action whose context groups by default** (`search_default_group_by_*`, or two levels
  deep) is simpler to capture through an own action with no `group_by` than by clicking its
  headers open.
- **Data that only an onchange sets** is not set by `create()`: set the resulting field directly
  on the fixture instead (e.g. `line.attendance_justification_id`).
- **Anything "current"** (a roll call, a schedule block) is made current regardless of the clock
  with a slot spanning the whole day (`start_time=0.0, end_time=23.0`).
- **Native screens with their real menus but only fixture rows:** inside the (rolled-back) test,
  overwrite the native action's `domain` (and `context` for a default filter) to the fixture ids,
  e.g. `self.env.ref('ems.action_ems_applicants').domain = str([('id', 'in', ids)])`; for a server
  action, overwrite its `code`. The navbar, breadcrumbs and filters then are the real ones. Likewise
  replace any real people a screen lists by configuration (task assignees, the company e-mail a
  development box rewrote) with fixtures before capturing.
- **Navbar section dropdowns** do not open in headless Chrome (neither synthetic nor CDP clicks);
  mark the section itself (`[data-menu-xmlid='<menu xmlid>']`) and let the manual's text give the
  full path. Dropdown entries carry no xmlid: to mark one, give it an id first with a small `run`
  script that finds it by its label.
- **Portal / pre-login pages:** a signup link needs `partner.signup_prepare(signup_type='signup')`
  and `signup_force_type_in_url='signup'`, or it falls back to the plain login page. An e-mail can
  be captured by rendering its template (`_render_field('body_html', ...)`) and writing it into a
  blank page with `run`.
- **Stored text built by a compute in the acting user's language** (e.g. the enrollment fee line
  name): `flush_all()` right after creating the fixture in a Catalan environment, or the pending
  compute runs later in another context.
- **Check every image for English text in a Catalan screen.** Capturing is the best moment to spot
  a label that never goes through the translation layer (a raw `_fields[f].selection` read, a
  string without `_()`, a `.po` block missing a view's or field's `#:` reference), and fixing it
  before the image is published.

## Tests

No dedicated test file for `tests/common.py` itself — these are test utilities, exercised
implicitly by every test file that imports and uses them (all of `tests/`, effectively).
