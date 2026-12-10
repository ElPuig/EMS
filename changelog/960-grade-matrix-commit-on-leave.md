# Fixes

## Grade grids keep the grade typed when the cell is left (teacher's and tutors' views):

- A grade typed in a cell was lost when the teacher clicked another cell; it is now kept, like with
  Enter or Tab.
- The up/down arrows keep the grade and move to the row below/above (they did nothing while typing);
  Shift+Enter goes up.
- Shift+Tab keeps the grade and moves to the left (it moved to the right).
- A click inside the edit box places the cursor instead of closing it. Escape still discards, and
  block copy/paste, selection and the apply buffer are unchanged.
- The key handling is shared by both grids (`grade_matrix_edit.js`); new tours cover each way of
  leaving a cell.
