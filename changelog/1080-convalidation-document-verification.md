# What's new:

## Convalidations, original documents verified by the secretariat:
- When reviewing a convalidation request, several documents can be asked for at once, marking which ones the secretariat must verify. The applicant gets one email with two lists: what to attach on the portal and which originals to take to the secretariat.
- The secretariat records a result for each original: verified (with its scan) or could not be verified (with the reason, and a file if there is one). It gets a task, and the request appears in its "Pending for me" list under the new state "Pending verification".
- The request goes back to the Head of Studies or Deputy Head of Studies once nothing is pending, with a notice of whatever could not be verified. The notice does not block the proposal.

# Changes:

## Convalidations, all the documentation in one tab:
- The "Supporting documents" and "Documentation requested" tabs are now a single "Documentation" tab: what was submitted with the request, and a table with every document the centre asked for, who provides it, its state, its files and the secretariat's result. Each file appears only once.
- The files submitted with the request cannot be changed while the secretariat is verifying the originals.
- The portal shows each document asked for with its state, and a file input for each one to attach. A document left out of the answer reads as not provided.
- The catalog of documentation request reasons is now "Documents that can be requested": the entries are document names, "Official language certificate" is new, and each one says whether the secretariat verifies it by default.

# Internal changes:

## Convalidation documentation requests stored per document:
- New model `ems.convalidation.document`, which replaces the single reason and text of a request. The migration turns the last request for information of each convalidation into a document, without changing the state of any request.
