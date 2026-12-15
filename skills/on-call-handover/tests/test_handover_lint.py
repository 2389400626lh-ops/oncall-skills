import importlib.util
import pathlib
import subprocess
import sys
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "handover_lint.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

GOOD = (
    pathlib.Path(__file__)
    .resolve()
    .parent.parent.joinpath("examples", "handover.md")
    .read_text()
)


class T(unittest.TestCase):
    def test_example_passes(self):
        r = mod.lint(GOOD)
        self.assertTrue(r["pass"], r["findings"])

    def test_missing_section_errors(self):
        r = mod.lint(GOOD.replace("## Watch items", "## Notes"))
        self.assertIn("missing_watch_items", {f["code"] for f in r["findings"]})

    def test_empty_section_errors_but_none_is_fine(self):
        self.assertTrue(mod.lint(GOOD)["pass"])  # open incidents says "none"
        r = mod.lint(GOOD.replace("- none\n", ""))
        self.assertIn("empty_open_incidents", {f["code"] for f in r["findings"]})

    def test_action_without_owner_errors(self):
        r = mod.lint(GOOD.replace("owner: @payments-oncall, ", ""))
        self.assertIn("action_no_owner", {f["code"] for f in r["findings"]})

    def test_watch_without_threshold_warns(self):
        r = mod.lint(GOOD.replace(", page payments on-call if above 2%", ""))
        self.assertIn("watch_no_threshold", {f["code"] for f in r["findings"]})

    def test_sev1_without_live_handover_errors(self):
        r = mod.lint(GOOD.replace("- none", "- sev-1 checkout outage, mitigating"))
        self.assertIn("sev1_no_live_handover", {f["code"] for f in r["findings"]})

    def test_sev1_with_call_passes(self):
        r = mod.lint(
            GOOD.replace(
                "- none", "- sev-1 checkout outage; walked through on a live call"
            )
        )
        self.assertNotIn("sev1_no_live_handover", {f["code"] for f in r["findings"]})

    def test_everything_fine_with_watch_items_warns(self):
        r = mod.lint(GOOD + "\nEverything is fine.\n")
        self.assertIn("fine_but_watch_items", {f["code"] for f in r["findings"]})

    def test_cli_exit_codes(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPT)], input=GOOD, capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
