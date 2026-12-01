# What's new:

## Staff Google groups:
- New catalog of Google groups (Educational Community > Configuration > Human resources). EMS checks whether each group exists in Google and can create the missing ones.
- Each department can have several groups, inherited by the departments below it. The accounts EMS creates from now on join the groups of their department, of the departments also managing them and of the departments they teach for, and follow later changes.
- Suspending any staff account removes it from the listed groups; reactivating it adds it back.
- Outside production no real group is touched: calls are simulated unless a test mode is switched on, which only reaches `ems-test-` groups and listed test accounts.

# Fixes:

## Departments could be edited by any internal user:
- Only who manages employees can now change departments. Installations created with an older version of Odoo's Employees module still let every internal user write them.

# Internal changes:

## Google group safeguards for development machines:
- `devel.sh` turns the test mode off and renames the listed groups with the `ems-test-` prefix.
- After deploying: list the groups in EMS, assign them to the departments and share each calendar with its group. The centre's Google service account already has the rights on groups.

# Related with:
- Closes #708
