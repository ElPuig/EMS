[Català](../../ca/head_of_studies/attendance-reports.md) | [Castellano](../../es/head_of_studies/attendance-reports.md) | [English](attendance-reports.md)

---

# Attendance Reports

**Attendance → Reports** opens the **Attendance reports** screen: a pivot table you can explore and export
yourself, plus 3 printable PDF reports (by group, by student, by subject) reachable from its header.

**Required role:** Head of Studies / Deputy Head of Studies / Director

---

## Exploring Attendance Reports

1. Navigate to **Attendance → Reports**. It opens directly on a **pivot table**. As Head of Studies or
   Deputy you see the students of **your area**: those of the studies managed by your area's departments
   (the **Managed by the department** field of each study), plus those of the tutors who report to you.
   The Director sees the **whole centre**. Like any teacher, you also see your own subjects.
2. The table groups by **subject, then student**. It opens unfolded down to the students;
   click a row to fold or unfold it. When there are too many rows to show at once, a blue notice says that
   some are folded: unfold the ones you need, or narrow the table down with the filters. The main number
   is the **% of absences per student** — **Count** (number of sessions counted) and **Strike count** are
   shown alongside it, so you can tell whether a 33% comes from 3 sessions or from 30, and whether it comes
   with disciplinary strikes attached. A subject your schedule splits into parts taught apart (its
   **topic**, e.g. the Physical Education of a CFGB module) is listed as a subject of its own, as
   "Subject - Topic".
3. Use the search bar to filter further (by student, group, subject or status), and **Group By** to change
   how the table is folded — e.g. by group to compare assistance rates across the school. The group is the student's own group on the date of each session: a session shared by several groups counts each student only in their own group.

   ![Attendance reports pivot table, expanded by subject and student](../../assets/head_of_studies/hos-attendance-reports-pivot.png)
4. Use the **spreadsheet/download icon** in the header to export the current pivot to Excel.
5. Switch to the **graph** view (top-right icons) for a visual breakdown — by default it shows the
   **% of absence per subject** across what you see, so you can spot which subjects have the highest
   absenteeism at a glance. The graph shows one measure at a time — use the **Measures** dropdown in its
   header to switch to **Strike count** if you want to see disciplinary strikes per subject instead.

---

## From a Student's File

To look at a single student's attendance, open their file and click the **Attendance** button at the top, next to **Meetings** and **Relations**. It opens the same pivot table, already filtered on that student (the **Student** filter in the search bar, which you can remove with its **×**). For a student of your area you'll see every subject. The graph view and the PDF reports work exactly as described in this manual.

![The Attendance button on a student's file](../../assets/tutors/tutor-informes-02-boto-fitxa.png)

![Attendance pivot table filtered on one student](../../assets/tutors/tutor-informes-03-alumne.png)

---

## Printing a PDF Report

On the **Attendance reports** screen, click the **printer** button, the last one in the row above the table
(next to the download one), also in the graph view. It's also in the **⚙ (gear)** menu, as **Print attendance
report**. If the table is filtered on a student, a group or a subject (in the search bar), the form opens on
that report with it already selected: from a student's file, for instance, it's that student's report. In the form, pick the **Report type** — by group, by student, or by subject — and the fields adapt
to your choice. The lists offer exactly the students, groups and subjects you see on the pivot table
(current course only), and the PDF covers the same sessions as the table.

**Attendance report (by group):**
1. Pick a **Group**.
2. The **Tutor** and the **From**/**To** dates fill in automatically from the group and its full session
   range.
3. Click **Print**. The PDF opens with an overall assistance/absence breakdown, a per-status count, and any
   session notes recorded for the period. It covers the group's students, in the group each one belonged to on the date of each session.

**Attendance report (by student):**
1. Pick a **Student**.
2. The **Tutor** and the **From**/**To** dates fill in automatically from the student and their full
   session range.
3. Click **Print**. The PDF opens with an overall assistance/absence breakdown, a per-status count, and any
   session notes recorded for the period.

**Attendance report (by subject):**
1. Pick a **Subject**.
2. The **Groups** field fills in automatically with every group that teaches the subject, and **Tutors**
   shows their tutors for reference. Remove any groups you don't want in the report — **Groups** stays
   editable.
3. The **From**/**To** dates fill in automatically to cover the full session range for your selection.
4. Click **Print**. The PDF opens with an overall assistance/absence breakdown, a per-status count, and any
   session notes recorded for the period.

**For any report type**, two controls govern the per-line detail in the PDF:
- **Detail statuses** — which statuses appear in the "Details" tables. It defaults to absence-related
  statuses only (**Miss**, **Justified Miss**, **Severe Delay**) so the report stays a manageable size;
  add more and a warning appears that the report may become slow to generate for large selections.
- **Include strikes** (on by default) — adds tables of the disciplinary strikes recorded during the period.
- **Length** — a report can have up to 1,000 pages. If yours would have more, a message says how many;
  choose a shorter period, fewer groups or fewer detail statuses.

The downloaded PDF is named after the report and the selected student, group or subject (e.g. `Attendance report_ by student_Name_Surname.pdf`), so several downloads can be told apart.

---

[← Back to Head of Studies manuals](index.md)
