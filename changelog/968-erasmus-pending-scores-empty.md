# Fixes

## Erasmus+ scoring (pending values shown empty, not as zero):

- Scoring tab: a pending record average (a student with no grade in EMS) is shown empty instead of 0.00, like the certificate average since #945. No real average is 0, so the same "blank zero" widget is used.
- Interview tab: an evaluator's general and English parts are shown empty until they submit, instead of 0 and 0, as the team's Interviews list already did (a submitted 0 is a real score, so it stays visible).
- Team manual (ca/es/en) and developer doc say so; the team's scoring tour checks both screens.
