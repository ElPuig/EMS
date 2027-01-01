# Changes

## Teachers see less of the students they do not tutor:
- On a student's form, a teacher who is not in that student's tutor scope sees whether the student has specific educational support needs, as Yes or No, but not the type.
- The student's tutor and the chiefs above them, the secretary's office, the Head of Studies, guidance and the administrator keep the type. Coexistence gets the Yes/No.
- The same limits apply on the server: reading, searching, sorting, grouping, exporting and unsaved form values.

## Payment data of the students is no longer for teachers or tutors:
- Only the secretary's office, the Head of Studies, the Deputy Head of Studies, the Director and the administrator read it, and the family its own on the portal. Teachers, tutors, Department and Seminar Chiefs, guidance and coexistence no longer do, not even for their own students.
- It covers the bonifications and exemptions, the bank accounts, and of each enrollment its fees (enrollment fee, AMPA...), prices, totals, payment method and terms, invoices and payment notices: on screen, on the PDF, in the product catalog and in the emails about it.
- Tutors still see which modules each student is enrolled in and the state of the enrollment, and still prepare and send the proposals. The server adds the fees of the template and works the amounts out; a fee is added or removed by the secretary's office.
- When a family comments on its enrollment and marks a fee, the tutor gets the comment and the modules marked, and the fee goes in a separate message for whoever reads the payments.
- Whether a student is an AMPA member (the fee is paid) is for the same roles, for the whole centre: the manual moved to the secretary's.
- The server refuses it too: reading, searching, sorting, grouping, exporting, printing and setting a price. Re-applying the benefits of a confirmed enrollment is now checked on the server as well.

# Fixes

## The name of a fee no longer repeats its bonification or exemption:
- The discount text could be written twice in the line of an enrollment fee.

## Heads of Studies are not offered to edit the bonifications and exemptions of a student:
- They only read them, so saving a new line ended in an access error.

# Internal changes

## Type of support needs split into a stored and a per-user field:
- `special_needs` is computed for each user on top of `stored_special_needs`. The existing column is renamed by a pre-migration in 18.0.0.61.1.
- The check of who sees a student's detail is shared by the support needs, documents and private notes, and always uses the saved tutor.

## Access to the invoices moved from the teachers' group to the Head of Studies':
- Teachers had it since 18.0.0.10.8 because Odoo's enrollment form counts the invoices for everybody. The button now carries `groups`, so nobody else needs the access.
- The payment subtype is loaded before the security rules, as one of them names it.

## One list of groups for everything that tells what a family pays:
- It is in `models/shared/payment_access.py`. The price, tax, total, payment and invoicing fields of the enrollments and their lines, and the benefits and bank accounts of the contacts, carry it as field-level `groups`, so Odoo drops them from every view, filter and export at once.
- The fee lines are left out when the lines of an enrollment are handed to the user, and by a record rule; the server's own computations keep working with all of them.
- Unsaved forms, of any model, answer only with the fields their user may read.
- The chatter notes that name the invoice have a subtype of their own. The existing ones, and the families' comments that mark a fee, are moved by a post-migration in 18.0.0.61.1.

## Local test databases are copied without blocking the tests already running:
- The first tours of a parallel `./test.sh` could time out while the databases of the other processes were being copied. They are created with PostgreSQL's `FILE_COPY` strategy now, which writes less to the disk.
- The student documents tour waits for the list before searching in it.
