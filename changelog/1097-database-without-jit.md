# Changes

## Faster screens with several courses of data (PostgreSQL's JIT turned off):
- EMS turns PostgreSQL's JIT off for its own database, and only there. With ten courses of history, a teacher's History goes from 0.5 s to 0.06 s and the attendance analysis from 1.4 s to 0.2 s; nothing gets clearly slower.
- It is checked at every start, so a clean install, an upgrade and a restored database are all covered without a migration. If the database user may not change it, the log says which command to run and EMS works as before.
- An administrator can turn JIT back on with `ALTER DATABASE ems SET jit = on`, and EMS respects it. New administrator manual and developer page.
