# Changes

## A meeting takes over its creator's own room reservation (issue #911):
- A teacher who reserved a room and then sets that same room and time as their meeting's room no longer gets "the room is not free": the minute shows a notice saying which of their reservations the meeting takes over and what stays reserved, with the box "Use my reservation".
- Ticked and saved, the meeting takes the room for the time it lasts and the reservation keeps only what lies outside it: deleted when covered entirely, shortened when it overlaps one end, split in two when the meeting is in the middle. Unticked, the save is refused as before.
- Only reservations of the minute's creator count (whoever is editing the minute, e.g. a secretary or an approver); someone else's reservation, another meeting or a weekly schedule block still refuse the room. The opposite order (meeting first, reservation afterwards) stays refused.
- Built on the same occupation check as everything else (`ems.space._get_space_busy`, whose holders now carry their reservation id): 2 queries and ~4 ms per form change warm, ~12 ms cold.
- Backend tests (whole, shortened, split, other people's, schedule block, edited by someone else) and a tour as a Department Chief; teachers' manuals (space reservation and minutes) in Catalan, Spanish and English, with a new screenshot.
