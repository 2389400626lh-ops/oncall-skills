import importlib.util
import pathlib
import unittest

SCRIPT = (
    pathlib.Path(__file__).resolve().parent.parent / "scripts" / "rollback_decision.py"
)
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

BASE = {
    "correlation": "likely",
    "slo_breaching": True,
    "previous_known_good": True,
    "rollback_path_tested": True,
    "forward_only_migration": False,
    "rollback_eta_min": 10,
    "fix_forward": {"written": False, "eta_min": None, "pipeline_healthy": True},
}


def variant(**kw):
    import copy

    a = copy.deepcopy(BASE)
    a.update(kw)
    return a


class T(unittest.TestCase):
    def test_breaching_likely_rolls_back(self):
        self.assertEqual(mod.decide(variant())["call"], "ROLL_BACK")

    def test_coincidence_holds(self):
        self.assertEqual(mod.decide(variant(correlation="coincidence"))["call"], "HOLD")

    def test_security_exposure_rolls_back_even_if_possible(self):
        r = mod.decide(
            variant(correlation="possible", slo_breaching=False, security_exposure=True)
        )
        self.assertEqual(r["call"], "ROLL_BACK")

    def test_forward_only_migration_escalates(self):
        r = mod.decide(variant(forward_only_migration=True, data_corruption_risk=True))
        self.assertEqual(r["call"], "ESCALATE")

    def test_escalate_reason_names_the_actual_trigger(self):
        # SLO breach only, no hard trigger: reason must not claim one.
        r = mod.decide(variant(forward_only_migration=True))
        self.assertEqual(r["call"], "ESCALATE")
        self.assertTrue(r["reason"].startswith("SLO breaching"), r["reason"])

    def test_roll_forward_when_fix_ready_and_not_breaching(self):
        r = mod.decide(
            variant(
                slo_breaching=False,
                fix_forward={"written": True, "eta_min": 5, "pipeline_healthy": True},
            )
        )
        self.assertEqual(r["call"], "ROLL_FORWARD")

    def test_unwritten_fix_never_rolls_forward(self):
        r = mod.decide(
            variant(
                slo_breaching=False,
                fix_forward={"written": False, "eta_min": 1, "pipeline_healthy": True},
            )
        )
        self.assertNotEqual(r["call"], "ROLL_FORWARD")

    def test_slower_fix_does_not_roll_forward(self):
        r = mod.decide(
            variant(
                slo_breaching=False,
                fix_forward={"written": True, "eta_min": 30, "pipeline_healthy": True},
            )
        )
        self.assertNotEqual(r["call"], "ROLL_FORWARD")

    def test_untested_path_is_a_named_risk(self):
        r = mod.decide(variant(rollback_path_tested=None))
        self.assertTrue(any("untested" in x for x in r["risks"]))

    def test_trace_covers_every_rule(self):
        r = mod.decide(variant())
        self.assertGreaterEqual(len(r["trace"]), 7)

    def test_bad_correlation_rejected(self):
        with self.assertRaises(ValueError):
            mod.decide(variant(correlation="maybe"))


if __name__ == "__main__":
    unittest.main()
