[Català](../../ca/admin/working-schedules.md) | [Castellano](../../es/admin/working-schedules.md) | [English](working-schedules.md)

---

# Teacher Working Schedules & Schedule Frameworks

Manage each teacher's weekly timetable from their own employee record, and set up the bell-schedule templates ("schedule frameworks") new teachers start from.

**Required role:** Department Chief or above (Department Chief, Head of Studies, Director, Administrator) can edit schedules and use the import wizard; every other role can only view their own schedule, read-only, but everyone can export a schedule to PDF. Someone whose only roles are Quality, Settings or Erasmus+, or who has no EMS role, doesn't have the **Schedule** tab. A Settings administrator with no other role sees teachers without their roles, tutorships and subjects.

---

## Concepts

- **Schedule framework**: a reusable weekly bell-schedule template (periods, breaks, coordination meetings) for a level of studies — e.g. one framework for ESO, one for BTX, one shared by the vocational-training levels. Frameworks never carry real subject assignments.
- **A teacher's schedule**: their own personal calendar, built from a framework and then filled in with their actual subjects/groups. It is never shared between two teachers.
- **Default schedule framework**: the one framework automatically used to start every new teacher's schedule.
- **Reinforcement group**: a class group that mixes students from different regular groups (and even different studies) for a specific reinforcement class — it has no tutor, delegate or sub-delegate, but still appears in a teacher's schedule like any other group. See "Reinforcement Groups" below.

---

## Access

- Schedule frameworks: **Configuration → Schedules → Schedule frameworks**
- Default framework setting: **Settings → Employees → "Default schedule framework"**
- A teacher's own schedule: **Employees → [open the teacher] → Schedule** tab
- Batch import from a file: **Configuration → Teachers → Working schedules** → ⚙️ (cog) menu → **Import planner data (XML)**
- Teaching hour reduction types: **Configuration → Schedules → Teaching hour reduction types**
- Assign a reduction to a teacher: **Employees → [open the teacher] → Human Resources** tab

---

## Set Up a Schedule Framework

1. Go to **Configuration → Schedules → Schedule frameworks** and create a new one (or open an existing one).
2. Set its **Name** and, if it's specific to one level of studies, its **Level**.
3. Add its weekly periods in the attendance lines below: day, start/end time, and optionally a name. Use exact times — periods don't need to be aligned to the hour (e.g. `10:25–11:25`).
4. For breaks and coordination meetings, use the **non-teaching** field on that line (e.g. `Break`, `Coordination Meeting`) instead of leaving it blank — these are real commitments every teacher following the framework will inherit.

> A framework is a template only: it never has subjects or groups assigned to its own periods.

---

## Co-teaching

If two teachers genuinely teach the same class together (same subject, same group, same room, same hour), EMS treats it as a **single** shared class rather than two independent ones: both teachers are listed as holders of that period, and there is only **one** attendance session for it — either teacher can mark it, and both see the same result.

This is detected automatically, whether the schedule was built by hand or imported:
- **Editing a schedule by hand**: if you assign a teacher to a period that exactly matches (same subject, group, room, day and time) a period already assigned to another teacher, EMS merges them into a shared period instead of raising a room-conflict error. If a teacher is later removed from that period while their co-teacher keeps it, the shared period simply reverts to being that co-teacher's own.
- **Importing schedules**: if a planner file assigns the exact same class to two teachers, importing it produces one shared period, the same as if you'd set it up by hand.

A shared period is otherwise not any different to look at: it just shows up, identically, on each holder's own **Schedule** tab.

---

## Set the Default Schedule Framework

1. Go to **Settings → Employees**.
2. Under **Default schedule framework**, pick the framework every *new* teacher should start from.
3. Save.

This field is required — the module ships with a generic default framework so it is never empty out of the box, but you should point it at the framework that matches your centre's most common level.

---

## Manage Non-teaching Types

The list of non-teaching reasons (Break, Guard, Coordination Meeting...) shown wherever a period isn't a subject is configurable, so you can add a new one yourself if your centre's external planner starts sending a code EMS doesn't recognise yet — no developer needed.

1. Go to **Configuration → Schedules → Non-teaching types**.
2. Click **New**, set a short **Code** (must match exactly what the external planner uses for that activity) and a **Name** (what teachers and reports will show).
3. Optionally mark it **Is a break** (dropped from the weekly hours summary entirely, like the patio break) or **Always a fixed-schedule commitment** (always counted in the "Other fixed-schedule hours" column, like a guard duty).
   If it is a guard duty, tick **Is guard duty** (it shows on the guard duty schedule) and, if whoever does it can be sent to cover classes and other guard duties, **Regular guard** too. Leave it unticked for a guard duty that is a fixed post, like the WC or break guard: whoever does it is never sent to cover anything, and when they are away, their guard duty is what needs covering.
   Tick **Add up its periods** for short periods that shouldn't count a whole hour each, like the break guard duty: the week's periods are added up and then rounded up to whole hours (three break guards of 25 minutes count 2 hours, not 3).
   Choose its **Schedule declaration code**: the row of the [official schedule declaration](#print-the-official-schedule-declaration)'s summary table its hours go to (leave it empty for something not declared, like the break).
4. Save. The new type is immediately available in the "non-teaching" dropdown when editing a schedule, and recognised the next time you import a planner file that uses its code.

---

## Manage Teaching Hour Reduction Types

A teaching hour reduction is an entitlement (e.g. an age-based reduction) that adds extra hours to a teacher's weekly teaching-hours total — unlike a non-teaching type, it is never scheduled as a real block on the weekly grid.

1. Go to **Configuration → Schedules → Teaching hour reduction types**.
2. Click **New**, set a **Code**, a **Name**, and the number of **Reduction hours** it grants.
3. Save.

To grant a reduction to a teacher:

1. Open the teacher's employee record and go to the **Human Resources** tab.
2. Under **Teaching hour reductions**, add one or more types — a teacher can have several at once.
3. Save. The reduction now shows up as an extra row (with its own hours) in the "Weekly teaching hours" column of that teacher's **Schedule** tab, added on top of their real teaching hours (see "View a Teacher's Schedule" below).

---

## A New Teacher's Schedule

When you create a new employee of type **Teacher**, EMS automatically:
- creates a personal working calendar for them (never shared with anyone else),
- points it at the centre's default schedule framework.

Nothing needs to be assigned yet — open their **Schedule** tab and use **Edit** to start filling in subjects, following the "Edit a Teacher's Schedule" section below. Renaming the teacher later automatically renames their calendar to match; deleting the teacher automatically deletes their personal calendar.

> **Automatic check-out on a day with no expected hours.** If a teacher checks in on a day their schedule expects nothing of them (their schedule has no time slots yet, e.g. a new teacher or a new course's schedule not filled in yet; a day they don't work; or a whole-day absence), the automatic check-out closes the attendance at the end of that day in the schedule's framework, and leaves a note on the attendance naming it. This keeps a forgotten check-out from turning their next check-in into a check-out. Make sure each teacher's schedule points at the framework that matches their real working day (e.g. the ESO framework for a morning-only teacher): with a framework that runs until the evening, the check-out would be set that late.

---

## View a Teacher's Schedule

1. Open the teacher's employee record.
2. Go to the **Schedule** tab.

Each block shows its exact start–end time, the subject/group or the non-teaching reason, and the classroom (taken from the group's own default classroom). Periods that are still unassigned simply show no block — the framework's structure (breaks, meetings) is what tells you a slot is expected there.

If a subject has a **topic** set (see "Edit a Teacher's Schedule" below), the block's label shows it right after the subject (e.g. "MP 3161 - Castellà") — this is how you tell apart the different teachers of a subject that's actually split into several distinct topics, each taught separately (e.g. a module split by language).

Below the grid, a small summary table shows the teacher's total weekly hours in two columns:
- **Weekly teaching hours**: one row per level of studies (e.g. CFGS, CFGM, ESO), one row per reinforcement group taught (these don't belong to a single level), plus any non-teaching activity not listed in the other column, plus one row per teaching hour reduction type assigned to the teacher (see "Manage Teaching Hour Reduction Types" above) — added as extra hours on top of the real teaching hours.
- **Other fixed-schedule hours**: guard duties (any day) and coordination meetings specifically on Wednesday.

The break is never counted in either column. A period that only partially overlaps an hour still counts as a full hour. Each column shows its own total, followed by the overall total (24 hours for a full-time teacher with no reduction assigned). This summary always reflects the saved schedule, so it disappears while you're editing and reappears (updated) once you save.

A block for a break the teacher hasn't explicitly set up may still show, filled in automatically from the schedule framework(s) of the level(s) the teacher actually teaches — this is a visual aid only; nothing is actually saved for it until it's added as a real card in Edit mode (see below).

Two blocks sharing the exact same time (see "Mid-Course Subject Handoff" below) show side by side instead of one hiding the other.

---

## See the Subject Assignation

**Educational Community → Configuration → Teachers → Subject assignation** shows, in a single list, which subject each teacher teaches to each group. EMS works it out from the schedules: saving or importing a schedule adds the new assignments and removes the ones no longer there.

![Subject assignation list, with no button to create or edit](../../assets/admin/working-schedules-subject-assignation.png)

That is why the list is read only, also for the Head of Studies, the Deputy Head of Studies and the Director. To change an assignment, edit the teacher's schedule (see the next section). Only the administrator can change it by hand, for an emergency: the change is lost the next time that teacher's schedule is saved.

---

## Edit a Teacher's Schedule

The weekly grid splits into 5 day columns (Monday–Friday); within each day, independent **cards** — one per real or still-unassigned period — hold everything about that block: an optional date range, its own start/end time, a subject/group or a non-teaching reason, and a classroom.

1. Open the teacher's **Schedule** tab and click **Edit**.
2. Each day's column starts pre-filled with the framework's own periods (including its breaks/meetings) as blank cards — pick a **subject** for one, or a **non-teaching** reason, from its own dropdown. To add one or more **groups**, start typing a group's name in the group field and pick it from the suggestions — each picked group shows as its own removable tag, so you can add several to the same card (click the **×** on a tag to remove it). This is how you set up a session where the same teacher runs an identical class for two (or more) groups at once, in the same room (e.g. an optional subject combining two official groups), instead of one group silently overwriting the other.
3. If the subject is actually split into several distinct topics, each taught separately (e.g. a module split by language) — see "View a Teacher's Schedule" above — type the **topic** in the card's own text field, right below the group tags. It's optional and free text: type it exactly the same way every time the same topic recurs (e.g. always "Castellà"), so the topic is correctly recognised as the same one everywhere it shows up. For attendance, each topic is a subject of its own: it gets its own roll-call, and the attendance reports list it apart as "Subject - Topic" (e.g. the Physical Education of a CFGB module). Changing a block's topic starts a new roll-call for it; the attendance already taken keeps the old topic.
4. To change a card's time: edit its start or end time field directly (moving the start keeps the card's length).
5. To set a classroom other than the group's own default: pick one from the card's own **Classroom** dropdown — leave it blank to keep using the group's default.
6. To remove a card entirely: use its own trash icon.
7. To add a card the framework didn't have (e.g. a teacher who mixes two levels' bell schedules, or the same weekday/time with two different subjects at different points in the year — see "Mid-Course Subject Handoff" below): click **+ Add** at the bottom of that day's column, set its time, and fill it in.
8. Click **Save** to apply, or **Cancel** to discard everything and leave the schedule untouched.

   ![Two cards on the same weekday, each with its own date range, time, subject, group and classroom](../../assets/admin/working-schedules-edit-cards.png)

Cards within a day are always shown sorted by start time, then end time — two cards at the exact same time sort by their own start date instead.

**Level and attention type of a tutoring card:** a card whose non-teaching type has the declaration code *Tutoring* or *Level or tutoring* (by default *Tutorship Time* and *Student support*) also shows a **Level** dropdown: pick the level whose students those hours are given to (ESO, Bachillerato...). A card of a *Level or tutoring* type also shows an **attention type** dropdown: **Support** (the default) counts its hours in that level's own row of the [schedule declaration](#print-the-official-schedule-declaration) (ESO, BAT, CFGM...), and **Tutoring** counts them in that level's tutoring row (T-ESO, T-BAT, T-FP...). A teacher with student support in two levels sets one level on each card. Leave the level blank and the declaration decides, as explained there. Importing the schedule again keeps both values on a block with the same day, hours and type.

**Changing a card's classroom (step 5) when the class is co-taught:** if the new room is free at that day/time, the change applies immediately for every teacher sharing that class — nothing else to do. If the new room is already taken by someone else at that exact time, the change is held back instead of failing outright: a yellow banner appears at the top of the teacher's own form, regardless of which tab is open ("A classroom change requested from this teacher's own schedule, but N teaching block(s) could not move to it automatically because of a room collision"), with a **Resolve pending classrooms** button. See "Resolving a Pending Classroom Conflict" in [Groups](groups.md) for how to resolve it from there — the same screen also opens from a group's own form when a group-wide classroom change hits the same kind of collision.

> Leaving a manually-added card unassigned and saving simply drops it — only real assignments are kept. If you re-open **Edit** later, the framework's own cards reappear as gaps to fill in, but a discarded manual card does not.

There is no drag-and-drop between cards or days — to move a card to a different day, remove it and add a new one there instead.

---

## Mid-Course Subject Handoff

The same weekday/time/room slot can hold two different subjects across the year — e.g. a regular module runs until February, then the end-of-course project takes over the exact same slot for the rest of the year. Set both halves up on the calendar upfront, in September, instead of having to remember to edit the schedule on the actual handoff day.

1. Open the teacher's **Schedule** tab and click **Edit**.
2. Fill in the first card as usual (subject, group, time).
3. Set its two date fields (start, then end) to the first half of the year (e.g. September to February).
4. Click **+ Add** on the same day to add a second card, and give it the exact same start/end time as the first.
5. Fill in the second card with the other subject/group, and set its own two date fields to the rest of the year (e.g. March to July).
6. Click **Save**.

   ![Both subjects showing side by side on Monday's read-only weekly grid](../../assets/admin/working-schedules-midcourse-handoff.png)

Both cards then show up side by side on the read-only weekly grid, instead of one hiding the other. Leaving a card's date fields blank means "valid all course year" — the normal, unchanged default for a card that never needs to hand off to anything else.

**Which course a class belongs to.** A class with no dates of its own is taken as taught from the first to the last day of classes (the **Course dates** setting) of the course being taught, also when you add it in the middle of the course: the teacher can take its attendance from that same day. In July and August, once classes are over, the timetables you enter are for the course that starts in September, so their classes aren't offered for roll-call until then.

---

## Import Working Schedules From a File

If your centre already exports schedules from an external planning tool (XML), use the batch importer instead of building schedules by hand — each file can already describe several teachers at once (matched by e-mail), and you can attach more than one file in the same run. There is no separate per-teacher import any more: a teacher joining mid-year gets their schedule via **New** on their own **Schedule** tab (see "Start a Teacher's Schedule From a Framework or From Another Teacher" below) or by hand, never a single-teacher file upload.

The wizard walks you through several screens, each showing its own short explanation of what it checks and what to do with it — the numbered steps below are a detailed reference, not the only place to find out what's going on.

1. Go to **Configuration → Teachers → Working schedules**.
2. Open the ⚙️ (cog) menu above the list and choose **Import planner data (XML)**.
3. On the **Welcome** screen, attach one or more XML files and choose how this import should treat each teacher's existing schedule:
   - **Combine with each teacher's existing schedule** (the default) — nothing a teacher already has is lost unless these files also describe it. Use this for a teacher shared between departments whose files are imported at different times (e.g. a reinforcement teacher, one file per department).
   - **Replace each teacher's existing schedule entirely** — these files become that teacher's complete schedule; anything they had that isn't in these files is dropped. Use this when a file is meant to be the full, authoritative description of a teacher's week.

   Either way, if these files describe the exact same day and time a teacher already had something else scheduled, the new one always wins. Uploading several files together in the same run (e.g. one per department) always combines them with each other first, regardless of which option you pick — the choice only affects what happens to a teacher's schedule from an **earlier, separate** import.

   Then click **Continue** — nothing is written yet at this point, and nothing about the files' content is checked here either.

   ![The wizard's Welcome screen with a planner file attached](../../assets/admin/working-schedules-import-01-welcome.png)
4. If the files mention any group name EMS couldn't match automatically, a **Resolve groups** screen lists each one: pick the real group from the dropdown for each row (or create one on the spot, the same way you would from any other group field), then click **Continue**. If every group was recognized automatically, you'll see a confirmation message instead of a list. **Continue** shows grayed out until every row has a group picked.

   ![The Resolve groups screen listing an unresolved group name found in the file](../../assets/admin/working-schedules-import-02-resolve-groups.png)

   This same screen also checks that every group referenced already has a classroom set — a group whose name resolved just fine but has no room of its own gets its own second list here, right below the first. Pick a classroom for each one and click **Continue**; the classroom you pick is saved on the group itself, not just for this one import, so you'll never be asked again for that group. If nothing is missing, you won't see this second list at all.

   ![The Resolve groups screen listing a group that resolved fine but still has no classroom assigned](../../assets/admin/working-schedules-import-02b-resolve-groups-classroom.png)
5. If a file names a subject that isn't actually taught in the group's own study (a wrong subject code, or a group assigned to the wrong subject), a **Resolve subjects** screen lists each mismatch, letting you correct **either side** — whichever one was actually the mistake: the **Group(s)** field starts on the file's own group(s) but can be changed (remove the wrong one, add the right one, same as any other group tag field); the **Subject** dropdown starts on the file's own subject and only lets you pick one actually taught in the group's (possibly just-corrected) study. Fixing the group alone is often enough on its own, if the file's subject was right all along. If every subject matched correctly, you'll see a confirmation message instead. **Continue** shows grayed out until every row has a valid combination.

   ![The Resolve subjects screen listing a subject/group mismatch found in the file](../../assets/admin/working-schedules-import-03-resolve-subjects.png)
6. If the files mention a teacher e-mail or not-yet-hired post code (`X1`, `X2`...) EMS couldn't match to an existing teacher, a **Resolve teachers** screen lists each one, with **New** ticked by default (assuming a genuinely never-hired teacher) — leave it ticked to create a brand-new pending-identification teacher for it at the final Import step (see "Teachers Not Yet Hired" below); for an e-mail-shaped row, the file's own e-mail is additionally kept and pre-filled as their **Work email**, editable by hand (**Assign corporate email manually** ticked) rather than auto-generated, since it hasn't been confirmed yet. If it's actually a typo/mismatch of an already-existing teacher — or a code/e-mail you recognize as the SAME real person already listed under a different row on this same screen — untick **New** and pick the real teacher from the dropdown instead (unticking is what unlocks it); picking the same teacher for two different rows resolves both to that one person, no duplicate created. If every e-mail/code was recognized, you'll see a confirmation message instead. **Continue** shows grayed out here too until every row has either a teacher picked or **New** ticked.

   ![The Resolve teachers screen with the New checkbox before the Teacher dropdown](../../assets/admin/working-schedules-import-04-resolve-teachers.png)
7. If two different teachers in the same batch end up scheduled in the same classroom at the same time — or the same real teacher (e.g. two identifiers you resolved to the same person on the previous screen) ends up double-booked at the same time in two different rooms — a **File conflicts** screen lists every colliding pair, grouped into a card per conflict type ("Co-teaching", "Join session" - the same teacher and subject with two different groups at once, e.g. two small groups joined into one class -, "Room conflict", "Same teacher, different room"), and within each card, one block per teacher+subject combination (ignoring which specific group/day/time each individual pair happens to fall on) holding every pair that shares it. Each block has its own dropdown at the top ("— apply to all —") — pick a resolution there and it's applied to every row underneath at once (you can still change any individual row by hand afterward). Each row spells out both colliding entries in full, joined by **"vs."** — reading left to right is what "Left"/"Right" mean in the resolution options below. The resolution options themselves: **"Confirm"** if they're genuinely sharing that class (only offered for "Co-teaching" and "Join session" rows); **"Reassign rooms"** for a real room clash — pick the actual room for each side, since both start pre-filled with the same colliding one; or **"Left prevails"/"Right prevails"** to simply keep one side (the one before/after "vs." on that row) and drop the other. A "Same teacher, different room" row only ever offers "Left prevails"/"Right prevails" — reassigning a room fixes nothing when the real problem is one teacher needed in two places at once. If there's nothing to resolve, you'll see a confirmation message instead. **Continue** shows grayed out until every row has an actual resolution (for "Reassign rooms", that means the two rooms must actually differ).

   ![The File conflicts screen grouped into a card, with a bulk resolution dropdown above each colliding pair](../../assets/admin/working-schedules-import-05-file-conflicts.png)
8. If any entry from the file collides with a classroom+time already actively used by someone else's existing schedule, an **Existing schedule conflicts** screen lists each one the same grouped-cards way — here each row labels its two sides **"New: ..."** (the entry from the file) and **"Old: ..."** (the already-existing session), joined by an arrow, instead of "vs.", and the room columns read **New classroom**/**Old classroom**. The resolution options follow the same wording: choosing **"New prevails"** archives the existing session (freeing the slot for the new one); choosing **"Old prevails"** drops the new entry instead, keeping the existing session untouched; **"Reassign rooms"** works as on "File conflicts" above. The existing session is only archived or moved when you click **Import**: until then, **Cancel** undoes everything. If there's nothing to resolve, you'll see a confirmation message instead.

   ![The Existing schedule conflicts screen, showing a File entry colliding with a Database session](../../assets/admin/working-schedules-import-06-existing-schedule-conflicts.png)
9. An **Overall summary** screen recaps the whole run before you commit to it: a count of every unresolved group name, teacher e-mail/code, pending teacher, and conflict resolved along the way, plus a list of every teacher this import already matched to a real, existing employee (whether recognized automatically or corrected on the "Resolve teachers" screen) — a heads-up that this import is about to update (override) their schedule/subject assignments. If none of the file's teachers already exist, you'll see a confirmation message instead of that list. Since none of the earlier steps let you go back, this is your last chance to check everything looks right before clicking Import.

   ![The Overall summary screen recapping every resolution made during the import](../../assets/admin/working-schedules-import-07-overall-summary.png)

   As soon as this screen appears, a CSV file with that same summary — one row per resolution made — downloads to your computer automatically, ready to keep as your own record of the run. Scroll to the bottom of the screen to see the download link if you want to grab it again.

   ![The download link for the summary CSV at the bottom of the Overall summary screen](../../assets/admin/working-schedules-import-07b-overall-summary-download.png)
10. Click **Import**. This is the point where everything is actually written.

> Run this during next-course preparation, once the previous course's schedules have already been archived by the "Setting Up the Next Course" wizard — running it against a course already in progress can create conflicts that then need manual resolution.

If any of the teachers found across the files already has a schedule, it's updated once you click **Import** according to whichever option you picked on the Welcome screen (combine or replace) — existing subject assignments and attendance templates stay in sync with the result either way.

---

## Teachers Not Yet Hired (Pending Identification)

New timetables sometimes arrive before every post is staffed — your planner tool names those rows with a placeholder code (`X1`, `X2`...) instead of a real teacher's e-mail. Importing such a file no longer fails on those rows:

> The same pending-identification mechanism also covers a genuine e-mail that doesn't match any existing teacher — tick **New** for that row on the **Resolve teachers** screen instead of picking one (see step 5 of "Import Working Schedules From a File" above). The only difference from a placeholder code is that the file's e-mail is kept, pre-filled as an editable **Work email** (**Assign corporate email manually** ticked), rather than generated automatically once the teacher is identified.

1. Attach the file and click through the wizard as usual (see "Import Working Schedules From a File" above) — a placeholder code isn't treated as a problem at any step.
2. Click **Import** on the final step. A new employee record is created for each not-yet-identified code, named after its code (e.g. "X1"), with **their schedule, subjects and attendance lists already set up** exactly as if they were a known teacher.
3. These records show a **"Pending identification"** badge in the Teachers list/kanban and a ribbon on their own form, so they're easy to find (use the **Pending identification** filter/group-by in the Teachers list) and easy to tell apart from a real, already-identified teacher.

These records are vacancies pending identification, the same kind a Head of Studies can also create by hand from the Teachers form (see [Creating and Editing Teachers](../head_of_studies/staff-management.md)): they get no Google account and no EMS user while they stay pending.

When the post is filled:

1. Open the pending teacher's employee record.
2. Set **Staffing type** to **Named teacher**.
3. Replace the placeholder **Name** with the real teacher's name, and fill in their **Personal email**.
4. Click **Save**.

The teacher's Google Workspace account and EMS login are created automatically in a few moments, the "Pending identification" badge disappears, and nothing about their already-imported schedule, subjects or attendance lists needs to be redone.

If the person already has a corporate account (e.g. on a different, unmerged record), set **Staffing type** to **Named teacher**, tick **Assign corporate email manually** and type that address instead: no new account is created, and **Create EMS User** in the **Actions** menu links their EMS login.

Re-importing an updated file for a post that's still unstaffed (same placeholder code) updates that same pending teacher's schedule in place, the same way re-importing an already-identified teacher's file does — it never creates a second, duplicate record for the same code.

---

## Start a Teacher's Schedule From a Framework or From Another Teacher

Use this to reset a teacher onto a different framework (e.g. they now teach a different level), or to start from a colleague's schedule:

1. Open the teacher's **Schedule** tab and click **New**.
2. Choose either a **schedule framework** (starts blank, following that framework's periods) or **another teacher** (copies their real subjects/groups).
3. Click **Load** — you'll see the loaded schedule in edit mode.
4. Adjust anything needed, then click **Save** to apply, or **Cancel** to discard and keep the teacher's previous schedule untouched.

> **New** replaces the whole schedule — nothing from before is kept unless it also appears in what you just loaded. Cancelling before Save leaves everything exactly as it was.

> **Substitutions** are registered on the substitute's own form instead (**Teaching → Substitute of**): EMS copies the schedule by itself, removes the replaced teacher from the guard duty board and gives the substitute access to their data. See [Register a Substitution](../head_of_studies/staff-management.md#register-a-substitution).

---

## Reinforcement Groups

A reinforcement group is a class **group** (the same "Groups" record a regular class group is) used for a support/reinforcement class that mixes students from different regular groups, and even different studies — e.g. a small maths reinforcement group with students pulled from three different first-year groups.

1. Go to **Configuration → Students → Groups** and create a new one.
2. Set its **Group type** to **Reinforcement**. This hides the Level/Study/Course/Acronym/Tutor/Delegate/Sub-delegate fields (a reinforcement group has none of these) and lets you type the group's **Name** directly — set it to exactly match whatever your external planner exports for this group, since the schedule importer matches by exact name.
3. Set its **Classroom**, same as any other group — it's still required for the schedule to import correctly.
4. On the **Students** tab, add the students who attend this reinforcement class, regardless of which regular group or study they belong to. This does **not** change each student's own main group.
5. Save.

Once created, a reinforcement group is used in a teacher's schedule exactly like any other group — assign it manually in the Schedule tab, or let the file importer resolve it by name.

---

## Administration and Services Staff Schedules

The administration and services staff (ASP) have their own kind of schedule: plain working hours, with a winter week and a summer week, applied on the days of the centre's **summer periods** (**Configuration → Schedules → Summer periods**). The Secretary, the Director and the administrator set them up from the **Schedule** tab of each ASP record; the full procedure is in [Administration and services staff schedules](../secretary/staff-schedules.md).

- Staff schedule templates are schedule frameworks with **Applies to** set to **Administration and services staff**, in the same **Schedule frameworks** list; instead of the **Working Hours** tab their form has a **Winter** and a **Summer** tab, each with just the day and the hours. A new one starts with the staff's standard week (37.5 hours, 8:00-15:30 Monday to Friday, the same in winter and summer), also when **Applies to** is changed on a framework being created. The list's **Teachers** and **Administration and services staff** filters separate them, and it opens filtered on what each person works with: the staff's templates for the Secretary, the teachers' frameworks for everybody else, both for the Director and the administrator. Only the Director and the administrator can change **Applies to**. The form shows only what EMS uses: flexible hours, the timezone (always the centre's) and the two-week calendar are hidden.
- Every block of a staff schedule has the non-teaching type **Working day** (code `WD`), filled in automatically. It is never offered on a teacher's schedule.
- The Department Chief, the Head of Studies and the TAC team can consult staff schedules but not change them; the Secretary can consult teachers' schedules and frameworks but not change them. Their forms open as plain reading for whoever can't save them.

---

## Print the Official Schedule Declaration

The Departament d'Educació i FP's schedule declaration ("Horari professor/a", from the *Annexos Dades anuals*) is printed by EMS ready to sign, always in Catalan, one page per teacher. Heads and Deputy Heads of Studies, the Director and the administrators can print it:

- For several teachers: in **Educational Community → Teachers**, switch to the list view, select them and choose **Print → Schedule declaration**.
- For one teacher: open their record and choose **Actions → Print schedule declaration**.

![A schedule declaration printed by EMS: the centre's and teacher's details, the weekly schedule and the summary table, with the cells that don't apply in grey](../../assets/teachers/declaracio-horaria-mostra.png)

Each page has the centre's code, name and municipality (from the company settings), the teacher's name, NIF and roles, their weekly schedule (without classrooms, to save space) and the summary table of hours. What EMS doesn't store (workplace/speciality, administrative situation, years of teaching, Catalan accreditation, place, date and signatures) is left blank, to be filled in by hand.

The groups' pages of the same form ("Horari grup d'alumnes" for ESO, Batxillerat, PFI..., and "Distribució horària dels Cicles Formatius" for the vocational cycles) are printed the same way, always in Catalan, one page per group, by the same people:

- For several groups: in **Educational Community → Groups**, switch to the list view, select them and choose **Print → Schedule declaration**.
- For one group: open it and choose **Actions → Print schedule declaration**.

Only main groups have one (their splits and optatives already appear in their schedule). The page is chosen by the group's level (its **Schedule declaration code**: CFGB, CFGM, CFGS and EFPS use the cycles' page, any other level the general one). It has the centre's data; the group's level (ESO, Batxillerat...), acronym (such as ESO1A), course, letter and tutor; its weekly schedule without classrooms and the teachers of each subject; the cycles' page also has the degree, the study's name and code, the number of students and the course's duration (the study's official **Duration (hours)**, 2000 for the vocational cycles and 600 for the specialisation course, from the Departament's curriculum; read-only on the study's form), and shows each teacher's weekly hours when several share a module. Place, date and the director's signature are left to fill in by hand. A group with many parallel classes (such as the optatives of 4th ESO) may take more than one page.

**Which row each hour goes to** is configuration, set up for you on installation and editable afterwards:

- A class counts in the row of its group's **level**: the level's **Schedule declaration code** (**Educational Community → Configuration → Curriculum → Levels**). EMS sets it for the official levels (ESO, BTX, CFGB, CFGM, CFGS, EFPS, PFI), as the Departament defines it, so it can't be changed on the form. A split or optative group with no level of its own takes the level of its main groups. A level with no code (e.g. one created by the centre) goes to *Altres*.
- A tutorship (a tutorship subject, or a non-teaching type coded as tutoring: *Tutorship Time* by default) counts in T-ESO, T-BAT or T-FP (or PFI) by the tutored group's level. A teacher who tutors no group: by the level where they teach the most hours. A tutoring block can also name its own **Level** on its card of the Schedule tab, and then counts in that level's row, whatever the teacher tutors or teaches.
- A non-teaching type coded **Level or tutoring** (*Student support* by default) finds its level the same way, and each block's **attention type** says where it counts: as **Support** (the default) in that level's own row (ESO, BAT, CFGM...), or in *Altres* if no level can be worked out; as **Tutoring** in that level's tutoring row. It adds no row to the summary table.
- Any other non-teaching hour counts in the row set in its type's **Schedule declaration code** (**Configuration → Schedules → Non-teaching types**); empty means not declared.
- Teaching-hour reductions appear only as their hours, in "Si disposeu de reducció de jornada", and are added to the lective TOTAL.

![The schedule declaration code on a level's form](../../assets/admin/admin-declaracio-horaria-nivell.png)

![The break guard duty's form: Add up its periods ticked and its schedule declaration code, G](../../assets/admin/admin-declaracio-horaria-tipus-no-lectiu.png)

As on the form, the cells of the summary table that don't apply are grey (e.g. fixed-schedule hours of ESO, lective hours of guard duties). If a number appears in a grey cell, the code of that level or non-teaching type needs reviewing.

Whether an hour is lective or fixed-schedule follows the same rule as the Schedule tab's summary (guard duties, and the coordination meeting on Wednesday, are fixed-schedule).

---

## Export a Teacher's Schedule to PDF

1. Open the teacher's **Schedule** tab and click **PDF**.
2. A printable weekly timetable is generated and downloaded — one row per period, one column per weekday, each cell showing the subject/group (with its topic, when set) or non-teaching reason and the classroom.

The document opens with the teacher's name and the current course, followed by their department (if assigned) and their role(s) — a tutor's line also shows which group they tutor, and a department head's line shows which department.

This is also available from the employee form's own **Print** menu, in case you need to export several teachers' schedules from a list view.

---

[← Back to main index](index.md)
