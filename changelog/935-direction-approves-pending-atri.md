# Changes:

## Direction can approve an ATRI absence the teacher has not confirmed (issue #935):
- An ATRI absence validated by its Area Manager (Head of Studies, Deputy Head of Studies or Secretary) waits for the teacher to confirm it is requested on the portal. Direction only saw it after that. It is now on Direction's own list ("Waiting For Me") from the start, with its "Pending ATRI confirmation" status, and can be approved there, from the row or from the form's Actions, after a confirmation.
- The request records that the confirmation was skipped and by whom, never that the teacher confirmed it. The teacher's task and its reminders are closed, and their daily summary tells them.
- The requests Direction sent back as not in ATRI stay out of that default list (they wait for the teacher), but can be approved too.
- Undoing such an approval returns the request to "Pending ATRI confirmation".

# Fixes:

## Direction's approval of an absence is only offered and accepted when it is possible (issue #935):
- The Director is no longer offered to approve their own absence, which ended in an access error.
- Direction's check can no longer be written on a request its Area Manager has not validated yet.
- A teacher confirming in ATRI a request that is no longer waiting for it is told so, instead of being told they have no permission.

## Spanish name of the job categories in their search view:
- Odoo's December update renamed "Jobs" to "Puestos de trabajo" in Spanish, a name EMS replaces with "Categorías profesionales" everywhere else. The search view of the job categories now has its own Catalan and Spanish entry, which also fixes the only failing check of `TestHrNamingTranslations` on databases with Spanish installed (listed in #1077).
