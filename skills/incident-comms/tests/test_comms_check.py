import importlib.util
import json
import pathlib
import subprocess
import sys
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "comms_check.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

BASE = {
    "impact": "checkout failing for ~30% of requests",
    "status": "mitigating",
    "audience": "users",
    "severity": "sev1",
    "known": ["errors stepped 14:07"],
    "unknown": ["retry amplification"],
    "workaround": "none known",
    "declared_at": "2026-03-04T14:15:00Z",
    "last_update_at": "2026-03-04T14:30:00Z",
    "now": "2026-03-04T14:52:00Z",
    "next_update_at": "2026-03-04T15:00:00Z",
    "text": "Next update at 15:00 UTC.",
}


def variant(**kw):
    import copy

    a = copy.deepcopy(BASE)
    a.update(kw)
    return a


class T(unittest.TestCase):
    def test_good_update_ready(self):
        self.assertTrue(mod.check(variant())["ready"])

    def test_missing_next_update_blocks(self):
        r = mod.check(variant(next_update_at=None))
        self.assertFalse(r["ready"])
        self.assertIn("no_next_update", {f["code"] for f in r["findings"]})

    def test_resolved_needs_no_next_update(self):
        self.assertTrue(
            mod.check(variant(status="resolved", next_update_at=None))["ready"]
        )

    def test_eta_promise_blocks(self):
        r = mod.check(variant(text="This will be fixed by 16:00."))
        self.assertIn("eta_promised", {f["code"] for f in r["findings"]})

    def test_cause_claim_blocked_for_users_allowed_for_responders(self):
        text = "Errors were caused by the deploy."
        self.assertIn(
            "unproven_cause",
            {f["code"] for f in mod.check(variant(text=text))["findings"]},
        )
        self.assertNotIn(
            "unproven_cause",
            {
                f["code"]
                for f in mod.check(variant(text=text, audience="responders"))[
                    "findings"
                ]
            },
        )

    def test_cadence_overdue(self):
        r = mod.check(
            variant(now="2026-03-04T15:20:00Z", next_update_at="2026-03-04T15:30:00Z")
        )
        self.assertIn("cadence_overdue", {f["code"] for f in r["findings"]})
        self.assertAlmostEqual(r["overdue_by_min"], 20.0)

    def test_first_update_late(self):
        r = mod.check(
            variant(
                last_update_at=None,
                now="2026-03-04T14:45:00Z",
                next_update_at="2026-03-04T15:00:00Z",
            )
        )
        self.assertIn("first_update_late", {f["code"] for f in r["findings"]})

    def test_no_impact_without_facts_warns(self):
        r = mod.check(variant(impact="no user impact", known=[]))
        self.assertIn("no_impact_unproven", {f["code"] for f in r["findings"]})

    def test_bad_status_blocks(self):
        self.assertFalse(mod.check(variant(status="working on it"))["ready"])

    def test_cli_exit_codes(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(BASE),
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
