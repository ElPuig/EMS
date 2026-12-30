# EMS email layout (card)

Every email EMS sends is wrapped in one shared layout, the card designed by Luis for the Google
account emails (issue #728) and extended to everything else in issue #775:
`ems.mail_layout_card` (`views/shared/mail_layout/card.xml`). Each area has its own family, a
small template that calls the card with its labels.

```mermaid
flowchart LR
    T["mail.template\n(email_layout_xmlid)"] --> F
    N["message_notify / _ems_notify\n(staff notices)"] --> F
    C["message_post on a student's or\nfamily's chatter / enrolment"] --> F
    F["ems.mail_layout_&lt;family&gt;\narea, unit, button, reply note"] --> K["ems.mail_layout_card"]
```

## What the card shows

- A header "EMS / *area*" and the company's name, an orange top stripe; the colours are the
  company's email colours (Settings > General > Emails), so a change of house style needs no code.
- The email's own body, untouched (issue #775 changed no text: bodies keep their greeting and
  signature).
- An optional button (`button_label`, `button_url`).
- A footer with the company and the *unit*, and either "Automatic email sent from EMS · There is
  no need to reply to this message." or the family's `reply_note` when the email is meant to be
  answered. `footer_note` is an extra footer line no family sets yet, kept for the "why you
  receive this / unsubscribe" line of issue #706.

The card accepts both ways Odoo renders a layout: a template sent with `send_mail()` (the body
comes as `message.body`, with `record` and `company`) and a notification (`message_notify`,
`message_post`), which also brings `has_button_access`/`button_access`, Odoo's link to the record
for a reader who may open it.

## Families

| Family | Area | Unit | Button | Answered | Used by |
|---|---|---|---|---|---|
| `mail_layout_google` | Google accounts | School Secretariat | Open my email | no | the 10 Google account templates |
| `mail_layout_certificate` | Certificates | School Secretariat | depends on the request's state | no | the 5 certificate templates |
| `mail_layout_grades` | Grades | Head of Studies | See the grades | no | grades published, grade claim answered |
| `mail_layout_minutes` | Meetings | - | Open the minute in EMS | yes | the call, the draft, meetings held by email |
| `mail_layout_attendance` | Attendance | - | - | to the tutor (attendance issues); no (walkouts) | attendance issues and rectification (3), student walkouts (13) |
| `mail_layout_coexistence` | Coexistence | - | - | yes | strike notifications (3) and escalation |
| `mail_layout_notices` | Notices | - | - | yes | notices to groups and families |
| `mail_layout_secretariat` | Secretariat | School Secretariat | - | yes, except the enrolment | enrolment, authorizations, contact data request |
| `mail_layout_equipment` | Laptops | - | - | yes, to the centre's address | asking to accept the loan of a laptop |
| `mail_layout_convalidations` | Convalidations | - | - | yes | information request, resolution |
| `mail_layout_withdrawal` | Ex officio withdrawal | - | - | yes | the 5 emails to the family along the circuit |
| `mail_layout_erasmus` | Erasmus+ | - | - | yes | the 20 Erasmus+ templates |
| `mail_layout_staff` | Staff | - | Open in EMS (Odoo's access link; EMS's home page for the daily summary, `ems_notify_button_home`) | yes, unless a scheduled action (OdooBot) sent it | every `message_notify()`/`_ems_notify()` of EMS: daily summary, absences, guard duties, schedule changes, attendance corrections, check-in registered by someone else |
| `mail_layout_contacts` | Messages | - | Open in EMS (Odoo's access link) | yes | comments and notes on a student's or family's chatter and on their enrolment, portal messages included |

"Answered" means the email has a reply address of its own (the tutor, the teacher who notified a
strike, whoever sent it); the reply note then says where an answer goes instead of "no need to
reply".

## How each kind of email gets its family

- **Templates**: their `email_layout_xmlid`. `mail.template.send_mail()` wraps the rendered body in
  it, `email_values['body_html']` overrides included (the notices). The two ex officio withdrawal
  texts for Social Services and the Inspection have none: they are never emailed, the tutor copies
  them (`_ems_render_copy_text`).
- **Staff notices**: every EMS call to `message_notify()`, and `mail.thread._ems_notify()`, passes
  `email_layout_xmlid=STAFF_MAIL_LAYOUT` (`models/shared/mail_thread.py`), and so do the two notes
  of an attendance correction's decision.
- **Conversations with contacts**: `res.partner.message_post()` and `sale.order.message_post()`
  give a comment (or note) on a student's or family's record, or on their enrolment,
  `CONTACTS_MAIL_LAYOUT` (`res.partner._ems_contact_mail_layout`), unless the caller chose a layout
  (Odoo's quotation email, a template through the composer). Automatic notifications
  (`message_type='notification'`) keep Odoo's.

**Out of scope**: Odoo's own emails (portal invitation, password reset, quotation/invoice, "an
activity has been assigned to you", which EMS suppresses anyway with `mail_activity_quick_update`).

## Cost

One QWeb render per email, as Odoo's own layout already took. Measured on the dev database
(`odoo shell`, 200 renders, warm): `mail.mail_notification_light` 0.23 ms, `mail_layout_secretariat`
0.19 ms, `mail_layout_staff` 0.38 ms per email (it also reads OdooBot's record to decide the reply
note). Nothing is stored.

## Tests

`tests/test_mail_layout.py`: every EMS `mail.template` but the two copy texts uses an
`ems.mail_layout_*` family that exists; a template sent comes out wrapped; each family's footer
(reply note or "no need to reply"); the staff notices and the conversations with contacts are
posted with their family, a caller's own layout is kept.
