# Fixes

## Erasmus+ interview schedule keeps the order of the list:

- The "Schedule interviews" wizard gave the slots in the applications' own order (latest submitted first) instead of the order of its list, so a planned timetable (each student at a chosen time) could not be loaded: the list was a many2many, which reads back in the comodel's `_order` once the dialog is saved. It is now a list of rows (`ems.erasmus.interview.schedule.line`) with a drag handle, and the slots follow it.
- The wizard's confirm button read "Horari"/"Horario" (timetable) in Catalan and Spanish, because it shared the generic "Schedule" label; it now reads "Programa les entrevistes"/"Programar las entrevistas".
- Manuals: how to reorder the list, and to run the wizard once per block (day, place and pair of evaluators), with a screenshot of the wizard.
