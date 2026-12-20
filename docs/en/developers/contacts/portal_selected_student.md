# Portal: one child at a time (selected student)

A family with several children chooses which one it is looking at in the portal header's selector.
Every portal page shows only that child's data (issue #1036). A family's portal used to mix two
siblings on the pages that read "the family's children" instead of "the selected child" (student
walkouts and Erasmus+). The rule now lives in the one helper every page reads the children from, so
a new page follows it without doing anything.

| Piece | Role |
|---|---|
| `res.partner.get_portal_students()` | The children the portal shows. On a family's own portal request, only the selected one. Anywhere else (backend, scheduled and queue jobs, another user's request), every child. **This is what pages and their helpers read.** |
| `res.partner._ems_portal_all_students()` | Every child the family may see (an adult child only with `auth_share`). Only for what concerns the family as a whole: the selector, the selection, rights and record rules. |
| `res.partner._ems_portal_viewer()` | The partner of the portal (share) user of the current HTTP request, or empty. Reads the request, like `website.get_current_website()`. |
| `res.partner._ems_portal_selected_student(students)` | `selected_student_id` when it is still one of `students`, else the first one (by id). |
| `res.partner._ems_portal_viewer_selects(student_id)` | The family browsing the portal now chooses that child (`_ems_portal_select_student`: stores `selected_student_id`, only for one of its own children). Used by `/my/select-student/<id>`, by the link parameter below and by the certificate page. |
| `res.partner._ems_portal_url(path)` | Absolute portal URL for an email about this student: `<base>/<path>?ems_student=<id>`. |
| `ir.http._frontend_pre_dispatch` (`models/contacts/portal_ir_http.py`) | On any frontend request carrying `?ems_student=<id>`, selects that child for the logged-in family. Ignored for anybody else, or for an id that is not one of its children. |

## How a page gets its children

```mermaid
flowchart TD
    A[Page or helper calls family.get_portal_students] --> B{More than one child?}
    B -- no --> C[That child]
    B -- yes --> D{The current request is this family browsing its own portal?}
    D -- no: backend, cron, queue job, another user --> E[Every child]
    D -- yes --> F[The selected child, or the first one]
```

Helpers built on it follow automatically: `_ems_walkout_family_lines()` (the walkout lines to
ratify), `_ems_erasmus_guardian_applications()`, `_ems_erasmus_guardian_mobilities()` and
`_ems_erasmus_guardian_group_participants()` (and with them `_ems_walkout_portal_visible()` and
`_ems_erasmus_portal_visible()`, so the menu entries follow the selected child too). A form posted
for a child that is no longer selected (the family switched in another tab) finds nothing to act on
and is refused, like any other record it may not reach.

### Why not a record rule

A record rule per selected child looks like the Odoo way, but it cannot do this job: portal pages
read their data with `sudo()` (portal users have no ACL on most EMS models), which skips record
rules, and Odoo caches a rule's domain per user, so a domain depending on the selection would keep
the first child after a switch. The selection is a presentation choice; the rights stay with the
rules, which cover every child.

## What reads every child, and why

The exceptions are listed, each with its reason, in `ALL_STUDENTS_CALLERS`
(`tests/test_portal_selected_student.py`). `test_only_the_listed_callers_see_every_child` fails
when anything else in the module (Python, or an XML expression or domain) calls
`_ems_portal_all_students()`, so a new page cannot quietly read every child:

- the selection itself: `get_portal_students()`, `get_portal_student()`, `_ems_portal_select_student()`;
- rights: `_ems_portal_can_act_for()`, `_ems_can_file_requests_for()`, and the record rule
  `rule_ems_authorization_portal` (Odoo caches a rule's domain per user, so it must never depend on
  the selection);
- the backend: `_ems_portal_login_conflict()` (portal access wizard);
- `_ems_portal_siblings()`: the contact data answer offers a new family contact to the other children;
- the header's selector and the home's notice for a family with no child left to see.

## Links in emails

An email about one student links to the portal with `_ems_portal_url()`, so the family lands on that
child whatever it had selected. Every `mail.template` with a portal link uses it (walkouts,
convalidations, enrollment and authorizations, contact data, Erasmus+), as does the grades
announcement (`_ems_grades_portal_url()`). The certificate page (`/my/certificats/<id>`) selects the
certificate's student when it opens, since its link carries the record and an access token instead.

A deploy reloads only a template's English source, and the Catalan and Spanish bodies already stored
win over the `.po`: on existing databases `migrations/18.0.0.58.0/post-migrate.py` rewrites the links
in those stored bodies, keeping their wording.

## Tests

`tests/test_portal_selected_student.py`, `TestPortalSelectedStudent`: the rule under a mocked portal
request, every child outside it, rights, the record rule, who may select which child, the email link
and the callers' list. The walkout ratification tour
(`TestStudentWalkoutTour.test_family_ratifies_on_the_portal`) opens the portal through that link,
with a family of two children of which only the second joins.
