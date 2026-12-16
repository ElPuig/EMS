# Changes

## Daily summary in the card style, overdue tasks first (#1023):
- The summary's own content now follows the style of the rest of EMS's card emails (tag, title, coloured blocks) instead of the old grey headings and its own blue "Open EMS" button.
- Overdue tasks come first, in a red block of their own, each saying its due date and how many days late it is ("due 03/12/2026, 13 days late"); the ones due today follow. The subject counts them too ("pending tasks: 8, 7 overdue").
- A link opens My Activities directly, where tasks are postponed.
- The card's single "Open in EMS" button now opens EMS: the summary is sent on the reader's own contact, so Odoo's button opened their own contact card. Done with an `ems_notify_button_url` context key read by an override of `mail.thread._notify_get_recipients_groups()`.

## Ex officio withdrawals: whose turn it is and what is overdue (#1023):
- The list opens on the new "Waiting on me" filter: the case files where the user has an open task (Odoo's `activity_user_id` search), instead of every open one.
- "In progress" covers the tutor's, Coexistence's and the Secretariat's steps, so the list's state column and a badge next to the form's status bar say whose turn it is ("In progress: Secretariat"); the status bar keeps its five states.
- The next deadline shows in red in the list and the form once it has passed, computed on the server from the company's day.
