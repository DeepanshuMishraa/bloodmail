"""Resource budgets use whole-process bytes and one logical CPU core."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from measure import budget_violations


class BudgetTests(unittest.TestCase):
    def test_peak_checks_include_transient_resident_pages_and_cpu(self):
        row = dict(rss_bytes=4_000_000, high_water_bytes=8_000_000, peak_1s_percent=3)
        report = {"phases": {"typing": row}}
        self.assertEqual(budget_violations(report), [])
        for field, excess in (("rss_bytes", 1), ("high_water_bytes", 1), ("peak_1s_percent", .001)):
            row[field] += excess
            self.assertEqual(len(budget_violations(report)), 1, field)
            row[field] -= excess

    def test_idle_growth_is_reported_even_when_totals_are_below_budget(self):
        row = dict(rss_bytes=3_000_000, high_water_bytes=4_000_000, peak_1s_percent=0,
                   one_core_percent=0, rss_delta_bytes=0)
        report = {"phases": {"inbox_idle": row}}
        self.assertEqual(budget_violations(report), [])
        row.update(rss_delta_bytes=4096, one_core_percent=.1)
        self.assertEqual(len(budget_violations(report)), 2)

    def test_sync_cpu_and_rss_are_independent_of_helper_processes(self):
        report = dict(phases={"contacts": dict(rss_bytes=3_000_000, high_water_bytes=6_000_000)},
                      activity=dict(peak_1s_percent=2.1), keyring_helper_peak_bytes=10_000_000)
        self.assertEqual(budget_violations(report), [])
        report["activity"]["peak_1s_percent"] = 4
        report["phases"]["contacts"]["high_water_bytes"] = 10_000_000
        self.assertEqual(len(budget_violations(report)), 2)
