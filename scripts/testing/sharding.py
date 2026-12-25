"""The decisions of the local parallel test runner, with no side effects (test_sharding.py):
what a --test-tags expression selects, whether it is worth running in parallel, how many
processes fit and what a benchmark of the machine says. run_sharded_tests.py runs them and
benchmark_machine.py measures.
"""
import math
import re
import statistics
from collections import namedtuple

# Below this estimated sequential time the clones and the extra Odoo start-ups (about 10 s per
# process) eat most of what running in parallel would save.
MIN_PARALLEL_SECONDS = 45

# A shard shorter than this costs more in start-up than it evens out.
MIN_SHARD_SECONDS = 30

# Bump when the benchmark changes what it measures, so every machine measures again.
PROFILE_VERSION = 1

# What each extra process needs, and what must stay free for everything else.
GB_PER_PROCESS = 1
GB_PER_BROWSER = 2
FREE_GB = 2

# A level of the benchmark must add at least this much throughput over the best one so far.
MIN_GAIN = 1.10

Selection = namedtuple('Selection', 'selectors catch_all excluded')

SELECTOR = re.compile(r'^(-?)/ems(?::(\w+)(\.\w+)?)?$')


def parse_expression(expression, backend, tours):
    """What the --test-tags expression selects: {class: [its tags]}, or None when it uses
    anything but '/ems', '/ems:Class', '/ems:Class.method' and '-/ems:Class' (it is then left to
    Odoo, in one process)."""
    known = set(backend) | set(tours)
    selected, excluded, everything = {}, set(), False
    for item in filter(None, (part.strip() for part in expression.split(','))):
        match = SELECTOR.match(item)
        if not match:
            return None
        negative, cls, method = match.groups()
        if (cls and cls not in known) or (negative and (method or not cls)):
            return None
        if negative:
            excluded.add(cls)
        elif cls:
            selected.setdefault(cls, []).append(item)
        else:
            everything = True
    if everything or (excluded and not selected):
        if selected:
            return None
        rest = {cls: [f'/ems:{cls}'] for cls in sorted(known - excluded)}
        return Selection(rest, True, excluded)
    if excluded or not selected:
        return None
    return Selection(selected, False, set())


def estimate_seconds(classes, timings, backend, tours):
    """Sequential duration of the classes; one never measured counts as the median of its kind."""
    total = 0.0
    for kind in (backend, tours):
        known = [timings[cls] for cls in kind if cls in timings]
        default = statistics.median(known) if known else 1.0
        total += sum(timings.get(cls, default) for cls in set(classes) & set(kind))
    return total


def should_parallelize(selection, timings, backend, tours):
    return (len(selection.selectors) > 1
            and estimate_seconds(selection.selectors, timings, backend, tours) >= MIN_PARALLEL_SECONDS)


def shard_count(seconds, slots, classes):
    """Shards of one kind: one per slot (each extra one pays its own Odoo start-up), never more
    than there are classes nor so many that each is shorter than MIN_SHARD_SECONDS."""
    return max(1, min(slots, classes, math.ceil(seconds / MIN_SHARD_SECONDS)))


def parse_result(log, database):
    """(failed, errors, tests) from the database's own result line of an Odoo test log, or None
    when it never got that far. A process may report other databases too."""
    results = re.findall(r'odoo\.tests\.result: (\d+) failed, (\d+) error\(s\) of (\d+) tests '
                         rf"when loading database '{database}'", log)
    return tuple(map(int, results[-1])) if results else None


def retry_of(shard, log, database, result, selectors):
    """The shard to run again after it failed: only its failed classes, as long as every
    failure of the result line can be traced to one; the whole shard otherwise (a crash, a
    module-level error, a skipped tour)."""
    failures = result[0] + result[1] if result else 0
    # 'TestX.test_y' or 'setUpClass (odoo.addons.ems.tests.test_x.TestX)'; a setUpModule names no
    # class and does not match.
    classes = re.findall(rf' ERROR {database} \S+: (?:FAIL|ERROR): (?:Subtest )?'
                         r'(?:(?:setUpClass|tearDownClass) \([\w.]*\.)?(\w+)(?=[.)])', log)
    if not failures or len(classes) < failures:
        return shard
    tags = ','.join(tag for cls in sorted(set(classes))
                    for tag in selectors.get(cls, [f'/ems:{cls}']))
    return {**shard, 'tags': tags}


def runtime_limits(profile, available_gb):
    """(processes, browsers) for this run: the machine's profile, lowered (never raised) when
    less memory is free right now."""
    spare = available_gb - FREE_GB
    return (max(1, min(profile['max_processes'], int(spare // GB_PER_PROCESS))),
            max(1, min(profile['max_browsers'], int(spare // GB_PER_BROWSER))))


def next_to_launch(queue, running, max_processes, max_browsers):
    """Index in queue of the first shard that can start beside the running ones, or None."""
    if len(running) >= max_processes:
        return None
    browsers = sum(1 for shard in running if shard['needs_chrome'])
    for index, shard in enumerate(queue):
        if not shard['needs_chrome'] or browsers < max_browsers:
            return index
    return None


def profile_is_stale(profile, cores, ram_gb):
    return (not profile or profile.get('version') != PROFILE_VERSION
            or profile.get('cores') != cores or profile.get('ram_gb') != ram_gb)


def pick_level(levels, max_slowdown):
    """How many simultaneous copies pay off, from the benchmark's levels (1, 2, 3... copies of
    the same run): the last one with no failure, each copy at most max_slowdown times slower
    than alone, some memory still free and enough throughput gained. 0 when one copy fails."""
    best, best_throughput = 0, 0.0
    for level in levels:
        throughput = level['copies'] / level['seconds']
        if (level['failures'] or level['seconds'] > levels[0]['seconds'] * max_slowdown
                or level['free_gb'] < FREE_GB or throughput < best_throughput * MIN_GAIN):
            break
        best, best_throughput = level['copies'], throughput
    return best
