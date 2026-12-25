#!/usr/bin/env python3
"""Measures how many test processes, and how many of them with a browser, this machine runs at
once to advantage, and keeps the answer in a file of its own. Used by run_sharded_tests.py
(`./test.sh --calibrate` measures again on demand).

It runs 1, 2, 3... simultaneous copies of the same classes on database clones and keeps the last
level that sharding.pick_level accepts.
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

from sharding import PROFILE_VERSION, pick_level, profile_is_stale

PROFILE_FILE = Path.home() / '.config' / 'ems' / 'test_machine.json'

# How much slower each copy may be than alone. Lower for tours: a browser step fails after a
# fixed 10 s, so they need the margin.
MAX_BROWSER_SLOWDOWN = 1.6
MAX_BACKEND_SLOWDOWN = 2.0


def hardware():
    with open('/proc/meminfo') as handle:
        total_kb = next(int(line.split()[1]) for line in handle if line.startswith('MemTotal:'))
    return os.cpu_count(), round(total_kb / (1024 * 1024))


def load_profile():
    try:
        return json.loads(PROFILE_FILE.read_text())
    except (OSError, ValueError):
        return None


def closest_to(classes, timings, seconds, count):
    """The `count` measured classes that take closest to `seconds`."""
    measured = sorted((cls for cls in classes if cls in timings),
                      key=lambda cls: (abs(timings[cls] - seconds), cls))
    return ','.join(f'/ems:{cls}' for cls in measured[:count])


def measure(runner, tags, needs_chrome, max_slowdown, cores):
    levels = []
    for copies in range(1, cores + 1):
        shard = {'name': f"benchmark-{'tours' if needs_chrome else 'backend'}-{copies}",
                 'tags': tags, 'needs_chrome': needs_chrome}
        runs = [runner.prepare(shard) for copy in range(copies)]
        finished, free_gb = runner.run(runs, copies, copies)
        level = {'copies': copies,
                 'seconds': round(statistics.mean(run.seconds for run in finished), 1),
                 'failures': sum(not run.ok for run in finished),
                 'free_gb': round(free_gb, 1)}
        levels.append(level)
        print(f"  {copies} at once: {level['seconds']} s each, {level['failures']} failed, "
              f"{level['free_gb']} GB free", flush=True)
        if pick_level(levels, max_slowdown) < copies:
            if copies == 1:
                print(finished[0].log_path.read_text(errors='replace')[-5000:])
            break
    return pick_level(levels, max_slowdown), levels


def load_or_measure(runner, backend, tours, timings, force=False):
    """This machine's profile, measured now if there is none, the hardware changed or force.
    Needs the template database and the Odoo service stopped."""
    cores, ram_gb = hardware()
    profile = load_profile()
    if not force and not profile_is_stale(profile, cores, ram_gb):
        return profile
    print(f'Measuring this machine ({cores} cores, {ram_gb} GB of RAM), only needed again if '
          'they change...', flush=True)
    started = time.monotonic()
    print(' With a browser:', flush=True)
    browsers, browser_levels = measure(runner, closest_to(tours, timings, 10, 2), True,
                                       MAX_BROWSER_SLOWDOWN, cores)
    print(' Without a browser:', flush=True)
    processes, backend_levels = measure(runner, closest_to(backend, timings, 8, 2), False,
                                        MAX_BACKEND_SLOWDOWN, cores)
    if not browsers or not processes:
        sys.exit('The benchmark tests failed running alone: fix them before measuring.')
    profile = {
        'version': PROFILE_VERSION, 'cores': cores, 'ram_gb': ram_gb,
        'max_processes': max(processes, browsers), 'max_browsers': browsers,
        'measured_on': time.strftime('%Y-%m-%d'),
        'seconds_spent': round(time.monotonic() - started),
        'browser_levels': browser_levels, 'backend_levels': backend_levels,
    }
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(json.dumps(profile, indent=1) + '\n')
    print(f"Up to {profile['max_processes']} processes at once, {browsers} with a browser. "
          f"Saved in {PROFILE_FILE} ({profile['seconds_spent']} s).", flush=True)
    return profile
