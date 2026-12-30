[Català](../../ca/head_of_studies/academic-history.md) | [Castellano](../../es/head_of_studies/academic-history.md) | [English](academic-history.md)

---

# Academic history: cohort queries

The **academic history** keeps one permanent record per student and course: study, group, subjects with their grades per learning outcome, attendance and academic result. It is generated automatically (at each withdrawal and at the course transition) as a **frozen copy** of the grades subsystem, so it survives the yearly cleanup of operational data.

As Head of Studies or Director you have **access to the whole history**: cohort-level queries, and applying a grade review to a course already closed.

---

## Where to find it

**Planning and Grading → Evaluations → Academic history** lists every record, grouped by course by default.

![Academic history list, grouped by course, with the academic result of each record](../../assets/head_of_studies/hos-academic-history-list.png)

Also, on any student's form, the **Academic history** section, at the end of the **Studies** tab, shows that student's records — including **former students** (alumni and withdrawals), whose Studies tab keeps just this section as their permanent record.

Cycles a student studied under a **previous curriculum** (the LOE cycles by units, UF, that SAGA managed) are kept as printed on their academic history or grades certificate. They show as one more line of the student's **Academic history**, with **Previous curriculum** ticked, and **Planning and Grading → Evaluations → Previous curricula** for all of them. The secretariat adds them (see the secretariat's academic history manual).

## Useful queries

- **Group by course + study:** results of each cohort, year by year.
- **Academic result filters:** *Fully passed*, *Partially passed*, *Repeating*, *Withdrawn* — e.g. how many students of a study repeated in a given course.
- **Title obtained:** every student who obtained the title in a course.
- **Placement pending:** modules whose work placement (EM) is still to be done, or to be repeated.

## How to read the grades

- A module's state and final grade follow the same criteria as Esfer@:
  - **Some outcome not graded:** the module is **Not passed** and has no final grade.
  - **Every outcome graded and some failed:** **Not passed**, with the final grade (4 at most), even with the work placement still to be done.
  - **Every outcome passed and the placement still to be done:** **Pending qualification (PQ)**, with no final grade.
  - **Every outcome passed with no placement, or with it passed:** **Passed**, with the final grade.
  - **Failed placement:** **Not passed** until it is done again and passed.

  With no final grade the column is empty or reads **PQ**: never a 0. The **EM** column reads **PQ** while the placement is pending, and is empty in modules without one.
- The stored **weights** (internal/EM and per RA) are the ones in force that course: the history is self-contained and keeps its meaning even if a later teaching plan changes the weights.
- The **academic result** is proposed automatically from grades and the destination enrollment; secretariat/administrators may have adjusted it by hand.
- A record marked **Current course** belongs to a course not closed yet: it only holds the subjects convalidated so far, with no academic result. The **Current course** and **Closed courses** filters tell them apart in queries.
- A **convalidated** subject carries the convalidation's grade, the **CV** mark and its **convalidation file** (CONV number). A module convalidated with the work placement pending shows as **Pending qualification (PQ)**, with the centre grade and the grade of each learning outcome, until the placement is graded.

## Applying a grade review

A grade review corrects the academic history of a course already closed: the grade of a subject through its learning outcomes, a subject missing from a record, or a subject that should not be there.

Open the student's record for that course and click **Grade review**. The full step-by-step is in the [secretariat manual](../secretary/academic-history.md#applying-a-grade-review) — the screen and the rules are the same for both roles.

## Adding a previous record

A course from before EMS, taken at another centre or at this one, is added to the history from the student's form, in the **Actions → Add a previous record** dropdown, from the Esfera academic record (PDF) or, with any other certificate, module by module. The same entry adds studies of any level and year without modules, kept with the document that gives them legal validity (e.g. foreign studies homologated to ESO), and a cycle of a previous curriculum. The full step by step is in the [secretariat manual](../secretary/academic-history.md#adding-a-previous-record). These records carry the **Previous record** ribbon, and the **Previous records** filter sets them apart in queries. A previous record or a previous curriculum record added by mistake is deleted from its **Actions → Delete**, after a confirmation (see the [secretariat manual](../secretary/academic-history.md#deleting-a-record-added-by-mistake)).

---

[← Back to main index](index.md)
