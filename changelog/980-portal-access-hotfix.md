# Fixes:
## Server side permission checks for the portal (issue #980):
- The server now checks what portal accounts may read and change, the same way the portal pages do.
- Internal helper methods can no longer be called from the client.

# Internal changes:
## Attendance report cells read by field path:
- The detail table of the attendance reports reads each cell by its field path.
