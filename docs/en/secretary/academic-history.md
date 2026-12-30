[Català](../../ca/secretary/academic-history.md) | [Castellano](../../es/secretary/academic-history.md) | [English](academic-history.md)

---

# Academic history: per-course student records

This guide explains the **academic history**: a permanent, per-course summary of each student (study, group, subjects with their grades per learning outcome, attendance and academic result). It is a **frozen copy** taken from the grades subsystem at the end of each course (or at the moment of a withdrawal), so it stays available after the operational data of the outgoing year is cleaned up during the course transition.

---

## Contents

1. [What the history contains](#what-the-history-contains)
2. [When records are created](#when-records-are-created)
3. [Consulting the history](#consulting-the-history)
4. [Adjusting the academic result](#adjusting-the-academic-result)
5. [Applying a grade review](#applying-a-grade-review)
6. [Adding a previous record](#adding-a-previous-record)
7. [Adding a previous curriculum record](#adding-a-previous-curriculum-record)
8. [Deleting a record added by mistake](#deleting-a-record-added-by-mistake)
9. [Pending placements](#pending-placements)

---

## What the history contains

One record per **student and course**, with three levels:

- **Course summary:** study, level, group, tutor and shift of that course, global attendance rate, number of attendance notifications sent to the family, academic result and whether the title was obtained that year.
- **Subjects:** one line per subject taken, with the group it was taken in (for an ESO optative, the optative itself, e.g. *Mediació (2n ESO)*), the internal grade, the work placement (EM) grade, the final grade, the state (**Passed / Not passed / Pending qualification**) and the frozen grading weights in force that course.
- **Learning outcomes (RA):** inside each subject, the grade of every RA round by round, with its weight.

> The history is a **copy, never recalculated**: the values are the ones the grades subsystem computed while the course was running, frozen with the weights of that year's teaching plan. Grades keep their meaning even if the plan changes in later years.

A module's state and final grade follow the same criteria as Esfer@:

- **Some outcome not graded:** the module is **Not passed** and has no final grade.
- **Every outcome graded and some failed:** **Not passed**, with the final grade (4 at most), even with the work placement still to be done.
- **Every outcome passed and the placement still to be done:** **Pending qualification (PQ)**, with no final grade.
- **Every outcome passed with no placement, or with it passed:** **Passed**, with the final grade.
- **Failed placement:** **Not passed** until it is done again and passed.

With no final grade the column is empty or reads **PQ**: never a 0. The **EM** column reads **PQ** while the placement is pending, and is empty in modules without one.

## When records are created

- **On a withdrawal:** the [withdrawal wizard](graduation-withdrawal.md) freezes the student's history **at that moment**, before detaching them from their group. A student leaving mid-course keeps the record of everything done until that day (subjects, grades, attendance), with the result **Withdrawn**. Once the history is frozen, the withdrawal **removes the student from everything operational**: their subject enrollments, the grade lines of the live sessions, the attendance lines and templates, and the group's delegate if it was them. From that moment they no longer appear in the group, in the evaluation matrix, in the attendance sessions or in the work placement grading — only in their academic history.
- **On the course transition:** the transition wizard (run by the administrator at the end of the course) generates the records of every active student before cleaning up the operational data.
- **When a convalidation is completed:** if the convalidation's course has no record yet, one is opened marked as **Current course**, holding only the convalidated subjects (grade, **CV** mark and CONV registration number), so teachers see the grade from day one. When the course is closed (transition, withdrawal or graduation) the record is completed with the rest of the subjects and the result, and loses the mark. A grade review cannot be applied to a current-course record: grades of the running course are corrected in the grade sessions. A module convalidated with the work placement pending shows as **Pending qualification (PQ)**, with the centre grade and the grade of each learning outcome, until the placement is graded.
- **From an academic certificate:** a course from before EMS, of this centre or another one, is added by hand, see [Adding a previous record](#adding-a-previous-record).

Re-running the generation never duplicates a record: the existing one is refreshed.

## Consulting the history

Two entry points:

- **Per student:** open the student's form — the **Academic history** section, at the end of the **Studies** tab, lists their records, ordered by study and course. For **former students** (alumni and withdrawals) the Studies tab stays visible with just this section: it is their permanent record.
- **Cohort queries:** **Planning and Grading → Evaluations → Academic history** lists every record. Filter or group by course, study, group or academic result — e.g. "all the students of study X in course Y", or every record with the **Title obtained** mark.

![A course record of the academic history, with its subjects tab and their grades](../../assets/secretary/academic-history-record.png)

## Adjusting the academic result

The **academic result** (*Fully passed*, *Partially passed*, *Repeating*, *Withdrawn*) is proposed automatically from the grades and the destination enrollment, but it is a plain field: secretariat and administrators can **adjust it by hand** on the record when the automatic proposal does not match reality (e.g. a study without enrollment flow resolved in September).

## Applying a grade review

A grade review corrects the academic history of a course already closed. Secretariat, administration, Head of Studies and Director may apply one.

1. Open **Planning and Grading → Evaluations → Academic history** and open the student's record for the course to correct.
2. Click **Grade review**.
3. Choose what the review does:
   - **Correct a subject:** pick the subject and set the **Resolved grade** of every learning outcome the review resolves.
   - **Add a missing subject:** pick the subject. Its weights and learning outcomes are proposed from the teaching plan of the study **for the same course being corrected** — not today's plan, so a correction on an old course always uses the weights that were actually in force then; fill in their grades.
   - **Remove a subject:** pick the subject to delete from the record.
4. Read **Result of the review**: the internal grade (grade of the centre), the state and the final grade the correction yields.
5. Read **Course result**: the proposed result is written on the record while **Update the course result** is ticked. Untick it to keep the current one.
6. Write the **Resolution** and click **Apply review**.

A subject is passed when every learning outcome is resolved at 5 or above. A subject whose work placement (EM) is not graded yet reads **Pending qualification (PQ)**; grade the placement from the work placement screen. *Repeating* and *Withdrawn* are not proposed by a grade review: adjust them by hand on the record.

### Forcing the internal grade manually

Esfera sometimes records a slightly different number than what the learning outcomes' own calculation yields (typically a rounding difference). Instead of having to make up outcome grades that happen to average out to that number, **Result of the review** shows the internal grade as two fields side by side: **Internal grade (calculated)**, always read-only, and **Internal grade (applied)**, always editable and starting equal to the calculated one — type the value Esfera has directly into the applied field.

The final grade recomputes automatically from that forced value (same as always, combined with the work placement grade when the subject has one). The state (passed/not passed) **never changes** because of the override — it keeps depending only on the learning outcomes. That's why the system won't let you force a grade of 5 or above when a learning outcome is failed, nor one below 5 when every learning outcome already passes — only the exact number within whichever side the outcomes already determine can be adjusted.

The subject keeps the date, the author and the text of the last review applied to it, and the **Corrected by a grade review** filter of the history list shows the records with at least one. The detail of every change is recorded in the student's log.

![The grade review wizard, with the learning-outcome grid and the result it yields](../../assets/secretary/academic-history-grade-review.png)

## Adding a previous record

When a student has courses taken before the history was kept in EMS, either at another centre (e.g. they come to take the second year after doing the first one at another school) or at this one (a former student from before EMS), those courses are added to the history. Secretariat, administration, Head of Studies and Director can do it.

Open the student's form and, in the **Actions** dropdown, click **Add a previous record** (also on the form of an alumnus or a withdrawal). Choose the **Record type**:

- **With modules and grades by learning outcome:** a VET course of the current curriculum, from the Esfera academic record or from any other certificate (the two sections below).
- **Without modules (document only):** studies of any level and year, kept with the document that gives them legal validity (see [Without modules (document only)](#without-modules-document-only)).
- **Previous curriculum:** a VET cycle of a previous curriculum, organised in units (see [Adding a previous curriculum record](#adding-a-previous-curriculum-record)).

### From the Esfera academic record (PDF)

1. In **Academic certificate**, upload the Esfera academic record PDF. Esfera's record screen printed to PDF, as some private centres hand it over, is accepted too.
2. The origin centre, its code, the study and a grid with every module, learning outcome (RA) and work placement of the certificate are filled in. Courses the student already has in the history are left out; if the certificate holds courses of more than one centre, each course keeps its own.
3. Check the grid:
   - **Certificate grade** is what the PDF says; **Grade** and **Graded** are what will be saved. Correct them if needed. An RA *No assolit* or *Pendent* (*NA* or *PDT* on the printed screen) is left without a grade, and its module not passed.
   - Lines with a **Warning** need attention: a course that does not exist in EMS is not imported (the academic administration has to create it first); a module that is not part of the study is not imported; if there is an equivalent one, pick it in **Module** and tick **Import**.
   - The other centre's own optional modules are not imported as such. If some are passed and their hours add up to at least this centre's optional module's, a **Recognised optional module** line passes it with their hours-weighted average grade; if they fall short, the line is flagged and not imported. The recognised optional module is kept in the history with the **Recognised** mark and no learning outcomes.
   - When the certificate's module grade differs from the one the RAs give with this centre's weights, the certificate's is applied, as long as both agree on passed or not passed.
4. Check that **Certificate student** is the student: if the identifier does not match their IDALU, or cannot be checked (the PDF does not carry it or the student has no IDALU), the record is not created.
5. Click **Create record**. The record and every ticked module are created at once, with the PDF attached.

![Previous record wizard with the review grid read from the PDF: modules, learning outcomes, pending work placement and recognised optional module](../../assets/secretary/academic-history-previous-record-review.png)

### From any other certificate

1. Fill in **Course** (only courses before the current one that the student does not have in the history yet are offered), **Study**, **Origin centre** and, if you have it, the **Origin centre code**. You can attach the certificate in **Academic certificate**.
2. Click **Create and add modules**. The **Grade review** opens to add the first module.
3. Pick the module and type the grade of each RA as shown on the certificate. If **Internal grade (calculated)** differs from the certificate's, type the certificate's in **Internal grade (applied)** (see [Forcing the internal grade manually](#forcing-the-internal-grade-manually)).
4. Click **Apply and add another module** to go on to the next module, with the same resolution and date. On the last module, click **Apply review**.

### Afterwards

If the certificate does not have a module's work placement (EM) grade yet, the module reads **Pending qualification (PQ)**, and the tutor of the student's current group grades it from the work placement screen.

![Previous record created in the history, with the Previous record ribbon, the origin centre, the certificate and the modules](../../assets/secretary/academic-history-previous-record.png)

The record shows with the **Previous record** ribbon, the origin centre and the certificate. The **Previous records** filter of the history list shows all of them. To correct it later, use the grade review as on any other record.

### Without modules (document only)

For studies that are not kept module by module: foreign studies homologated to ESO or Batxillerat by the Ministry, a certificate of another level, an old title. The record keeps the document and its details, for consultation.

1. In **Record type**, choose **Without modules (document only)**.
2. Fill in **Year of the accredited qualification**: the year the studies the document accredits ended. 2022 is the 2021-2022 course, which **Course name** shows. It must be a course before the current one that the student does not have in the history yet; if EMS does not have that course, it is created.
3. In **Study**, pick the equivalent study (of any level). If it does not exist, the academic administration has to create it first in the curriculum.
4. In **Studies on the document**, type the studies as the document names them (e.g. the foreign title).
5. Fill in the **Origin centre**, the **Origin country**, or both.
6. Choose the **Document type** (*Academic certificate*, *Homologation*, *Convalidation* or *Other*) and upload the document in **Academic certificate**.
7. If the document accredits a title, tick **Title obtained** and fill in the **Title date**. You can also type the **Average grade** (0 to 10).
8. Click **Create record**.

![Previous record wizard without modules: foreign studies homologated to ESO, with the document, the origin country, the title and the average grade](../../assets/secretary/academic-history-previous-record-document-wizard.png)

The record shows in the student's **Academic history** with the **Previous record** ribbon, the document type and the document, and without modules. It is for consultation only: its title does not change the student's situation (they do not leave the centre as a graduate) and it does not count as a title obtained at this centre in convalidation requests. Secretariat and administration can correct the document's details on the record itself.

![Previous record without modules in the history, with the document type, the origin country and the document](../../assets/secretary/academic-history-previous-record-document.png)

## Adding a previous curriculum record

A cycle the student studied under a **previous curriculum** (the LOE cycles organised in units, UF, which SAGA managed) does not fit the per-course history: it is kept apart, exactly as printed on its academic history or grades certificate, so it can be looked up, for example to decide a convalidation request. Secretariat, administration, Head of Studies and Director can add it.

1. Open the student's form, click **Actions → Add a previous record**, choose **Previous curriculum** in **Record type** and click **Continue**.
2. In **Academic document**, upload the PDF of the academic history (*Historial acadèmic*) or of the grades certificate (*Certificat de qualificacions de mòduls i unitats formatives*).
3. The curriculum, the centre, the years (the certificate does not give them) and a grid with every module and, under it, its units are filled in, with their hours, grade and sitting. Correct any grade or sitting that was not read right.
4. **Title obtained** is ticked when every module listed is passed, since the document does not say whether the student graduated. With a grades certificate it is never ticked, as it may list only some of the modules. Confirm or correct it and, if you know it, fill in **Title date**.
5. Check that **Document student** is the student: the academic history is checked against their IDALU and the grades certificate, which carries no IDALU, against their **Document ID** (DNI/NIE) or their **Previous DNI/NIE**. If they do not match, or cannot be checked, the record is not created.
6. Click **Create record**.

![Previous curriculum record wizard with the review grid read from the PDF: modules, units, grades and sittings](../../assets/secretary/academic-history-previous-curriculum-review.png)

![Previous curriculum record with its modules and units, the title and the attached document](../../assets/secretary/academic-history-previous-curriculum.png)

The record shows as one more line of the student's **Academic history** (**Studies** tab), with its years in the **Course** column and **Previous curriculum** ticked, and in the **Academic history** tab of the student's convalidation requests. Click the line to open it. **Planning and Grading → Evaluations → Previous curricula** lists all of them. A title obtained at this centre also shows the **Holds a title obtained at this centre** notice on the convalidation request. To correct a grade, the title or the notes later, open the record and edit it.

## Deleting a record added by mistake

A previous record or a previous curriculum record added by mistake (to the wrong student, twice) can be deleted. Secretariat, administration, Head of Studies and Director can do it.

1. Open the record: on the student's form, **Studies** tab, click its line of the **Academic history**; or from **Planning and Grading → Evaluations → Academic history** or **Previous curricula**.
2. Click **Actions → Delete**. When it is the record's only action, **Delete** is a button on its own.
3. Check what is going to be deleted: the student, the course or the years, the studies, the document, the origin centre or country and the number of modules.
4. Click **Delete**.

![Confirmation before deleting a previous record without modules from the academic history](../../assets/secretary/academic-history-delete.png)

The record is deleted with its modules and its document, and the student's form keeps a note of what was deleted, by whom and when. It cannot be undone: to get it back, add it again.

The records EMS creates from the grades (at a withdrawal or at the course transition) cannot be deleted: they are corrected with the [grade review](#applying-a-grade-review).

## Pending placements

Modules whose work placement (EM) is still to be done, or repeated after a failed one, show the **Placement pending** mark. The **Placement pending** filter of the history list gives the work list: when the placement is graded, the archived module's final grade and state are completed with the frozen weights.

---

[← Back to main index](index.md)
