# A former student's access to their grades

A student who leaves the centre (withdrawal, expulsion or graduation) keeps consulting on the portal the
grades they were given up to that moment, and nothing else (issue #1102). The access does not expire.

| Piece | Where |
|---|---|
| Who has access and with which account | `models/contacts/former_student.py` |
| Which grades | `models/grades/year_record_evaluation.py` |
| Nothing else can be opened | `ir.http._pre_dispatch` (`models/contacts/portal_ir_http.py`), `res.users._check_credentials`, `ir.model.access._get_allowed_models` |
| The page and its PDF | `controllers/portal_former_student.py`, `views/portal/portal_former_grades.xml`, `ems.report_former_student_grades` |
| Giving or taking it away by hand | `ems.portal.access.wizard` ([portal access wizard](portal_access_wizard.md)) |

## Who

`res.partner.former_portal_access` says that a former student may consult their grades. Every exit sets
it, so whoever left before the feature doesn't have it until it is given by hand (see [Access control](#access-control)).
`_ems_has_former_access()` also asks for an ex-student contact type: on an applicant (somebody holding an
offer to come back) the mark has no effect, and it is still there if the offer is never confirmed.
Becoming a student again clears it. Only EMS's own code writes it (`write()` refuses anybody else).

```mermaid
flowchart TD
    A["Exit: withdrawal wizard, title of a student with no group,\ncourse transition, end of an Erasmus+ mobility"] --> B["_ems_close_portal_and_archive()"]
    B --> C["former_portal_access = True"]
    C --> D["_ems_revoke_student_portal()\na family that may go on consulting\nthese grades keeps its account"]
    D --> E["the contact is archived"]
    E --> F{"_ems_former_access_problems()"}
    F -- "no personal email, or not theirs alone" --> G["the exit's result says it"]
    F -- none --> H["queue job: _ems_grant_former_access()\naccount + Odoo's portal invitation"]
```

**Family.** `_ems_portal_former_students()` is the only source of a student for the page: the former
student themself or, for a family contact, its children who left, while they are minors or if they
authorized sharing (`_ems_family_may_consult()`). It is evaluated on every request with the company's
date, so it ends by itself on the 18th birthday. The authorization is the one of the course they left:
`auth_share` reads the running course, where a former student has none. It only counts if it was answered once
the student was 18: what a family answered for a minor is cancelled on the birthday while the student is at the
centre, and nobody cancels it afterwards. A family never gets a new account
from an exit: it keeps the one it has, or it is given one by hand.

**Account.** The login is the student's own email and never the corporate one, which is suspended after
the exit: `_ems_portal_login()` returns no login for a former student whose only email is the corporate
one or also a family member's (issue #833). "Sign in with Google" is unlinked on granting, and a former
student is never matched by the corporate address. Changing the email moves the access, as it does for a
student.

**The contact stays archived.** Odoo refuses to archive a contact linked to an active user, and brings the
contact back when its user is created or activated. An active former student would appear in every list,
picker and mailing of current contacts, more of them every year. So the exit follows Odoo's rule (revoke,
archive) and only afterwards activates the account, with a context flag that makes `write()` leave
`active` out. The flag is a `SERVER_FLAG`: a client can't send it.

## Only their grades

`_ems_is_former_only()` tells an account that must see nothing else: a former student, or a family all
whose children with access have left. A family with a child still at the centre keeps its portal, and
finds on the Grades page a link to the sibling who left. Such accounts carry the group
`ems.group_former_student`, which `_ems_sync_former_group()` keeps up to date on every exit, return,
granting and new family relation. With it:

- **Pages:** `ir.http._pre_dispatch` only lets through the page and its PDF, and what a visitor can open
  without signing in. Any other route behind a login, and everything under `/my`, leads to the page (or
  is refused, for a JSON call), including routes written later.
- **Data:** `_get_allowed_models()` narrows the account to the models a visitor may access, whatever the
  portal group is given.
- **External API:** the password opens no XML-RPC or JSON-RPC session.

The menu shows a single entry and no profile. The page takes an optional `student`, looked up only among
the ones the account may consult. The password is changed with "Reset password" on the sign-in page.

## Which grades

The exit deletes the student's live grade lines, and the academic history keeps one result per subject with
no trace of what had been published. So closing the course also keeps its evaluations as the portal showed
them, one `ems.student.year_record.evaluation` per subject and round:

| Field | Meaning |
|---|---|
| `session_id` | the evaluation's session: while it is not published, the row is hidden |
| `is_published` | set when a published session is deleted (the course transition deletes them all) |
| `content` | the subject's entry of `res.partner._ems_grade_rounds()`, and `frozen`, what the history said |

```mermaid
stateDiagram-v2
    [*] --> Hidden: the student leaves, evaluation not published
    [*] --> Visible: the student leaves, evaluation published
    Hidden --> Visible: published
    Visible --> Hidden: reopened
    Visible --> Kept: session deleted
    Hidden --> Never: session deleted
```

- The state is read from the session on every request, so nothing is copied when an evaluation is published
  or reopened. An evaluation never published before its session is deleted stays hidden for good.
- A subject nobody had graded when the student left is not kept: it would only say "Pending".
- A later correction of the history (grade review, convalidation, work placement) shows in the subject's last
  evaluation, and only if that one is visible.
- Subjects with no evaluation of their own (the courses of a student who continued, a convalidated module)
  show the history's result under "Course grades", unless `grades_unpublished` says their last evaluation
  was not published when the course was closed.
- A record closed before publication was recorded (`knows_publication` unset) is hidden while its course
  runs. Giving access by hand links its subjects to the sessions still there (`_ems_link_to_sessions()`).
- Records of other centres, records kept only as a document and provisional ones are never shown.

Rows are only written for a student who leaves in that course, or with something unpublished, so their
number follows the exits and not the enrolments.

**What the page shows:** the student's name and, per course, the study, the group and each published
evaluation with its modules, grades, learning outcomes and the teacher's comments. It does not show the
tutor's comment, claims, attendance, documents or personal data.

## Access control

| Role | Give or take away the access | Read `ems.student.year_record.evaluation` |
|---|---|---|
| Secretary's office | any former student | no |
| Academic administrator | any former student | read |
| Head of Studies, Deputy Head of Studies, Director | any former student | no |
| Tutor, Department Chief, Seminar Chief, teacher | no | no |
| Former student, family | no | only through the page |

A former student has no group, so no tutor either: there is nothing to resolve the hierarchy from, and that is
why the Head of Studies and the Deputy act on all of them and not on those of a branch. For a current student
they keep the tutor scope. The check is `ems.portal.access.wizard._user_can_manage()`, read by the form's button
(`can_manage_portal_access`), by the dialog of a main email change, when the wizard opens and again when it is applied.
