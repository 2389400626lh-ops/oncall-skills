import importlib.util
import json
import pathlib
import subprocess
import sys
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "triage_check.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

BASE = {
    "name": "A",
    "severity": "warning",
    "firing_duration_min": 30,
    "labels": {"service": "s", "team": "t", "runbook": "https://x"},
    "annotations": {"summary": "s"},
    "user_facing": False,
    "scope": {"affected": 1, "total": 10},
    "trend": "flat",
    "history": {"fires_7d": 1, "self_resolved_7d": 0},
}


def variant(**kw):
    import copy

    a = copy.deepcopy(BASE)
    a.update(kw)
    return a


class T(unittest.TestCase):
    def test_critical_user_facing_pages(self):
        self.assertEqual(
            mod.triage(variant(severity="critical", user_facing=True))["verdict"],
            "PAGE",
        )

    def test_flapping_is_noise(self):
        r = mod.triage(variant(history={"fires_7d": 5, "self_resolved_7d": 5}))
        self.assertEqual(r["verdict"], "NOISE")
        self.assertTrue(r["flapping"])

    def test_flapping_but_user_facing_still_pages(self):
        r = mod.triage(
            variant(
                severity="critical",
                user_facing=True,
                history={"fires_7d": 5, "self_resolved_7d": 5},
            )
        )
        self.assertEqual(r["verdict"], "PAGE")

    def test_missing_runbook_and_owner_are_findings(self):
        r = mod.triage(variant(labels={"service": "s"}))
        codes = {f["code"] for f in r["findings"]}
        self.assertIn("no_runbook", codes)
        self.assertIn("no_owner", codes)

    def test_unknown_impact_blocks_page_decision(self):
        r = mod.triage(variant(severity="critical", user_facing=None))
        self.assertEqual(r["verdict"], "WATCH")
        self.assertIn("impact_unknown", {f["code"] for f in r["findings"]})

    def test_majority_scope_pages_despite_warning_label(self):
        r = mod.triage(variant(user_facing=True, scope={"affected": 9, "total": 10}))
        self.assertEqual(r["verdict"], "PAGE")

    def test_step_trend_hands_off_to_correlation(self):
        r = mod.triage(variant(trend="step"))
        self.assertTrue(any("deploy-correlation" in x for x in r["reasons"]))

    def test_missing_name_rejected(self):
        with self.assertRaises(ValueError):
            mod.triage({})

    def test_cli_json_out(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(BASE),
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0)
        json.loads(p.stdout)

    def test_cli_bad_input_exit_2(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPT)], input="nope", capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
