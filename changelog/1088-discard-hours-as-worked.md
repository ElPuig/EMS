# Changes

## Discarded absences can count as worked hours:
- Discarding a detected absence now records the teacher's attendance for the hours of their schedule it covers, so a day with a reduced schedule no longer leaves them with a negative balance.
- Each discard reason says whether its hours count as worked (they do by default, except for a strike). The discard dialog shows it, but it can't be changed there.
- Hours already covered by an absence request, public holidays and absences that are not over yet are left alone.
- Absences discarded before this change are regularized on upgrade, only where the reason counts the hours and the day's balance is still negative.
