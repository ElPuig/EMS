# Internal changes

## Development databases from a backup (one way to get them):

- Restoring a backup only restores it. `devel.sh` is now the single step that turns a machine into a development one, anonymising the personal data on the way, and it never runs on the production server.
