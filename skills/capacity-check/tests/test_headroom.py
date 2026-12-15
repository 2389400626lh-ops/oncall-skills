import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "headroom.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run(**kw):
    base = {
        "resource": "db pool",
        "peak_util_pct": 50,
        "saturation_pct": 85,
        "growth_pct_points_per_week": 1.0,
        "lead_time_days": 14,
    }
    base.update(kw)
    return mod.headroom(base)


class T(unittest.TestCase):
    def test_safe(self):
        self.assertEqual(run()["verdict"], "SAFE")

    def test_projected_over_saturation_at_risk(self):
        self.assertEqual(run(projected_load_multiplier=2.0)["verdict"], "AT_RISK")

    def test_saturation_before_lead_time_at_risk(self):
        r = run(peak_util_pct=80, growth_pct_points_per_week=7, lead_time_days=30)
        self.assertEqual(r["verdict"], "AT_RISK")

    def test_tight_near_saturation(self):
        self.assertEqual(run(peak_util_pct=78)["verdict"], "TIGHT")

    def test_days_to_saturation_linear(self):
        r = run(peak_util_pct=50, growth_pct_points_per_week=7)
        self.assertAlmostEqual(r["days_to_saturation"], 35.0)

    def test_exponential_growth(self):
        r = run(
            peak_util_pct=42.5,
            growth_pct_points_per_week=None,
            growth_relative_pct_per_week=100,
        )
        self.assertAlmostEqual(r["days_to_saturation"], 7.0)

    def test_already_saturated(self):
        self.assertEqual(run(peak_util_pct=90)["days_to_saturation"], 0.0)

    def test_max_multiplier(self):
        self.assertAlmostEqual(
            run(peak_util_pct=42.5)["max_load_multiplier_before_saturation"], 2.0
        )

    def test_missing_growth_is_finding(self):
        r = run(growth_pct_points_per_week=None)
        self.assertIsNone(r["days_to_saturation"])
        self.assertTrue(r["findings"])

    def test_invalid_util_rejected(self):
        with self.assertRaises(ValueError):
            run(peak_util_pct=140)


if __name__ == "__main__":
    unittest.main()
