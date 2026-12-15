"""The composite GitHub Action metadata must stay wired to the checker."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACTION = ROOT / "action.yml"


class TestActionMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = ACTION.read_text()

    def test_action_file_exists(self):
        self.assertTrue(ACTION.is_file())

    def test_composite_with_branding(self):
        self.assertIn('using: "composite"', self.text)
        self.assertIn("branding:", self.text)

    def test_inputs_and_outputs_declared(self):
        for name in ("before:", "after:", "diff:", "fail-on:"):
            self.assertIn(name, self.text)
        for name in ("risk-level:", "gate:", "findings-count:"):
            self.assertIn(name, self.text)

    def test_runs_the_real_checker(self):
        script = "skills/change-safety/scripts/risk_check.py"
        self.assertIn(script, self.text)
        self.assertTrue((ROOT / script).is_file())

    def test_inputs_passed_via_env_not_interpolated(self):
        # Direct ${{ inputs.* }} interpolation into run: is a script
        # injection vector; inputs must flow through env:.
        run_block = self.text.split("run: |", 1)[1]
        self.assertNotIn("${{ inputs.", run_block)


if __name__ == "__main__":
    unittest.main()
