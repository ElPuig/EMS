# What's new:

## Department analyses of the evaluation results:
- Once every group of a study has held its evaluation board, its Department Chief and Seminar Chief get a task to write the data analysis and the improvement proposals, in Evaluations > Department analyses. It replaces the old spreadsheet.
- The screen shows, per subject and group, the students passed, failed, not evaluated and convalidated, the percentage of passes, that of the earlier evaluations and that of the previous course, and what the teachers wrote in their own analysis.
- Transversal subjects (languages, training and labour guidance) are analysed by their own department, set on the subject's form.
- The figures are kept when the course closes.
- Each group's row unfolds what its teachers wrote, next to the figures and above the two texts of the department.
- "Download spreadsheet" gives the whole course in the layout of the departments' own report, to paste it there.

# Changes:

## Convalidated students are left out of the pass percentages:
- At the foot of the grade grid, the Centre and Final columns counted them as passed. They now have their own row, as in the other columns.

# Internal changes:

## Migration:
- `migrations/18.0.0.61.0/post-migrate.py` sets the department of the transversal subjects and creates the analyses of the evaluations already past their board.
