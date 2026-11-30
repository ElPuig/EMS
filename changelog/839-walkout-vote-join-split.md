# Breaking changes

## Student walkout: the joining can no longer be extended:

- The delegates and the tutors can no longer extend the joining: it already lasts until the last moment that keeps the notice to the Head of Studies, and nobody can join afterwards.
- The setting with the hours of each phase is replaced by the least and most hours of the group vote (1 and 24 by default) and the least hours of the joining (24); the existing value is converted on upgrade.

# What's new

## Student walkout: the delegate splits the time between the two phases:

- When proposing, a slider lets the delegate choose how long the group votes, within the limits (half of the time available by default); joining gets the rest, with no maximum and never less than its minimum. All the hours are counted as the notice is.
- A proposal that can no longer fit both phases and the notice is refused, saying until when it could have been made.

## Student walkout: joining through the tutor:

- While joining lasts, the tutor (or whoever is above them) can mark that a student who has not answered joins, for one with no access to the portal; the student's own answer always prevails.

## Student walkout: every student is told when joining closes:

- A new email says whether they are on the list and, if not, that joining is no longer possible and the absence is an ordinary one. Emails, portal and manuals say so before the deadline too.

## Student walkout: maximum advance and clearer split:

- A walkout can be proposed at most 10 school days ahead (setting).
- The walkout day is picked on Odoo's calendar, where only the days that can be proposed are clickable.
- The delegate drags the border between the vote and the joining on a bar to scale, with buttons for phones, and sees how far the vote can reach, and when the minute goes to the Head of Studies and with what notice.

# Fixes

## Student walkout and settings:

- The delegate's page counted the joining answers over the students who could vote, not over the whole group, and could show more answers than students.
- Several texts of the Settings screen had no Catalan or Spanish translation.

# Internal changes

## Design plans moved to their issues:

- The `plans/` folder is removed: each design plan now lives only in the body of its GitHub issue, and the developer documentation, code comments and project guidelines point there.
