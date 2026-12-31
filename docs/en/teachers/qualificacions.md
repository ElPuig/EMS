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
11. [Saving the grades](#saving-the-grades)
12. [The evaluation analysis](#the-evaluation-analysis)
13. [Working with a spreadsheet](#working-with-a-spreadsheet)
14. [When more than one person teaches the subject](#when-more-than-one-person-teaches-the-subject)
15. [Reinforcement groups](#reinforcement-groups)
16. [Evaluation states](#evaluation-states)
17. [How the grade is computed](#how-the-grade-is-computed)

---

## Access

**Planning and Grading → Evaluations → Evaluation list**

---

## Finding your grade session

**Planning and Grading → Evaluations → Evaluation list** is a list with **one line per group and round**, grouped by round. You can search for a group, filter by state, see only **My groups** (those you tutor) or group by study or state. The **Ready for the board** column says, while the evaluation is open, whether every subject has its grades and its analysis; hover over a **No** to see which ones to check.

Click your group's line. The screen depends on the evaluation's **state** (see [Evaluation states](#evaluation-states)):

- **Open:** your subjects in that group, **one by one**, with the **◀ ▶** arrows or the list at the top. The group's tutor (and whoever is above them) also has only the subjects they teach there, plus the **By student** tab with all their students' grades, for reference only; if they teach none, they get that view straight away.
- **Board and later:** the **group's students one by one**, with all their subjects, as the tutor sees them, **read only** (unless your role may edit in that state).

The bar at the top always has **← Evaluations**, the group, how far the evaluation is and, from the board on, **Open the minute**. Each evaluation has its own address: you can reload the page or bookmark it.

![List of evaluations](../../assets/teachers/teachers-01-llista-sessions.png)

## The evaluation's messages

Beside the screen (below it, on a narrow one) are the **evaluation's messages**, where the whole teaching team can write, for instance if somebody cannot attend the board. A message does not email everybody: only whoever you mention with **@**.

---

## The grading grid

Opening the session shows a spreadsheet-like grid:

- **Rows:** one student per row, with photo, first name and last name. Click the photo or the name to open the student's form in a new browser tab.
- **Outcome columns:** one column per learning outcome of the subject, with its acronym and its weight (for example, **RA1-60%**). The weight comes from the module's [planning](planning.md); one created or changed later also reaches the evaluations not yet published, and so do the learning outcomes added to the module afterwards. Every module of a PFI profile, general modules included, has the learning outcomes of its official curriculum, so its grid lists its students like any other.
- **External column:** the work-placement grade (external part), when the subject has one.
- **Subject-grade columns:** **Internal**, **Final** and **Comments** (see [The subject-grade columns](#the-subject-grade-columns)).

![Overview of the grading grid](../../assets/teachers/teachers-02-graella.png)

**Students of another group.** If you grade somebody who belongs to another group, their row starts with an arrow icon; hover over it to see which board discusses them. Grade them as usual: you will not find them in this group's board.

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

> Grades **save on their own** (see [Saving the grades](#saving-the-grades)).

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
- In the evaluation you set it in, you can correct it, also by accepting a claim. Once it is **carried over** from the previous one, only the Head of Studies removes it, until the evaluation is published.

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
| **Final** | **Final grade** of the subject, combining the internal and external grades according to the planning percentages. A grade followed by **CV** means the subject is convalidated for that student: it counts as passed with the convalidation's grade. **CV** alone means it was convalidated without a grade: passed, but with no grade to count towards the average. **PQ CV** means it was convalidated with the work placement pending: the final grade comes once the placement is graded. |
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
| **Students who did not sit** | Second sitting only: students who did not sit in that column. Those whose work placement is pending are in **Students not evaluated**. |
| **Of which orientative** | Orientative grades (in **Internal**, those marked with an asterisk). Only shown when there is one. |
| **Students convalidated** | Students with the module convalidated. The teachers have not evaluated them: they are counted apart and left out of the percentages. Only shown when there is one. |
| **Convalidation requested** | Students who have asked to convalidate the module and wait for the resolution (**VR**). They are counted apart and left out of the percentages. Only shown when there is one. |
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

## Saving the grades

There is no save button: the grid **saves on its own** a moment after your last change and when you leave (to another subject, the list or another menu). You can keep typing while it saves.

- Above the grid you see the state: **Pending changes…**, **Saving…** or **Saved**. While changes are pending, **Internal** and **Final** are greyed.
- If it cannot save, **Not saved** appears with **Retry**.
- If somebody else changed any of those grades while you had them open, you choose **Overwrite with mine** or **Cancel**.
- While typing in a cell, **Esc** discards what you are typing.

---

## The evaluation analysis

Besides the grades, each evaluation of each subject needs its **analysis**, below the grid:

- **Results analysis**
- **Improvement proposals**
- **Planning accomplishment**
- **Harmonization analysis**: only mandatory when other groups of the study have the subject with a different team of teachers.

![The red banner and the analysis fields](../../assets/teachers/teachers-09-analisi.png)

The figures for the results analysis are in the [passed and failed summary](#passed-and-failed-summary).

After the board, the Department Chief and the Seminar Chief read what you wrote next to the results to write the [department's analysis](../department_chiefs/evaluation-results.md).

While any part is missing, a **red banner** above the grid says how many you have written and which are missing; **Write it now** takes you to the fields. Every time you apply grades with the analysis pending a window opens to write it (you can choose **Later**), and the task stays in your daily summary until it is complete. The grades are saved anyway.

You write it until the group moves to the board. **In the board only the tutor writes it**: if you have not finished it, send them your texts; your daily summary keeps the task **Send the evaluation analysis to the tutor** until it is complete. It cannot be written while the evaluation is ready to publish, and once published you can complete it again until it is finalised.

Without it the group does not move to the board (unless the Head of Studies forces it), the tutor cannot send the minute for approval and the evaluation cannot be finalised.

---

## Working with a spreadsheet

You can put the grades, the comments and the evaluation analysis in a spreadsheet (Excel or LibreOffice) and upload it to EMS afterwards. You find it in the **Actions** dropdown of the evaluation screen's top bar, for the module on screen, while you can enter grades:

![The Actions dropdown with Download template and Upload grades](../../assets/teachers/teachers-12-full-de-calcul-accions.png)

### Downloading the template

**Actions → Download template** downloads an `.xlsx` file with what EMS holds now:

- One row per student with **IDALU**, **Last name**, **First name** and **Email**.
- One column per learning outcome, in the grid's order; **External**, when the planning gives the work placement a weight; and **Comments**.
- Grey cells are outcomes passed in an earlier evaluation: they cannot be changed and are ignored on upload.
- Grey cells reading **VR** belong to a student whose convalidation is requested: on upload their grades are ignored and only the comment is read.
- Under the students, the **Evaluation analysis (mandatory)**: one row per section, with the text on the right. When you cannot write it in the evaluation's current state, its cells are grey.

### Filling it in

- In each outcome or External cell type a number from 0 to 10; decimals are rounded as in the grid (6.49 is a 6 and 6.5 a 7). For the loss of the right to continuous assessment type **P** (not in the second sitting, nor in External).
- Whether a grade is orientative is marked in the grid, on the outcome's column: it is not typed in the sheet (**6\*** is not a valid grade).
- An empty cell changes nothing.
- You can sort the rows and add rows and columns of your own (for instance, a list that also has the students repeating the module). Only this grade session's students and columns are read; the rest is ignored.
- Each student is found by the **IDALU** or, when it is empty or matches no one of the session, by the **Email**. The name columns are for reference only. The IDALU and Email headers carry a note saying so.

### Uploading it

1. **Actions → Upload grades**, choose the file and click **Continue**.
2. Check the summary: how many grades, comments and analysis sections will change, how many cells and rows are ignored, and the list of those that are not imported and why.
3. Click **Import**. The grid shows the new grades.

![The import confirmation, with the summary and the cells that are not imported](../../assets/teachers/teachers-13-full-de-calcul-confirmacio.png)

**Import** only appears when the file changes something. A file downloaded from another grade session is refused: download the template of the session you want to upload it to.

---

## When more than one person teaches the subject

Every teacher of the subject in the group shares **the same session**: they can give grades and comments, write the analysis (a single one) and answer claims. The **Teachers** column and field say who they are.

If somebody else changes a grade, a comment or a text while you had it open, EMS never overwrites it silently: for grades, a window shows their value and yours and you can choose **Overwrite with mine** or **Cancel**; for the analysis, nothing is saved and you see their text, with yours still on screen.

## Reinforcement groups

If you teach a subject in a **reinforcement group**, that group has **its own line** in the evaluation list and you grade your subject there while the evaluation is open, as in any other group. A reinforcement group has no board of its own: from the board on, its students' grades appear with their other subjects in the evaluation of their **main group**, and their tutor takes over from there. The evaluation of a reinforcement group moves to the next state together with its main group.

---

## Evaluation states

Each evaluation (a group and a round) has a **state** that determines who can edit it:

| State | Who can edit |
|-------|--------------|
| **Open** | The teachers of the subject enter and modify grades (the Head of Studies can correct them too). The tutor looks at all of them but edits only those of the subjects they teach. |
| **Board** | The **tutor** edits from the moment they start the board's session, as can the Head of Studies and the administration; teachers see the students' view, read only. |
| **Ready to publish** | Neither teachers nor the tutor can change anything (grades, comments or analysis); only the Head of Studies, the Director and the administrator correct grades. |
| **Published** | The grades are visible to students and families in the portal, and the claims period is open. Only the **administration** can edit them. |
| **Finalised** | Only the **administration**. The 3rd evaluation is finalised with every grade entered and definitive (a 0 if needed); only the work placement may stay pending. |

The tutor who follows a student can also edit that student's grades in a session of another group (for example, a 1st-year subject of a 2nd-year student), once the evaluation of the student's group is at the board.

The Head of Studies changes the state. If you do not have permission in the session's state, you will see the grades but will not be able to modify them. If you find a mistake once it is **Ready to publish** or **Published**, [request a grade change](grade-change-requests.md).

**Who can look at the board.** From the board on, every teacher of the group sees the students' view with what is written for the minute, and can open it. Guidance and the coexistence coordination see the evaluations of every group. Both read only. Whoever has nothing to do with a group does not see its evaluations.

![The evaluation's state on the top bar](../../assets/teachers/teachers-07-estat.png)

---

## How the grade is computed

- **Internal grade:** weighted average of the **evaluated** outcomes according to their weights, on a 0-to-10 scale. If any outcome is still to be evaluated, it is computed only with the evaluated ones and is **orientative** (see [Orientative grades](#orientative-grades)). If any evaluated outcome is failed (below 5), the internal grade is **capped at 4** (the subject cannot be passed with a failed or pending outcome).
- **Work-placement grade:** informed manually in the **External** column.
- **Final grade:** combines the internal and external grades according to the [planning](planning.md) percentages. To pass the subject **both parts must be passed**; if one part is failed, the final grade is capped at 4.
- **The internal grade cannot be typed by hand:** it always comes from the outcomes. In an exceptional case only the Head of Studies (until the evaluation is published) or the administration can override it.

---

## Students with a convalidated subject

From the moment the student requests the convalidation until it is resolved, their row reads **VR** (*convalidation requested*) in every grade of the subject, in every evaluation of the course. Nobody can grade them meanwhile, but you can still write the comment. They do not count in the percentages, and their grade is not needed to take the subject to the board. If you had already entered grades, they are kept and shown again if the convalidation is refused.

![A student with the convalidation requested, with VR (CS in the screenshot) in every grade, and their row in the counts](../../assets/teachers/teachers-14-convalidacio-sollicitada.png)

When the secretariat completes the convalidation of a subject you teach, you get a notice (in Odoo's inbox or by email, as your preferences say) about the student, with the grade and the convalidation's registration number. It is only for your information: there is nothing to mark as done. From then on the student no longer takes the subject: they leave your attendance lists and the open grade session, even if you had already graded them. Rounds already closed keep them, with the grade followed by **CV**. If it was convalidated with the work placement pending, they show the outcomes' grades of the resolution, with a padlock because they cannot be changed, and **PQ CV** as the final grade.

---

[← Back to the teachers index](index.md)
