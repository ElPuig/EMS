import hashlib, logging, re, traceback
from lxml import etree
from markupsafe import Markup
from odoo import SUPERUSER_ID, api, models, fields, _
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)

# Issues #723 and #853: who prints the official schedule declarations, of teachers and of groups
# (Heads and Deputy Heads of Studies, the Director, who implies it, and the administrators;
# developer, 2026-10-29).
SCHEDULE_DECLARATION_GROUPS = ('ems.group_head_of_studies', 'ems.group_academic_admin', 'base.group_system')

class EmsBase(models.AbstractModel):
    _name = 'ems.base'
    _description = 'EMS base model\'s code)'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    user_is_admin = fields.Boolean(default=lambda self: self.get_user_is_admin(), store=False)
    user_is_tutor = fields.Boolean(default=lambda self: self.get_user_is_tutor(), store=False)
    active = fields.Boolean(default=True)

    # TODO: Some Odoo models define this method to archive them and also their related fields.
    #       Implement this in all our models! Needed, for example, to avoid deleting sessions.
    def action_archive(self):
        for record in self:
            record.active = False

    @api.model
    def check_can_print_schedule_declaration(self):
        """Heads and Deputy Heads of Studies, the Director and the administrators only, checked by the
        buttons of the teacher and group forms and by their report models: /report/pdf renders without
        looking at the report's groups."""
        if not any(self.env.user.has_group(group) for group in SCHEDULE_DECLARATION_GROUPS):
            raise AccessError(_("Only the Heads and Deputy Heads of Studies, the Director and the administrators can print the schedule declaration."))

    @api.private
    def next_course_number(self, key, label, prefix, course):
        """Next registry entry of `course` for one kind of record: <prefix>-<start>-<end, two
        digits>-<4-digit counter>, the counter starting again every course. One ir.sequence per
        kind and course (code `<key>.course.<course id>`), created the first time it is needed,
        so nothing has to be prepared before a new year opens. Shared by convalidations (CONV) and
        ex officio withdrawals (BO). sudo: the record may be created from the portal or by a
        role that cannot read sequences."""
        if not course:
            return False
        Sequence = self.env['ir.sequence'].sudo()
        code = f'{key}.course.{course.id}'
        if not Sequence.search_count([('code', '=', code)]):
            Sequence.create({
                'name': f"{label} {course.name}",
                'code': code,
                'prefix': f"{prefix}-{course.start}-{str(course.end)[-2:]}-",
                'padding': 4,
                'company_id': False,
            })
        return Sequence.next_by_code(code)

    def task_users(self, users, what):
        """The users of `users` who can get a task: archived users and OdooBot never do, nobody
        reads their inbox. Logs a warning when nobody is left, naming `what` the task was for."""
        users = users.filtered(lambda user: user.active and user.id != SUPERUSER_ID)
        if not users:
            _logger.warning("Nobody can take the task for %s: none will be scheduled.", what)
        return users

    def role_task_users(self, role_xmlid):
        """The users holding a position of the centre (ems.role), for a task that is theirs."""
        role = self.env.ref(role_xmlid, raise_if_not_found=False)
        return self.task_users(self.role_users(role), role_xmlid)

    def role_users(self, role):
        """The users of whoever holds `role` (an ems.role, possibly empty)."""
        if not role:
            return self.env['res.users']
        return self.env['hr.employee'].sudo().browse(role.sudo().employee_ids.ids).exists().user_id

    @api.private
    def secretariat_task_users(self):
        """The whole secretariat, for a task that is its. The EMS administrator is left out: it
        implies every group, so a group alone would hand it every task of every kind - the very
        reason Task Assignment stopped deriving its recipients from groups."""
        users = self.env.ref('ems.group_secretary').sudo().users
        administrators = self.env.ref('ems.group_academic_admin', raise_if_not_found=False)
        if administrators:
            users -= administrators.sudo().users
        return self.task_users(users, 'ems.group_secretary')

    # The current user is admin.
    def get_user_is_admin(self):
        """The academic administrator only: the one with rights on EMS's records. For a check
        above the whole hierarchy, use get_user_is_top_admin()."""
        return self.env.user.has_group('ems.group_academic_admin')

    def get_user_is_top_admin(self):
        """The administrator at the top of the permission pyramid, above Direction: the system's
        (base.group_system) or the academic one. Whatever a permission check resolves from the
        hierarchy, they can do it too (CLAUDE.md, "The administrator is always at the top")."""
        return self.env.su or self.env.user._ems_is_top_admin()

    # The current user is secretary.
    def get_user_is_secretary(self):
        return self.env.user.has_group('ems.group_secretary')

    # The current user may add, change or remove a student's enrollments (issue #534): academic
    # admin and the secretary's office only - a tutor only customizes which sessions are attended.
    def get_user_can_edit_enrollments(self):
        # Unbound-safe: view_read_only_for_non_enrollment_editors() calls it from other models.
        return EmsBase.get_user_is_admin(self) or EmsBase.get_user_is_secretary(self)

    # Turns a get_view() result for one of `view_xmlids` into a read-only screen (no New, or
    # whatever `operations` lists) for whoever may not edit enrollments: the Heads of Studies only
    # read Academic management > Enrollment (issue #654), though their ACL allows more elsewhere.
    # Per user, like Odoo's own _postprocess_access_rights(): the cached view is shared by every
    # group, and an inherited view can't carry groups. Called unbound from res.partner and
    # sale.order.
    def view_read_only_for_non_enrollment_editors(self, result, view_xmlids, operations=('create',)):
        if EmsBase.get_user_can_edit_enrollments(self):
            return result
        return EmsBase.view_without_operations(self, result, view_xmlids, operations)

    # The get_view() result for one of `view_xmlids` without `operations` (create, edit, delete):
    # for a user whose ACL allows them but whom record-level checks would refuse anyway. Called
    # unbound by the wrappers above and by models that don't inherit ems.base.
    def view_without_operations(self, result, view_xmlids, operations):
        view_ids = {self.env['ir.model.data']._xmlid_to_res_id(xmlid, raise_if_not_found=False)
                    for xmlid in view_xmlids}
        if result['id'] not in view_ids:
            return result
        node = etree.fromstring(result['arch'])
        for operation in operations:
            node.set(operation, '0')
        return dict(result, arch=etree.tostring(node, encoding='unicode'))

    # The current user is Head of Studies, Deputy Head of Studies or Director - all three
    # share the single ems.group_head_of_studies group (Director implies it).
    def get_user_is_head_of_studies(self):
        return self.env.user.has_group('ems.group_head_of_studies')

    # The current user signs changes to a closed academic history (ems.student.year_record): grade
    # reviews (issue #493) and records from another centre (issue #585).
    def get_user_can_edit_history(self):
        return self.get_user_is_secretary() or self.get_user_is_admin() \
            or self.get_user_is_head_of_studies()

    # Why an academic certificate read from a PDF cannot be told to be `student`'s, if it cannot:
    # its identifier (IDALU) was not read, the student has none to check it against, or they
    # differ. Shared by every certificate reader (Esfera, issue #585; previous curricula, #672). A
    # document that names the student by their DNI/NIE instead of the IDALU (the grades certificate
    # of a previous curriculum, issue #732) is checked against their Document ID the same way.
    def get_certificate_student_problem(self, student, identifier, name, document_id=False):
        if document_id and not identifier:
            return self._get_certificate_document_id_problem(student, document_id, name)
        own = student.student_id
        if not identifier:
            return _("The student identifier could not be read from the certificate, so it cannot "
                     "be checked against the student's IDALU.")
        if not own:
            return _("%(student)s has no Student ID (IDALU) to check the certificate's (%(identifier)s) "
                     "against: fill it in first.", student=student.display_name, identifier=identifier)
        if identifier != own:
            return _("The certificate belongs to %(name)s (%(identifier)s), not to this "
                     "student (%(own)s).", name=name, identifier=identifier, own=own)
        return False

    def _get_certificate_document_id_problem(self, student, document_id, name):
        def normalized(value):
            return re.sub(r'[\s.-]', '', value or '').upper()
        # An older certificate may name the student by the NIE they had before their DNI (issue #1005).
        known = {normalized(student.document_id), normalized(student.previous_document_id)} - {''}
        if not known:
            return _("%(student)s has no Document ID (DNI/NIE) to check the certificate's (%(document)s) "
                     "against: fill it in first.", student=student.display_name, document=document_id)
        if normalized(document_id) not in known:
            own = student.document_id or student.previous_document_id
            return _("The certificate belongs to %(name)s (%(identifier)s), not to this "
                     "student (%(own)s).", name=name, identifier=document_id, own=own)
        return False

    # The current user works with every student (secretary's office, academic administration,
    # Head of Studies/Deputy/Director); anyone else who reaches students - a tutor - only with the
    # ones of the groups they tutor. Called unbound (base.EmsBase.get_user_sees_every_student(self))
    # from models that don't inherit ems.base.
    def get_user_sees_every_student(self):
        user = self.env.user
        return any(user.has_group(xmlid) for xmlid in (
            'ems.group_academic_admin', 'ems.group_secretary', 'ems.group_head_of_studies'))

    # The current user acts as tutor of some group: its tutor, or a chief above the tutor (issue #483).
    def get_user_is_tutor(self):
        return bool(self.env['hr.employee'].sudo().search_count([
            ('tutorship_ids', '!=', False), ('tutor_scope_user_ids', '=', self.env.uid)], limit=1))

    # The current user acts as tutor of `tutor`'s tutees: `tutor` themselves, or a Head of
    # Studies/Director above them (hr.employee.tutor_scope_user_ids, issue #483). Called unbound
    # (base.EmsBase.user_acts_as_tutor(self, tutor)) from models that don't inherit ems.base.
    def user_acts_as_tutor(self, tutor):
        return bool(tutor) and self.env.user in tutor.sudo().tutor_scope_user_ids

    # The current user is the tutor of the current model's instance.
    def get_user_is_tutor_of_self(self):
        if 'tutor_id' in self.env[self._name]._fields:
            return EmsBase.user_acts_as_tutor(self, self.tutor_id)

    # The web client offers Archive/Unarchive (cog menu, form and list) whenever the model's
    # `active` field isn't readonly - it never checks whether the user may write the record. A
    # teacher's write access to a model comes from ems.group_teacher, whose record rules narrow it
    # to a tutor's own students/families (and archiving a student is a withdrawal, which only the
    # secretary, the Head of Studies or an admin may register), so a plain teacher got the entry
    # only to hit an error.
    # Called from a model's fields_get() override, unbound
    # (base.EmsBase.fields_get_active_readonly_for_teachers(self, res)), since res.partner,
    # hr.employee and the catalog models of ems.in_use_guard.mixin don't inherit ems.base.
    def fields_get_active_readonly_for_teachers(self, res):
        if 'readonly' in res.get('active', {}) and not EmsBase.user_can_archive(self):
            res['active']['readonly'] = True
        return res

    # The current user holds write access to the current model through some group other than
    # ems.group_teacher (or through an ACL granted to everyone).
    def user_can_archive(self):
        accesses = self.env['ir.model.access'].sudo().search([
            ('model_id.model', '=', self._name), ('perm_write', '=', True)])
        if any(not access.group_id for access in accesses):
            return True
        writers = accesses.group_id - self.env.ref('ems.group_teacher')
        return bool(writers & self.env.user.groups_id)

    # Returns a hashcode which is persistent between execution (not like the Python's native one).
    def persistent_hash(self, data):
        data_bytes = str(data).encode('utf-8')
        digest = hashlib.sha256(data_bytes)
        return digest.hexdigest()

    # Safe <ul><li>...</li></ul> from plain strings - each item is HTML-escaped by
    # Markup(...).format(). Markup('').join(...) (not plain str.join) keeps the Markup type
    # through the join, or the outer format() below would re-escape the already-escaped
    # fragments and show literal &lt;li&gt; tags instead of a real list - the same subtle
    # gotcha independently found and fixed in every wizard that builds this kind of HTML.
    def build_html_list(self, items):
        if not items:
            return Markup("")
        return Markup("<ul>{}</ul>").format(
            Markup("").join(Markup("<li>{}</li>").format(item) for item in items)
        )

    # Shared body for an "already in use, exclude from picker" Many2many compute: `False`
    # unless `condition(record)` is truthy, in which case `record.mapped(mapped_path)`. The
    # field's own @api.depends stays on the caller's concrete compute method - only the body
    # is shared, since Odoo requires the decorator on the actual method that owns the field.
    def compute_exclusion_ids(self, field_name, condition, mapped_path):
        for record in self:
            record[field_name] = False
            if condition(record):
                record[field_name] = record.mapped(mapped_path)

    # To send a notification (won't be sent till a BBDD commit)
    def notify(self, title, message, notification_type, sticky=False):
        # notification_type: success; warning; danger; info
        # NOTE: uses _bus_send (user channel) instead of bus.bus._sendone (partner channel) — the partner
        # channel is not reliably subscribed in Odoo v18 multi-worker production environments.
        self.env.user._bus_send("simple_notification", {
            "title": title,
            "message": message,
            "type": notification_type,
            "sticky": sticky
        })

    # Writes a regular log message in the chatter. 
    def ems_elide(self, text):
        """Catalan elision of "de" before a vowel or an h in a text built with a name ("revisar l'esmena
        de Anna" -> "d'Anna"), only when `self.env` is in Catalan; not before a semivowel i/u ("de
        Iolanda", "de Huelva")."""
        if not (self.env.lang or '').startswith('ca'):
            return text
        return re.sub(r"\b([Dd])e (?![IiUu][aeiouàèéíòóú]|[Hh][iu][aeiou])(?=[aeiouàèéíïòóúüh])", r"\1'", text,
                      flags=re.IGNORECASE)

    def chatter(self, message):
        self.message_post(
            body = message,
            message_type = 'notification',
            subtype_xmlid='mail.mt_note'
        )

    # Writes an exception (using a red warning block) in the chatter.
    def chatter_exception(self, exception):
        # NOTE: exception/traceback text is untrusted (an exception message can echo raw
        # user/DB-derived content, e.g. an uploaded file's cell value in a ValidationError) -
        # Markup(...).format() auto-escapes plain-str args, unlike a plain f-string, which
        # would have inserted it into the HTML unescaped.
        self.chatter(
            Markup(
                """
                <div class="alert alert-danger mb-0" role="alert">
                    <h5 class="alert-heading mb-1">
                        <i class="fa fa-exclamation-triangle me-1"></i>
                        {}
                    </h5>
                    <p class="mb-2">{}</p>
                    <hr class="mt-1 mb-2">

                    <details>
                        <summary class="text-muted fw-bold" style="cursor: pointer;">
                            <i class="fa fa-bug me-1"></i> {}
                        </summary>

                        <pre class="mt-2 p-2 bg-light border text-dark rounded" style="font-size: 0.85em; white-space: pre-wrap; max-height: 250px; overflow-y: auto;">{}</pre>
                    </details>
                </div>
                """
            ).format(
                _("An error occurred during the process"),
                str(exception),
                _("See technical details (Exception)"),
                traceback.format_exc(),
            )
        )