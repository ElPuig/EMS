# What's new:

## Former students keep access to their grades on the portal (#1102):
- Whoever leaves the centre (withdrawal, expulsion or graduation, course transition included) goes on
  consulting the grades they were given up to that moment, with their non-official PDF, and nothing else
  of the portal. The access doesn't expire.
- They sign in with their personal email, never with the corporate one. EMS sends Odoo's portal invitation
  once the exit is done. If there is no personal email, or it isn't theirs alone, the withdrawal wizard
  says so before confirming and again at the end, and so does the course transition.
- The family has the same access while the student is a minor. From the 18th birthday on, only if the
  student, already an adult, authorized sharing their information.
- An evaluation not published when the student left appears when the group's one is published, and is
  hidden again if it is reopened. One never published before the transition deletes it is never shown.
- A family with another child at the centre keeps its portal and finds on "Grades" a link to the one who left.
- Those who left before don't get it on their own: the secretary's office, the Head of Studies, the
  Deputy Head of Studies, the Director and the administrators give it, or take it away, with "Portal access", from the former student's Actions menu or from the list.
- Coming back to the centre, or undoing the withdrawal, gives the whole portal back with the same user.

# Internal changes:

## How a former student's account is closed to everything else (#1102):
- The contact stays archived while its portal user is active, so former students don't show up in lists,
  pickers or mailings. Odoo's own rule is not changed: only EMS's flow can keep it archived.
- The accounts carry the group `ems.group_former_student`: any other page behind a login is refused before
  reaching its controller, no model can be read beyond what a visitor can, and the external API is closed.
- New model `ems.student.year_record.evaluation`: each evaluation of the course left, as the portal showed
  it, linked to its session so that publishing or reopening it needs no copy.
- New indexes on the academic history's subjects and outcomes (by record and by subject).
- No migration: the new fields are empty for whoever left before.
