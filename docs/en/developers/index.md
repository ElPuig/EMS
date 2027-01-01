# EMS — Developer Documentation

Technical reference for developers working on the EMS module.

---

## Curriculum

| Model | Description |
|-------|-------------|
| [ems.level](curriculum/level.md) | Study levels (top of the curriculum hierarchy) |
| [ems.study](curriculum/study.md) | Study programmes under a level: subjects, curriculum documents, the `uses_enrollment_flow` derived flag |
| [ems.subject](curriculum/subject.md) | Subjects: the most widely referenced curriculum node, and the automatic `product.product` sync on create/write |
| [ems.outcome](curriculum/outcome.md) | Learning outcomes nested in a subject's form — no menu of its own; the `subject_id` dangling-compute bug fix |
| [ems.criteria](curriculum/criteria.md) | Evaluation criteria nested two levels deep (subject → outcome popup → criteria popup); the identical dangling-compute bug fix on `outcome_id` |
| [ems.content](curriculum/content.md) | Content items with a real self-referencing "Composite" hierarchy; fixes a view-context bug where adding a nested child silently created a sibling instead |

---

## Settings

| Model | Description |
|-------|-------------|
| [ems.course](settings/course.md) | Academic year windows; known limitation — no course-management UI exists yet (only the "Current course" selector), see the doc for the unbuilt "Setup next course" TODO |
| [res.company (EMS extension)](settings/company.md) | Every centre-wide config field EMS adds, grouped by area with cross-links to their owning feature docs; the Fernet-encrypted credential pattern (`limesurvey_pwd`, `google_ws_sa_json`) and a real `NameError` bug fixed in its inverse method |
| [res.config.settings (EMS extension)](settings/settings.md) | The related-field proxy that makes every `res.company` field above editable from Settings; `set_values()`'s EMS auto-checkout cron activation |

---

## Facilities

| Model | Description |
|-------|-------------|
| [ems.space_type](facilities/space_type.md) | Kinds of physical space (classroom, lab...); removed a stale TODO comment about a config page that already existed |
| [ems.space](facilities/space.md) | Physical spaces, widely referenced by scheduling/attendance/documentation models |
| [ems.space_reservation](facilities/space_reservation.md) | Space reservations: what holds a space (schedule blocks, reservations, meetings) and the single availability check |

---

## Equipment

| Topic | Description |
|-------|-------------|
| [Equipment inventory](equipment/equipment.md) | `ems.equipment` and why it is not `maintenance`: identifiers and label formats, retirement, VPN ranges, counts of a place, the scanner widget |
| [Reception of equipment](equipment/equipment_delivery.md) | `ems.equipment.delivery`: delivery notes, registering each laptop by reading its label (or a photo of it), what counts as documented for the insurance company and the ZIP for a claim |
| [Equipment loans](equipment/equipment_loan.md) | `ems.equipment.loan`: the circuit, who accepts it (an EMS authorization for students, in EMS for staff), who sees it, leaving, coming of age and theft |
| [File for Ansible](equipment/ansible_file.md) | The CSV from which Ansible prepares the assigned laptops: columns, which user is created and which one removed |
| [File for Kea](equipment/kea_file.md) | The address reservations for the DHCP server: format, and which laptops lack theirs |
| [Laptop password](equipment/laptop_password.md) | How it is encrypted, who sees it and how it is written down, changing it and the page on the portal |
| [INDIC and GLPI](equipment/external_inventories.md) | What the other two inventories say: reading their files without keeping personal data, the SQL view of warnings and what each one means |

---

## Contacts

| Model | Description |
|-------|-------------|
| [ems.group](contacts/group.md) | The core class-group model — one of the most widely-referenced in EMS; `group_type` switching, the tutor-role sync bug fix, the side-effecting `enrollment_view_ids` compute |
| [Group schedule (read-only aggregation)](contacts/group_schedule.md) | The group form's "Schedule" tab: aggregating teachers' `resource.calendar.attendance` rows by `group_ids`, deriving the break period from the level's schedule framework, the "Subject → Teacher(s)" co-teaching summary, and the PDF export |
| [Expected withdrawal](contacts/withdrawal_expected.md) | The tutor marks a student whose withdrawal is being processed: roll-calls create their line already removed ("not required to attend", with the reason), the form shows a ribbon and the schedule dashed classes; reverting turns those sessions into absences without notifying the family |
| [Student schedule (read-only aggregation)](contacts/student_schedule.md) | The student form's own "Schedule" tab: the same read-only mechanism as the group's, reused via the shared `readonly_schedule_grid` widget, but scoped per `(subject_id, group_id)` enrollment pair instead of a whole group — and the overlap-aware column-split layout that scoping makes necessary |
| [ems.contact.data.request](contacts/contact_data_request.md) | Contact data update requests: sending them from the backend (individually or by group, study or level), the portal page students and families answer on, family-contact recognition and linking, and the review/approval flow that applies the staged changes |
| [Portal: one child at a time](contacts/portal_selected_student.md) | A family with several children sees on every portal page only the child selected in the header; what may still read every child, and the `?ems_student=` links in emails |
| [Portal: header menu](contacts/portal_menu.md) | The portal header: daily entries in the open, the rest grouped by topic, only what applies to the user and the selected child; desktop and mobile |
| [Portal profile](contacts/portal_profile.md) | The read-only `/my/account` page for students and families: school data, own contact details, the review status and the family contacts |
| [Students coming of age](contacts/coming_of_age.md) | The daily check for students turning 18 and the hook every feature plugs into that day (Google Workspace OU move), versus the live `is_adult` checks that need nothing |

---

## Employees

| Topic | Description |
|-------|-------------|
| [hr.employee (EMS extension)](employees/employee.md) | Map of the whole model — cross-links every already-documented area (roles, schedule, photo, Google Workspace) plus a real `compute_sudo` bug fix on `read_only`, new `get_report_role_lines()` branch coverage, and a flagged `ems.group.create()` gap |
| [Academic role hierarchy](employees/role_hierarchy.md) | Teacher → Tutor → Department Chief → Head of Studies → Director → Administrator group chain and how roles sync to `res.users.groups_id` |
| [Department Chief / Seminar Chief / Head of Studies / Director cascade](employees/department.md) | `hr.department.manager_id`/`seminar_chief_id`/`is_top_level`/`top_level_role` (Head of Studies/Deputy/Secretary) plus `res.company.director_id` driving `hr.employee.parent_id` (between departments and up to the Director) and the `role_dchieff`/`role_seminar`/`role_hos`/`role_dhos`/`role_secretary`/`role_director` roles automatically |
| [hr.job (EMS extension)](employees/job.md) | Two fields only (`employee_type`, `group_id`) — the security-group auto-grant is consumed and already tested from `hr.employee`'s side |
| [ems.workgroup](employees/workgroup.md) | Simple free-form employee grouping (project teams, committees) — no business logic |
| [ems.teaching](employees/teaching.md) | Ternary teacher/group/subject relation, derived from and kept in sync with the schedule via `_sync_from_schedule()` |
| [ems.non_teaching_type](employees/non_teaching_type.md) | Catalogue of non-subject schedule period types (breaks, guard duties); note the admin group is `group_department_chief`, not the usual `group_academic_admin` |
| [Employee attendance: access, list and archiving](employees/employee_attendance.md) | Who sees and corrects whose `hr.attendance` (own, chain of command, branch, centre-wide), the optional "Heads of Studies see everybody's" setting, the flat/grouped list per role and the archiving of a past course's records |
| [hr.attendance auto-checkout (EMS extension)](employees/attendance_autocheckout.md) | Closing stale open attendances on check-in, and the EMS nightly cron mode using the employee's real schedule instead of fixed hours |
| [res.users (EMS extension)](employees/user.md) | `_sync_ems_implied_groups()` — compensates for Odoo's own implied-group grants being permanent/never auto-revoked |
| [ems.tracking](employees/tracking.md) | Free-form student follow-up notes; flags a possible access-scope mismatch (teachers described as able to "add" notes but only granted read access) |
| [Teacher working schedules & schedule frameworks](employees/working_schedule.md) | The "Schedule" tab widget, schedule frameworks, the empty-slot rule, employee lifecycle hooks, the XML import wizard |
| [Google Workspace staff integration & EMS user auto-creation](employees/google_workspace_staff.md) | Corporate Google account creation (Directory API), automatic `res.users` with OAuth pre-link, lifecycle sync (archive ↔ suspend), required-fields chain |
| [Staff Google groups](employees/google_workspace_groups.md) | Catalog of Google groups, department membership rules, removal on suspension, non-production safeguards |
| [Profile picture disable switch](employees/photo_visibility.md) | The `res.users.image_disabled` toggle, keeping `hr.employee`/`res.users` photos in sync, and the `write_photo()` mimetype-safety helper |

---

## Attendance

| Model | Description |
|-------|-------------|
| [ems.attendance_template](attendance/attendance_template.md) | Who teaches what, where and for whom: schedule sync/reconciliation from the "Schedule" tab and the XML importer, co-teaching, external-conflict detection |
| [ems.student_phone_check](attendance/student_phone_check.md) | The day's "phone stored / not stored" mark of each student, set from the roll-call screen: checks, the issue it creates through the attendance-issue pipeline, access control, efficiency |
| [ems.attendance_status](attendance/attendance_status.md) | Archivable model replacing the old hardcoded status enum; `status_id` field rename across the session line, justification, issue-notification and reporting code; the "Issue" status retirement now that `ems.strike` covers it |
| [Guard Duty Schedule Board](attendance/guard_duty_board.md) | Read-only, centre-wide view of every teacher's occupied time blocks per weekday, with guard-duty teachers highlighted separately; extends `ems.course`, `ems.non_teaching_type.is_guard` |

---

## Coexistence

| Model | Description |
|-------|-------------|
| [ems.strike](coexistence/strike.md) | Disciplinary notices issued from the roll-call view: recipient/authorization rules, HoS/DHoS-branch escalation matching, access control |

---

## Meetings

| Model | Description |
|-------|-------------|
| [ems.meeting.presence](meetings/meeting_presence.md) | Meeting attendance confirmed with the NFC tag at a public token-protected kiosk: convened list by scope, scan outcomes, closing, access control, and how it joins the quality work's minutes |

---

## Erasmus+

| Model | Description |
|-------|-------------|
| [Erasmus+ calls and applications](erasmus/erasmus.md) | `ems.erasmus.call` (+ modalities, requested documents) and `ems.erasmus.application` (+ document lines): who can apply (modality levels), call and application states, document versions and review, admission checks (requirements, and conduct warnings this course checked automatically), the `/my/erasmus` portal and access control; phase 2: the scoring of art. 12 (record average and conduct warnings frozen at closing, manual criteria), `ems.erasmus.interview` with two evaluators and the per-modality ranking; phase 3: resolutions, claims, place offers and the participants spreadsheet; phase 4: the staff call (`audience`), its panel and `ems.erasmus.plan_rating`, the staff criteria of art. 11 and one ranking per call |

## Quality

| Model | Description |
|-------|-------------|
| [Quality management](quality/quality_overview.md) | `ems.quality.*`: the process map, procedures and controlled documents with their Drive links, agreements and improvement actions with their follow-up, numbering, states and access control |

---

## Certificates

| Model | Description |
|-------|-------------|
| [ems.certificate](certificates/certificate.md) | Certificate requests (the FCT certificate first): types with an approval circuit configured by the administrator (positions that complete, issue and approve), portal requests and the token link for former students, the numbered PDF with EMS stamps and the agreement appended, and the collaborating companies |

---

## Enrollment

| Model | Description |
|-------|-------------|
| [ems.enrollment_proposal_wizard](enrollment/enrollment_proposal_wizard.md) | Bulk draft enrollments from a student selection, and the secretary-only `allow_other_study` flag that enrolls a current student into a different study |
| [ems.enrollment_close_wizard](enrollment/close_unconfirmed_wizard.md) | Close the enrollments nobody confirmed: delete applicants who were never students, send ex-students back to alumni/withdrawal, withdraw students without a group, cancel the rest |
| [Enrollment benefits](enrollment/enrollment_benefits.md) | Fee bonifications/exemptions: draft-order recompute, freeze after confirmation and the secretary re-apply action that regenerates the invoice |
| [AMPA membership](enrollment/ampa.md) | Who is an AMPA member (paid AMPA fee on the running course, or a member sibling) and how tutors and the chiefs above them see and filter it |

---

## Settings

| Model | Description |
|-------|-------------|
| [ems.course_transition_wizard](settings/course_transition_wizard.md) | End-of-year transition: study-scoped preview and apply, graduates archived as alumni, bulk placement from the destination enrollments and conditional course flip |

---

## Shared

| Topic | Description |
|-------|-------------|
| [Free-pick color widget](shared/color_widget.md) | `widget="color"` + the `ems_color_swatch` styling, the `role_color_tags` badge widget, and `ems.hex_color_mixin` — used by `ems.role`, `ems.attendance_template`, and `hr.department`'s `custom_color` |
| [Custom style sheet](shared/custom_style.md) | The CSS sheet set in the settings, and `--ems-chart-color-N`, the graph views' colours |
| [A record's own files](shared/attachments.md) | `ems.attachment_mixin` + the `ems_attachments` widget: direct upload, preview/download/delete, files tied to their record and deleted when removed - used by `ems.attendance_justification` and `ems.study` |
| [Form "Actions" dropdown](shared/actions_dropdown.md) | One header button listing a form's actions on its record, each entry keeping its own `invisible=`/`groups=`/`confirm=` - used instead of loose header buttons or the cog menu on the contact form |
| [Archive instead of delete](shared/in_use_guard.md) | `ems.in_use_guard.mixin`: a record can only be deleted while nothing points at it; the academic catalog is archived instead (issue #52) |
| [Own records first in dropdowns](shared/mine_first_mixin.md) | `ems.mine_first_mixin`: departments, workgroups and groups offer the user's own first; departments shown in the reader's language |
| [Upgrades reload every module](shared/upgrades.md) | `-u all` on every upgrade and deploy, and what EMS sets again after native data reloads (issue #902) |
| [Backups in Drive](shared/backup_drive.md) | The Drive side of the backups: upload, list, stream, bin and the connection test (issues #962, #1050) |
| [Database backups](settings/db_backup.md) | Administrator-only encrypted backups (zip or pg_dump) kept on the server or in Drive, with an outbox for a Drive that does not answer, rotation, the deploy's own backup through the same system, `scripts/restore_backup.sh`, and the anonymisation of a restored database by `devel.sh` |
| [Task assignment](shared/task_assignment.md) | `mail.activity.type`'s `ems_task_assignment`/`ems_assignee_ids` — an explicit, config-driven recipient list decoupled from security groups |
| [Daily summary](shared/daily_summary.md) | One message per person at the moment chosen in their profile: pending tasks, a tutor's attendance issues and queued informative notices (`ems.info_notice`); by email or in the EMS inbox |
| [Chatter conversations and their answers by email](shared/chatter_email_answers.md) | Who follows a contact (nobody for creating it), how an emailed answer is filed on the chatter (answers address, incoming mail server), and why a development machine reads no mailbox |
| [Who receives the answer to an EMS email](shared/mail_reply_to.md) | The `Reply-To` of each kind of email: direct notices (`message_notify`) answered to whoever caused them, templates, and chatter messages |
| [EMS email layout](shared/mail_layout.md) | The card every EMS email is wrapped in (issue #775): one family per area (header, unit, button, reply note), and how templates, staff notices and chatter conversations get theirs |
| [`ems.base`](shared/base.md) | Chatter/notification helpers (`notify`, `chatter`, `chatter_exception`), permission checks (`get_user_is_admin`/`_tutor`), `persistent_hash` — the foundational mixin inherited by most business models |
| [`ems.datetime_utils`](shared/datetime_utils.md) | Timezone-aware ↔ naive-UTC ↔ float-hour conversions shared by every attendance/schedule model |
| [Dates, times and timezones](shared/timezones.md) | The one-timezone policy (always the company's): server-side helpers, the web client's company-timezone service and `serverNow()`, and the record-level `tz` alignment |
| [`ems.multithreading`](shared/multithreading.md) | The `run_in_thread()` setup/compute/store/callback engine behind the LimeSurvey integration's long-running actions |
| [`ems.schedule_report_mixin`](shared/schedule_report_mixin.md) | The shared weekly-schedule aggregation-to-report pipeline (report-line building, break derivation, colour/time-label helpers) behind both the group's and the student's own read-only Schedule tab |
| [`google.workspace.mixin`](shared/google_workspace_mixin.md) | The Directory API client, password policy, and text/phone normalization shared by the staff and student Google Workspace integrations |
| [User menu "Documentation" entry](shared/user_menu_documentation.md) | Points the avatar dropdown's native "Documentation" entry at EMS's own user manuals, in the user's language, instead of Odoo's developer docs |
| [Shared test utilities](shared/testing.md) | `tests/common.py`: `create_level_study(_group)`, `mock_outgoing_email`, `make_synchronous_run_in_thread` — fixture/mock boilerplate extracted after it was found duplicated across dozens of test files |

---

## Tooling

| Topic | Description |
|-------|-------------|
| [AI agent test notifications when running inside a container](tooling/ai_agent_test_notifications.md) | Why push/desktop notifications from an AI coding agent don't reach you inside an LXC/Incus/Docker container reached via an editor extension, and how to bridge them with a host-side file-drop watcher + a Claude Code hook |
| [Spelling and grammar check (LanguageTool)](tooling/languagetool.md) | How Catalan and Spanish manuals and translations are checked with LanguageTool: the script, personal credentials, the editing hook and the release close review |

---

More information about the project on the [GitHub repository](https://github.com/ElPuig/EMS).
