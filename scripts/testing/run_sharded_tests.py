#!/usr/bin/env python3
"""Runs EMS tests in parallel, each process on its own throwaway clone of the `ems` database -
the local counterpart of ci-unit-testing.yml's matrix. Called by test.sh, which stops the Odoo
service before and starts it again after.

Usage: run_sharded_tests.py                    every test
       run_sharded_tests.py '<test tags>'      a list of classes, when it is worth it
       run_sharded_tests.py --calibrate        only measure this machine again

Exit code: 0 passed, 1 failed, SEQUENTIAL (75) when test.sh must run the expression itself in
one process.

How many processes and browsers run at once comes from a benchmark of this machine
(benchmark_machine.py), saved in ~/.config/ems/test_machine.json and measured again only when
the CPU cores or the RAM change. See docs/en/developers/shared/testing.md.

Neither Odoo nor OCA run a module's tests in parallel (--test-enable is one process against one
database), hence this script.

`ems` is upgraded once (`-u ems`, as a scoped run does), then copied into a template database
while the service is stopped; every process gets a clone of that template ("CREATE DATABASE ...
TEMPLATE", a few seconds; pg_dump/restore was tried and is too slow). Clones are always dropped
at the end.

What fails is run again up to twice before it counts as a failure: first together, then one at a
time (browser steps have a fixed timeout, which a busy machine can miss). Only the failed classes
of a shard run again. This leniency is local only: CI never retries. What needed it is always
named in the summary.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from benchmark_machine import PROFILE_FILE, load_or_measure
from compute_test_shards import build_shards, discover_classes, load_timings
from sharding import (Selection, estimate_seconds, next_to_launch, parse_expression,
                      parse_result, retry_of, runtime_limits, shard_count, should_parallelize)
from update_test_timings import class_durations

SEQUENTIAL = 75
CONF = '/etc/odoo/odoo.conf'
FILESTORE_ROOT = Path('/var/lib/odoo/.local/share/Odoo/filestore')
SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATE_DB = 'ems_shard_template'
# This machine's own class durations: they depend on the data of its database, so they can be
# far from CI's (test_timings.json, measured on an empty one).
LOCAL_TIMINGS_FILE = PROFILE_FILE.with_name('test_timings.json')
BASE_HTTP_PORT = 18069
LEVEL_NAMES = {2: 'retry', 3: 'retry, one at a time'}


def available_ram_gb():
    with open('/proc/meminfo') as handle:
        for line in handle:
            if line.startswith('MemAvailable:'):
                return int(line.split()[1]) / (1024 * 1024)
    return 4.0


def conf_value(key):
    match = re.search(rf'^\s*{key}\s*=\s*(.*?)\s*$', Path(CONF).read_text(), re.M)
    return match.group(1) if match else None


def sh(*command, **kwargs):
    # cwd: the odoo and postgres users can't enter every developer's folder.
    return subprocess.run(command, cwd='/tmp', **kwargs)


def copy_db(source, target):
    # FILE_COPY: PostgreSQL's default writes the whole copy to its log and fills the shared memory with
    # it, so the tests already running wait for the disk, up to 13 s for one page (issue #544).
    drop_db(target)
    sh('sudo', '-u', 'odoo', 'psql', '-q', '-d', 'postgres',
       '-c', f'CREATE DATABASE {target} TEMPLATE {source} STRATEGY FILE_COPY;', check=True)
    if (FILESTORE_ROOT / source).exists():
        sh('sudo', '-u', 'odoo', 'cp', '-r', str(FILESTORE_ROOT / source),
           str(FILESTORE_ROOT / target), check=True)


def drop_db(name):
    sh('sudo', '-u', 'odoo', 'dropdb', '--if-exists', '--force', name,
       stderr=subprocess.DEVNULL)
    sh('sudo', '-u', 'odoo', 'rm', '-rf', str(FILESTORE_ROOT / name))


def remove_leftovers():
    """Drops the clones of a run that was killed before it could (test.sh's lock guarantees no
    other run is using them)."""
    names = sh('sudo', '-u', 'odoo', 'psql', '-At', '-d', 'postgres', '-c',
               r"SELECT datname FROM pg_database WHERE datname LIKE 'ems\_shard\_%'",
               capture_output=True, text=True, check=True).stdout.split()
    for name in names:
        drop_db(name)
    for folder in Path(tempfile.gettempdir()).glob('ems_test_shards_*'):
        shutil.rmtree(folder, ignore_errors=True)


def all_timings():
    try:
        local = json.loads(LOCAL_TIMINGS_FILE.read_text())
    except (OSError, ValueError):
        local = {}
    return {**load_timings(), **local}


def save_local_timings(runs):
    """Keeps how long each class took here, for the next split. The classes ran side by side,
    so these are a bit longer than alone: what matters is how they compare."""
    measured = {}
    for run in runs:
        if run.tests:
            measured.update({cls: round(seconds, 1)
                             for cls, seconds in class_durations(run.log_path).items()})
    try:
        previous = json.loads(LOCAL_TIMINGS_FILE.read_text())
    except (OSError, ValueError):
        previous = {}
    LOCAL_TIMINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_TIMINGS_FILE.write_text(json.dumps(dict(sorted({**previous, **measured}.items())),
                                             indent=1) + '\n')


def process_tree(pid):
    """pid and every process started under it."""
    children = {}
    for stat in Path('/proc').glob('[0-9]*/stat'):
        try:
            parent = int(stat.read_text().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(parent, []).append(int(stat.parent.name))
    tree = [pid]
    for process in tree:
        tree += children.get(process, [])
    return tree


def odoo_command(database, *options):
    # as_odoo.sh: the environment Chrome needs to start in tour tests (issue #563).
    return [str(SCRIPT_DIR / 'as_odoo.sh'), 'odoo', '-d', database, '-c', CONF, '--logfile=',
            '--stop-after-init', *options]


class Run:
    """One Odoo test process on its own clone."""

    def __init__(self, shard, database, log_path):
        self.shard = shard
        self.database = database
        self.log_path = log_path
        self.process = self.started = self.seconds = None
        self.tests = self.failed = self.errors = 0
        self.result = None
        self.ok = False

    def start(self, port):
        self.started = time.monotonic()
        with open(self.log_path, 'w') as log:
            self.process = subprocess.Popen(
                # --db-filter: odoo.conf's own (^ems$) would reject the clone's web requests.
                odoo_command(self.database, f'--db-filter=^{self.database}$', '--test-enable',
                             f"--test-tags={self.shard['tags']}", f'--http-port={port}'),
                cwd='/tmp', stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)

    def finish(self):
        self.seconds = time.monotonic() - self.started
        result = self.result = parse_result(self.log_path.read_text(errors='replace'),
                                            self.database)
        if result:
            self.failed, self.errors, self.tests = result
        self.ok = bool(result) and not self.failed and not self.errors and not self.process.returncode
        if self.ok and self.shard['needs_chrome'] and 'Tour' in self.shard['tags']:
            # A skipped tour still ends in "0 failed" (issue #563).
            self.ok = not sh(str(SCRIPT_DIR / 'check_no_skipped_tours.sh'), str(self.log_path),
                             stdout=subprocess.DEVNULL).returncode


class Runner:
    """Creates the clones, runs shards within the limits and removes everything it created."""

    def __init__(self, work_dir):
        self.work_dir = work_dir
        self.runs = []

    def prepare(self, shard):
        number = len(self.runs)
        run = Run(shard, f'ems_shard_{number}', self.work_dir / f"{shard['name']}-{number}.log")
        self.runs.append(run)
        copy_db(TEMPLATE_DB, run.database)
        return run

    def run(self, queue, max_processes, max_browsers):
        """Runs the queue (shards, or runs already prepared) to the end. Returns the finished
        runs and the least memory that was free while they ran."""
        def shard_of(item):
            return item.shard if isinstance(item, Run) else item

        queue, active, finished, free_gb = list(queue), [], [], available_ram_gb()
        while queue or active:
            index = next_to_launch([shard_of(item) for item in queue],
                                   [run.shard for run in active], max_processes, max_browsers)
            if index is not None:
                item = queue.pop(index)
                run = item if isinstance(item, Run) else self.prepare(item)
                run.start(BASE_HTTP_PORT + self.runs.index(run))
                active.append(run)
                continue
            time.sleep(1)
            free_gb = min(free_gb, available_ram_gb())
            for run in [run for run in active if run.process.poll() is not None]:
                active.remove(run)
                run.finish()
                drop_db(run.database)
                finished.append(run)
        return finished, free_gb

    def cleanup(self):
        running = [run for run in self.runs if run.process and run.process.poll() is None]
        if running:
            pids = [str(pid) for run in running for pid in process_tree(run.process.pid)]
            sh('sudo', 'kill', '-KILL', *pids, stderr=subprocess.DEVNULL)
        for run in self.runs:
            drop_db(run.database)


def upgrade_ems(work_dir):
    """`-u ems` on the real database, so the clones run the code and data of the working copy."""
    print('Upgrading ems...', flush=True)
    log_path = work_dir / 'upgrade.log'
    with open(log_path, 'w') as log:
        code = sh(*odoo_command('ems', '-u', 'ems'), stdout=log, stderr=subprocess.STDOUT).returncode
    text = log_path.read_text(errors='replace')
    for line in text.splitlines():
        if re.search(r' (WARNING|ERROR|CRITICAL) ', line):
            print(line)
    if code or ' CRITICAL ' in text:
        print(text[-5000:])
        sys.exit('The upgrade of ems failed: no test was run.')


def what_to_run(arguments, backend, tours, timings):
    if not arguments:
        return Selection({cls: [f'/ems:{cls}'] for cls in backend + tours}, True, set())
    selection = parse_expression(arguments[0], backend, tours)
    if selection and should_parallelize(selection, timings, backend, tours):
        return selection
    return None


def shards_for(selection, backend, tours, timings, max_processes, max_browsers):
    chosen_backend = [cls for cls in backend if cls in selection.selectors]
    chosen_tours = [cls for cls in tours if cls in selection.selectors]
    counts = [shard_count(estimate_seconds(classes, timings, backend, tours), slots, len(classes))
              for classes, slots in ((chosen_backend, max_processes), (chosen_tours, max_browsers))]
    shards = build_shards(chosen_backend, chosen_tours, timings, *counts,
                          selectors=selection.selectors, catch_all=selection.catch_all,
                          all_tours=tours, excluded=selection.excluded)
    # The browser ones first: they are the scarcest slots.
    return sorted(shards, key=lambda shard: not shard['needs_chrome'])


def run_with_retries(runner, shards, max_processes, max_browsers, selectors):
    """{shard name: [its runs, one per level it needed]}."""
    attempts, pending = {shard['name']: [] for shard in shards}, shards
    for level in (1, 2, 3):
        if level > 1:
            print(f"\n{len(pending)} shard(s) failed ({LEVEL_NAMES[level]}): "
                  f"{', '.join(shard['name'] for shard in pending)}", flush=True)
        limits = (1, 1) if level == 3 else (max_processes, max_browsers)
        finished = runner.run(pending, *limits)[0]
        pending = []
        for run in finished:
            attempts[run.shard['name']].append(run)
            if not run.ok:
                pending.append(retry_of(run.shard, run.log_path.read_text(errors='replace'),
                                        run.database, run.result, selectors))
        if not pending:
            break
    return attempts


def report(shards, attempts, seconds):
    for shard in shards:
        for level, run in enumerate(attempts[shard['name']], start=1):
            note = f' ({LEVEL_NAMES[level]})' if level > 1 else ''
            print(f"\n===== shard: {shard['name']}{note} =====")
            print(run.log_path.read_text(errors='replace'))
    tests = failed = errors = 0
    ok = True
    for shard in shards:
        runs = attempts[shard['name']]
        last = runs[-1]
        state = 'ok' if last.ok else 'FAILED'
        note = f' ({LEVEL_NAMES[len(runs)]})' if len(runs) > 1 else ''
        # A retry may run only part of the shard: the first run says how many tests it has.
        shard_tests = max(run.tests for run in runs)
        print(f"{shard['name']}: {state}{note}, {shard_tests} tests, {last.failed} failed, "
              f"{last.errors} error(s), {sum(run.seconds for run in runs):.0f} s")
        ok = ok and last.ok
        tests, failed, errors = tests + shard_tests, failed + last.failed, errors + last.errors
    print(f"\n{'PASSED' if ok else 'FAILED'}: {tests} tests, {failed} failed, {errors} error(s) "
          f"in {len(shards)} shards, {seconds:.0f} s")
    return 0 if ok else 1


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main(arguments):
    calibrate = '--calibrate' in arguments
    arguments = [argument for argument in arguments if argument != '--calibrate']
    os.chdir(SCRIPT_DIR.parent.parent)  # discover_classes reads tests/ from the module's root
    backend, tours = discover_classes()
    timings = all_timings()
    selection = None
    if not calibrate:
        selection = what_to_run(arguments, backend, tours, timings)
        if not selection:
            print('Running in one process.')
            return SEQUENTIAL

    # SIGINT too: a process started in the background inherits it ignored.
    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupt)
    remove_leftovers()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='ems_test_shards_') as folder:
        work_dir = Path(folder)
        os.chmod(work_dir, 0o755)
        runner = Runner(work_dir)
        try:
            upgrade_ems(work_dir)
            copy_db('ems', TEMPLATE_DB)
            profile = load_or_measure(runner, backend, tours, timings, force=calibrate)
            if calibrate:
                return 0
            # The service can come back now, but only one pinned to 'ems': any other would run
            # the clones' pending jobs and send their emails (issue #590).
            if conf_value('db_name') == 'ems':
                sh('sudo', 'service', 'odoo', 'start')
            max_processes, max_browsers = runtime_limits(profile, available_ram_gb())
            shards = shards_for(selection, backend, tours, timings, max_processes, max_browsers)
            print(f"Running {len(shards)} shards, up to {max_processes} at once "
                  f"({max_browsers} with a browser).", flush=True)
            attempts = run_with_retries(runner, shards, max_processes, max_browsers,
                                        selection.selectors)
            save_local_timings(run for runs in attempts.values() for run in runs)
            return report(shards, attempts, time.monotonic() - started)
        finally:
            for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, signal.SIG_IGN)
            runner.cleanup()
            drop_db(TEMPLATE_DB)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
