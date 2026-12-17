# What's new

## Deploy backups are uploaded to Drive:

After every successful deploy, the backup taken before it is uploaded to a shared drive folder (new setting "Backups folder in Drive" in the Google Workspace settings); the copies older than 30 days are sent to the bin. If the upload fails the deploy still ends green and the log warns. Without the folder set, or in dry-run mode, nothing is uploaded.

# Internal changes

## Drive folder pattern shared:

The Drive folder link pattern (DRIVE_FOLDER_ID) now lives in the Google Workspace mixin and is used by both the minutes and the backups.

# Related with

- Closes #962
