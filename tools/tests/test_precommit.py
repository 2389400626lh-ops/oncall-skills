"""Tests for the pre-commit hook entry point (tools/precommit_change_safety.py)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "tools" / "precommit_change_safety.py"

MANIFEST = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: payments
  namespace: prod
spec:
  replicas: {replicas}
  selector:
    matchLabels:
      app: payments
  template:
    metadata:
      labels:
        app: payments
    spec:
      containers:
        - name: payments
          image: payments:1.4.2
"""


def git(repo, *args):
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        },
    )


class TestPrecommitHook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        (self.repo / "deploy.yaml").write_text(MANIFEST.format(replicas=6))
        git(self.repo, "add", "deploy.yaml")
        git(self.repo, "commit", "-qm", "initial")

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, *args):
        return subprocess.run(
            [sys.executable, str(HOOK), *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def stage(self, replicas):
        (self.repo / "deploy.yaml").write_text(MANIFEST.format(replicas=replicas))
        git(self.repo, "add", "deploy.yaml")

    def test_dangerous_staged_change_fails_gate(self):
        self.stage(0)
        result = self.run_hook("deploy.yaml")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("replicas-to-zero", result.stdout)
        self.assertIn("risk_level=critical", result.stdout)

    def test_safe_staged_change_passes(self):
        self.stage(7)
        result = self.run_hook("deploy.yaml")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_no_changes_passes(self):
        result = self.run_hook()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no changes", result.stdout)

    def test_unstaged_change_checked_when_nothing_staged(self):
        (self.repo / "deploy.yaml").write_text(MANIFEST.format(replicas=0))
        result = self.run_hook("deploy.yaml")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_json_flag_emits_full_report(self):
        self.stage(0)
        result = self.run_hook("--json", "deploy.yaml")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('"risk_level": "critical"', result.stdout)

    def test_hooks_metadata_points_at_executable(self):
        text = (ROOT / ".pre-commit-hooks.yaml").read_text()
        self.assertIn("id: change-safety", text)
        self.assertIn("entry: tools/precommit_change_safety.py", text)
        self.assertIn("language: script", text)
        self.assertTrue(os.access(HOOK, os.X_OK), "hook script must be executable")


if __name__ == "__main__":
    unittest.main()
