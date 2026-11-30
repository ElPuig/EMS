# Manual test of #879, #880 and #881 (FP evaluation, issue general #882)

**Status (2026-11-28): current.** Written at the end of the autopilot session that built #879, #880 and #881.
None of them has been tested by hand yet. Delete this file once the three issues are validated.

**Where:** branch `881-evaluation-board-decisions`, which contains 878 → 879 → 880 → 881 (each branch
starts from the previous one). Dev database `ems` (`ems.environment_type = dev`: every email goes to the
developer's redirect inbox).

**How to use it:** Juan runs the steps in the browser; the Claude session prepares the data, checks the
database when needed, fixes what fails (on the branch of the issue the bug belongs to, then carried up to the
next branches) and ticks the boxes here. A failed step is written under it as **FAIL:** with what happened.

## People and data

No names, logins or passwords here (this file is public): the Claude session looks them up in the dev
database at the start and tells Juan who to log in as.

| Role in the script | How to find them |
|---|---|
| **HoS** (Head of Studies) | the Head of Studies Juan usually tests with ("Fer") |
| **Tutor** | `ems.group` DAM2A's `tutor_id` (also teacher of 0486) |
| **Teacher A** | teacher of DAM2A's 0488 session |
| **Teacher B** | teacher of DAM2A's 0490 session (a teacher with no say on Teacher A's claims) |
| **Student** | the adult DAM2A student used in the #878 test (files claims himself in the portal) |

DAM2A, 1st evaluation: 7 sessions (0486, 0488, 0489, 0490, 0492, 1710, OPT3), state **Publicada**, 1 to 3
RAs graded per module, some provisional, invented comments. Its claims period is in the future
(14-18 Dec 2026), so step A1 moves it.

## Preparation (the Claude session, before Juan starts)

- [x] `git status` clean on `881-evaluation-board-decisions`; `./upgrade.sh` clean.
- [x] `ems.environment_type` is `dev`.
- [x] No grade claims and no `JA` minutes yet (`ems_grade_claim`, `ems_minute` of type JA): a clean start.

## A. Grade claims (#879)

- [x] **A1 Claims period.** HoS: **Planificació i qualificació → Qualificacions → Avaluació per grup i
  matèria**, filter DAM2A 1a, and set the claim dates from yesterday to 3 days from today (columns editable
  in the list). *Expected:* saved; a teacher cannot edit them.
- [x] **A2 Portal.** Student: portal → **Qualificacions**. *Expected:* the grades table; the claims section
  explains that a claim is for a grade that does not match the calculation the teacher shared; only graded RAs
  of published sessions are offered (no final grade until every RA is graded).
- [x] **A3 File a claim.** Student claims one 0488 RA with a reason. *Expected:* listed as pending; filing the
  same RA again is refused; Teacher A gets a task "answer the claim" (daily summary, no loose email).
- [x] **A4 Deny (1st instance).** Teacher A: **Qualificacions → Reclamacions de notes**, open it,
  **Denegar**, reason *La nota coincideix amb el càlcul compartit*. Try **Altres** first with no text.
  *Expected:* "Altres" asks for the details; once denied, Student gets an email (redirect inbox) with the reason;
  the task is done.
- [x] **A5 Second instance.** Student: portal shows the denial and its reason, and offers to take it to the
  tutor until the later of the end of the period and 2 school days after the denial. He does it with a text.
  *Expected:* state "tutor"; Tutor gets the task.
- [x] **A6 Accept (2nd instance).** Tutor accepts with a new grade. *Expected:* the RA grade
  changes in the session and in the portal; Student gets the email; another teacher (Teacher B) cannot answer it.
- [x] **A7 Head of Studies.** Student files a claim on a 0490 RA; HoS answers it from **Reclamacions de
  notes** (first instance). *Expected:* HoS can; Teacher B sees only claims of his own sessions.
  **FAIL:** the teacher's task did not show in the top bar's activity counter (it was due at the end of the
  claims period, and Odoo only counts activities due today or overdue). Fixed in #879 (e36185e3): due the day
  the claim reaches the teacher or tutor.
- [x] **A8 Finalising blocked.** With a claim pending, HoS tries **Accions → Canviar l'estat** to
  *Finalitzada* on that session. *Expected:* refused while the claim is pending; allowed once answered (then
  go back to Publicada).
- [ ] **A9 Denial reasons catalog.** HoS: **Gestió d'avaluacions → Motius de denegació de reclamacions**:
  reorder, add one, tick **Demana detalls**, archive it. *Expected:* the deny dialog follows the catalog.
  **SKIPPED** by Juan (2026-11-30): not tested by hand, trusted to the catalog shared with convalidations.

## B. Evaluation board minute (#880)

- [x] **B1 Minute created.** HoS moves the 7 DAM2A 1a sessions **Publicada → Junta d'avaluació**
  (**Gestió d'avaluacions → Canviar l'estat de la sessió d'avaluació**). *Expected:* one minute
  "Acta de junta d'avaluació" for DAM2A, 1a avaluació, written by Tutor, who gets a quiet task.
  Moving back and forth does not create a second one.
- [x] **B2 Contents.** Tutor: **Reunions → Actes i registres**, open it. *Expected:* attendance =
  teaching team; the 4 difficulty areas; statistics (term from 1 Sept, withdrawals, absences >25%,
  unjustified >5%); one row per tutored student with RA aprovats / avaluats; no "Decisió de la junta" column
  in the 1st evaluation.
  **FAIL:** the difficulties' "Resultat" was free text and the columns were all the same width. Fixed in #880
  (07c3058c, 474bf9ef): M/R/B/MB rating as in the spreadsheet, narrow rating columns with wrapped titles,
  free texts wide.
  **Added** at Juan's request (#880, e49603f4 + fix): group totals of RA aprovats / avaluats (list footer) and,
  in Statistics and the PDF, RA aprovats, RA avaluats and % de RA aprovats of the whole group.
  Then (Juan's mock-up) the students table's footer reads "TOTAL" and shows the group's pass rate
  under the comments; the table's titles wrap instead of being cut.
  **Added** (#880): the difficulties start with the centre's default Proves / Objectius texts (the spreadsheet's,
  typos fixed), editable by the HoS in **Gestió d'avaluacions → Textos per defecte de la junta**.
- [x] **B3 Fill in.** Difficulties, **Treballa** on two students (the counter follows), teaching team
  comments, a family comment for Student. Change a grade in a session and press **Actualitza els RA a partir de
  les notes**. *Expected:* counts update; PDF of the minute prints difficulties, statistics and the teaching
  team comments, never the family comment.
- [x] **B4 Send for approval.** *Expected:* the writing task is done; the usual approval flow.
- [x] **B5 Family comment in the portal.** HoS moves the sessions back to **Publicada**. Student: portal →
  Qualificacions and its PDF. *Expected:* the tutor's comment under the 1st evaluation table; nothing else
  of the minute. While in Junta, the portal showed no grades of that round.
- [x] **B6 Privacy.** A teacher outside DAM2A's team cannot open the minute nor its student lines.
  **FAIL:** any tutor (e.g. one of SMX) could read and edit DAM2A's minute: the type's approver post is
  Tutor/a, and the minute rules let every holder of the post in even when the minute names its approver.
  Pre-existing in production for teaching team and department minutes. Fixed in #883 (ed6d423f, new branch
  from main, merged into 880) and in #880's own line rules; re-test B6 with that same tutor.

## C. Board decisions (#881)

**Redesigned 2026-11-30 (Juan), before C2** (Abandona without the Baixa prevista button since a581de64): rounds 1-3 are the continuous evaluation (first sitting); round
4 is the **second sitting** ("Segona convocatòria"), only for the modules each student has pending. The 3rd
evaluation and the second sitting decide (Titula / Promociona / Repeteix); **Abandona** is a box apart; the
"Matrícula recomanada" column is gone: a **Genera la proposta de matrícula** button per row creates the
enrollment (repeats: same course, pending modules only; promotes: next course + pending) and opens it in a new
tab. In the second sitting, RA aprovats / avaluats count only what the student sat.

- [x] **C1 Extraordinary sessions (old design).** Superseded: the Claude session deleted DAM2A's round 4
  sessions and minute 554, created DAM2A's **3rd evaluation** (carried over from the 1st, simulated grades:
  Isaac Moran, Jordi Navarro and Martí Pérez de Tudela pass everything; Student fails 0488 and 0489; every
  other student fails one to three modules) and moved it to **Junta** as HoS: minute 664.
**Priority (Juan, 2026-11-30):** the 1st evaluation is days away: the ordinary evaluation (1st and 2nd)
comes first. C2-C9 (3rd evaluation and second sitting) are deferred and can be finished later.

- [ ] **C1b 2nd evaluation forecast.** The Claude session created DAM2A's 2nd evaluation (carried over from the
  1st, one more RA graded per module, some failed) and moved it to **Junta** as HoS: minute 707. Tutor opens
  it. *Expected:* column "Decisió de la junta" with only **Possible repetidor / Pot titular** (DAM2A is the
  last course; a 1st-year group shows Passa a 2n instead), empty (nothing proposed); the **Abandona** box;
  no enrollment proposal button; the PDF prints the forecast and "Abandona"; nothing of it in the portal once
  the sessions are back to **Publicada**.
  **FAIL:** the students' rows could be deleted (trash icon). Fixed in #880 (627575f8): no delete in the list,
  and teachers and the secretary have no create/delete right on the students' and difficulties' lines.
  **Changed** (Juan): **Abandona** no longer shows a **Baixa prevista** button; the tutor processes the
  withdrawal as usual (#881, a581de64).
  **FAIL (step 5):** the PDF's students' table only had the outcomes, the teaching team's comments and the
  decision with "Abandona" in the same cell, under the title "Comentaris de l'equip docent". Fixed (Juan: the
  minute records everything said at the board): table "Alumnat" with Treballa and the family comment (#880,
  23173485) and, from the 2nd evaluation, Decisió de la junta and Abandona in their own columns (#881).
  Minute 707's forecasts and Abandona boxes were lost when the Claude session upgraded the dev database on
  branch 880 (no such fields there); restored from Juan's PDF.
- [ ] **C1c Portal: current evaluation apart.** Student: portal → **Qualificacions** (DAM2A: 2nd evaluation
  published with its claims period running, 3rd back in Junta). *Expected:* a block **Avaluació actual** (2a) with
  its table, the tutor's comment, and **Reclamacions de notes** inside it, offering only 2nd evaluation grades;
  below, **Avaluacions anteriors** with the 1st evaluation's table and its two claims (accepted, denied),
  read-only (no "Porta-la al tutor"). The PDF still lists every evaluation.
  **Asked** by Juan after C1b: the page mixed every evaluation and the claim form offered the 1st evaluation's
  grades while the 2nd was the last published. Fixed in #879 (374f2445, 6100db0a): server and portal.
  **Added** (Juan): each answer says who gave it, "Professor/a (Fernando Porrino): ..." (#879, d5f55ad3).
  **FAIL:** the 2nd evaluation offered RAs already graded (and even claimed) in the 1st, e.g. 0490 RA3 (4).
  Fixed (Juan's rule): what an earlier evaluation graded is not claimable again, only what the new one grades
  for the first time (#879, 5cc7f920). Refined (Juan): every outcome with a new grade in the evaluation can be
  claimed once, including a failed one graded again with another score; one carried over unchanged cannot,
  and the table marks it ↺ (#879, 90a7572c).
  **Changed** (Juan): the grades PDF prints every evaluation on its own page, with its claims (#879).
- [ ] **C2 3rd evaluation board.** *(deferred)* Tutor opens the 3rd evaluation minute. *Expected:* column "Decisió de la
  junta" with only **Titula / Repeteix** (last course); **Titula** proposed for the three who passed
  everything, nothing for the rest (they go to the second sitting); RA counts of the 3rd evaluation; no
  "Matrícula recomanada" column; no proposal button on a Titula row.
- [ ] **C3 Abandona.** Tick **Abandona** on a student. *Expected:* the **Baixa prevista** button appears
  (only for the tutor and the chain above, the secretary, admin); the decision does not change; nothing is
  marked on its own (cancel the wizard).
- [ ] **C4 Second sitting sessions.** The Claude session creates DAM2A's round 4 (the wizard would also create
  DAM1A/DAM2B's). Teacher A opens 0488's. *Expected:* only the students with 0488 pending (Student, Ahmad
  Mustafa, Neifer Florian); the failed RAs empty, the passed ones locked with their grade. Session list:
  "Segona convocatòria".
- [ ] **C5 Second sitting board.** Grades: Student passes 0488 and does not sit 0489 (left empty); the Claude
  session simulates the rest. HoS moves the sessions to **Junta d'avaluació**. *Expected:* a minute for the
  second sitting listing only the 10 students with something pending (not the three graduates, nor the student
  with no module); Student's RA aprovats / avaluats count only 0488's RAs; Student's decision **Repeteix**
  (0489 still pending).
- [ ] **C6 Enrollment proposal from the minute.** Admin: **Configuració → Gestió EMS → Ajustos de gestió de
  cursos**: set **Curs de matriculació** to 2027-2028 and a **Període de preinscripció** that includes today
  (note the current values to restore them). Tutor: Student's row → **Genera la proposta de matrícula**.
  *Expected:* a new tab with Student's enrollment: 2nd-year DAM, only 0489 plus the tutorship and the fee
  lines; add another module there (the teaching team's choice) and save. Back in the minute, the button reads
  **Obre la proposta de matrícula** and opens the same one.
- [ ] **C7 PDF.** Print the second sitting's minute. *Expected:* decision and "Abandona" in the students'
  table. Nothing of it in the portal.
- [ ] **C8 Transition warning.** Change Student's decision to **Titula**. Admin: **Configuració → Gestió EMS →
  Preparar el curs següent**, outgoing 2026-2027, incoming 2027-2028, study DAM, **preview only** (never
  apply). *Expected:* the warning "... does not match the evaluation board's decision ..." naming Student.
  With **Repeteix** back, the warning goes away.
- [ ] **C9 Academic record (optional).** The decision is copied when the record is generated (transition apply
  or an exit). Register a withdrawal of the "Abandona" student, check **Històric acadèmic → Decisió de la
  junta**, then **Desfés la baixa**.

## To review (Juan, 2026-11-30), before going on with C2

- [x] How the **Matrícula recomanada** column is filled: replaced by the proposal button (see the redesign
  above).
- [x] Students who already passed everything in the 3rd evaluation do not appear in the second sitting (neither
  its sessions nor its minute): sessions only for the modules pending.
- [x] Students who do not sit the second sitting: the module keeps its 3rd evaluation grade for the decision and
  the enrollment; RA aprovats / avaluats count only what was sat (Juan's choice).

**Where the session stopped (2026-11-30):** redesign done on branch 881 (608f600b, scoped tests green). DAM2A
has a 3rd evaluation (minute 664) and a 2nd evaluation (minute 707), both in Junta. Next: C1b, then the
closings (#883, #879, #880; #881 with C2-C9 deferred).

## Cleanup

- [ ] Restore **Curs de matriculació** and the **Període de preinscripció**; cancel/delete the test
  enrollment of C6.
- [ ] Leave the 3rd evaluation and second sitting sessions or delete them, as Juan prefers.
- [ ] Report each FAIL fixed (issue, commit) and push the affected branches.
- [ ] Close #883: final commit with "Closes #883", closing checklist table (permission audit of Meetings per
  role with 0 mismatches, user manuals on who sees minutes), then Juan moves it to Ready to merge.
- [ ] Closing checklist for #879, #880 and #881 with this session's fixes (LanguageTool for Fer).
