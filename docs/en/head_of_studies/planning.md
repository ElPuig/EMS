[Català](../../ca/head_of_studies/planning.md) | [Castellano](../../es/head_of_studies/planning.md) | [English](planning.md)

---

# Plannings: setting the grading ponderations

This guide explains how the Head of Studies and the Deputy Head of Studies create and edit the
**plannings**: the configuration each module's grades are calculated with.

---

## Contents

1. [Access](#access)
2. [What a planning is](#what-a-planning-is)
3. [Finding a planning](#finding-a-planning)
4. [Editing a planning](#editing-a-planning)
5. [Creating a planning](#creating-a-planning)
6. [Archiving a planning](#archiving-a-planning)
7. [What you cannot do](#what-you-cannot-do)

---

## Access

**Planning and Grading → Plannings**

You can see and edit every planning of the centre. Teachers can only consult the plannings of
the subjects they teach, without changing them.

## What a planning is

A planning is the grading configuration of one subject, in one study, for one specific academic
year:

- **Internal grading ponderation (%)** and **External grading ponderation (%)**: how much of the
  final grade comes from the centre's own assessment and how much from the work placement. They
  must add up to 100.
- **Outcome ponderation**: within the internal part, how much weight each learning outcome (RA)
  carries. They must add up to 100 too.

Teachers' grade screens use it to calculate the internal grade and the final grade of each
module, and a grade review of a closed course uses the planning of that same course.

A planning belongs to a course, shown read-only in its **Course** field. Changing this year's
weights never changes how a past course's grades were calculated. When the course transition
moves a study to a new academic year, it copies that study's plannings to the new course
automatically, so you only need to edit the ones that change.

Within the current course, a change of weights recalculates the grades of the evaluations not yet published (open, in the board or ready to publish). Published and finalised ones do not change.

## Finding a planning

![Plannings list](../../assets/head_of_studies/hos-planning-list.png)

The list opens with two filters on:

- **Show only mine**: only the subjects you teach yourself. Remove this facet from the search
  bar to see every planning of the centre.
- **Show only current course**: only the plannings of the current academic year. Remove it to
  reach past years' plannings.

Each planning is named after its study, its subject and its course.

## Editing a planning

![A planning's form](../../assets/head_of_studies/hos-planning-form.png)

1. Open the planning.
2. Change the **Internal grading ponderation (%)** and **External grading ponderation (%)**, if
   needed.
3. In the **Outcome ponderation** tab, change the **Ponderation (%)** of each learning outcome.
   To add a learning outcome missing from the list (for example, one added to the module's
   curriculum), click **Add a line**; to remove one, click the bin icon at the end of its row.
4. Save. If either pair of values does not add up to 100, the planning is not saved and a
   message says which one to correct.

The history panel beside the form records every change: who changed the study, the subject, the
course or the internal/external ponderations, and when.

## Creating a planning

1. Click **New**.
2. Choose the **Study** and then the **Subject** (only the subjects of that study are offered).
   The planning is created in the current course.
3. The learning outcomes of the subject are filled in automatically, with the weight split
   evenly among them. Adjust them if needed.
4. Save.

Each study and subject can only have one planning per course.

## Archiving a planning

A planning that should no longer be used is archived: open it and use **Action** (⚙) → **Archive**. A new grade session no longer picks it and the course transition no longer copies it, but the grades already given with it keep it. To see it again, choose the **Archived** filter in the search options (▾); **Action** (⚙) → **Unarchive** restores it.

---

## What you cannot do

- **Delete a planning**: only the academic administration can, and only one nothing uses yet (no grade session).
- **Change a planning's course**: it is always the course it was created in.

---

[← Back to the Head of Studies index](index.md)
