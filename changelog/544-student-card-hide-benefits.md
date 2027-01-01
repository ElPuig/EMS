# Changes

## Teachers see less of the students they do not tutor:
- On a student's form, a teacher who is not in that student's tutor scope no longer sees the enrollment benefits (bonification or exemption).
- They see whether the student has specific educational support needs, as Yes or No, but not the type.
- The student's tutor and the chiefs above them, the secretary's office, the Head of Studies, guidance and the administrator keep the detail. Coexistence keeps the benefits and gets the Yes/No.
- The same limits apply on the server: reading, searching, sorting, grouping, exporting and unsaved form values.
- Tutors keep their saved filters and export templates, which return the detail of their own students only.

## Enrollment prices, invoices and payments are no longer for teachers:
- Only the secretary's office, the Head of Studies, the Deputy Head of Studies, the Director and the administrator read what an enrollment costs, its invoices and its payments, and the family its own on the portal. Teachers, tutors, Department and Seminar Chiefs, guidance and coexistence no longer do, not even for their own students.
- They keep opening and preparing the enrollments they already could, without prices, totals, the *Invoices* button or the payment notices: also on the enrollment PDF, in the product catalog and in the emails about it. The amounts are worked out all the same.
- Whether a student is an AMPA member (the fee is paid) is now for the same roles, for the whole centre. Tutors and the Department and Seminar Chiefs no longer have the column, the filters and the badge; the manual moved to the secretary's.
- The server refuses it too: reading, searching, sorting, grouping, exporting, printing and setting a price. Re-applying the benefits of a confirmed enrollment is now checked on the server as well.

# Internal changes

## Sensitive student details split into a stored and a per-user field:
- `special_needs` and `benefit_status` are computed for each user on top of `stored_special_needs` and `stored_benefit_status`. The existing columns are renamed by a pre-migration in 18.0.0.61.1.
- The check of who sees a student's detail is shared by the benefits, support needs, documents and private notes, and always uses the saved tutor.

## Access to the invoices moved from the teachers' group to the Head of Studies':
- Teachers had it since 18.0.0.10.8 because Odoo's enrollment form counts the invoices for everybody. The button now carries `groups`, so nobody else needs the access.
- The payment subtype is loaded before the security rules, as one of them names it.

## One list of groups for everything that tells the price of an enrollment:
- The price, tax, total and invoicing fields of the enrollments and their lines carry field-level `groups`, so Odoo drops them from every view, filter and export at once.
- Unsaved forms, of any model, answer only with the fields their user may read.
- The chatter notes that name the invoice have a subtype of their own; the existing ones are moved by a post-migration in 18.0.0.61.1.
