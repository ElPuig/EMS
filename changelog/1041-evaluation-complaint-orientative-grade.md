# What's new:
## Grade claims on an orientative grade, and deferring them when the teacher is on sick leave (#1041):
- A grade claim now shows whether the claimed grade is orientative (backend list, form and answer window, portal with an asterisk, and the answer email).
- Whoever can answer a claim can mark one student's grade as orientative (and take the mark back), without touching the rest of the learning outcome column. The mark is carried to the next evaluation.
- When the teacher of a claim is on a validated sick leave and has no substitute, the Head of Studies (or the Deputy Head of Studies, or an administrator) can defer the claim to the next evaluation: the grade stays orientative for that student, the claim stops holding up the end of the evaluation, and when the next evaluation of the group and subject is created the claim goes back to the teacher, who answers it there. Where the evaluation does not allow orientative grades (the second sitting), the Head of Studies answers it for the absent teacher. Department and Seminar Chiefs do not take part.

# Changes:
## Grade claims circuit: tutor as reviewer and a third instance:
- The tutor no longer changes the grade. They either ask the teacher to review it again, with a message, or deny the claim; the teacher then accepts it or denies it for good.
- After the teacher's final denial or the tutor's denial, the student can take the claim to the Head of Studies, who can set any grade after talking to the teacher (a tick box and a note are required). The teachers of the subject get a notice of the change in their daily summary.
- The Head of Studies no longer answers the teacher's and the tutor's instances, except for a teacher on sick leave.

## Minor students can file their own grade claims:
- A student files their own grade claims from the portal whatever their age. Their family keeps filing them as before; convalidations and certificates are unchanged.

# Internal changes:
## Orientative mark per student:
- New fields on the outcome grade for the per-student mark, which clients can never write (server-only flag), carried over by `_ems_carried_grades()`.
