# Changes

## Erasmus+ calls, one button to publish (issue #1047):

- A draft call had two *Publish* buttons, one in the header and one in the *Next step* box. Only the second stays.

## Erasmus+ screens on small and nearly empty pages (issue #1047):

- The six figures of a project are shown two per row on a phone, where they ran off the screen.
- *Pending* keeps its width when there is little or nothing to do.
- The columns of the individual mobilities' kanban follow the order of the process.

## Erasmus+ project archive, with every receipt (issue #1047):

- The project's ZIP now includes its expenses with their receipts (the index says which ones have none) and the invoices of its participants that do not name a project.

# Fixes

## Erasmus+ project: its grant can be entered again (issue #1047):

- Typing the grant of a project with two or more participants whose stays start the same day, or have no dates yet, gave an error and left the amount at 0.

## Erasmus+ information that was wrong or missing (issue #1047):

- An accompanying teacher saw "0 selected students" in their group mobility; they now see the same figures and steps as the leader, without the names on the reserve list.
- The warning about a staff call's dates talked about an interviews' deadline, which a staff call does not have: it now says the commission's deadline, as the form does.
- A teacher sees until what time a staff call is open, not only the day.
- The email that confirms an application no longer announces a list of documents when none was sent.
- The Secretary can correct the concept of an invoice shared by several participants; it gave an access error.

## Erasmus+ texts and automatic notes (issue #1047):

- Some automatic notes on payments and signatures came out in English; they follow the reader's language now.
- Old Catalan and Spanish texts that no longer matched their English source are updated.
- The manuals pointed to menus that no longer exist (Financial management, and the lists under Calls and Mobilities): they now say where each one is.

# Internal changes

## Preparing an Erasmus+ list is checked on the server (issue #1047):

- `action_prepare` of a resolution refuses anyone but the Erasmus team, also by RPC: the Head of Studies and the Direction could call it directly, though they never had the button.

## Erasmus+ quality tours with the new Odoo build (issue #1047):

- Two tours opened a server action by its URL, which Odoo now asks to confirm first; they open the indicators from the menu, as a user does.

## Migration (issue #1047):

- `migrations/18.0.0.58.1/pre-migrate.py` drops the old Catalan and Spanish translations of a few texts so the new ones load. Fold it into the release version's folder if that one is lower.

# Related with

- Closes #1047
