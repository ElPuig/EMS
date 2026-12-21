# What's new

## Meeting kiosk can open before the official start (#1058):

- On the meetings page, whoever runs a meeting (convener, managers, chiefs above the convener, Director) passes their tag: with a single meeting today it is picked straight away, with several the list shows as before.
- If the meeting's kiosk is not taking tags yet, the page asks whether to start attendance right now or X minutes before the official start (1 to 60, 15 offered), showing the time it will open at; "OK" confirms. If that time has already passed, it opens at once. Passing the tag again before it opens shows the question again with the minutes chosen, so the choice can be changed. A meeting already open goes straight to its kiosk with no question.
- Whoever answers is marked present at that moment if they are on the convened list (not added if they are not), even when the kiosk opens later.
- The kiosk, while waiting, says the time it opens at ("Attendance opens at 16:45") instead of "not started yet", and switches on by itself at that time (it already polls every 5 s).
- The minutes are stored relative to the start (`kiosk_lead_minutes`, 0 to 60, SQL check), so moving the meeting moves the opening; "right now" is stored as `kiosk_opened_at`, cleared if the meeting is moved to another time. The form shows both and the resulting opening time; the minutes can also be set there. Nobody deciding anything keeps the opening at the official start.
- `POST /ems/meetings/start` (public, like the rest of the page): the server looks the tag up again and requires the meeting to be one that person runs, never trusting the page; minutes out of range or not an integer are refused and nothing is saved. `kiosk_opened_at` can only be written by the meetings page (superuser), not by a plain write. A chatter note says who set the opening time, in the centre's language, since the page acts as superuser.
- Motivation: at the staff meeting of 21/12 people arrived before the start and could not register until someone moved the meeting's start time by hand.
- Manuals (secretary, three languages) and the teachers' minutes manual updated, with new screenshots of the question and of the kiosk waiting; developer doc updated; translations ca/es.
