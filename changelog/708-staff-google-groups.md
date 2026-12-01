# What's new:

## Staff Google groups:
- New catalog of Google groups (Educational Community > Configuration > Human resources). EMS checks whether each group exists in Google and can create the missing ones.
- Each department can have several groups, inherited by the departments below it. The accounts EMS creates from now on join the groups of their department, of the departments also managing them and of the departments they teach for, and follow later changes.
- Suspending any staff account removes it from the listed groups; reactivating it adds it back.
- Outside production no real group is touched: calls are simulated unless a test mode is switched on, which only reaches `ems-test-` groups and listed test accounts.

# Internal changes:

## Google group safeguards for development machines:
- `devel.sh` turns the test mode off and renames the listed groups with the `ems-test-` prefix.
- Deployment needs the Google service account to get the Groups admin privilege, the groups listed in EMS and assigned to the departments, and each calendar shared with its group.

# Related with:
- Closes #708
