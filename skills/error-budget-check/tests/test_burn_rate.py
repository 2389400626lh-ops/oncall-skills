import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "burn_rate.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run(**kw):
    base = {
        "slo_target": 99.9,
        "window_days": 30,
        "consumed_fraction_of_budget": 0.2,
        "windows": [{"label": "72h", "hours": 72, "good": 7196400, "total": 7200000}],
    }
    base.update(kw)
    return mod.burn_rate(base)


class T(unittest.TestCase):
    def test_budget_minutes_999_30d(self):
        self.assertAlmostEqual(run()["budget_minutes_total"], 43.2)

    def test_percent_and_fraction_targets_agree(self):
        self.assertEqual(
            run(slo_target=0.999)["budget_minutes_total"],
            run(slo_target=99.9)["budget_minutes_total"],
        )

    def test_fast_burn_pages(self):
        r = run(windows=[{"label": "1h", "hours": 1, "good": 98500, "total": 100000}])
        self.assertEqual(r["call"], "PAGE_INCIDENT")

    def test_exhausted_budget_freezes(self):
        self.assertEqual(
            run(consumed_fraction_of_budget=1.05)["call"], "FREEZE_FEATURE_DEPLOYS"
        )

    def test_low_budget_still_burning_freezes(self):
        r = run(
            consumed_fraction_of_budget=0.85,
            windows=[{"label": "72h", "hours": 72, "good": 7185600, "total": 7200000}],
        )
        self.assertEqual(r["call"], "FREEZE_FEATURE_DEPLOYS")

    def test_healthy_ships(self):
        r = run(
            windows=[{"label": "72h", "hours": 72, "good": 7199000, "total": 7200000}]
        )
        self.assertEqual(r["call"], "SHIP")

    def test_unknown_remaining_is_caution_not_ship(self):
        r = run(consumed_fraction_of_budget=None)
        self.assertEqual(r["call"], "SHIP_WITH_CAUTION")
        self.assertIsNone(r["budget_remaining_fraction"])

    def test_derived_consumed_from_events(self):
        r = run(
            consumed_fraction_of_budget=None,
            slo_window_events={
                "good": 999000,
                "total": 1000000,
                "projected_total": 1000000,
            },
        )
        self.assertAlmostEqual(r["budget_remaining_fraction"], 0.0, places=3)

    def test_burn_rate_math(self):
        r = run(windows=[{"label": "1h", "hours": 1, "good": 99900, "total": 100000}])
        self.assertAlmostEqual(r["windows"][0]["burn_rate"], 1.0)

    def test_invalid_window_rejected(self):
        with self.assertRaises(ValueError):
            run(windows=[{"label": "1h", "hours": 1, "good": 10, "total": 5}])


if __name__ == "__main__":
    unittest.main()
