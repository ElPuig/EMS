# Breaking changes

## Student walkout: the joining can no longer be extended:

- The delegates and the tutors can no longer extend the joining: it already lasts until the last moment that keeps the notice to the Head of Studies, and nobody can join afterwards.
- The setting with the hours of each phase is replaced by the least school days of the group vote and of the joining (one each by default); existing values are converted on upgrade.

# What's new

## Student walkout: the delegate splits the time between the two phases:

- When proposing, a slider over all the time available lets the delegate lengthen the group vote; joining gets the rest and never less than its minimum. Weekends, public holidays and school breaks never count for those minimums.
- A proposal that can no longer fit both phases and the notice is refused, saying until when it could have been made.

## Student walkout: joining through the tutor:

- While joining lasts, the tutor (or whoever is above them) can mark that a student who has not answered joins, for one with no access to the portal; the student's own answer always prevails.

## Student walkout: every student is told when joining closes:

- A new email says whether they are on the list and, if not, that joining is no longer possible and the absence is an ordinary one. Emails, portal and manuals say so before the deadline too.

# Internal changes

## Design plans moved to their issues:

- The `plans/` folder is removed: each design plan now lives only in the body of its GitHub issue, and the developer documentation, code comments and project guidelines point there.
