[Català](../../ca/quality/records.md) | [Castellano](../../es/quality/records.md) | [English](records.md)

---

# Records: risks, nonconformities and improvements

**Quality → Records** holds the records of the quality system: **risks**, **nonconformities**,
**improvement opportunities**, **observations** and **change plans**. They all share one form: what changes
from one type to another is how it is rated.

Quality coordination, the quality committee, the Director and the administrator see and manage all of
them.

---

## Dashboard

The first screen that opens on clicking **Quality** (also **Quality → Records → Dashboard**). It shows how the records
stand at a glance:

- **At the top**, the open records, those still to be analysed, those in review, those with a high rating and the
  overdue ones.
- **One card per type** (risk, nonconformity, improvement opportunity, observation and change plan), with its open
  records by state, the closed ones and the high-rated ones still open.
- **Open records by process**, with how many there are of each type.

Click any figure to see those records as cards; if they are of more than one type, there is one column per type. Click a card to
open its record, or the list icon at the top right to see them as a list. On going back, the dashboard keeps its filters.

The three filters at the top right apply to the whole dashboard:

- **My processes**: on when it opens, it shows only the processes your post answers for. Turn it off to see them all.
- **Origin**: where the records were detected.
- **Rating**: high, medium, low or not rated.

![Dashboard of the quality records](../../assets/quality/registres-04-panell.png)

To sort the cards, choose a criterion in **Sort by**, at the top right: entry date, type, rating, state or code.
In columns, they are sorted within each column.

![Records as cards, one column per type](../../assets/quality/registres-05-targetes.png)

## The list of records

**Quality → Records → All records** opens with the **My processes** and **Open** facets applied, and the records grouped by **type** and, within each type,
by **process**, with how many records each has. Click a process to see its records:

- **My processes**: the records of the processes your post answers for. Quality coordination also gets those with
  no process yet, such as the teachers' new proposals.
- **Open**: those that are not closed.

To see the records of every process, remove the **My processes** facet with its cross. The post answering for
each process is set in the [process form](document-registry.md). Other useful facets:

- By type: **Risks**, **Nonconformities**, **Improvement opportunities**, **Observations**, **Change
  plans**.
- **To analyse**: the records still *New*, such as the proposals teachers send (see
  [My proposals](../teachers/quality-proposals.md)).
- **Overdue**: the open records with an action past its deadline. In the list they carry the red *Overdue* label.
  Only dates count: a deadline written in words has none.
- By state (**To analyse**, **Analysed**, **In progress**, **In review**, **Closed**) and by rating.
- **Current course**, and grouping by type, process, state, rating or course.

![List of records grouped by type and process](../../assets/quality/registres-01-llistat.png)

## Creating a record

1. **New**.
2. Choose the **type**. Once the record is saved it cannot be changed: if another type was needed, open a new
   record and, if it comes from the first one, say so in **Derives from**.
3. Fill in the **entry date**, the **process** it concerns, its **origin** (where it was detected: an audit, a
   complaint, a survey...) and **what was detected**.
4. If you can already rate it, choose the impact and the other factors of its type (see *Rating* below).
5. If it derives from another record (for instance, a change plan born of an observation), choose it in
   **Derives from**, in the **Related records** block.
6. Save. The **code** is issued automatically: `NC-<course>-<number>` for nonconformities,
   `RISC-<course>-<number>` for risks and `OM-<course>-<number>` for improvement opportunities,
   observations and change plans.

The form shows everything on one page. At the top, what was detected and, below it, two lines: the facts with the
rating, and where it comes from (the origin and the documents). Then the analysis, the actions, the assessment of
efficacy, the evolution and the related records.

![Form of a record: what was detected, the rating, the analysis, the actions and the evolution](../../assets/quality/registres-02-formulari.png)

## Rating

| Type | You fill in | Total | Low / Medium / High |
|---|---|---|---|
| Risk | Impact on the system and probability, from 1 to 5 | Impact × probability | up to 8 / up to 15 / above |
| Improvement opportunity, observation, change plan | Impact on the system and opportunity assessment, from 1 to 10 | Impact × opportunity | below 30 / below 70 / the rest |
| Nonconformity | Impact on the system, from 1 to 10 | The impact | below 5 / below 8 / the rest |

Each value is chosen from a dropdown. Leave it blank until it is rated.

## What each phase needs

EMS asks for the details as the record moves forward. If any is missing, it is not saved and EMS says which one:

| To... | It needs |
|---|---|
| Open it | The type, the entry date, the course, what was detected, the process and the origin |
| Add the action | Also the complete rating, the date of the proposal and who answers for each action. For a nonconformity, the root cause analysis too |
| Add evolution | Also the action (both, for a nonconformity), when it will be finished and how its efficacy will be measured |

The staff's proposals arrive with no process or origin: whoever analyses them fills them in.

An imported record without some of these can still be corrected. EMS asks for what is missing when an action or an
evolution entry is added to it.

**To turn a proposal down**, add an evolution entry with the state *Closed* explaining why. It is the only case in
which a record is closed with no action.

## Analysis and actions

1. For a nonconformity, write the **Root cause analysis**: why it happened.
2. In the **Actions** block, give the **date of the proposal**: when the plan was proposed.
3. Add the action with its button: what is to be done, who answers for it and the deadline. Each record has a single
   action, of the type that goes with it; a nonconformity has two, the **repair** and the **corrective** one.
4. If another plan is needed, open a new record and choose this one in **Derives from**, in the **Related records** block.

Who answers for an action can be a **responsible post**, one or more **responsible workgroups** (such as the
*Equip directiu* (management team): all its members, including whoever joins later) and **responsible people**, in any
combination. Each of them gets the task of carrying it out in their
[daily summary](../teachers/daily-summary.md) while the record is open.

In the **Assessment of efficacy** block, write when it will be considered finished and how its efficacy will be
measured.

## The state comes from the evolution

A record's state is not picked from a dropdown:

| Situation | State |
|---|---|
| No actions yet | New (pending) |
| With actions, no evolution entry | Analysed (planning) |
| With evolution | The state of the latest entry |

To move it forward, add an entry at the end of the **Evolution** block: the date, the state it leaves the record in
(chosen from a dropdown) and what happened. The entry is signed with your name, which cannot be changed. Entries read
from the oldest, at the top, to the newest, at the bottom. Its actions take the record's state: when the record is closed, the responsible people's
tasks are marked as done.

The date cannot be in the future or before the last entry already there; two entries may share a date. When you
correct an entry's date, it has to stay between the previous entry and the next one.

The responsible people of its actions can read the record and add evolution entries too, from the action
itself with **Actions → Add follow-up** (in **Quality → Actions and agreements**, or from their task).

## Documents and links

In the second line of facts, beside the **origin**:

- **Documents and links**: paste a link, or a title with its link.
- The **controlled documents** and **minutes** in EMS it relates to.
- For a nonconformity, the **indicators that trigger it**.

## Importing records

To bring records from elsewhere into EMS (for instance, the registries kept up to now in spreadsheets), with
their actions and their evolution:

1. In **Quality → Records → All records**, click **Import records**.
2. **Download the template** and fill it in. It has a sheet with instructions, one for the records, one for
   their actions and one for their evolution, linked by the record's reference. The type, process, origin,
   action type, responsible post and state are chosen from drop-down lists, which carry what EMS has at that
   moment.
3. Upload the filled template in **Filled template** and click **Check**. EMS shows how many records,
   actions and evolution entries it will create and, if there is any, every error with its sheet and row.
   Nothing is written yet.
4. If there are errors, correct them in the spreadsheet, click **Upload another file** and check it again.
5. If there are warnings, review the dates they point at: an entry or proposal date too long ago or in the
   future, or a closed record with a later evolution entry that leaves it open. Warnings do not prevent
   importing. Such a date in the evolution is an error instead, because it would change the record's state.
6. With no errors, click **Import** and confirm.

![Import records: the summary after checking the template](../../assets/quality/registres-03-importacio.png)

When importing:

- Each record keeps its texts, dates, responsible people and evolution as they are in the template. Its
  course follows the entry date.
- The responsible people of the actions still open get their task, but nobody gets a notice.
- A record whose reference was already imported is left as it is, so the same file can be uploaded again
  after adding rows to it.

## Origins

**Quality → Origins** is the list of places where a record can be detected. Quality coordination can add
new ones or archive those no longer used.
