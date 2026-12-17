# Internal changes:

## Guard duty board action log (so a day's decisions can be followed afterwards):
- Every board action that changes something (guards, arrangements, applied proposals, notices to the families) is now recorded with who did it, when, with which arguments and what came out of it.
- When a proposal is applied, the log also keeps every step the board showed, so what was left unchecked can be told afterwards.
- Invisible to users, with no setting: the administrator reads it from a database dump. Rows older than 90 days are removed daily.
