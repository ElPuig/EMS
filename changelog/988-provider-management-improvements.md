# Changes

## Providers screen (companies by default, VAT number):
- Educational Community > Providers now opens on the "Companies" filter, so the kanban and the list show the provider companies without their contact people; a "Contact people" filter shows the opposite. It is the same search view as Collaborating companies (`view_company_search`, moved to `views/community/contact/search.xml` and shared by both actions); the old `view_provider_search` is gone.
- The "Contacts" filter of that shared search is now "Contact people" (ca "Persones de contacte", es "Personas de contacto"), and its Spanish "Companies" reads "Empresas" instead of "Compañías".
- A provider company's form shows its VAT number (NIF), editable, like a collaborating company's; its contact people don't.

# Fixes

## No "Create Google account" on contacts who are not students:
- The action was offered on any contact who is not a student (providers, family members, collaborating companies), where it did nothing. `can_create_google_account` is now only true on a student, so the Actions dropdown no longer offers it and a direct call is refused with an access error.

## Providers managed by the secretary's office and the Director only:
- Only the secretary's office (its staff and the Secretary) and the Director, plus the administrator, see Educational Community > Providers and create, edit or delete a provider. The menu used to show to every staff role: most could only read it, yet the form looked editable and saving failed, and the Erasmus team and the VET coordinator were offered "New" and got an access error on saving.
- The Head of Studies keeps full access to every other contact but now only reads the providers (`rule_contact_head_of_studies` excludes them; a new `rule_contact_director_provider` keeps the Director's). The Erasmus team still manages its host entities, which are providers, from the Erasmus screens.
