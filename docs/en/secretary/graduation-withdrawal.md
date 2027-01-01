[Català](../../ca/secretary/graduation-withdrawal.md) | [Castellano](../../es/secretary/graduation-withdrawal.md) | [English](graduation-withdrawal.md)

---

# Marking a graduation and registering a withdrawal

This guide explains the two ways a student leaves the school — **graduation** (marked in advance, takes effect later) and **withdrawal** (immediate) — and what each one actually does.

---

## Contents

1. [Two different actions, two different timings](#two-different-actions-two-different-timings)
2. [Marking a graduation](#marking-a-graduation)
3. [Registering a withdrawal](#registering-a-withdrawal)
4. [What a withdrawal does, step by step](#what-a-withdrawal-does-step-by-step)
5. [A former student's access to their grades](#a-former-students-access-to-their-grades)
6. [Undoing a withdrawal registered by mistake](#undoing-a-withdrawal-registered-by-mistake)

---

## Two different actions, two different timings

- **Graduation** is a **deferred mark**: you flag now that a student will graduate, but nothing else changes immediately — they keep attending classes, keep their group, keep their portal access. The actual conversion to alumni happens later, at the course transition.
- **Withdrawal** is **immediate**: the student leaves today. Their group, subjects, and portal access are all removed as part of the same action.

Select one or more students (from the list or a single student's form) and use **Actions → Graduation** or **Actions → Withdrawal** — both also appear as a button on the student's own form.

## Marking a graduation

Only students in the **last course of their study** can be marked (e.g. 2nd of CFGM/CFGS/Batxillerat, 4th of ESO) — the wizard shows why a student can't be marked yet if that's not the case (not in the last course, or already enrolled for next course, which is treated as incompatible with graduating). Tutors can mark their own tutorands; secretary and admin can mark anyone.

![Graduation wizard: one student can be marked, the other shows why not (not in the last course)](../../assets/secretary/graduacio-01-assistent.png)

Marked a student by mistake? **Unmark** reverses it — except the internal "has graduated at least once" record, which is permanent and is what decides alumni-vs-withdrawal if that student ever leaves later on. Unmarking never undoes that.

## Registering a withdrawal (or an expulsion)

Secretary, Head of Studies, Deputy Head of Studies, Director and admin can register one. You'll be asked to choose between **Withdrawal** and
**Expulsion**, the **exit date** and, optionally, a **reason** — then confirm. A withdrawal
registered by mistake can be undone: see [Undoing a withdrawal registered by mistake](#undoing-a-withdrawal-registered-by-mistake).

![Withdrawal wizard with the kind (Withdrawal/Expulsion), exit date, reason and the pending enrolment it will cancel](../../assets/secretary/baixa-01-assistent.png)

- **Withdrawal** covers the student leaving on their own, whether that's their own decision or
  the school's administrative decision ("de oficio") — there's no separate option for that
  distinction, just note the specific circumstances in the reason field.
- **The reason is not private:** the student's name and the reason appear in the group's evaluation board
  minute, which the teaching team reads. Write it briefly and leave out delicate details. Without a
  reason, the minute only says the kind of withdrawal.
- **Expulsion** is for a student permanently expelled from the centre. It goes through the exact
  same steps below as a withdrawal (same cancellations, same history freeze, same portal
  revoke), the only difference is the final result: **Expelled** instead of **Withdrawal** —
  shown as a red ribbon on the student's record, at a glance, alongside Alumni (green) and
  Withdrawal (orange) for every other former student.
- The confirm button's label changes to match your choice ("Withdraw" or "Expel").

Archiving a student from the generic Archive action (list or form) opens this same wizard automatically — there is no separate "just archive" path for an active student; this wizard is what archiving means for a student.

## What a withdrawal (or expulsion) does, step by step

1. Any **pending enrolment** (draft or sent, not yet confirmed) for that student is cancelled.
2. Their [academic history](academic-history.md) is frozen **at that exact moment** — everything done up to that day (subjects, grades, attendance) is kept permanently, with the result **Withdrawn**.
3. They are removed from everything operational: subject enrollments, live grading sessions, attendance sheets and templates, and the group's delegate role if they held it.
4. If you chose **Expulsion**, they become **Expelled** — always, regardless of any earlier graduation mark. Otherwise, they become **alumni** if they had ever been marked as graduated (even long ago), or **withdrawal** otherwise.
5. Their portal access is revoked, and their family's too, **unless** a family member still has another child actively enrolled at the school (a sibling keeps the family's access working). In exchange they get access to **their grades, and nothing else**: see [A former student's access to their grades](#a-former-students-access-to-their-grades).
6. The student's record is archived.
7. Their corporate Google account is scheduled for suspension: EMS emails the student (personal and corporate address) telling them the account will be suspended in 30 days and deleted 30 days after that, and shows both dates on their record as they are set.

---

## A former student's access to their grades

Whoever leaves the centre (withdrawal, expulsion or graduation) goes on checking on the portal the grades they were given up to that moment, with no time limit. EMS does it on its own: it sends them an invitation at their **personal email**. The family keeps its account with the same access while the student is a minor; afterwards, only if the student authorized it as an adult. What they see is explained in [their manual](../families/manual-antic-alumnat.md).

**Check the email before confirming.** If the student won't be able to sign in, the withdrawal wizard says so in the **Note** column and again when it finishes. It happens when:

- there is no personal email on the record, or the only one is the corporate one;
- the email is also their family's;
- another contact already uses that email.

The withdrawal can be confirmed anyway. To fix it later, enter an email of their own on the record and give the access by hand.

**Giving, sending again or taking away one person's access.** It is also for whoever left the centre before this access existed (early 2027), who doesn't have it unless it is given. The secretary's office, the Head of Studies, the Deputy Head of Studies, the Director and the administrators can do it, for any former student (tutors, Department Chiefs and Seminar Chiefs can't):

1. Open the record (**Educational Community → Students → Student list**, **Former students** filter) and choose **Actions → Portal access (students/families)**. From the list it can be done for several people at once.
2. Choose the action: **Grant access**, **Revoke access**, or regenerate the credentials if the invitation was lost.
3. Tick the recipients and apply. The family is only listed if it may check the grades.

![The portal access wizard with a former student](../../assets/secretary/antic-alumnat-acces.png)

Revoking the former student's access takes it from the family as well. The **Access to their grades after leaving** box, on the record's **Former student** page, says whether they have it.

If the former student enrols again, or the withdrawal is undone, they get the whole portal back with the same user.

---

## Undoing a withdrawal registered by mistake

If a student was withdrawn by mistake (for example, mixed up with a sibling with almost the same name), Secretary, Head of Studies, Deputy Head of Studies, Director and admin can undo it:

1. Open the student's form (in **Educational Community → Students → Student list**, with the **Former students** filter).
2. Click **Actions → Undo withdrawal** and confirm.

The option only shows when all three conditions hold:

- it is a **withdrawal**, not an expulsion;
- the withdrawal is from the **current course**;
- the student has their **enrollment for the current course confirmed**, with a group.

Undoing it:

- The student is an active student again, in the group and subjects of their enrollment: they show up again in roll-calls and grade sessions.
- The **Withdrawal** result is removed from their [academic history](academic-history.md) for the current course. The course's convalidations are kept.
- Portal access is granted again, as for a new enrollment: to the student and, if they are a minor, to their family.
- The corporate Google account is kept: the scheduled suspension is cancelled, or the account is reactivated if it was already suspended.
- A note is left in the form's history. If the student already had grades before the withdrawal, the note lists them subject by subject so the teachers can enter them again.

Not recovered:

- attendance from before the withdrawal;
- roll-calls taken while the student was withdrawn;
- pending enrollments the withdrawal cancelled.

A withdrawal from an earlier course is not undone: the student enrolls again through the usual enrollment process.

---

## The corporate Google account after a withdrawal

The account is not touched the day the student leaves — it keeps working for 30 days, then is suspended, and 30 days after that it is deleted for good (mailbox and Drive files included).

In the **Actions** menu of the student's record:

- **Postpone deactivation** — keeps the account working until a later date. Choose the new date (30 days after the scheduled one is proposed; to keep it for the whole school year, choose the end of the year). EMS emails the student (personal and corporate address) the new dates. When the new date arrives the account is suspended, unless you postpone it again.
- **Suspend Google account** — suspends it straight away, without waiting out the 30 days. This also starts the 30-day countdown to deletion.
- **Delete Google account** — deletes it for good, without waiting. Asks for confirmation first; it cannot be undone.
- **Reactivate Google account** — brings a suspended account back and calls off its deletion.

Bringing the student back (**Undo withdrawal**, or enrolling them again) does the same automatically: it calls off whichever step was scheduled, and EMS emails the student that the account will not be deactivated, or it reactivates the account if it was already suspended. If the account had already been deleted, a new one is created with fresh credentials. Unarchiving the record alone does not bring the student back: the deactivation stays scheduled.

To see every student with something pending, go to **Educational Community → Students → Student list** and use the **Google suspension pending** or **Google deletion pending** filters. Both dates are available as optional columns in the list view (the toggle at the right end of the header row), so you can sort by them; **Group By → Google suspension date** groups them by month.

If the portal access can't be revoked for some reason, the student is **not** archived — you'll see that flagged in the confirmation message, and can retry once the underlying issue is resolved.

---

[← Back to Secretariat index](index.md)
