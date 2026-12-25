# Fixes:

## Local parallel test run failed every browser tour:
- Since `odoo.conf` pins `dbfilter = ^ems$` (18.0.0.34.0), `./test.sh` with no argument rejected the web requests of its database clones. Each process now gets its own database filter.

# Internal changes:

## Long test class lists run in parallel:
- `./test.sh` with a long list of classes (or exclusions) now splits it across database clones, like the full run already did. 126 classes went from 10 to 5 minutes on a 6-core machine. `--sequential` keeps a single process (used by CI).
- How many processes and browsers each machine takes is measured once by a benchmark and saved locally (`./test.sh --calibrate` repeats it).
- The parallel run upgrades `ems` before cloning, keeps the Odoo service stopped only while doing so, and removes the clones of runs that were killed.
- A class that fails is retried on its own, not its whole shard.
- `devel.sh` raises a local PostgreSQL's `shared_buffers` to 1/8 of the RAM, which makes parallel runs about 12 % faster.
