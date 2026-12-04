[Català](../../ca/teachers/qualificacions.md) | [Castellano](../../es/teachers/qualificacions.md) | [English](qualificacions.md)

---

# Evaluation: Record grades by learning outcome

This guide explains how teachers record and review the grades for their subjects in the **Evaluation by group and subject** view, where each student is graded **learning outcome (LO) by learning outcome** and the system computes the subject grade.

---

## Contents

1. [Access](#access)
2. [Finding your grade session](#finding-your-grade-session)
3. [The grading grid](#the-grading-grid)
4. [Entering the outcome grades](#entering-the-outcome-grades)
5. [Locked outcomes](#locked-outcomes)
6. [The subject-grade columns](#the-subject-grade-columns)
7. [Passed and failed summary](#passed-and-failed-summary)
8. [Provisional grades](#provisional-grades)
9. [Applying the changes](#applying-the-changes)
10. [The evaluation analysis](#the-evaluation-analysis)
11. [When more than one person teaches the subject](#when-more-than-one-person-teaches-the-subject)
12. [Evaluation states](#evaluation-states)
13. [How the grade is computed](#how-the-grade-is-computed)

---

## Access

**Planning and Grading → Grades → Evaluation by group and subject**

---

## Finding your grade session

The view shows the list of **grade sessions** grouped first by **Round** (1a, 2a…) and then by **Group**, so you can quickly find the one you need.

Each session corresponds to a combination of **group + subject + round**. Expand the round and the group and click the row of your subject to open it.

![Grade session list grouped by round and group](../../assets/teachers/teachers-01-llista-sessions.png)

> **Tip:** You can filter or search by group, subject or round in the top bar. The **State** column shows whether the session is open, in the board stage, published or finalised (see [Evaluation states](#evaluation-states)).

---

## The grading grid

Opening the session shows a spreadsheet-like grid:

- **Rows:** one student per row, with photo, first name and last name.
- **Outcome columns:** one column per learning outcome of the subject, with its acronym and its weight (for example, **RA1-60%**).
- **External column:** the work-placement grade (external part), when the subject has one.
- **Subject-grade columns:** **Override Internal**, **Internal**, **Final** and **Comments** (see [The subject-grade columns](#the-subject-grade-columns)).

![Overview of the grading grid](../../assets/teachers/teachers-02-graella.png)

The cell colours help you read it at a glance:

- **Green:** grade equal to or above 5 (pass).
- **Red:** grade below 5 (fail).
- **White:** not informed yet.

---

## Entering the outcome grades

The grid works like a spreadsheet. To enter the grades:

- **Type:** click a cell and start typing, or double-click it (or press **Enter**) to edit its value.
- **Move around:** use the keyboard **arrows**; **Enter** moves down to the next row and **Tab** moves to the column on the right.
- **Clear:** select the cell and press **Del**.
- **Paste from a spreadsheet:** copy a block of grades (for example from Excel or Google Sheets) and paste it (**Ctrl+V**) on the starting cell; the block fills in automatically downwards and to the right.

Grades are whole numbers from **0 to 10**.

![Editing an outcome cell in the grid](../../assets/teachers/teachers-03-edicio-cel-la.png)

> **Important:** The changes you make in the grid are **not saved** until you press **Apply changes** (see [Applying the changes](#applying-the-changes)).

---

## Locked outcomes

If a student **already passed an outcome in an earlier evaluation with a definitive grade** (5 or more), it cannot be assessed again. The cell is shown in **green with a padlock** with the grade they had; it cannot be edited, cleared or pasted over.

Outcomes **failed** (below 5) or with a **provisional** grade in an earlier evaluation can be assessed again: the cell starts from the previous grade, which you can change.

![Outcome locked with the padlock for passed in an earlier round](../../assets/teachers/teachers-04-ra-bloquejat.png)

---

## The subject-grade columns

To the right of the outcome columns are the columns that summarise the subject grade:

| Column | Meaning |
|--------|---------|
| **External** | Work-placement grade (external part). Informed manually, like another outcome. |
| **Override Internal** | Checkbox to **override the internal grade**. When ticked, you can set the internal grade manually instead of letting it be computed from the outcomes. |
| **Internal** | **Internal grade**, computed automatically from the outcomes according to their weights. |
| **Final** | **Final grade** of the subject, combining the internal and external grades according to the planning percentages. A grade followed by **CV** means the subject is convalidated for that student: it counts as passed with the convalidation's grade. **CV** alone means it was convalidated without a grade: passed, but with no grade to count towards the average. |
| **Comments** | Free per-student remark (optional). |

![Subject-grade columns: External, Override Internal, Internal, Final and Comments](../../assets/teachers/teachers-05-columnes-nota.png)

---

## Passed and failed summary

At the **foot of the grid**, under each outcome column, **External**, **Internal** and **Final**, you have the group's counts:

| Row | What it counts |
|-----|----------------|
| **Students passed** | Students with a grade of 5 or more, as a number and a percentage. |
| **Students failed** | Students with a grade below 5, as a number and a percentage. |
| **Students evaluated** | Passed plus failed: the 100% of the percentages. |
| **Students not evaluated** | Students with no grade yet in that column. |
| **Of which provisional** | Provisional grades (in **Internal**, those marked with an asterisk). Only shown when there is one. |
| **Students convalidated** | Students with the module convalidated and no grade in that column. In **Internal** and **Final** they count as passed. Only shown when there is one. |
| **Total students** | Every student in the grid. |

- It counts everything the grid shows, provisional grades and outcomes passed in earlier evaluations included.
- The outcome columns and **External** are recounted as you type. **Internal** and **Final** stay greyed until you apply the changes.
- When the module has a work-placement part, **Final** has no data until that grade is entered. When it has none, the **External** column is not counted.
- In the second sitting, the total is the students who sit it.

---

## Provisional grades

**A provisional subject grade.** While there are **outcomes still to be evaluated**, the internal grade is shown **in italics with an asterisk** (`*`): it has been computed only with the outcomes already evaluated and may change when you inform the missing ones. The final grade only appears once every outcome is evaluated.

**A provisional outcome grade.** You can mark the grade of an outcome as provisional when it is still waiting for something (a submission, a resit…); the student sees it with the asterisk in the portal:

- **One grade:** type the grade followed by `*` or `p` (for example `6*` or `6p`). The cell shows `6*` in italics. Typing the grade again without the mark makes it final.
- **The whole outcome:** tick **Provisional** in the outcome's column header. Every grade of that outcome becomes provisional, also those you enter later, while the box stays ticked. Untick it to enter final grades again.

The hint above the grid reminds you of both ways. They only appear when the evaluation allows provisional grades, which is the default; the Head of Studies decides it for a group's whole evaluation. A student with any provisional grade in a module also sits that module's second sitting.

![The "Provisional" box ticked on RA3 (1) and the hint above the grid (2)](../../assets/teachers/teachers-08-provisional.png)

In the image, **(1)** is the **Provisional** box of an outcome and **(2)** the hint.

---

## Applying the changes

The grid works with a **local draft**: everything you type, paste or clear is stored temporarily and is not sent to the system until you press the **Apply changes** button.

- While there are pending changes, the computed columns (Internal, Final) are shown in **grey** until you apply.
- When you press **Apply changes**, everything is saved at once and the system recomputes the subject grades.
- If you try to **leave the view or move to another session** with the arrows at the top **without applying**, the system warns you so you do not lose your work: **Stay** keeps you in the session with your changes, **Leave and discard** drops them.

![Apply changes button with pending changes](../../assets/teachers/teachers-06-aplicar-canvis.png)

---

## The evaluation analysis

Besides the grades, each evaluation of each subject needs its **analysis**, below the grid:

- **Results analysis**
- **Improvement proposals**
- **Planning accomplishment**
- **Harmonization analysis**: only mandatory when other groups of the study have the subject with a different team of teachers.

![The red banner and the analysis fields](../../assets/teachers/teachers-09-analisi.png)

The figures for the results analysis are in the [passed and failed summary](#passed-and-failed-summary).

While any part is missing, a **red banner** above the grid says how many you have written and which are missing; **Write it now** takes you to the fields. Every time you apply grades with the analysis pending a window opens to write it (you can choose **Later**), and the task stays in your daily summary until it is complete. The grades are saved anyway.

It can be written until the evaluation is finalised. Without it the group does not move to the board (unless the Head of Studies forces it), the tutor cannot send the minute for approval and the evaluation cannot be finalised.

---

## When more than one person teaches the subject

Every teacher of the subject in the group shares **the same session**: they can give grades and comments, write the analysis (a single one) and answer claims. The **Teachers** column and field say who they are.

If somebody else changes a grade, a comment or a text while you had it open, EMS never overwrites it silently: for grades, a window shows their value and yours and you can choose **Overwrite with mine** or **Cancel**; for the analysis, nothing is saved and you see their text, with yours still on screen.

---

## Evaluation states

Each grade session has a **state** that determines who can edit it:

| State | Who can edit |
|-------|--------------|
| **Open** | The teachers of the subject and the group's tutor can enter and modify grades. |
| **Board** | Only the **tutor** (and the administration) can edit; teachers can only view. |
| **Ready to publish** | Neither teachers nor the tutor can change anything (grades, comments or analysis); only the Head of Studies, the Director and the administrator correct grades. |
| **Published** | The grades are visible to students and families in the portal, and the claims period is open. Only the **administration** can edit them. |
| **Finalised** | Only the **administration**. |

The tutor who follows a student can also edit that student's grades in a session of another group (for example, a 1st-year subject of a 2nd-year student) while it is open or in the board stage.

The Head of Studies changes the state. If you do not have permission in the session's state, you will see the grades but will not be able to modify them.

![Grade session state in the header](../../assets/teachers/teachers-07-estat.png)

---

## How the grade is computed

- **Internal grade:** weighted average of the **evaluated** outcomes according to their weights, on a 0-to-10 scale. If any outcome is still to be evaluated, it is computed only with the evaluated ones and is **provisional** (see [Provisional grades](#provisional-grades)). If any evaluated outcome is failed (below 5), the internal grade is **capped at 4** (the subject cannot be passed with a failed or pending outcome).
- **Work-placement grade:** informed manually in the **External** column.
- **Final grade:** combines the internal and external grades according to the [planning](planning.md) percentages. To pass the subject **both parts must be passed**; if one part is failed, the final grade is capped at 4.
- **Overriding the internal grade:** if you tick the **Override Internal** checkbox, you can set the internal grade manually instead of letting it be computed from the outcomes.

---

## Students with a convalidated subject

When the secretariat completes the convalidation of a subject you teach, you get a notice (in Odoo's inbox or by email, as your preferences say) about the student, with the grade and the convalidation's registration number. It is only for your information: there is nothing to mark as done. From then on the student no longer takes the subject: they leave your attendance lists and the open grade session, even if you had already graded them. Rounds already closed keep them, with the grade followed by **CV**.

---

[← Back to the teachers index](index.md)
