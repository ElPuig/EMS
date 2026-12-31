# Changes

## Teachers see less of the students they do not tutor:
- On a student's form, a teacher who is not in that student's tutor scope no longer sees the enrollment benefits (bonification or exemption).
- They see whether the student has specific educational support needs, as Yes or No, but not the type.
- The student's tutor and the chiefs above them, the secretary's office, the Head of Studies, guidance and the administrator keep the detail. Coexistence keeps the benefits and gets the Yes/No.
- The same limits apply on the server: reading, searching, sorting, grouping, exporting and unsaved form values, plus the enrollment invoices, which teachers now read only for their own tutor scope.
- Tutors keep their saved filters and export templates, which return the detail of their own students only.

# Internal changes

## Sensitive student details split into a stored and a per-user field:
- `special_needs` and `benefit_status` are computed for each user on top of `stored_special_needs` and `stored_benefit_status`. The existing columns are renamed by a pre-migration in 18.0.0.61.1.
- The check of who sees a student's detail is shared by the benefits, support needs, documents and private notes, and always uses the saved tutor.
