# Fixes

## A minute's attendance lists follow the kiosk while the meeting is held (#1059):

- Every tag passed at a meeting's kiosk (convened or not, and the convener's own tag on the meetings page) now writes the minute's attendee and absentee lists and its absence notes at once. Before, the lists only changed with a correction by hand, when attendance was closed or when the minute was sent for approval, so at the staff meeting of 21/12 the minute showed 79 attendees while the kiosk had 104 (79 was the count at the last correction by hand).
- The minute's open form reads those three fields again every 15 seconds while the meeting is held with the NFC tag and its attendance is open, and redraws them without marking the minute as modified and without taking the cursor out of the text being written (#755). Not while the browser tab is hidden, and never in the middle of an automatic save.
- The "(justified)" note that EMS writes in the minute's absence notes is now always in the centre's language, since it can be triggered from the anonymous kiosk page in any language.
- Cost: about 10 ms and 12 queries more per tag (measured on a 124-person session); the form's reading is about 5 ms warm, 30 ms cold, every 15 seconds.
- Teachers' minutes manual (three languages) and developer doc updated; backend tests and a browser tour (department chief writing a minute while tags are passed at the kiosk).

## Meetings page in the centre language (it showed in English):

- The meetings page (`/ems/meetings`) took its language from the company's own contact (`partner_id.lang`), English on the dev database, so the whole page, the #1058 question about when to open the kiosk included, showed in English. Nobody is logged in there, so it now speaks the centre language (`ems_lang`, issue #746), like every other text EMS writes for an anonymous visitor. The kiosk itself was not affected: it keeps the language chosen for its session.
