# Changes

## Erasmus+ call form: only what its phase needs (issue #1003):

- One level of tabs instead of two. The selection ones show until the definitive resolution and the mobility ones from then on; the resolutions stay, with the places, which can still change.
- Once a call is published its settings are one folded line, read-only: who it is for, the course, who can apply, the minimum score, the rules, the information for applicants, the modalities and the documents asked for. The server refuses the change too. While nobody has submitted, "Back to draft" opens them again.

## Erasmus+ application form: documents and admission together (issue #1003):

- The "Documents and admission" tab has the documents, the conduct of the course and the exclusion reason; "Application" keeps what the applicant declared. An interview not scheduled yet says so instead of showing empty fields.

## Erasmus+ calendar: moving a date moves the ones after it (issue #1003):

- Moving the closing date, or any deadline, moves the later ones by the same number of days, on a school day. It shows before saving and any date can be adjusted. A date without an hour is set at 14:00, the closing date included.
- Duplicating a call copies its rules too and moves every date 52 weeks, for the next course.

## Erasmus+ staff call: first mobility, yes or no (issue #1003):

- Criterion 2 is worked out by EMS when the call closes (what the teacher declares and what EMS has) and the team corrects it, as criteria C, D and E of the students' call. Staff calls already published keep scoring when the last mobility was, as their rules say.

## Erasmus+ staff call: merits with a title and their document (issue #1003):

- Each merit of criterion 3 has a title and, optionally, the document that proves it. The merits can't be marked as reviewed while one has no title.

# Internal changes

## Erasmus+ call form migration (issue #1003):

- `18.0.0.57.3` marks the staff calls already published so that they keep their bands, turns each merit's justification into its title, and drops the old translations of the texts that changed.

# Related with

- Closes #1003
