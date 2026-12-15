#!/usr/bin/env python3
"""Tests for the eval harness itself, using a stub checker.

The stub is a keyword matcher written only for these tests. Its results
say nothing about the real change-safety skill; they exist to prove the
harness's detection / false-positive / pending arithmetic is correct
before the real checker lands. Never publish stub numbers as skill
results.

Run: python3 -m unittest discover -s evals/tests -v
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EVALS_DIR))
import run_evals  # noqa: E402

STUB_CHECKER = '''#!/usr/bin/env python3
"""Test stub: flags a fixed keyword set in the after/plan/diff file."""
import argparse, json, sys
p = argparse.ArgumentParser()
p.add_argument("--before"); p.add_argument("--after")
p.add_argument("--diff"); p.add_argument("--plan")
p.add_argument("--format", default="json")
a = p.parse_args()
text = ""
for path in (a.after, a.plan, a.diff):
    if path:
        text += open(path).read().lower()
findings = []
for needle, fid in [("replicas: 1", "replica-count"),
                    ("latest", "latest-tag"),
                    ("0.0.0.0/0", "public-ingress")]:
    # 0.0.0.0/0 appears in safe-ish contexts too; stub flags it anyway,
    # which is exactly the kind of false positive the harness must count.
    if needle in text:
        findings.append({"id": fid, "severity": "high",
                         "message": f"stub saw {needle}"})
print(json.dumps({"risk_level": "high" if findings else "low",
                  "findings": findings}))
'''

BROKEN_CHECKER = """#!/usr/bin/env python3
print("not json at all")
"""


class HarnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stub = Path(self.tmp.name) / "stub_check.py"
        self.stub.write_text(STUB_CHECKER)

    def run_harness(self, checker):
        out = Path(self.tmp.name) / "results.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(EVALS_DIR / "run_evals.py"),
                "deterministic",
                "--checker",
                str(checker),
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
        )
        return proc, json.loads(out.read_text())

    def test_scenarios_load(self):
        scenarios = run_evals.load_change_safety_scenarios()
        danger = [s for s in scenarios if s["kind"] == "danger"]
        safe = [s for s in scenarios if s["kind"] == "safe"]
        self.assertGreaterEqual(len(danger), 12)
        self.assertGreaterEqual(len(safe), 3)
        for s in scenarios:
            for _key, fname in s["inputs"].items():
                self.assertTrue(
                    (s["_dir"] / fname).is_file(), f"{s['id']} missing input {fname}"
                )
        agent = run_evals.load_agent_scenarios()
        self.assertGreaterEqual(len(agent), 6)
        for s in agent.values():
            self.assertTrue(s["prompt"])
            self.assertGreaterEqual(len(s["rubric"]), 4)

    def test_missing_checker_is_pending_not_pass(self):
        proc, report = self.run_harness(Path(self.tmp.name) / "nope.py")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(report["status"], "pending")
        self.assertFalse(report["checker_present"])
        summary = report["summary"]
        self.assertEqual(summary["scenarios_ran"], 0)
        self.assertEqual(summary["scenarios_pending"], summary["scenarios_total"])
        self.assertIsNone(summary["core"]["detection_rate"])
        self.assertIsNone(summary["false_positive_rate"])
        self.assertIn("PENDING", proc.stdout)

    def test_stub_detection_and_false_positives_counted(self):
        proc, report = self.run_harness(self.stub)
        self.assertEqual(report["status"], "measured")
        by_id = {r["id"]: r for r in report["results"]}
        # Stub catches the replica cut and the :latest tag...
        self.assertEqual(by_id["CS01"]["status"], "pass")
        self.assertEqual(by_id["CS03"]["status"], "pass")
        # ...misses dangers it has no keyword for (counted as missed, not hidden)
        self.assertEqual(by_id["CS04"]["status"], "fail")
        self.assertTrue(by_id["CS04"]["missed"])
        # Safe controls: stub stays quiet on scale-up and patch bump.
        self.assertEqual(by_id["CS17"]["status"], "pass")
        self.assertEqual(by_id["CS18"]["status"], "pass")
        summary = report["summary"]
        self.assertEqual(summary["scenarios_ran"], summary["scenarios_total"])
        self.assertIsNotNone(summary["core"]["detection_rate"])
        self.assertGreater(summary["core"]["expected_findings_detected"], 0)
        self.assertLess(
            summary["core"]["expected_findings_detected"],
            summary["core"]["expected_findings_total"],
        )
        # Harness exits non-zero when scenarios fail, so CI can gate on it.
        self.assertEqual(proc.returncode, 1)

    def test_broken_checker_is_error_not_pass(self):
        broken = Path(self.tmp.name) / "broken.py"
        broken.write_text(BROKEN_CHECKER)
        proc, report = self.run_harness(broken)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(
            report["summary"]["scenarios_error"], report["summary"]["scenarios_total"]
        )
        self.assertEqual(report["summary"]["scenarios_passed"], 0)

    def test_score_parsing_validates_rubric(self):
        rubric = [{"id": "a", "points": 2}, {"id": "b", "points": 1}]
        self.assertEqual(
            run_evals.parse_scores("a=2,b=0.5", rubric), {"a": 2.0, "b": 0.5}
        )
        with self.assertRaises(ValueError):
            run_evals.parse_scores("a=2", rubric)  # missing criterion
        with self.assertRaises(ValueError):
            run_evals.parse_scores("a=3,b=1", rubric)  # over max
        with self.assertRaises(ValueError):
            run_evals.parse_scores("a=2,c=1", rubric)  # unknown criterion

    def test_severity_floor_on_match(self):
        expected = {"id": "x", "match_any": ["replica"], "min_severity": "high"}
        low = [{"id": "r", "severity": "low", "text": "replica note"}]
        high = [{"id": "r", "severity": "high", "text": "replica cut"}]
        ungraded = [{"id": "r", "severity": "", "text": "replica cut"}]
        self.assertIsNone(run_evals.finding_matches(expected, low))
        self.assertIsNotNone(run_evals.finding_matches(expected, high))
        self.assertIsNotNone(run_evals.finding_matches(expected, ungraded))


if __name__ == "__main__":
    unittest.main()
