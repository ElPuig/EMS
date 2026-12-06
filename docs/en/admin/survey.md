[Català](../../ca/admin/survey.md) | [Castellano](../../es/admin/survey.md) | [English](survey.md)

---

# Surveys: LimeSurvey Integration

**Required role:** Administrator, Quality coordinator or quality committee member (see [Visibility](#visibility-who-sees-which-surveys) below for the difference)

---

## What a Survey Is

EMS's **Surveys** feature (**Communications → Surveys**) generates and manages LimeSurvey
questionnaires for students, teachers or ASP staff — evaluation/satisfaction surveys sent out
and tracked without leaving EMS. Not to be confused with Odoo's own native Surveys app, which
is hidden in this installation.

---

## The Survey Lifecycle

A survey moves through a fixed sequence of states as you work through it:

1. **Draft** — define the survey's **Title**, **Description**, **Audience** (Students / Teachers
   / ASP) and its content **Blocks** (the questions/sections, as tab-separated templates).
2. **Compute recipients** — EMS works out who should receive the survey (filtered by Level/
   Study/Group, or by special per-subject/per-internship rules on individual blocks) and builds
   the **Recipients** list, each with their own enrollment snapshot.
   To take someone out of the survey, use the trash icon on their row in **Recipients**: if they
   were already uploaded, they are also removed from LimeSurvey. You can remove the recipients of
   the surveys you created.
3. **Upload** — the survey and its recipients are created in LimeSurvey itself via its API.
4. **Open** — the survey is live; recipients can respond. Use **Remind** to resend the
   invitation to anyone who hasn't answered yet.
5. **Close** — stops accepting responses.
6. **Download** — pulls the response data back into EMS as a CSV, ready for analysis (e.g. in
   Metabase).

![A draft survey, with the lifecycle status bar and the Compute recipients button](../../assets/admin/admin-survey-form.png)

You can return an uploaded/computed survey to **Draft** (recomputing recipients from scratch)
at any point before it's closed.

---

## Visibility: Who Sees Which Surveys

Everyone with access to Surveys (Administrators, the Quality coordinator and quality committee members) sees
every survey centre-wide, but the list always opens filtered to **"Show only mine"** by
default (a tag in the search bar), so day to day everyone comfortably works with just their
own. Removing that filter reveals every survey centre-wide, for whenever you need to check on
someone else's work.

- **Administrators** can fully manage every survey regardless of the filter — it only affects
  what's *shown* by default, not what they're allowed to do.
- The **Quality coordinator** and **quality committee members** can only **create, edit or
  delete the surveys they personally created**: someone else's survey opens in read-only mode
  even with the filter removed.

If your account isn't linked to a teacher and you'd rather never see "Show only mine" checked,
remove it once and use the search bar's **Favorites → Save current search**, ticking
**Default filter** — Odoo remembers that per login from then on.

---

## Deleting a Survey

- A survey can be deleted while in **Draft**, **Recipients computed**, or **Closed** state.
- Deleting a **Closed** survey also permanently deletes it from LimeSurvey — if the response
  data hasn't been downloaded yet, it is lost for good. EMS asks for confirmation before doing
  this.
- A survey that is **Uploaded**, **Open**, or otherwise mid-flight cannot be deleted directly —
  close it first.

---

[← Back to Admin manuals](index.md)
