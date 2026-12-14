# Changes

## Every EMS email in the same card layout:

- Every email EMS sends now uses the card layout of the Google account emails (#728), with a header "EMS / <area>" per area: attendance issues and student walkouts, strikes, notices, the secretariat's emails (enrolment, authorizations, contact data), convalidations, ex officio withdrawals, Erasmus+ (replacing its own header, #682), certificates, grades and meetings as before.
- The notices to staff (daily summary, absences, guard duties, schedule changes, attendance corrections, check-ins registered by someone else) use a "Staff" card with an "Open in EMS" button when the reader may open the record; a message on a student's or family's chatter or enrolment (portal messages included) uses a "Messages" card.
- The footer says where an answer goes when the email is meant to be answered ("Answering this message writes to the student's tutor" / "to whoever sent it"), and "no need to reply" otherwise. It also has room for the "why you receive this" line of #706.
- No text of any email changed: the bodies keep their wording and their translations. Odoo's own emails (portal invitation, password, quotation) keep Odoo's layout.

# Internal changes

## Email layout families and their test:

- One family per area in `views/shared/mail_layout/card.xml`; templates get it through `email_layout_xmlid`, staff notices through `STAFF_MAIL_LAYOUT` passed to every `message_notify()`/`_ems_notify()`, chatter conversations through `res.partner`/`sale.order` `message_post()` (unless the caller chose a layout). `ems.mail_notification_erasmus` is removed.
- `tests/test_mail_layout.py` fails if an EMS template is left without a card family; developer doc `docs/en/developers/shared/mail_layout.md`; admin manual on the email colours.
