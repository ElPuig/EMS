# Internal changes

## Guard duty board tests independent from public holidays:

- The guard board and absence coverage tests no longer fail when the database they run on has a public holiday or vacation on the days their fixtures use: those days are made working days inside each test's rolled-back transaction.
- Checked with the clock moved to a working week, a public holiday and the Christmas vacation.
