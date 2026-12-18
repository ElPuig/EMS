# What's new:
## Grade claims waiting for an absent teacher or tutor reach the Head of Studies in time (#1038):
- A claim that was filed before the teacher's sick leave was validated now reaches the Head of Studies and the Deputy Head of Studies as a task in their daily summary (within the hour), and the task goes away when the leave ends.
- The same applies to a claim waiting for the student's tutor when the tutor is on sick leave with no substitute: the Head of Studies answers in their place, and the claim form says so. A substitute of the tutor now receives the task too.
- The list of claims has a new filter, "Waiting for someone on sick leave".

# Internal changes:
## Scheduled action keeps the answering tasks in step with the sick leaves:
- New hourly action that only touches the claims whose task owners changed; the unavailable-teacher lookup is shared with the tutor case and runs one leave search per call.
