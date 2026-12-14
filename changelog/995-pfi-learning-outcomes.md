# Fixes:
## PFI evaluation sessions opened with no students (issue #995):
- The PFI modules without learning outcomes in the catalog (Ofimàtica, Projecte, Prevention of occupational risks and the four general modules) now have the outcomes of their official curriculum, so their evaluation session lists the students and the outcome columns.
- A migration gives their lines to the sessions already created, unless a teacher had already left something in them.
- The weight of each outcome still comes from the module's planning.

## A planning made after the evaluation was ignored by it (issue #995):
- Creating a planning, or moving it to another study, subject or course, now reaches the evaluation sessions not yet published, so their outcome weights follow it. Before, they stayed without planning at 0 % until something unrelated recomputed them. Published and finalised sessions keep their weights.
