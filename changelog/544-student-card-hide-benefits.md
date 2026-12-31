# Changes

## Teachers see less of the students they do not tutor:
- On a student's form, a teacher who is not in that student's tutor scope no longer sees the enrollment benefits (bonification or exemption).
- They see whether the student has specific educational support needs, as Yes or No, but not the type.
- The student's tutor and the chiefs above them, the secretary's office, the Head of Studies, guidance and the administrator keep the detail. Coexistence keeps the benefits and gets the Yes/No.
- The same limits apply on the server: reading, searching, sorting, grouping, exporting and unsaved form values.
- Tutors keep their saved filters and export templates, which return the detail of their own students only.

## Enrollment invoices are no longer for teachers:
- Only the secretary's office, the Head of Studies, the Deputy Head of Studies, the Director and the administrator read the enrollment invoices, and the family its own on the portal. Teachers, tutors, Department and Seminar Chiefs, guidance and coexistence no longer do, not even for their own students.
- They keep opening the enrollments they already could, without the *Invoices* button, the invoiced amounts or the payment notices in the messages. The price of the enrollment and whether the AMPA fee is paid stay visible.
- The server refuses it too: reading, searching, exporting and printing. Re-applying the benefits of a confirmed enrollment is now checked on the server as well.

# Internal changes

## Sensitive student details split into a stored and a per-user field:
- `special_needs` and `benefit_status` are computed for each user on top of `stored_special_needs` and `stored_benefit_status`. The existing columns are renamed by a pre-migration in 18.0.0.61.1.
- The check of who sees a student's detail is shared by the benefits, support needs, documents and private notes, and always uses the saved tutor.

## Access to the invoices moved from the teachers' group to the Head of Studies':
- Teachers had it since 18.0.0.10.8 because Odoo's enrollment form counts the invoices for everybody. The button now carries `groups`, so nobody else needs the access.
- The payment subtype is loaded before the security rules, as one of them names it.
