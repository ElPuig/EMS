# Fixes

## Agreement follow-up always announced in the agenda:

- The agenda sent with a meeting's call (and with the opening email of a meeting held by email) now lists "Seguiment dels acords" whenever the minute carries open agreements from earlier meetings, right after approving the previous minute, whatever the minute type. Before, it only did when the type included that section, so the staff meeting's call never announced it even though the meeting itself showed the follow-up block. `_ems_agenda_entries()` inserts the centre's follow-up section when the type leaves it out.

## Items to discuss can be reordered by dragging:

- The drag handle of the items to discuss showed but did nothing: the field appears twice in the minute form (a tab to prepare the meeting, a block to write it), and the web client kept the second list's order, which was not by sequence, so it disabled resequencing. Both lists now carry `default_order="sequence, id"`; the agenda below the list follows the new order at once. The same fix applies to the "Content" tab of record-type minutes (`section_value_ids`), which had the same problem.
- New backend test (a type without the follow-up section still announces it) and a browser tour, logged in as a department chief, that drags an item above another and checks the saved order.
