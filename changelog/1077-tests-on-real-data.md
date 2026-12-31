# Internal changes

## Project rule: tests assume the worst case for data volume:
- `CLAUDE.md` now asks for pessimistic tests: whatever reads or processes data that grows has to be proved to hold with far more of it, in time and in memory.
- A failing test blocks "Ready to merge" even when it also fails without the change.
