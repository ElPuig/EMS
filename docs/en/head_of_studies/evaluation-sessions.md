[Català](../../ca/head_of_studies/evaluation-sessions.md) | [Castellano](../../es/head_of_studies/evaluation-sessions.md) | [English](evaluation-sessions.md)

---

# Evaluation sessions: creating, publishing and closing them

This guide explains how the Head of Studies (and the Deputy Head of Studies) manages each evaluation round: creating its grade sessions, moving them through their states and publishing the grades to students and families.

---

## Contents

1. [Access](#access)
2. [Creating the sessions of a round](#creating-the-sessions-of-a-round)
3. [Changing the claims period or the provisional grades](#changing-the-claims-period-or-the-provisional-grades)
4. [The states of a session](#the-states-of-a-session)
5. [Changing the state](#changing-the-state)
6. [Publishing the grades](#publishing-the-grades)
7. [Grade claims](#grade-claims)

---

## Access

**Planning and Grading → Grades → Evaluation management**:

- **Create grade sessions**
- **Change grade session state**

The sessions themselves are in **Planning and Grading → Grades → Evaluation by group and subject**.

---

## Creating the sessions of a round

1. Open **Create grade sessions**.
2. Choose the **Mode** and select what to open: **By study**, **By level** (every study of a level) or **By group** (one or more groups, even of different studies or levels).
3. Review the **Proposal**: one line per group, with the evaluations **Already created** and, under **Evaluation**, the one that will be created. If a group must not create it now, choose **Don't create**.
4. Press **Create sessions**. Nothing is created until then.

![The proposal before creating the sessions](../../assets/head_of_studies/evaluation-sessions-01-crear.png)

How the proposal is made:

- Each group can only create its **next evaluation**, and only once the previous one is **Finalised**. Groups with an evaluation not finalised are listed in a yellow warning and get nothing.
- If some groups of the selection already have an evaluation and others do not, it is proposed to those missing it. If all of them have it, the next one is proposed.
- A group has an evaluation or it does not: it is not completed later with more subjects.

EMS creates one session per subject of the group (tutorships aside): those with enrolled students and those of its study taught to it, even with nobody enrolled. Groups with no enrolled student are not in the proposal. The fourth evaluation is the **second sitting**: its sessions only include, for each module, the students who have not passed it in the continuous evaluation (the 1st, 2nd and 3rd evaluations), and a module nobody has pending gets no session.

When it ends, a message says how many groups were created and how many were left out, and you are back on the screen you were on, with your filters.

---

## Changing the claims period or the provisional grades

Each session keeps its **Claims from** and **Claims until** dates and the **Provisional grades allowed** box (ticked by default: teachers may mark a learning outcome's grade as provisional).

- **One session:** change them on the session's form.
- **Several sessions at once:** in the sessions' list, select them, change the value in one of the selected rows and confirm: it is applied to all of them.

Only the Head of Studies and the administration can change them.

---

## The states of a session

| State | What it means |
|-------|---------------|
| **Open** | The session's teacher and the tutor enter the grades. |
| **Board** | Evaluation board: only the tutor (and the administration) can modify the grades. Moving a group's sessions here creates the [evaluation board minute](../tutors/board-minute.md) for its tutor. |
| **Published** | Students and families see the grades in the portal, and the claims period is open. Only the administration can modify them. |
| **Finalised** | The round is closed. Only the administration can modify the grades. It cannot be finalised while any grade claim is unanswered. |

An evaluation moves **one step at a time**, forwards or backwards: from Open to Board, from Board back to Open or on to Published, and so on. The state changes **for the whole group at once**: all the subjects of a group move together.

---

## Changing the state

1. Open **Change grade session state**.
2. Choose the **Mode** (**By study**, **By level** or **By group**) and select them.
3. The evaluation is not asked: for each group the one **in progress** changes (the first not finalised; if all are, the latest, so that its finalisation can be undone). The **These evaluations will change** box lists them, group by group, with the state they are in.
4. The **Target state** only offers the states they can move to, the next one by default. Press **Apply**.

Whole groups always change: the state cannot be changed from a session or from a selection in the list. When it ends, a message says how many groups changed and you are back on the screen you were on.

---

## Publishing the grades

When the target state is **Published**:

- Fill in **Claims from** and **Claims until**: the days students may claim a grade. Both are required and the period must not have ended. If the sessions already share one, it is filled in; what you enter replaces whatever they had.
- If any of them has **no learning outcome graded at all**, a warning lists them (a whole module may have been forgotten). You can publish them anyway.
- Tick **Announce the publication** to email every student, and the family of the minors, that the grades are in the portal. They get one email per evaluation, with the claims period and a button to the portal; the email never carries the grades.

![Publishing the evaluation of two groups and announcing it](../../assets/head_of_studies/evaluation-sessions-02-publicar.png)

From then on, students and families see the grades in the portal's **Grades** card and can download them as a non-official PDF (see the [student portal guide](../families/manual-portal-alumne.md#checking-the-grades)).

---

## Grade claims

During the claims period, students can claim a published grade from the portal. The teacher answers first and the tutor in a second instance; you can answer either instance of the claims of the students of your area, from **Grades → Grade claims** (see [Grade claims: answering them](../teachers/grade-claims.md)).

The reasons teachers and tutors choose when denying a claim are in **Evaluation management → Claim denial reasons**: you can add, rename and reorder them, and archive the ones you do not use. Tick **Requires details** for a reason that needs an explanation, like **Others**.

The texts every new evaluation board minute starts with in **Group difficulties** (the **Tests** and the **Teaching team's objectives** of each area) are in **Evaluation management → Evaluation board default texts**. If you change them, new minutes take them; existing ones keep their own, which the tutor adapts to each group.

**Evaluation management → Evaluation board settings** holds the **Hours passed to promote (%)** (60% by default): in the second sitting's board, EMS proposes that a student of a course other than the last one promotes when the hours of the modules they passed reach this share of the hours of their modules, and that they repeat otherwise.

---

[← Back to the Head of Studies index](index.md)
