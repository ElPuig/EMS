[Català](../../ca/teachers/qualificacions.md) | [Castellano](../../es/teachers/qualificacions.md) | [English](qualificacions.md)

---

# Evaluation: Record grades by learning outcome

This guide explains how teachers record and review the grades for their subjects in the **Evaluation** view, where each student is graded **learning outcome (LO) by learning outcome** and the system computes the subject grade.

---

## Contents

1. [Access](#access)
2. [Finding your grade session](#finding-your-grade-session)
3. [The grading grid](#the-grading-grid)
4. [Entering the outcome grades](#entering-the-outcome-grades)
5. [Locked outcomes](#locked-outcomes)
6. [Loss of the right to continuous assessment (PDAC)](#loss-of-the-right-to-continuous-assessment-pdac)
7. [Second sitting](#second-sitting)
8. [The subject-grade columns](#the-subject-grade-columns)
9. [Passed and failed summary](#passed-and-failed-summary)
10. [Orientative grades](#orientative-grades)
11. [Applying the changes](#applying-the-changes)
12. [The evaluation analysis](#the-evaluation-analysis)
13. [When more than one person teaches the subject](#when-more-than-one-person-teaches-the-subject)
14. [Evaluation states](#evaluation-states)
15. [How the grade is computed](#how-the-grade-is-computed)

---

## Access

**Planning and Grading → Grades → Evaluation**

---

## Finding your grade session

The **Evaluation** entry lists **one line per evaluation** (a group and a round), grouped by the evaluation's number (1a, 2a…). Click the line of your group to open it. It is the same entry for everybody; what opens depends on the **state** of the evaluation (see [Evaluation states](#evaluation-states)): Inside an evaluation, the **← Evaluations** button takes you back to the list.

- **Open (grading):** your subjects in that group, **one by one**. At the top there is a pager (the **◀ ▶** arrows, the list of subjects and a counter such as *1 / 2*) to move between the subjects you teach the group. You only see yours.
- **Board and later:** the **students one by one**, with all their subjects, exactly as the group's tutor sees them, but **read only** (you cannot change anything unless your role may edit in that state). The **By subject** tab takes you to the subject form (statistics and analysis), which you can also read. Only the group's own students appear.

![Evaluation list grouped by round](../../assets/teachers/teachers-01-llista-sessions.png)

> **Tip:** Type part of the group's name in the search box to find it. The badge next to each group shows the state of its evaluation.

---

## The grading grid

Opening the session shows a spreadsheet-like grid:

- **Rows:** one student per row, with photo, first name and last name.
- **Outcome columns:** one column per learning outcome of the subject, with its acronym and its weight (for example, **RA1-60%**).
- **External column:** the work-placement grade (external part), when the subject has one.
- **Subject-grade columns:** **Internal**, **Final** and **Comments** (see [The subject-grade columns](#the-subject-grade-columns)).

![Overview of the grading grid](../../assets/teachers/teachers-02-graella.png)

**Students of another group.** If you grade somebody who belongs to another group, their row shows that group's name next to the surname. Grade them as usual: they are discussed at their own group's board, so you will not find them in this group's board.

The cell colours help you read it at a glance:

- **Green:** grade equal to or above 5 (pass).
- **Red:** grade below 5 (fail).
- **White:** not informed yet.

---

## Entering the outcome grades

The grid works like a spreadsheet. To enter the grades:

- **Type:** click a cell and start typing, or double-click it (or press **Enter**) to edit its value.
- **Move around:** use the keyboard **arrows**; **Enter** moves down to the next row, **Tab** moves to the column on the right and **Shift+Tab** to the one on the left.
- **Keep or discard:** what you type in a cell is kept when you leave it, with the keyboard or by clicking another cell; **Esc** discards it.
- **Clear:** select the cell and press **Del**.
- **Paste from a spreadsheet:** copy a block of grades (for example from Excel or Google Sheets) and paste it (**Ctrl+V**) on the starting cell; the block fills in automatically downwards and to the right.

Grades are whole numbers from **0 to 10**.

![Editing an outcome cell in the grid](../../assets/teachers/teachers-03-edicio-cel-la.png)

> **Important:** The changes you make in the grid are **not saved** until you press **Apply changes** (see [Applying the changes](#applying-the-changes)).

While a learning outcome has no grade, its cell reads **Pending**, and so does the **External** cell of a module with a work-placement weight. The **Internal** and **Final** columns also read **Pending** while the grade cannot be computed. Type the grade as usual; if you delete it, the cell is pending again.

---

## Locked outcomes

If a student **already passed an outcome in an earlier evaluation with a definitive grade** (5 or more), it cannot be assessed again. The cell is shown in **green with a padlock** with the grade they had; it cannot be edited, cleared or pasted over.

Outcomes **failed** (below 5) or with an **orientative** grade in an earlier evaluation can be assessed again: the cell starts from the previous grade, which you can change.

![Outcome locked with the padlock for passed in an earlier round](../../assets/teachers/teachers-04-ra-bloquejat.png)


---

## Loss of the right to continuous assessment (PDAC)

- Type **P** in the cell of each affected outcome: it reads **PDAC** and counts as a 1.
- **Whole module:** select the student's outcome cells (by dragging, or with Shift and the arrows) and type **P**: all of them are filled. Outcomes passed with a definitive grade do not change.
- There is no comment to write: the student and their family read, on the portal and the PDF, for instance "Loss of the right to continuous assessment: RA2, RA3.", or "whole module".
- It stays in the following evaluations. In the second sitting the cell is blank again and can be graded. There is no PDAC there: a student who does not sit is left blank.
- In the evaluation you set it in, you can correct it, also by accepting a claim. Once it is **carried over** from the previous one, only the Head of Studies removes it, while the evaluation is **Ready to publish**.

![Grid with a student's PDAC](../../assets/teachers/teachers-10-pdac.png)

---

## Second sitting

**In the second sitting** an outcome without a grade is not pending: its cell reads **Did not sit**. The module is failed, with the weighted average of the grades there are, 4 at most. There is nothing to type for a student who does not sit.

- **Sits some outcome:** the module gets a final grade (failed if any is left without a grade) and the sitting is used up.
- **Sits none:** **Final** reads **NP** and the sitting is not used up. **Internal** keeps the average of the outcomes already passed or, with none, reads **Did not sit**.

![Second sitting grid with outcomes not sat](../../assets/teachers/teachers-11-segona-convocatoria.png)

---

## The subject-grade columns

To the right of the outcome columns are the columns that summarise the subject grade:

| Column | Meaning |
|--------|---------|
| **External** | Work-placement grade (external part). Informed manually, like another outcome. |
| **Internal** | **Internal grade**, computed automatically from the outcomes according to their weights. |
| **Final** | **Final grade** of the subject, combining the internal and external grades according to the planning percentages. A grade followed by **CV** means the subject is convalidated for that student: it counts as passed with the convalidation's grade. **CV** alone means it was convalidated without a grade: passed, but with no grade to count towards the average. |
| **Comments** | Free per-student remark (optional). |

![Subject-grade columns: External, Internal, Final and Comments](../../assets/teachers/teachers-05-columnes-nota.png)

---

## Passed and failed summary

At the **foot of the grid**, under each outcome column, **External**, **Internal** and **Final**, you have the group's counts:

| Row | What it counts |
|-----|----------------|
| **Students passed** | Students with a grade of 5 or more, as a number and a percentage. |
| **Students failed** | Students with a grade below 5, as a number and a percentage. |
| **Students evaluated** | Passed plus failed: the 100% of the percentages. |
| **Students not evaluated** | Students with no grade yet in that column. |
| **Of which orientative** | Orientative grades (in **Internal**, those marked with an asterisk). Only shown when there is one. |
| **Students convalidated** | Students with the module convalidated and no grade in that column. In **Internal** and **Final** they count as passed. Only shown when there is one. |
| **Total students** | Every student in the grid. |

- It counts everything the grid shows, orientative grades and outcomes passed in earlier evaluations included.
- The outcome columns and **External** are recounted as you type. **Internal** and **Final** stay greyed until you apply the changes.
- When the module has a work-placement part, **Final** has no data until that grade is entered. When it has none, the **External** column is not counted.
- In the second sitting, the total is the students who sit it.

---

## Orientative grades

**An orientative subject grade.** While there are **outcomes still to be evaluated or with an orientative grade**, the internal grade is shown **in italics with an asterisk** (`*`): it has been computed only with the outcomes already evaluated and may change when you inform the missing ones. The final grade only appears once every outcome is evaluated, and carries the same asterisk while any of them is orientative.

**An orientative outcome grade.** You can mark the grade of an outcome as orientative when it is still waiting for something (a submission, a resit…); the student sees it with the asterisk in the portal:

It is marked for the **whole outcome**: tick **Orientative** in the column header. Every grade of that outcome becomes orientative, also those you enter later and those coming from a claim, the official import or students added afterwards, while the box stays ticked. Untick it to have final grades again. A single grade cannot be marked.

The hint above the grid reminds you of it. The box only appears when the evaluation allows orientative grades, which is the default; the Head of Studies decides it for a group's whole evaluation. A student with any orientative grade in a module also goes on to that module's next sitting.

![The "Orientative" box ticked on RA3 (1) and the hint above the grid (2)](../../assets/teachers/teachers-08-provisional.png)

In the image, **(1)** is the **Orientative** box of an outcome and **(2)** the hint.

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
| **Board** | Only the **tutor** (and the administration) can edit; teachers see the students' view, read only. |
| **Ready to publish** | Neither teachers nor the tutor can change anything (grades, comments or analysis); only the Head of Studies, the Director and the administrator correct grades. |
| **Published** | The grades are visible to students and families in the portal, and the claims period is open. Only the **administration** can edit them. |
| **Finalised** | Only the **administration**. |

The tutor who follows a student can also edit that student's grades in a session of another group (for example, a 1st-year subject of a 2nd-year student) while it is open or in the board stage.

The Head of Studies changes the state. If you do not have permission in the session's state, you will see the grades but will not be able to modify them.

![Grade session state in the header](../../assets/teachers/teachers-07-estat.png)

---

## How the grade is computed

- **Internal grade:** weighted average of the **evaluated** outcomes according to their weights, on a 0-to-10 scale. If any outcome is still to be evaluated, it is computed only with the evaluated ones and is **orientative** (see [Orientative grades](#orientative-grades)). If any evaluated outcome is failed (below 5), the internal grade is **capped at 4** (the subject cannot be passed with a failed or pending outcome).
- **Work-placement grade:** informed manually in the **External** column.
- **Final grade:** combines the internal and external grades according to the [planning](planning.md) percentages. To pass the subject **both parts must be passed**; if one part is failed, the final grade is capped at 4.
- **The internal grade cannot be typed by hand:** it always comes from the outcomes. In an exceptional case only the Head of Studies (while the evaluation is **Ready to publish**) or the administration can override it.

---

## Students with a convalidated subject

When the secretariat completes the convalidation of a subject you teach, you get a notice (in Odoo's inbox or by email, as your preferences say) about the student, with the grade and the convalidation's registration number. It is only for your information: there is nothing to mark as done. From then on the student no longer takes the subject: they leave your attendance lists and the open grade session, even if you had already graded them. Rounds already closed keep them, with the grade followed by **CV**.

---

[← Back to the teachers index](index.md)
