# -*- coding: utf-8 -*-


from psycopg2.extras import Json

from . import controllers
from . import models


def post_init_hook(env):
    """'resource.calendar' auto-fills 'attendance_ids' from the company's own calendar whenever a new
    calendar is created without attendance lines in the same create() call (resource_calendar.py's
    '_compute_attendance_ids', @api.depends('company_id')) — this silently injects extra lines into
    any schedule framework whose own attendance lines are created as separate child records/rows
    (CSV parent+child files, e.g. data/custom/resource.calendar[.attendance].csv). Every legitimate
    framework attendance line ships with a real xmlid; the auto-filled ones never get one, so purge
    any attendance line on a framework calendar that isn't backed by one."""
    env.cr.execute("""
        DELETE FROM resource_calendar_attendance rca
        USING resource_calendar rc
        WHERE rca.calendar_id = rc.id
          AND rc.is_framework = true
          AND NOT EXISTS (
              SELECT 1 FROM ir_model_data d
              WHERE d.model = 'resource.calendar.attendance' AND d.res_id = rca.id
          )
    """)
    # First: what follows may write Catalan translations, which only stick once it is installed.
    env['res.company']._ems_seed_centre_lang()
    _backfill_default_schedule_framework(env)
    _enable_unaccent_extension(env)
    _disable_login_presence_control(env)
    _fix_native_presence_translations(env)
    # Must run before _ems_seed_enrollment_default() below: that method's own "course after the
    # operational one" logic already reads is_current to decide, and would otherwise always find
    # it empty on a fresh install.
    _ems_seed_current_course(env)
    # ems.planning.course_id (issue #503) can't have a DB-level default resolved at the time the
    # centre's own data/custom/ccff/*.csv rows are created (current_course_id isn't set until
    # the line above runs, strictly after all data has loaded) - backfill any still-empty one
    # now that it is.
    current_course = env.company.current_course_id
    if current_course:
        env['ems.planning'].search([('course_id', '=', False)]).write({'course_id': current_course.id})
    # is_enrollment_default is not a CSV column (it is live state the centre moves when it
    # opens the next campaign), so a fresh install needs it seeded once.
    env['ems.course']._ems_seed_enrollment_default()
    _backfill_missing_teacher_calendars(env)
    # Every partner, employee and calendar created while the data loaded got its 'tz' from the
    # installer's browser: align them all with the company's (docs/en/developers/shared/timezones.md).
    env['res.company']._ems_align_timezones()
    # Installing hr_holidays hands its Administrator group to every existing user via
    # 'base.default_user'; take it back from everyone EMS does not actually grant it to.
    env['res.users']._ems_sync_time_off_groups()
    # hr_attendance does the same with its own Administrator group (issue #543).
    env['res.users']._ems_revoke_unearned_attendance_groups()
    # Odoo's own absence types are none of the centre's nine, and carry noupdate=True
    # so no data file can archive them.
    env['hr.leave.type']._ems_deactivate_native_types()
    # Same reason, same mechanism: the Catalan Odoo ships for the two approval activity types
    # is machine-generated nonsense, and it heads every request in the chatter.
    env['mail.activity.type']._ems_fix_approval_activity_names()
    _default_strike_family_notification_kicked_out(env)
    _seed_notice_email_signature_default(env)
    _apply_icu_collation_to_sort_fields(env)
    # Issue #622: each study starts out managed by the department that gives most of its
    # groups' classes (the centre's schedules, data/custom); from then on it is set on its form.
    env['ems.study']._backfill_managing_department()
    # Issue #924: likewise the department that analyses each transversal subject's results.
    env['ems.subject']._backfill_analysis_department()
    _translate_area_names(env)
    # Issue #723: the non-teaching types' schedule declaration codes, configured by the centre from then on
    # (the levels' codes are catalog data, data/cat/ems.level.csv, issue #751).
    _seed_declaration_codes(env)
    # The levels that allow convalidations: not part of the catalog, so upgrades keep the centre's choice.
    env['ems.level']._ems_seed_convalidation_levels()
    # Issue #475: likewise for the space types that are not reservable (WC).
    env['ems.space_type']._ems_seed_not_reservable()
    # Issue #800: the levels whose groups may call a student walkout, from the law; the centre's from then on.
    env['ems.level']._ems_seed_walkout_levels()
    # Issue #463: the levels that store their phones, and the strike reason of a phone caught in use.
    env['res.company']._ems_seed_phone_storage_levels()
    env['ems.strike.reason']._ems_seed_notify_family_now()
    env['ems.convalidation.info_reason']._ems_seed_requires_verification()
    # Issue #1088: a strike's hours never count as worked.
    env['ems.absence_pending.discard_reason']._ems_seed_counts_as_worked()
    # Issue #828: a new installation counts a student walkout's hours from the moment of the proposal.
    env['res.company'].search([]).write({'walkout_count_from': 'proposal'})
    # Issue #904: EMS's .po files also rename native 'hr' terms (job positions, work locations), but
    # installing a module never overwrites a translation that already exists. An upgrade does
    # (upgrade.sh, '--i18n-overwrite'); a fresh install needs it once, here.
    env['ir.module.module'].search([('name', '=', 'ems')])._update_translations(overwrite=True)


def _seed_declaration_codes(env):
    env['ems.non_teaching_type']._ems_seed_declaration_codes()


def _ems_seed_current_course(env):
    """res.company.current_course_id is never auto-seeded on a fresh install (the code itself
    already documents this gap - see res.company.get_current_course_or_raise()) - nothing sets
    it, so a freshly installed instance runs with no operational course at all until an admin
    configures one by hand. Seeds the course of the installation date, which starts on the first
    day of classes (an installation made in January belongs to the course of the year before), and
    sets it as current, so a fresh install starts in a sane state.

    Reuses an existing course for that year if one already exists (e.g. an existing
    installation's __import__-owned courses already cover it) instead of creating a
    duplicate - ems.course's own unique_course_name constraint would block that anyway."""
    year = env['ems.course']._ems_course_start_year()
    course = env['ems.course'].search([('start', '=', year)], limit=1) \
        or env['ems.course'].create({'start': year, 'end': year + 1})
    env['res.company'].search([]).write({'current_course_id': course.id})


def _backfill_default_schedule_framework(env):
    """'res.company.default_schedule_framework_id' is required, and its default resolves
    'ems.schedule_framework_default' via env.ref(). On a fresh install, Odoo's schema init
    (which evaluates that default and enforces NOT NULL) runs before this module's own data
    files are loaded, so the xmlid doesn't exist yet, the default resolves to nothing, and the
    NOT NULL constraint fails to apply (logged as an odoo.schema ERROR, but non-fatal — see
    migrations/18.0.0.20.0 and 18.0.0.21.0's post-migrate.py for the same fix on the upgrade
    path). post_init_hook runs after data files are loaded, so the xmlid is guaranteed to exist
    here — backfill any company still missing it."""
    framework = env.ref('ems.schedule_framework_default', raise_if_not_found=False)
    if not framework:
        return
    env['res.company'].search([('default_schedule_framework_id', '=', False)]).write({
        'default_schedule_framework_id': framework.id,
    })


def _backfill_missing_teacher_calendars(env):
    """'hr.employee.create()`'s auto-calendar override (models/employees/employee.py) only exists
    since commit bc29e04b (18.0.0.20.0, 2026-07-12) - a teacher already in the database before
    then (or one whose employee_type only became 'teacher' later, which write() has no equivalent
    logic for) can still be missing a personal resource.calendar. See
    plans/calendar_driven_attendance_templates.md's "Migration requirement" section for the real
    import bug this was found from, and migrations/18.0.0.22.0/post-migrate.py's own counterpart
    for the same backfill on the upgrade path (this one only ever matters for a fresh install
    whose own data files created a teacher outside the normal create() path, e.g. a hand-rolled
    CSV import - not the common case, but cheap to cover here too for the same "every one-time
    setup action needs both paths" reason as every other backfill in this file)."""
    env['hr.employee'].with_context(active_test=False).search([
        ('employee_type', '=', 'teacher'), ('resource_calendar_id', '=', False),
    ])._ems_create_personal_calendar()


def _default_strike_family_notification_kicked_out(env):
    """strike_family_notification_mode defaults to 'all' at the field level, so an
    installation upgrading into this version keeps today's always-notify-the-family
    behaviour unchanged (no migration script needed - the plain field default already
    covers the upgrade path via the schema backfill). A brand-new installation has no prior
    behaviour to preserve, so it starts on the stricter 'kicked_out' option instead."""
    env['res.company'].search([]).write({'strike_family_notification_mode': 'kicked_out'})


def _seed_notice_email_signature_default(env):
    """res.company.notice_email_signature (Html, translate=True) replaces what used to be a
    hardcoded 'Kind regards,<br/>{company name}' baked into ems.mail_notice's own body_html -
    seed every company still missing it with the exact same text, in all 3 shipped languages,
    so a fresh install's notices keep looking the same as before this became editable (see
    migrations/<version>/post-migrate.py for the upgrade-path counterpart)."""
    for company in env['res.company'].search([('notice_email_signature', '=', False)]):
        # Two ORM approaches were tried and rejected before this one - both real gotchas, not
        # style choices: (1) a plain sequence of with_context(lang=X).write(...) calls
        # auto-cascades a new value to every OTHER language that still looks "not manually
        # customized," so writing en_US then ca_ES then es_ES in a loop ends up clobbering
        # earlier languages with later ones (confirmed empirically - en_US ended up with the
        # Catalan text); (2) record.update_field_translations(field, {lang: value}) - the
        # ORM's own multi-lang API - silently returns False and writes nothing here, because
        # fields.Html sets `translate` to the html_translate *function*, not the literal
        # `True`, so the ORM takes the term-by-term "translate existing content" code path
        # (expects {lang: {old_term: new_term}} and requires a pre-existing value to diff
        # against) instead of the "set the whole value" path - neither applies when seeding a
        # brand-new, still-empty field. A direct SQL write of the full jsonb value sidesteps
        # both: correct and simple for a one-time initial seed (not an ongoing translation
        # workflow, which is what those ORM APIs are actually built for).
        env.cr.execute(
            "UPDATE res_company SET notice_email_signature = %s WHERE id = %s",
            (Json({
                'en_US': f"Kind regards,<br/>{company.name}",
                'ca_ES': f"Salutacions cordials,<br/>{company.name}",
                'es_ES': f"Saludos cordiales,<br/>{company.name}",
            }), company.id),
        )


def _enable_unaccent_extension(env):
    """Once the PostgreSQL 'unaccent' extension is present, Odoo core automatically wraps
    every ilike/like search domain (list/kanban search bars, name_search, filters...) with
    the SQL unaccent() function, for every model, with no EMS code changes needed (see
    odoo/modules/db.py::has_unaccent and odoo/modules/registry.py). Fresh installs get it
    here; existing installs upgrading to this version get it via
    migrations/18.0.0.22.0/post-migrate.py."""
    env.cr.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")


def _disable_login_presence_control(env):
    """The presence dot on the Teachers/ASP screens must follow the attendance check-in/out
    only (issue #555): hr's login-based control (on by default) shows as Present anyone who just
    has EMS open in a browser, checked in or not, and as Absent once they leave it idle. Fresh
    installs get it here; existing installs via migrations/18.0.0.33.0/post-migrate.py."""
    env['res.company'].with_context(active_test=False).search([]).write({'hr_presence_control_login': False})


# The presence dot's labels (the tooltip, and the record's selection value) as hr/hr_holidays ship
# them in Catalan/Spanish, where they are missing or wrong (issue #555): 'Out of Working hours' has
# no Catalan translation at all, 'On leave' is "En sortir" in Catalan, and 'Present but on leave'
# is "...de vacaciones" in Spanish although the leave can be of any type.
_NATIVE_PRESENCE_TRANSLATIONS = {
    'presence_out_of_working_hour': {'ca_ES': "Fora de l'horari laboral"},
    'out_of_working_hour': {'ca_ES': "Fora de l'horari laboral"},
    'presence_holiday_absent': {'ca_ES': "De permís"},
    'presence_holiday_present': {'es_ES': "Presente pero con permiso"},
}


def _fix_native_presence_translations(env):
    """Written straight into the selection values: loading a .po never overwrites a translation
    that already exists, so EMS's own i18n files can't correct hr's/hr_holidays' ones - and, for the
    same reason, a later upgrade of those modules leaves these alone. Fresh installs get it here;
    existing installs via migrations/18.0.0.33.0/post-migrate.py."""
    for value, translations in _NATIVE_PRESENCE_TRANSLATIONS.items():
        env.cr.execute("""
            UPDATE ir_model_fields_selection selection
               SET name = selection.name || %s::jsonb
              FROM ir_model_fields field
             WHERE field.id = selection.field_id
               AND field.model IN ('hr.employee', 'hr.employee.base', 'hr.employee.public')
               AND field.name IN ('hr_icon_display', 'hr_presence_state')
               AND selection.value = %s
        """, (Json(translations), value))


# The three areas (top-level departments) data/custom/hr.department.csv seeds, by xmlid: the name
# the CSV gives them and its Catalan and Spanish (issue #637, where they head the guard duty board's
# columns and filter). Their departments were translated by hand in the app; these never were.
_AREA_NAMES = {
    '__import__.department_esobtx': ('ESO / BTX', {'ca_ES': 'ESO / BTX', 'es_ES': 'ESO / BTX'}),
    '__import__.department_vet': ('VET', {'ca_ES': 'FP', 'es_ES': 'FP'}),
    '__import__.department_asp': ('ASP', {'ca_ES': 'PAS', 'es_ES': 'PAS'}),
}


def _translate_area_names(env):
    """A CSV row can't carry translations, and data/custom is frozen after its first load anyway
    (see CLAUDE.md), so they are written here: only into a name still as the CSV left it, and only
    for a language nobody has filled in yet - a centre that renamed an area keeps its name. Fresh
    installs get it here; existing installs via migrations/18.0.0.38.0/post-migrate.py."""
    for xmlid, (original, translations) in _AREA_NAMES.items():
        area = env.ref(xmlid, raise_if_not_found=False)
        if not area:
            continue
        env.cr.execute("SELECT name FROM hr_department WHERE id = %s", (area.id,))
        name = env.cr.fetchone()[0] or {}
        if name.get('en_US') != original:
            continue
        missing = {lang: value for lang, value in translations.items() if lang not in name}
        if missing:
            env.cr.execute("UPDATE hr_department SET name = name || %s::jsonb WHERE id = %s", (Json(missing), area.id))
    env['hr.department'].invalidate_model(['name'])


def _apply_icu_collation_to_sort_fields(env):
    """This database's default collation ('C.UTF-8', fixed at CREATE DATABASE time and never
    changeable afterwards without recreating the whole database) sorts strings by raw Unicode
    code point rather than alphabetically - an accented uppercase letter like 'Á' (U+00C1) has
    a higher code point than 'Z' (U+005A), so it sorts *after* every plain A-Z letter instead of
    next to 'A' (issue #454). This has nothing to do with the 'unaccent' extension above, which
    only affects ilike/like search, never ORDER BY.

    PostgreSQL's built-in ICU collations (bundled with this server, no extra install needed)
    fix this per-column: overriding a column's collation to 'und-x-icu' (locale-neutral Unicode
    default ordering - deliberately not a Catalan/Spanish-specific collation, since these
    columns hold personal names of many different origins) makes every ORDER BY on that column
    sort accented letters next to their base letter, with no application code changes. Verified
    empirically (2026-09-16): ALTER TABLE ... ALTER COLUMN ... TYPE varchar COLLATE "und-x-icu"
    transparently rewrites the column and rebuilds any dependent index in place - existing data,
    NOT NULL constraints and indexes all survive untouched, only the sort order changes.

    Scoped to the columns actually used to order the app's main people/catalog list views -
    not a blanket fix for every text column in the database. Fresh installs get it here;
    existing installs upgrading to this version get it via
    migrations/18.0.0.26.0/pre-migrate.py.

    Gotcha confirmed empirically 2026-09-16: PostgreSQL refuses to ALTER COLUMN TYPE on a
    column any view depends on ('cannot alter type of a column used by a view or rule').
    hr_employee.name is one such column - hr.employee.public (hr/models/hr_employee_public.py)
    is a native Odoo SQL-view model selecting it. Drop the view first; Odoo unconditionally
    recreates it (CREATE OR REPLACE VIEW in its own init(), inherited/extended by
    hr_attendance and hr_skills) as part of every module load that follows, install or
    upgrade alike, so dropping it here is always safe."""
    env.cr.execute("DROP VIEW IF EXISTS hr_employee_public")
    for table, column in _ICU_COLLATION_SORT_COLUMNS:
        env.cr.execute(f'ALTER TABLE {table} ALTER COLUMN {column} TYPE varchar COLLATE "und-x-icu"')


_ICU_COLLATION_SORT_COLUMNS = [
    ('ems_group', 'name'),
    ('ems_level', 'name'),
    ('ems_study', 'name'),
    ('ems_subject', 'name'),
    ('hr_employee', 'name'),
    ('res_partner', 'name'),
    ('res_partner', 'firstname'),
    ('res_partner', 'lastname'),
    ('res_partner', 'complete_name'),
]