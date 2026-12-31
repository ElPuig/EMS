# Fixes

## Texts shown in English to Catalan and Spanish users:
- About 230 texts per language had no translation or kept the one of an earlier wording: 66 help texts, 55 selection values (months, round names, classroom conflicts...), 38 model names, 37 field labels, group descriptions, constraint messages, two action names, a menu and an email body.
- 12 messages (notices, LimeSurvey, generic error) had an empty translation, and two texts of the web client had none.
- The files of the group, classroom, student and guard duty schedules now download with a name in the user's language.
- About 20 translations per language repeated the same sentence two or three times; they now say it once.

# Internal changes

## Translation coverage test:
- `TestI18nCoverage` now checks every translatable text of every EMS record (helps, selection values, model names, constraints, views, menus, actions, groups, email templates, catalogs) and the web client's templates, and fails when a text changes and keeps its old translation. The failure lists the exact references to add.
- The descriptions of four technical models are now short names, with the explanation in the docstring.
- New developer page on translations.
