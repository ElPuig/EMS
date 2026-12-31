# Translations (`i18n/ca_ES.po`, `i18n/es_ES.po`)

English is the source language of every text EMS adds; the Catalan and Spanish live in the two
`.po` files. `tests/test_i18n_coverage.py` (`TestI18nCoverage`) fails when a text has none.

## How Odoo finds a translation

| Text | Reference in the `.po` | How it is matched |
|------|------------------------|-------------------|
| `_("...")` in Python | `code:addons/ems/<path>.py:0` + `#. odoo-python` | By text, read from the file at runtime |
| `_t("...")` in JS and the texts of `static/src/**/*.xml` | `code:addons/ems/<path>:0` + `#. odoo-javascript` | By text, read from the file at runtime |
| A plain translated field: field labels and helps, selection values, model names, menus, actions, groups, constraints, email templates, catalogs | `model:<model>,<field>:ems.<xmlid>` | **By reference only**: the text of the block is ignored |
| A field translated term by term: views, the empty-list help of an action | `model_terms:<model>,<field>:ems.<xmlid>` | By reference and exact term, inline markup and indentation included |

Two consequences of the third row:

- The same text already translated for another record doesn't cover a new one: add the new record's
  reference to that block.
- When a text changes, its old block still translates it, with the meaning of the earlier text. If
  both blocks carry the reference, the last one in the file wins. Take the reference out of the old
  block (and the block out of the file when it was its only one).

```mermaid
flowchart LR
    src["Python, JS and XML sources"] -->|install or upgrade| db[("Database: en_US")]
    po["i18n/*.po"] -->|"model:, model_terms: references"| db2[("Database: ca_ES, es_ES")]
    po -->|"code: references"| rt["Read at runtime"]
    db --> test["TestI18nCoverage"]
    po --> test
    db2 --> test
```

## What the test checks

It takes every record with an `ems` XML ID, goes through every translatable field its model has, and
requires, in both languages, a translated block with that reference **and that very text**, and only
one. It then checks that the translation is in the database. The comparison is made with the `.po`
files because a development database keeps translations a new installation never gets. A new kind of
record is covered without touching the test. The failure lists `reference: 'text'`, ready to be
copied into the `.po`.

Fields need one more rule, since EMS has records for native ones too:

- Every field of EMS's own models counts, the chatter's and the activities' included: Odoo stores
  their label and help once per model, so nobody else translates them.
- On a native model, a label or a help counts when EMS adds the field or gives it that text.

Not checked:

- The names of native models EMS extends, and records another module declares: that module's.
- `data/custom/` records (`__import__`): written in Catalan on purpose, see
  [Data loading](data_loading.md).
- The constants at the top of the test, each with its reason: the official documents written only in
  Catalan (`CATALAN_ONLY_VIEWS`, `CATALAN_ONLY_REPORTS`), the views with a Catalan source
  (`CATALAN_SOURCE_VIEWS`) and the texts equal in every language (`SAME_IN_EVERY_LANGUAGE`:
  acronyms, codes, example values). A translation equal to the English text (`Total`) can also just
  be written in the `.po`.

A report's file name (`print_report_name`) is a Python expression: its translation is the whole
expression with the literal text translated. A `_description` is a text too (Odoo shows it in access
errors): keep it a short name and leave the explanation to the docstring.

## Running it

```bash
./upgrade.sh                    # loads the .po files into the database
./test.sh TestI18nCoverage      # a few seconds
```

Catalan and Spanish wording is checked with [LanguageTool](../tooling/languagetool.md).
