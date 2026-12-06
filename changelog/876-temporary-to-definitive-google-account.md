# Changes

## Google account being created (notice and automatic refresh):

- A teacher or ASP record now says that its Google account is being created, and reloads itself
  once it is ready, so the new corporate email shows up without reloading the page. A form with
  unsaved changes is never reloaded under the user's hands.

# Fixes

## Google account created but not shown in EMS (#876):

- If the creation was interrupted after Google had already created the account, EMS kept no email
  and the next attempt created a second account. It now recognises the person's own account (same
  recovery email and organizational unit) and links it: with a new password if nobody had signed
  in yet, untouched otherwise. An employee already affected only needs "Create Google account".
