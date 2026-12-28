#!/usr/bin/env python3
"""Tests of the decisions behind the parallel test runner (sharding.py, compute_test_shards.py).

Plain unittest, no Odoo and no database:  python3 -m unittest discover -s scripts/testing -p 'test_sharding.py'
"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from compute_test_shards import build_shards
from run_sharded_tests import report, run_with_retries
from sharding import (estimate_seconds, next_to_launch, parse_expression, parse_result,
                      pick_level, profile_is_stale, retry_of, runtime_limits, shard_count,
                      should_parallelize)

BACKEND = ['TestA', 'TestB', 'TestC', 'TestD']
TOURS = ['TestATour', 'TestBTour']
TIMINGS = {'TestA': 30.0, 'TestB': 20.0, 'TestC': 1.0, 'TestD': 1.0, 'TestATour': 40.0, 'TestBTour': 10.0}


def parse(expression):
    return parse_expression(expression, BACKEND, TOURS)


class TestParseExpression(unittest.TestCase):

    def test_positive_list(self):
        selection = parse('/ems:TestA,/ems:TestATour')
        self.assertFalse(selection.catch_all)
        self.assertEqual(selection.selectors, {'TestA': ['/ems:TestA'], 'TestATour': ['/ems:TestATour']})

    def test_methods_of_one_class_stay_together(self):
        selection = parse('/ems:TestA.test_x,/ems:TestA.test_y')
        self.assertEqual(selection.selectors, {'TestA': ['/ems:TestA.test_x', '/ems:TestA.test_y']})

    def test_exclusions_select_everything_else(self):
        for expression in ('-/ems:TestA,-/ems:TestATour', '/ems,-/ems:TestA,-/ems:TestATour'):
            selection = parse(expression)
            self.assertTrue(selection.catch_all)
            self.assertEqual(sorted(selection.selectors), ['TestB', 'TestBTour', 'TestC', 'TestD'])
            self.assertEqual(selection.excluded, {'TestA', 'TestATour'})

    def test_whole_module(self):
        selection = parse('/ems')
        self.assertTrue(selection.catch_all)
        self.assertEqual(sorted(selection.selectors), sorted(BACKEND + TOURS))

    def test_what_is_not_understood_is_left_to_odoo(self):
        for expression in ('*/ems:TestA', 'post_install', '/ems:TestUnknown', '/other:TestA',
                           '/ems:TestA,-/ems:TestA.test_x', '/ems/tests/test_a.py', ''):
            self.assertIsNone(parse(expression), expression)


class TestDecision(unittest.TestCase):

    def test_unknown_class_counts_as_the_median_of_its_kind(self):
        self.assertEqual(estimate_seconds(['TestNew', 'TestNewTour'], TIMINGS, BACKEND + ['TestNew'],
                                          TOURS + ['TestNewTour']), 10.5 + 25.0)

    def test_one_class_is_sequential(self):
        self.assertFalse(should_parallelize(parse('/ems:TestATour'), TIMINGS, BACKEND, TOURS))

    def test_short_list_is_sequential(self):
        self.assertFalse(should_parallelize(parse('/ems:TestC,/ems:TestD'), TIMINGS, BACKEND, TOURS))

    def test_long_list_is_parallel(self):
        self.assertTrue(should_parallelize(parse('/ems:TestA,/ems:TestB'), TIMINGS, BACKEND, TOURS))


class TestBuildShards(unittest.TestCase):

    def test_scoped_list_has_no_empty_nor_catch_all_shard(self):
        shards = build_shards(['TestA'], ['TestATour'], TIMINGS, 4, 4)
        self.assertEqual([(s['name'], s['tags'], s['needs_chrome']) for s in shards],
                         [('backend-1', '/ems:TestA', False), ('tours-1', '/ems:TestATour', True)])

    def test_selectors_replace_the_class_tag(self):
        shards = build_shards(['TestA'], [], TIMINGS, 2, 2, selectors={'TestA': ['/ems:TestA.test_x']})
        self.assertEqual(shards[0]['tags'], '/ems:TestA.test_x')

    def test_catch_all_shard_excludes_tours_listed_and_excluded(self):
        shards = build_shards(['TestB', 'TestC'], ['TestATour'], TIMINGS, 2, 1,
                              catch_all=True, all_tours=TOURS, excluded={'TestA'})
        self.assertEqual(shards[0]['tags'], '/ems:TestB')
        self.assertEqual(shards[1]['tags'],
                         '/ems,-/ems:TestATour,-/ems:TestBTour,-/ems:TestB,-/ems:TestA')


class TestParseResult(unittest.TestCase):
    line = "odoo.tests.result: {} failed, {} error(s) of {} tests when loading database '{}' "

    def test_takes_the_clone_own_line(self):
        log = '\n'.join([self.line.format(1, 0, 4, 'ems_shard_1'),
                          self.line.format(0, 0, 0, 'ems')])
        self.assertEqual(parse_result(log, 'ems_shard_1'), (1, 0, 4))

    def test_no_result_line(self):
        self.assertIsNone(parse_result(self.line.format(0, 0, 3, 'ems_shard_10'), 'ems_shard_1'))


class TestRetryOf(unittest.TestCase):
    shard = {'name': 'backend-1', 'tags': '/ems,-/ems:TestATour', 'needs_chrome': False}

    @staticmethod
    def failure(flavour, description, database='ems_shard_1'):
        return f'2026-01-01 10:00:00,000 1 ERROR {database} odoo.addons.ems.tests.test_x: {flavour}: {description}\n'

    def retried(self, log, result, selectors=None):
        return retry_of(self.shard, log, 'ems_shard_1', result, selectors or {})['tags']

    def test_only_the_failed_classes_run_again(self):
        log = (self.failure('FAIL', 'TestB.test_one') + self.failure('FAIL', 'TestB.test_two')
               + self.failure('ERROR', 'setUpClass (odoo.addons.ems.tests.test_c.TestC)')
               + self.failure('FAIL', "Subtest TestA.test_three (lang='es_ES')")
               + self.failure('FAIL', 'StaffJourney.test_four'))
        self.assertEqual(self.retried(log, (4, 1, 40)),
                         '/ems:StaffJourney,/ems:TestA,/ems:TestB,/ems:TestC')

    def test_keeps_the_methods_that_were_asked_for(self):
        self.assertEqual(self.retried(self.failure('FAIL', 'TestA.test_x'), (1, 0, 1),
                                      {'TestA': ['/ems:TestA.test_x']}), '/ems:TestA.test_x')

    def test_whole_shard_when_a_failure_cannot_be_traced_to_a_class(self):
        one = self.failure('FAIL', 'TestB.test_one')
        for log, result in (('', None),                      # crashed: no result line
                            ('', (0, 0, 40)),                # e.g. a skipped tour
                            (one, (2, 0, 40)),               # more failures than lines
                            (self.failure('ERROR', 'setUpModule (odoo.addons.ems.tests.test_x)'), (0, 1, 1)),
                            (self.failure('FAIL', 'TestB.test_one', 'ems'), (1, 0, 40))):
            self.assertEqual(self.retried(log, result), self.shard['tags'], (log, result))


class TestShardCount(unittest.TestCase):

    def test_bounded_by_slots_classes_and_duration(self):
        self.assertEqual(shard_count(1000, 3, 100), 3)
        self.assertEqual(shard_count(1000, 3, 2), 2)
        self.assertEqual(shard_count(70, 6, 100), 3)
        self.assertEqual(shard_count(61, 6, 100), 3)
        self.assertEqual(shard_count(0, 6, 0), 1)


class TestScheduling(unittest.TestCase):
    browser = {'needs_chrome': True}
    backend = {'needs_chrome': False}

    def test_browser_limit_lets_a_backend_shard_go_first(self):
        self.assertEqual(next_to_launch([self.browser, self.backend], [self.browser], 3, 1), 1)

    def test_process_limit(self):
        self.assertIsNone(next_to_launch([self.backend], [self.backend, self.browser], 2, 2))

    def test_memory_only_lowers_the_limits(self):
        profile = {'max_processes': 6, 'max_browsers': 3}
        self.assertEqual(runtime_limits(profile, 29.0), (6, 3))
        self.assertEqual(runtime_limits(profile, 6.0), (4, 2))
        self.assertEqual(runtime_limits(profile, 0.5), (1, 1))


class TestProfile(unittest.TestCase):
    profile = {'version': 1, 'cores': 6, 'ram_gb': 31, 'max_processes': 6, 'max_browsers': 3}

    def test_stale_only_when_the_hardware_changes(self):
        self.assertFalse(profile_is_stale(self.profile, 6, 31))
        self.assertTrue(profile_is_stale(self.profile, 8, 31))
        self.assertTrue(profile_is_stale(self.profile, 6, 16))
        self.assertTrue(profile_is_stale(None, 6, 31))
        self.assertTrue(profile_is_stale({**self.profile, 'version': 0}, 6, 31))


class TestPickLevel(unittest.TestCase):

    @staticmethod
    def level(copies, seconds, failures=0, free_gb=20.0):
        return {'copies': copies, 'seconds': seconds, 'failures': failures, 'free_gb': free_gb}

    def test_last_level_that_pays(self):
        levels = [self.level(1, 20), self.level(2, 22), self.level(3, 26)]
        self.assertEqual(pick_level(levels, 1.6), 3)

    def test_stops_at_a_failure_a_slowdown_no_gain_or_low_memory(self):
        first = self.level(1, 20)
        second = self.level(2, 22)
        for third in (self.level(3, 26, failures=1), self.level(3, 33), self.level(3, 31),
                      self.level(3, 26, free_gb=1.0)):
            self.assertEqual(pick_level([first, second, third], 1.6), 2, third)

    def test_nothing_usable_when_one_copy_fails(self):
        self.assertEqual(pick_level([self.level(1, 20, failures=1)], 1.6), 0)


class TestRetriesAndReport(unittest.TestCase):

    def test_reports_the_shard_size_and_the_last_outcome(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'shard.log'
            log.write_text(TestRetryOf.failure('FAIL', 'TestB.test_one'))
            asked = []

            def run(queue, max_processes, max_browsers):
                first = not asked
                asked.append((queue[0]['tags'], max_processes))
                return [SimpleNamespace(
                    shard=queue[0], database='ems_shard_1', log_path=log, seconds=10,
                    ok=not first, tests=40 if first else 2, failed=int(first), errors=0,
                    result=(int(first), 0, 40 if first else 2))], 8.0

            shards = [{'name': 'backend-1', 'tags': '/ems:TestA,/ems:TestB', 'needs_chrome': False}]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                attempts = run_with_retries(SimpleNamespace(run=run), shards, 6, 4, {})
                code = report(shards, attempts, 20)
        self.assertEqual(asked, [('/ems:TestA,/ems:TestB', 6), ('/ems:TestB', 6)])
        self.assertEqual(code, 0)
        self.assertIn('backend-1: ok (retry), 40 tests, 0 failed, 0 error(s), 20 s', output.getvalue())
        self.assertIn('PASSED: 40 tests', output.getvalue())


if __name__ == '__main__':
    unittest.main()
