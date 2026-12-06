# What's new:

## Social integrator job position grants the guidance team's access:
- New catalog job position "Social integrator" (TIS), which grants `ems.group_orientation` to whoever holds it, the same way "Secretary" grants the secretary group.
- The position production had typed by hand ("Integració social") is linked to the catalog record by the 18.0.0.55.7 pre-migration, so it is updated in place and its current holders receive the access on upgrade.

# Changes:

## Job position security groups follow every change:
- Changing a job position's security group, or deleting the position, updates everyone who holds it.
- The security group of a job position can only be set by administrators.
- An ASP employee moved to a department without a job position (or out of any department) loses the one inherited from the previous department, and the access it granted.
- Creating an employee with a user, or linking a user to an employee, now grants what its roles and job position carry.

# Fixes:

## Job position employee type and security group were hidden:
- Both fields are shown again on the job position form, the list shows the type, and the type is required.
- A job position created from an employee or department dropdown takes the right type, so it is offered where it was created.
- Untyped teacher positions typed by hand ("Professor/a (substitut/a)") are typed as teacher by the migration.

# Internal changes:

## Faster security group sync:
- Users needing the same group change are written together (setting a group on a position held by 117 people: 4.2 s to 0.36 s on a development database).
