[Català](../../ca/erasmus/scoring-and-interviews.md) | [Castellano](../../es/erasmus/scoring-and-interviews.md) | [English](scoring-and-interviews.md)

---

# Erasmus+ scoring and interviews

Score the admitted applications with the criteria of art. 12 of the call, organise the interviews with two evaluators and get the ranking of each modality.

**Required role:** *Erasmus coordinator* or *Erasmus mobility technician* (Erasmus+ > Manager).

---

## 1. Close the call: EMS freezes the data

When the application period is over, EMS closes the applications on its own (within the hour after the closing date). At that moment EMS saves, for every submitted application:

- **A. Record average:** every module of the student's current cycle, all its years. Past years count with the final grade; this year's modules with the provisional grade of the learning outcomes evaluated so far. A module repeated counts once, with its latest grade. Convalidated modules, those with the convalidation requested and modules with nothing evaluated yet are left out. The average is weighted by the hours of each module.
- **F. Conduct warnings:** the student's warnings in this cycle up to the closing date. EMS only has the warnings recorded since it started being used.

Later warnings do not change F. The average, however, you can compute again whenever you like (for example, after the 1st assessment): click **Actions > Recompute the record average** on the call. EMS computes it again for every submitted application with the grades it has at that moment, and notes in the call's history which averages changed, from what to what. You can do it as many times as needed, until the provisional resolution is published.

You see these values in the folded **Scoring** line of each application, with the list of modules used.

Each criterion shows its points over its maximum (*36 / 40*), and the date is under **Average and warnings taken on**.

![A criterion's points over their maximum](../../assets/erasmus/puntuacio-sobre-maxim.png)

> **Tip:** close the call right after the closing date. If you want the average to count later grades, recompute it before the provisional resolution.

A student who joined the centre this year only has this year's modules: their average is the provisional grade of the learning outcomes already graded. If a student has no learning outcome graded at all, the average stays *pending* and the application has no complete score; while pending, **Record average** shows empty. Then enter in **Certificate average** (**Scoring** line) the average of the academic certificate of their previous studies they bring (article 12 of the call): it counts as criterion A, and EMS records who entered it and when. If EMS later finds an average when it is recomputed, the one in EMS prevails.

## 2. Check criteria C, D and E

EMS works out criteria C, D and E from what the student declares and the documents you validate. You only fill in **Correct** when what EMS works out doesn't hold. On the **Scoring** line of each admitted application, the **Checked by the Erasmus team** block shows what EMS has and, under each one, **Correct**:

| Criterion | What EMS uses | Points |
|---|---|---|
| C. Languages | **Declared language certificate**: the level the student chose in the form. It counts once you mark the **Official language certificates** document *Valid*. *None* counts 0. | B1 2.5, B2 5, C1 7.5, C2 10 |
| D. Fewer opportunities | **Declares fewer opportunities** (only the Erasmus team sees it). If the student declares nothing, 0. If they declare it, 10 once you mark the evidence *Valid*. | 10 or 0 |
| E. First mobility | **EMS says: first mobility**, worked out when the call closes from the student's **Erasmus+ participations in EMS**: in a GM modality any earlier Erasmus+ mobility as a student counts; in a GS modality only an earlier higher-education one (those of GM don't count). | 5 or 0 |

![Criteria C, D and E as EMS works them out, each with its correction](../../assets/erasmus/barem-comprovat-equip.png)

Fill in **Correct** only for the exceptions, for example:

- The certificate is of another level than the one declared: choose the right level.
- The student declared fewer opportunities but the evidence hasn't arrived in time (for example, a grant still being processed): decide **Yes** or **No**.
- The student took part in an Erasmus+ mobility before EMS: EMS only knows the mobilities managed with it, from the 2026-2027 call on. Choose **No**.

Whatever you fill in always prevails over what EMS works out, and EMS records who filled it in and when. Leave it empty and EMS works it out.

A criterion EMS can't work out yet (a level declared whose certificate isn't valid yet, fewer opportunities declared without valid evidence) stays pending. **A pending criterion is never zero:** the application stays without a complete score and out of the ranking until it is resolved.

> In calls created before version 18.0.0.55.11, the students didn't declare their language level: criterion C stays pending until you fill in its correction.

## 3. Organise the interviews

**Many at once:** on the call, click **Actions > Schedule interviews**. Choose the modality (or none, for every one), the **First interview**, the **Minutes per interview**, the **Place** and the **Evaluators**: the whole [evaluation committee](process-and-deadlines.md#the-evaluation-committee-and-its-minute) is there, leave only those who do these slots. EMS proposes the admitted applicants without an interview date yet, by modality and name: remove whoever you don't need, add a row with **Add a line**, and drag the rows by their handle to put them in the order of the slots. **Schedule interviews** gives each one, in the order of the list, the next slot, assigns them the evaluators and, with **Send the interview calls** ticked, emails each applicant the date and place (at least 24 hours ahead). Each evaluator gets a task per interview, which is done when they submit its score, and the whole list (date and time, place and applicant) in their next daily summary, not one email per interview. If someone has no email address, the notices of the rest go out and a message names who was not sent it.

![The interview schedule: drag the rows by their handle to set the order of the slots](../../assets/erasmus/programar-entrevistes.png)

**Several pairs of evaluators or several days:** run **Schedule interviews** once per block (the same day, place and pair of evaluators, slots one after the other), with only that block's applicants in the list.

If a slot ends after the call's **Interview deadline**, the form warns you with the names of the applicants concerned: their evaluators could not submit the score. Schedule them earlier or extend the deadline. It is only a warning: **Schedule interviews** stays available.

An interview can only be submitted from its start time on (neither the evaluators nor the Erasmus team can submit it earlier), and never without an interview date.

**One by one**, on the **Interview** line of each admitted application (while it has none, the line says so):

1. Fill in the **Interview date** and **Interview place**.
2. In the list, add the **two evaluators** (anyone of the staff). Each evaluator gets a task in EMS and sees the interview in **Erasmus+ > My participation > Interviews to score**. They only see their own interview, not the other evaluator's score nor the rest of the application.
3. Click **Actions > Send the interview notice**. The student receives an email with the date and place. It must be sent at least 24 hours before the interview. If the student has no email address, EMS tells you and does not record the notice as sent: tell them yourself, or add the address and send it again.

Each evaluator scores on one screen: the 0, 1, 3 and 5 buttons of each of the rubric's 7 criteria (annex 4) and, beside them, the fixed question and the descriptors of the criterion being scored (one question per general criterion, three for the English conversation). Every score is saved at once, and **Submit the score** opens a review before sending it. The interview score is the mean of the two. If for a justified reason only one person could assess it, write it in **Reason for a single assessment**.

Students see on their portal the four topics of the interview (**Motivation**, **Organisation**, **The unexpected** and **In English**), never the questions.

In the **Interview** line's list, an evaluator's general and English parts show empty until they submit their score, and do not count for the mean.

On the call, the **Interview deadline** sets until when the evaluators can reopen and change their own evaluation. After it, only the Erasmus team can reopen an interview, from the **Interviews** button (the call's **Applications** line) of the call, writing a **Rectification note**.

If a student does not attend the interview, write the reason and click **Actions > Exclude**.

## 4. The ranking

Click **Ranking** in the call's **Applications** line. It opens on a screen of its own, with one tab per modality, and shows in order the position, the name, the group, the score and the result: *Among the places*, *Reserve* or why it can't be said yet (for example *Score incomplete* or *Tie*). The line *Up to here, the N places* marks the cut. When it is time, the **Prepare the provisional resolution** button is at the top.

![The ranking of a call, with one tab per modality](../../assets/erasmus/classificacio-convocatoria.png)

The **full list** (list icon, top right) shows each criterion's score, grouped by modality. There, **an incomplete score is greyed**, with what is still missing in the **Missing** column (for example *Record, interview*; only the Erasmus team sees it). Its position is not final yet. The applications list does the same, and in the form the total says, for example, *15 / 100 (incomplete)*.

In this list, the **Within the places** column says who gets one of the modality's places (*Selected*) and who stays in *Reserve*.

- A modality is only ranked when **every** admitted application in it has a complete score. Until then the rank is 0.
- Ties are broken, in this order, by fewer opportunities, first mobility, the English part of the interview and the record average.
- If two applications are still tied, they are marked **Needs a draw**. The Erasmus coordinator clicks **Actions > Draw the ties** on the call (Resolutions tab): EMS orders each tied set at random and keeps the draw (who, when, the applications tied and the order drawn), which nobody can change. The order is in **Draw** (the lowest number goes first). If a correction (for example, a claim upheld) ties someone with applications already drawn, they are marked **Needs a draw** again and the whole tie is drawn anew; both draws are kept.
- Applications below the call's **Minimum score** (50 by default) say *Below the minimum score* in the ranking: they are not eligible.

---

[← Back to Erasmus+ manuals](index.md)
