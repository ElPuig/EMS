[Català](../../ca/head_of_studies/absences.md) | [Castellano](../../es/head_of_studies/absences.md) | [English](absences.md)

---

# Managing staff absences

**Role required:** Head of Studies, Deputy Head of Studies or Direction

---

## Contents

1. [Who approves each area](#who-approves-each-area)
2. [Approving or refusing](#approving-or-refusing)
3. [Adjusting what an absence counts towards](#adjusting-what-an-absence-counts-towards)
4. [Direction's approval](#directions-approval)
5. [Undoing a decision](#undoing-a-decision)
6. [Per-employee report](#per-employee-report)
7. [Monthly report](#monthly-report)
8. [Staff walkouts](#staff-walkouts)
9. [Detected absences](#detected-absences)

---

## Who approves each area

| Area | Approved by |
|---|---|
| VET | Deputy Head of Studies for VET |
| ESO / BTX | Head of Studies |
| ASP | Secretary |

Everyone's approver is the manager of their top-level department, set on the department's own form in the **Area Manager** field, and it follows the post when the holder changes.

An Area Manager is the approver of their own absence too: you validate your own request (and its supporting document, when it needs one) like any other in your area, and Direction then reviews it as usual. You cannot undo a decision on your own absence; Direction can.

---

### Teachers managed by another area

Some teachers belong to a department of one area but are on the staff of another, for example a language teacher of ESO / BTX who only teaches in VET. Open the teacher's form (**Educational Community > Teachers**) and choose that area in **Management transferred to**, below **Manager**.

![Teacher form with the Management transferred to field below Manager](../../assets/head_of_studies/hos-staff-management-transfer.png)

From then on, the manager of the chosen area:

- approves their absences and check-in corrections, and reviews their detected absences (the tasks still pending are handed over),
- acts as their Head of Studies or Deputy everywhere else in EMS,
- organises their covers and guard duties, and counts them in that area in the staff walkout reports.

The Head of Studies of their own area no longer manages them: their requests can still be read, but not decided, changed or withdrawn, and their schedule cannot be organised. Their Seminar Chief and Department Chief stay the same.

> **Management transferred to** was introduced in version 18.0.0.57.0. It replaces the previous **Also managed by the departments** field.

---

## Approving or refusing

When somebody in your area sends a request you receive an email with the employee, the absence type, the dates and the hours, so you can arrange the cover, and the request is added to your activities.

**Messages on the request.** While a request is in your hands, you and the employee are its only followers: what either of you writes in its message history (**Send message**) reaches the other and nobody else. The Department Chief and the Seminar Chief do not follow it: they receive the filing and, afterwards, only what changes the cover (refused, cancelled, other dates or another type). Once you validate it and it reaches Direction, the Director follows it instead of you. If Direction sends the supporting document back, or undoes its way back to one of your steps, the request is in your hands again and you receive an email saying so. An ATRI absence Direction sends back as not in ATRI (or with its ATRI documentation insufficient) stays with Direction, since the employee settles it on the portal.

**Employee Attendances > Absences > Management > Requested absences**.

That lists your area's requests, opening on **Waiting For Me**: the ones pending your acknowledgement and the ones whose supporting document you have to validate. Every absence goes through you first and then through Direction, and the list has one column for each:

| Column | Shows |
|---|---|
| **Status** | Where the request stands |
| **Head status** | Your side: Pending, Awaiting documentation, Pending validation, Approved or Refused |
| **Direction status** | Direction's: Pending, Done or Refused |

**Your side has two steps when the absence type requires a supporting document** (every type except `Health` and `ATRI`), because the document often only exists after the absence:

1. **Received: pending documentation** (inbox icon in the list, or at the top of the form). You acknowledge the request without having seen the document yet. It becomes **Awaiting documentation** and the employee is asked for the document. If they had already attached it with the request, it goes straight to **Pending validation**.
2. When the employee attaches the document, the request comes back to you on its own as **Pending validation**. Open it, check the document and use **Validate documentation** (also a tick icon in the list). It then goes to Direction.

If the document is not valid, **Documentation insufficient** asks you why (required) and sends the request back to the employee (Awaiting documentation) with a message that includes your reason. The employee also sees it at the top of the request until they attach a new document. If the new document is not valid either, the dialog opens with your previous reason so you can edit it; once you validate a document, the reason is cleared.

**If the document is not going to arrive and is not needed**, while the request is **Awaiting documentation** use **Exempt from supporting document** (at the top of the form). It asks for confirmation, and the request goes on to Direction as if the document had been validated, but its status is **Waived**, so it is told apart from a document somebody checked. The employee stops receiving reminders and gets a message saying it is no longer required. Direction and the administrator can do it too, and it is undone like any other decision.

For `Health` and `ATRI` there is a single step: **Validate** (the thumb in the list). A `Health` absence then goes straight to Direction. An `ATRI` one always stops first at **Pending ATRI confirmation**: the employee has to confirm they have requested it on the ATRI portal (**I confirm it is requested in ATRI**, at the top of the form), and only then does it reach Direction. You validate first on purpose, because ATRI is often picked for what is not, and the other way round: correct the type before validating. The employee is reminded like for a missing supporting document, and you are told once if it stays unconfirmed a few days after the absence.

The cross refuses, at any of these steps. Once you decide from the form, you are taken back to the list.

**Refusing asks for the reason first.** A dialog opens with a box for the reason of the refusal, which is optional: what you write is sent to the employee alone (not to the Department Chief, the Seminar Chief or anyone else) and stays at the top of the request, in red, while it is refused. Confirm with **Refuse**, or cancel to leave the request as it was.

![Dialog to refuse an absence request, with the box for the reason](../../assets/head_of_studies/hos-absences-refuse.png)

The absence takes effect (absence calendar, hour balance, guard duty board) as soon as you acknowledge it, even while the document is missing or Direction has not reviewed it yet.

If the employee has not attached the document a few days after the absence (three, unless the centre has set otherwise), you receive a message and an activity to follow it up; the employee is reminded every day. Each reminder and each message waits for the start of its reader's working day: nobody gets them outside their working hours.

![Absences list, with Approve/Refuse actions on a pending request](../../assets/head_of_studies/hos-absences-list.png)

You see the **written reason** and the **supporting document**; the rest of the staff do not.

If you refuse by mistake, [undo it](#undoing-a-decision): the request returns to where it stood and the reason is forgotten.

You can attach a **supporting document** to any request, of any type, and at any point in its life: a certificate handed in after the absence goes on that same request.

---

## Adjusting what an absence counts towards

One field on the form, changeable at any time:

| Field | What it does | Ticked on |
|---|---|---|
| **Adds the hours to the monthly report** | Makes these hours part of the monthly count | Every type except `Sick leave` |

You can also correct the **absence type** when the employee picked one that does not apply, while the request is pending (or refused or cancelled). An approved request can no longer be changed: [undo the approval](#undoing-a-decision) first, correct it and validate it again.

**The employee is told what you change.** When you (or Direction) change the absence type, the dates or the times of a request somebody else filed, the next time you decide on it (acknowledging, validating, sending the document back, refusing) a dialog shows the changes and lets you write a message for the requester. Leave it blank and they are only told what was changed. Either way it reaches the requester alone, not the Department Chief, the Seminar Chief or anyone else. On a request that is already refused or cancelled, the requester is told as soon as you save the change.

![Dialog listing the changes made to the request, with the box for the message to the requester](../../assets/head_of_studies/hos-absences-change-message.png)

Whether an absence is a whole day or a few hours is controlled by the **Whole day?** checkbox, which you can also correct while the request is pending: ticked counts 7.5 hours per working day, unticked counts the hours given. When the times of a request cover the employee's whole timetable for that day, the form proposes a whole day on its own (not coming in at all counts the full 7.5 hours); the employee can untick it, and you can correct it either way while the request is pending.

---

## Direction's approval

**Only Direction.** Direction reviews the supporting document of every absence and, for **ATRI** absences, checks that the request really was filed on the Generalitat's portal.

Direction goes last: a request reaches you once its Head has validated it, together with its supporting document when the type requires one.

**Employee Attendances > Absences > Management > Requested absences** opens on **Waiting For Me**: every absence **Pending Direction**, which also leave you an activity ("Direction review of the absence"), and the ATRI ones still at **Pending ATRI confirmation**, except your own and the ones you sent back yourself, which wait for the employee.

Review them from the list with the icons beside **Direction status**, or open one and use the actions at the top of the form, which takes you back to the list once done:

| Icon | Button | Result |
|---|---|---|
| Ticked box | **Direction: done** | Approved |
| Ticked circle | **Approve without the ATRI confirmation** | Approved. Only absences Pending ATRI confirmation, see below |
| Sheet | **Documentation insufficient** | Back to the employee, Awaiting documentation. It asks for the reason first, which the employee receives. On an ATRI absence the documentation is on the portal, not in EMS: it goes back to Pending ATRI confirmation and, once the employee confirms, straight back to Direction without going through the Head |
| Reply arrow | **Not in ATRI** | Only ATRI absences, when it does not appear on the portal. Back to the employee, Pending ATRI confirmation. It asks for the reason first, which the employee receives |
| Arrow back | **Undo the last decision** | Back to the previous status, see [Undoing a decision](#undoing-a-decision) |
| Cross | **Refuse** | Refused. It refuses the whole request, and it asks for confirmation first |

When an absence reaches Direction (Pending Direction) you receive an email with its summary, and from then on you follow it instead of the Head: messages written on it reach you and the employee, and nobody else.

**Approving without the ATRI confirmation.** An absence **Pending ATRI confirmation** waits for the employee to confirm they have requested it on the portal. If you already know it is there, you do not have to wait: **Approve without the ATRI confirmation**, in the list or in the form's actions, approves it straight away. It asks for confirmation first.

![Direction's list with an absence pending the ATRI confirmation and another pending Direction, each with its own icons](../../assets/head_of_studies/direction-absences-pending-atri.png)

- Nothing else is asked of the employee: their task is closed, the reminders stop and their daily summary tells them.
- The request keeps that the confirmation was skipped and who did it (**ATRI confirmation skipped by**).
- If the employee confirms before you approve it, the absence becomes **Pending Direction** and you approve it like any other.
- The administrator can do it too. Nobody approves their own absence.

**Status**:

| Status | Means |
|---|---|
| Pending | The Head has not acknowledged it yet |
| Awaiting documentation | Received by the Head, waiting for the employee's supporting document |
| Pending validation | The document is attached, the Head has to validate it |
| Pending ATRI confirmation | ATRI absences only: validated by the Head, waiting for the employee to confirm it is requested in ATRI, or for Direction to approve it without that confirmation |
| Pending Direction | Validated by the Head, waiting for Direction |
| Approved | Both have |
| Refused | The Head or Direction refused it |
| Cancelled | The employee withdrew it |

The search panel on the left filters by **Status**.

---

## Undoing a decision

A decision taken by mistake is taken back with **Undo the last decision**: the arrow-back icon at the end of the row in the list, or at the top of the form. It asks for confirmation and goes back one step at a time:

| Status | Undoing it leaves it |
|---|---|
| Approved | Pending Direction, or Pending ATRI confirmation when Direction had approved it without the confirmation |
| Pending Direction | Pending validation, Awaiting documentation when the document had been waived, or Pending when the type requires no supporting document |
| Pending validation, Awaiting documentation | Pending |
| Pending ATRI confirmation | Pending, or Pending Direction when Direction had sent it back as not in ATRI |
| Refused, Cancelled | The status it had just before |
| Awaiting documentation after a *Documentation insufficient* | The status it had just before, while the employee has not attached a new document |

Who can undo what:

| Who | Undoes |
|---|---|
| The Head (Head of Studies, Deputy, Secretary) | The decisions of the Head's side, on their own area's requests |
| Direction | The Head's decisions and its own |
| Administrator | Any |

Nobody undoes a decision on their own absence, except Direction and the administrator.

Undoing the Head's first step (received, or validated when there is no document) returns the request to **Pending**, so **the absence stops counting** in the absence calendar, the hour balance and the guard duty board until it is acknowledged again. The employee is always told, and their department's chiefs too whenever the absence goes in or out of effect.

After undoing from the form you stay on the request, to correct it or decide on it again.

---

## Per-employee report

**Absences > Reporting > by employee**.

Grouped by person and filtered by the current course, 1 September to 31 August.

The **Health hours** column totals each person's `Health` hours. The limit is **15 hours per course**. Going over blocks nothing: the employee is warned and the request goes through, but it stays visible to you here.

---

## Monthly report

**Absences > Reporting > Monthly totals**.

Grouped by month, with the summed hours and the number of absences behind each. Only absences with **Adds the hours to the monthly report** ticked are included; refused and cancelled ones are left out.

To change the period, remove the **Current Course** filter and pick the one you need.

---

## Staff walkouts

**Absences > Reporting > Staff walkouts**, for the Head of Studies, the Deputy Head of Studies and the Director, like the other reports in that menu.

On a walkout day, the figures for the Departament's form you fill in about every hour: how many members of staff (teachers and administrative and services staff) are on walkout so far, separately for each contract type.

1. Choose the day (today by default, or a day already over) and click **Show**.
2. Each row is a time slot of the day that has already started. For each staff type and contract type there are four figures:
   - **On walkout**: whoever has not checked in at all that day, counted from the first slot of their own schedule that has started. They keep counting in the following slots: each figure adds up the earlier ones.
   - **Not on walkout**: whoever was expected to work and has checked in or is on a justified absence.
   - **Expected to work**: whoever had a slot of their schedule started by then.
   - **% on walkout**: the share of those expected to work who are on walkout.

   The **Total** row adds up every slot, and since each slot already includes the earlier ones, it means nothing: ignore it. The figure to report is the last slot's.
3. Click a figure to see the names behind it, or switch to the list. The download button exports the table to a spreadsheet. To see one area only (VET, ESO / BTX, ASP), use the search bar: type the area's name and choose the **Area** option, or **Group By > Area**; in the table, clicking a row or column header also offers **Area**.

![Staff walkout report: one row per time slot and, for each staff type and contract type, On walkout, Not on walkout, Expected to work and % on walkout](../../assets/head_of_studies/hos-staff-walkout-report.png)

Not counted as on walkout:

- Whoever has an absence request covering that slot, approved or waiting for approval (sick leave, permissions, training...): they count as not on walkout.
- Whoever has checked in at any time of the day, even late.

Today's figures are those at the moment you click **Show**, and the title says that time. Reloading the page shows the same figures again: to update them, open the report again from the menu.

Only staff with their own schedule in EMS appear. The contract type is the **Contract Type** field of the employee's form, next to the employee type; whoever does not have one appears under **None**.

### Control sheet to print

To note down by hand who comes, before the day starts or during it:

1. In the same dialog, choose the day (any day, also a coming one) and, if you want, an **Area** (VET or ESO / BTX). Empty, it takes every teaching area.
2. Click **Control sheet (xlsx)**. A spreadsheet downloads with two sheets per area:
   - **By period**: every teacher once, in the first period of their schedule that day, grouped by period. For each one: department, contract, activity, group, classroom code and classroom, expected students, **Students present**, **Attendance**, **Arrival time** and **Remarks**. Beside each period, the **Cumulative figures** table gives, per contract type, how many teachers are on walkout, present or absent up to that period, counting the earlier ones too. The figures update by themselves when you change the **Attendance** column.
   - **Grid**: every teacher by period, as on the guard duty board, with the group (in brackets the students present out of those expected, once the roll call is taken, and the classroom code) or the duty, and a box to tick.

   If you have not chosen an area, the first sheet, **Total**, is the overall view of the walkout: every period of every area, each with only the cumulative figures table of the whole teaching staff. Its figures come from each area's **By period** sheet, so they also update as you fill those in.

![Staff walkouts dialog: Date, Area (all teaching areas when empty), and the Show and Control sheet (xlsx) buttons](../../assets/head_of_studies/hos-staff-walkout-dialog.png)

The attendance columns come filled in with what EMS knows when you download the sheet (the third line says when):

- **Attendance**: **Present** if the teacher has checked in (at any time), **On walkout** if their first period has started and they have not, **Absence** if an absence request covers it. Empty, with a box, while their first period has not started yet. **Arrival time** is their first check-in.
- **Students present**: those marked as attended (or with a minor delay) in that class's roll call that day. Empty if the roll call has not been taken yet.

To update them, download the sheet again.

Beside each period, from column N, a small table gives the figures so far for each contract type: how many teachers are on walkout, present or absent, counting that period and every earlier one. They are formulas: when you change a teacher's **Attendance** by hand (pick **Present**, **On walkout** or **Absence** from its list), the figures update.

Teachers with an absence request covering that period, approved or waiting for approval, appear in grey and their remarks say which. The **Expected students** are those on the class's attendance list or, if it has none, its group's students; the column is empty for a split, optional or reinforcement group, whose students are not recorded in EMS.

---

## Detected absences

**Employee Attendances > Absences > Management > Detected absences**.

This list holds the teachers' absences that nobody has requested yet. They come from two places, shown in the **Origin** column:

- **Informed**: you (or a Department or Seminar Chief) entered it because you already knew the teacher would be away (they phoned in this morning, or it was agreed in a meeting).
- **No check-in**: EMS added it on its own once the day was over, because the teacher did not check in at all, or checked in after their first lesson had ended. It goes from their first lesson to their last one, or to the time they checked in. Only the teachers of the areas the administrator has chosen go through this (for now, VET), and only on the days their schedule has lessons: a teacher with no schedule loaded is never detected.

### Entering one

1. Click **New**.
2. Choose the **Teacher**. Only the teachers in your own area are offered: a Head of Studies or Deputy sees their own teachers, and Direction sees everyone. Department and Seminar Chiefs can also enter them, for the teachers of their own department. Members of the management team (such as the Secretary) count as teachers of the area their department belongs to: the Secretary, who teaches in a VET department, is offered to the Head of Studies or Deputy in charge of VET. Teachers of other departments who teach a group the department manages (the **Managed by the department** field of the group's study), and those whose management is transferred to your area (**Management transferred to**), are offered too.
3. Set **From** and **To**, date and time. They start out as today, 08:00 to 15:00. An absence can span several days.
4. Optionally, add **Notes** for your own reference. The teacher can open the entry but never sees the notes.
5. Save.

From that moment the teacher appears on the guard duty schedule as absent with a request still awaiting approval (lighter italic red), for the hours you entered.

### Reviewing a detected absence

Every detected absence, whatever its origin, starts out **To review**: the teacher is not told anything and does not see it yet. Instead, the teacher's Head of Studies or Deputy (the person who corrects their check-ins) gets a **Review detected absence** task, which also appears in the daily summary of pending tasks. If the teacher has no Head of Studies above them, the task goes to the administrators. This keeps false alarms away from staff: for instance, a teacher who was not convened to the Wednesday meeting slot and checks in at 16:00.

The list opens with the absences not resolved yet: **To review**, **Action requested**, **Justification prepared** and **Correction requested**. Open one: a blue notice at the top sums up the four decisions, which are in its **Actions** menu:

- **Request action**: the teacher has to regularize it. From now on they are reminded at the start of their working day to request the absence (or a check-in correction, if they were at the centre), every day unless the centre has set otherwise. If they still have not requested it a few days after you asked (three, unless the centre has set otherwise), you receive a message and an activity to follow it up.
- **Correct check-in**: the teacher was at the centre. EMS records their attendance for the hours detected, with your name as whoever registered it, and nobody is told. If they arrived late, the check-in they did make is kept and the missing part before it is added. Only offered once the absence is over. The red check-in of that day (the one marking it as a day without check-in), if there was one, disappears. From the form, it first asks for the hours the teacher was at the centre (the whole absence by default): if you narrow them, only those hours are recorded and the rest stays as a detected absence **To review**, split in two if the hours you corrected fall in the middle. For example, a teacher who forgot to check in at 14:00 and left at 15:00: correct 14:00 to 15:00, then **Request action** for the rest.
- **Prepare justification**: you prepare the absence request for the teacher, with the absence type you choose in the dialog. It is not sent: the teacher is told, opens it already filled in, checks it, accepts the responsible declaration and sends it, and from then on it follows the usual steps (approval, supporting document, ATRI, Direction). Until they send it they are reminded, and you are told after a few days, as with **Request action**.
- **Discard**: it was nothing. A dialog asks you why (**Strike**, **Error**, **Others**...) and, optionally, for some details. The detected absence is closed and archived with that reason, and nobody is told: the teacher never sees the reason. You can still find it with the **Archived** filter. Only the administrators can delete a detected absence altogether.

**Request action**, **Prepare justification** and **Correct check-in** first ask, from the form, for the hours they apply to (the whole absence by default). If you narrow them, the decision only covers those hours and the rest stays as a detected absence **To review**, split in two if the hours you chose fall in the middle; the teacher only hears about the hours you chose.

![A detected absence to review, with the notice explaining the four decisions](../../assets/head_of_studies/hos-detected-absence-review.png)

![Prepare justification dialog, with the hours of the whole detected absence prefilled and the absence type to choose](../../assets/head_of_studies/hos-detected-absence-prepare-justification.png)

![Correct check-in dialog, with the hours of the whole detected absence prefilled](../../assets/head_of_studies/hos-detected-absence-correct-check-in.png)

![Discard dialog, with the reason to choose (the first one by default) and optional details](../../assets/head_of_studies/hos-detected-absence-discard.png)

To deal with several at once, select them in the list and choose the action from the **Actions** menu (the gear) at the top (from the list, every decision applies to whole absences). Each action is only applied to the absences still waiting for review that you may review; EMS tells you how many it skipped and why.

Only the teacher's own Head of Studies or Deputy, Direction and the administrators can take these actions. Department and Seminar Chiefs can enter and see detected absences of their department, but not review them.

**Talking with the teacher.** Once you have requested an action or prepared the justification, the teacher follows the detected absence: write to them with **Send message**, in the message history at the bottom of its form, and their answer comes back there and by email, to you and to whoever entered it. While it is **To review** the teacher knows nothing about it, so a message would not reach them either.

![Detected absences list, one per stage: one to review, one with an action requested, one whose check-in was corrected and one already requested](../../assets/head_of_studies/hos-detected-absences-list.png)

### What happens next

When the teacher requests the absence, from the detected absence or on their own, it is linked to it automatically and its status changes to **Requested** while the request is dealt with, and to **Justified** once it is approved. If the request is refused, cancelled or deleted, or moved to other days, the detected absence comes back to **To review**, with a new task for you (the part the request covered, if it only covered part of it). The same happens with a check-in correction: while it waits for a decision the status is **Correction requested**; accepted, **Check-in corrected**; rejected (now or after accepting it), back to **To review**. A requested entry can no longer be edited.

**If the teacher's attendance turns up later** (registered from the guard duty schedule, or an accepted correction request), a detected absence from a missing check-in that the attendance overlaps keeps only the part still missed: it is shortened, split in two if the attendance falls in its middle or, if nothing is left, **Discarded** on its own. Being at the centre for part of a lesson counts as being there. An attendance outside the absence's hours never changes it, so you can narrow an absence to the hours really missed before asking the teacher. The chatter says why it changed, so you can tell it apart from one discarded by hand.

### Organising the cover

Once an absence is on the guard duty schedule, detected or requested, organise it from the schedule's **Absences table**: send a guard to each class, propose a notice to the families when the students can come in later or leave earlier (if the administrator has switched these changes on), and correct what an absence that changed afterwards made unnecessary. Whatever you organise for a detected absence stays when the teacher requests it. See [Organising an absence](../department_chiefs/absences.md#organising-an-absence).

A class whose teacher has not checked in when it starts also appears on the Absences table, to be covered with a guard. If the teacher turns out to be in the classroom, you can register their check-in from the table: see [Teachers who have not checked in](../teachers/guard-duty-schedule.md#teachers-who-have-not-checked-in).
