[Català](../../ca/teachers/attendance-session.md) | [Castellano](../../es/teachers/attendance-session.md) | [English](attendance-session.md)

---

# Taking Attendance: The Daily Roll-Call and Guard Mode

**Student's Attendances → Current** is where you take the roll-call for your sessions: mark each
student's status, add notes, issue a strike if needed, and — when you're covering someone else's
class — take attendance for a session that isn't yours.

**Required role:** Teacher

---

## The Three View Modes

A selector at the top of the screen switches between three modes:

- **Current session** (the default): shows only the session(s) or scheduled slot(s) whose time
  range covers *right now*. This is what you land on when you open the app.
- **Manual**: lets you pick any date (up to today — you can't take attendance for a future day)
  and browse every session or scheduled slot for that day, not just the current one. Use this to
  go back and finish a roll-call you didn't get to earlier, or to check an earlier period's
  session.
- **Guard**: shows *other teachers'* sessions and not-yet-started slots for today only — see
  "Guard Mode" below.

In **Manual** and **Guard** modes, a **group filter** appears next to the mode selector so you can
narrow the list down to one group.

---

> The day and the time this screen goes by (which slot is "current", what "today" is) are always
> the centre's, Spanish time, taken from the server: a computer with a wrong clock or timezone
> doesn't change them.

## Sessions vs. Planned Slots

The selector on the right lists what's available for the chosen date, split into two groups:

- **Sessions**: a roll-call that has already been started — select one to see and edit its
  students' statuses.
- **Planned (no session)**: a scheduled slot (from your weekly timetable) for which no session has
  been created yet. Selecting one shows a **Start session** button — click it to create the
  session and load its students. A class whose roll-call has already been taken that day only
  appears under **Sessions**, even if its timetable entry changed afterwards (e.g. its classroom).

> If more than one session or planned slot matches the current time slot, you'll see a warning
> telling you to pick one manually or switch to **Manual** mode — this can happen if your
> timetable has overlapping entries.

### A class that changed time

When an arrangement of the [guard duty board](guard-duty-schedule.md#the-email-about-an-arrangement) moves one of
your classes to another time (a swap, or a class brought forward, for example), look for it at its new
time that day: **Current session** shows it when it is due, and not at its usual time. The name of the
class carries the new time and, in brackets, the usual one: "(moved from 12:00 - 13:00)".

![A class brought forward, offered at its new time with the usual one in brackets](../../assets/teachers/passlist-03-classe-moguda.png)

- The session is saved with the time the class was held, which is what the tutor and the family see if
  there is an absence.
- The absent teacher's class that yours took the place of is not held that day, so it is not listed.
- If the arrangement is undone before the class, it is back at its usual time. A class already held
  keeps the time it was held at.
- The weekly timetable does not change: the following week the class is at its usual time again.

### Continuing a Double Period

If a subject spans two consecutive periods on the same day (e.g. two back-to-back lessons), starting
the second period's session copies each student's status from the first one automatically — a
banner tells you this happened. A student marked **Minor Delay** or **Severe Delay** in the first
period is presumed to have arrived by the second (shown as **Attended**); a **Justified Miss**
carries forward as an unconfirmed **Miss** unless their justification's own date actually covers
the second period too. You can freely change any of the copied statuses.

The copy also happens when the teachers change from one period to the next, as long as it is the same
subject and you teach both: for example, a first period you share with a colleague followed by a
second one you teach on your own.

---

## Marking Attendance

Once a session is loaded, you get one row per student with a button for each attendance status
(e.g. **Attended**, **Minor Delay**, **Severe Delay**, **Miss**, **Justified Miss** — the exact set
and their colours are configured by the administration, see the
[Administrator's manual](../admin/attendance-status.md)). Click the button matching the student's
status for that session — it's saved immediately, no need to click a separate Save button.

- **Minor Delay** never counts as an absence and doesn't notify the family. **Severe Delay** counts
  as an absence and notifies the family, exactly like a Miss — use it for a delay serious enough to
  warrant the same treatment as a missed session.

- A shield icon next to a student's name means their absence is **already justified** (an approved
  justification or a prevision covers this session) — their status and notes are locked, since the
  justification is what decides it. The only exception: if the student came to class after
  all, you can switch the line between **Attended**, **Minor Delay**, **Severe Delay** and
  **Justified Miss**; only the ordinary **Miss** stays locked. Leaving Justified Miss asks you to
  confirm, the student's tutor is told in their daily summary, and the line shows a check mark.
  To go back, click **Justified Miss** again: the justification and its notes were never lost.
- The **Justified Miss** button can't be clicked unless the centre allows it: only the student's
  tutor justifies an absence, by registering a justification. Hover over it to see why. Mark the
  student as **Miss** and the tutor's justification will turn it into a Justified Miss.
- Use the **sort** dropdown (top-right) to reorder the list by lastname or first name, ascending or
  descending.
- The number before each student is their position in the list, in the order you have chosen. Students
  removed from the roll-call have no number, so the last one tells you how many students should be in
  class. You can also use it to pick someone at random: choose a number and look for it in the list.
- Click a student's name to open their record in a new tab; the roll-call stays open in its own.
- Hover over a student's photo to see it enlarged, with their name underneath; it closes when you
  move the mouse away. On a tablet or touch screen, tap the photo to enlarge it and tap it again to
  close it.

![Current session with the status buttons, a note, and a student with a justified absence (shield), one who is justified but came to class (check mark) and one removed from the roll-call (last row)](../../assets/teachers/passlist-01-assistencia-actual.png)

---

## Adding Notes

Click the pencil icon on a student's row to open a small notes dialog, write anything relevant for
that session, and click **Save**. A short preview of the note then shows directly in the row. This
is disabled for a justified absence, same as the status buttons.

---

## Issuing a Strike

If a student's behaviour during the session needs to be flagged, click the strike icon (⚠) on
their row — see the [Strikes manual](strike.md) for the full flow (reason, kicked-out checkbox,
what happens after you send it).

---

## Removing a Student from the Roll-Call

Sometimes a student isn't required to attend a particular session, for example an exam that only
some of the group sit. Instead of marking them as attended or absent, click the remove icon (a
person with a cross) at the end of their row and confirm (see the last row in the screenshot under "Marking Attendance"). The row stays on the list, greyed out
and with its buttons locked, and the student counts **neither as attended nor as absent**: they're
left out of the attendance reports and percentages, and the family isn't notified.

- If you had already marked them absent and the family had **not** been notified yet, the
  notification is cancelled. If it had already been sent, the family gets the usual correction
  email saying the student wasn't required to attend.
- If the subject continues in the next period (a double period), the student is also removed
  there.
- Made a mistake? Click the restore icon (a curved arrow) on the greyed-out row and the student is
  back on the roll-call with the status they had.
- A student who got a strike in that session can't be removed: they were in class.

### Students EMS takes off by itself

A student can also be already off the roll-call when you start the session, with the reason under
their name (in the "Marking attendance" screenshot, *Laia Exemple*'s row):

- **Not required to attend: expected withdrawal**: their tutor has marked that they are leaving the
  centre while the withdrawal is processed (see [A Student's Expected Withdrawal](../tutors/withdrawal-expected.md)).
- **Not required to attend: convalidation in process**: they have asked to convalidate this subject
  and chose not to attend it while it is resolved.
- **Not required to attend: student walkout**: they joined their group's student walkout of that day. If
  they are a minor and their family has not said it agrees, the label says so: the family gets the notice
  of this class, for information.

They count neither as attendance nor as an absence either. If the student turns up anyway, click the
restore icon and mark them like anyone else. If you restored them by mistake, remove them again: their
reason comes back. If the expected withdrawal is reverted, or the subject
is not convalidated, those sessions become absences. You get a notice of both in your
[daily summary](daily-summary.md).

---

## Guard Mode

Switch the mode selector to **Guard** when you're covering a class that isn't your own (a
substitution). It shows, for today only:

- Sessions other teachers have already started (excluding your own, since those already show
  under **Current**/**Manual**).
- Slots from other teachers' timetables that haven't been turned into a session yet — pick one and
  click **Start session** just like in normal mode.

![Guard mode, showing a colleague's slot not started yet](../../assets/teachers/passlist-02-mode-guarida.png)

**If the guard schedule sends you to a class** (you are its guard teacher, or the support, for that
hour), you don't need to switch modes: the class appears in **Current** at its hour, like your own,
and you start it and take the roll-call from there. Only the hours you were sent to are offered, not
the group's other lessons.

Marking statuses, adding notes and issuing strikes work exactly the same way as in your own
sessions. The **Delete session** button isn't available in Guard mode — only the teacher who
actually owns the slot (or an Administrator) can delete a guard-covered session.

In a class that is not yours you can only take the roll-call and make changes **on the same day**. If you later open,
from **Manual**, a class you covered and somebody else started, you will see it but not be able to
change it: ask its teacher or the student's tutor.

---

## Automatic Check-In

If the centre has enabled it, starting a session also checks you in automatically, as long as you
haven't checked in yet today and you are taking the roll-call **during your own working hours**.
Taking the roll-call outside them (from home, before your shift starts) records the attendance
normally but doesn't check you in. When you leave, check out at the kiosk as usual.

---

## Deleting a Session

If you started a session by mistake, select it and click **Delete session** in the header, then
confirm. This isn't available in Guard mode, and it permanently removes the session and every
status/note recorded in it — there's no undo.

---

## Reviewing Past Sessions

**Student's Attendances → History** lists every session ever taken, most recent first — by
default it shows everyone's, not just yours; use the **Show only mine** filter to narrow it down,
or the **Archived** filter to see sessions that no longer count (e.g. because the underlying
schedule was archived by a course transition). Opening a session here is read-only: you can review
who was marked with which status, any notes, and — per student — how many strikes were issued
during that session, with a button to see their full detail. You can't delete a session from here (only
the administrator can): delete your own with **Delete session** on the roll-call screen.

> If you need to change something in a past session instead of just reviewing it, go back through
> **Current** in **Manual** mode and pick that session from the selector — the History list itself
> doesn't allow edits.

Students removed from a session's roll-call also appear in the session, at the end of the list, greyed out and
struck through, with **Not required to attend** instead of a status: they count neither as attended nor as absent.

---

## For Administrators

An Administrator who isn't a teacher sees every session and slot of the day, not only their own,
and can start any slot's roll-call on behalf of its teacher: the session is recorded under that
teacher, and nobody is checked in automatically.

Otherwise it's the same screen a teacher uses — what
shapes what appears here is entirely configuration, covered in the Administrator manuals:

- [Teacher Working Schedules & Schedule Frameworks](../admin/working-schedules.md) sets up the
  schedules that generate the planned slots and sessions shown here.
- [Attendance Statuses: Managing the Passlist Options](../admin/attendance-status.md) configures
  the status buttons themselves (which ones exist, their order and colours).

---

[← Back to Teachers manuals](index.md)
