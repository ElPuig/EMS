# What's new

## Identity documents: the number goes with the scan and reaches the student's profile:
- Uploading a DNI/NIE, passport or health card (TIS) from the portal now asks for its number, required and prefilled with the one on the student's profile. A DNI/NIE is checked with its control letter before it is sent (same rule as the contact data request), with a message on the page when it is empty or wrong.
- The secretary's office sees the number next to the scan (new optional column in Student Documents, field in the form), can correct it while the document is pending, and on approval it is copied to the student's profile, replacing the one on file. A document registered from the backend (approved on save) requires the number too.
- Documents submitted before this change have no number and leave the profile alone when approved.
- The review form shows the document itself below its data (PDF viewer or image), so the secretary's office checks it without downloading it; other file types keep the download link.
- Manuals for families and the secretary's office updated in ca/es/en, with new screenshots.

# Changes

## Student documents load faster:
- Building a document's download link no longer reads the file's content, only its attachment: computing it for every document went from 3.5 s to 59 ms (cold, 1,877 documents), and the student form's document list runs one attachment search instead of one per row.
