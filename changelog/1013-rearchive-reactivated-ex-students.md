# Fixes

## Ex-students reactivated by the shared-email portal migration (archived again):

- The 18.0.0.49.3 migration (#833) gave a portal user to archived ex-students whose main email was the family's; creating a user reactivates its contact, so those withdrawals and alumni came back as active contacts without their "Withdrawal"/"Alumni" ribbon and with portal access (8 in the development copy of production).
- New migration 18.0.0.56.1 revokes the portal of every active ex-student that has one (family included, same rule as any exit) and archives them again; archiving also schedules again the Google Workspace suspension the reactivation had cancelled.
