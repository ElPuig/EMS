# Changes

## Providers screen (companies by default, VAT number):
- Educational Community > Providers now opens on the "Companies" filter, so the kanban and the list show the provider companies without their contact people; a "Contact people" filter shows the opposite. It is the same search view as Collaborating companies (`view_company_search`, moved to `views/community/contact/search.xml` and shared by both actions); the old `view_provider_search` is gone.
- The "Contacts" filter of that shared search is now "Contact people" (ca "Persones de contacte", es "Personas de contacto"), and its Spanish "Companies" reads "Empresas" instead of "Compañías".
- A provider company's form shows its VAT number (NIF), editable, like a collaborating company's; its contact people don't.

# Fixes

## No "Create Google account" on contacts who are not students:
- The action was offered on any contact who is not a student (providers, family members, collaborating companies), where it did nothing. `can_create_google_account` is now only true on a student, so the Actions dropdown no longer offers it and a direct call is refused with an access error.
