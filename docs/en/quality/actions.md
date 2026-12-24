[Català](../../ca/quality/actions.md) | [Castellano](../../es/quality/actions.md) | [English](actions.md)

---

# Actions and agreements

A **meeting agreement** and an **improvement action** are the same thing: somebody commits to doing
something, by a date, and somebody has to follow it up. That is why in EMS they are one screen:
**Quality → Actions and agreements**.

It answers in one place **what do I owe and by when**.

---

## How the screen opens

With two facets already applied: **Open** and **Current course**. Remove one and you also see closed
items, or earlier years.

Other useful facets: **Overdue** (past their deadline and still open; the list shows this label in red), and by type: meeting agreements,
improvement actions, or corrective and preventive ones.

This screen also shows the actions of the [quality records](records.md). **Meetings → Agreements** shows only
the agreements taken in meetings.

![List of actions and agreements with the facets Open and Current course](../../assets/quality/acords-01-llistat.png)

## Who sees and who changes an agreement

An agreement tells apart three ways of being in it:

- **Whoever manages its content** (what was agreed, its scope, the responsible people, the people
  involved, the deadline): the chain of command of the department or of the group's tutor (Department
  or Seminar Chief, Head or Deputy Head of Studies, Director) and, while the minute is not approved,
  whoever writes or approves it. An action that comes from no minute, also whoever created it.
- **The responsible people** and whoever holds the **responsible post**: they carry its progress.
  They add follow-up entries with **Actions → Add follow-up** and write its **description** (how to
  carry it out: links, instructions), but do not change what was agreed. Their
  chain of command may also do it in their place. Anyone can be responsible, with or without a post.
- **The people involved**: those who have to do something about the agreement (for instance, the whole
  department updates its syllabuses). They can read it, with its follow-up. They get no notices about
  it: the minute already tells them what was agreed.

Whoever can read the minute it comes from, or those of its scope, can read it too. The **quality
committee**, **quality coordination** and the **administrator** see and change them all.

An agreement you may not change opens in read-only mode.

## How the responsible people hear of it

Everything reaches them in their [daily summary](../teachers/daily-summary.md), never as an email of its own:

- **A task**, *Carry out the agreement*, due on the deadline (or on the same day, if there is no date). It is
  marked as done when the agreement is closed, and disappears for whoever stops being responsible.
- **A notice when you become responsible**, if the deadline is later, so that you know about the agreement
  before the task is due.
- **A notice for each follow-up entry** someone else adds: who wrote it, what happened and the state it
  leaves the agreement in.

Each notice also says which meeting the agreement comes from, its scope, the responsible people, the
deadline and its state. An agreement taken in a meeting is notified once its minute is approved; one agreed
and done in that same meeting arrives as a notice that there is nothing left to do. The people involved and
the chain of command get none of this.

## Creating an agreement

1. **New**.
2. Fill in the subject: what was agreed.
3. Set the **type**. For a meeting agreement, leave *Agreement*.
4. Set the **responsible post** and, if needed, the **responsible people**. Both can be filled in: the
   centre's records often say "management team and department heads" or "one person plus volunteers", and
   that should not be lost. Everybody who holds the post gets the task of carrying it out, so a post held
   by several people (such as *Tutor*) reaches them all, across the whole centre: when you choose one,
   EMS tells you how many people that is. If only some of them have to carry it out, leave the post
   empty and choose them in **Responsible people**.
   You can also choose one or more **responsible workgroups** (such as *Equip directiu*): all their
   members get the task, including whoever joins the workgroup later.
5. Set the **scope**: department, workgroup, group, or *Centre-wide* for staff-meeting agreements. The
   scope is what the code is numbered against.
6. The **deadline**: put a date if you have one. If the agreement said "by the final meeting of the
   year", write that in **Deadline (as agreed)** and leave the date empty.
7. Save. The **code** is issued automatically: `ACORD-<scope>-<course>-<number>`.

![Form of an agreement: responsibility, deadline, scope and the description in the tab below](../../assets/quality/acords-02-formulari.png)

(1) The responsible people, who carry its progress; (2) the people involved, who only read it; (3) the deadline and (4) the scope.

## The code and the numbering

The counter runs **per scope and course**, so a department's agreements are consecutive: if a
department's list shows 003 and 005, 004 is missing and it shows. That is why there is no global number.

## The state is not edited: it is derived from the follow-up

An agreement's state is **not picked from a dropdown**. It comes from the latest follow-up entry:

| Situation | State |
|---|---|
| No owner and no deadline | New (pending) |
| Owner or deadline, but no follow-up yet | Analysed (planning) |
| With follow-up | The state of the latest entry |

So moving an agreement forward means adding a follow-up entry in the **Follow-up** tab: the date, the
state it leaves it in, and what happened. This is deliberate: it forces the **reason** for the change to
be written down, which is exactly what an audit asks for.

The entry is signed with the name of whoever writes it, which cannot be changed. Entries read from the oldest, at the
top, to the newest, at the bottom.

The date cannot be in the future or before the last entry already there; two entries may share a date. When you
correct an entry's date, it has to stay between the previous entry and the next one.

![Follow-up tab of an agreement with an entry in progress](../../assets/quality/acords-03-seguiment.png)

![Add follow-up dialog with the date, the state and what happened](../../assets/quality/acords-04-afegeix-seguiment.png)

A responsible person adds the follow-up with **Add follow-up**, without being able to change what was agreed.

## Actions of a quality record

The actions of a [quality record](records.md) (a nonconformity, an improvement, a risk...) are created from the
record, in its **Actions** block. They have no follow-up of their own: they follow their record.

- Their state is the record's state.
- **Actions → Add follow-up** on one of them adds an entry to the record's evolution.
- The responsible people keep their task while the record is open, and it is marked as done when the record
  is closed.

## Closing an agreement

Add a follow-up entry with state **Closed** and say how it was resolved. The **Closure** tab is where the
criteria go beforehand: when it will be considered finished and how efficacy will be measured.
