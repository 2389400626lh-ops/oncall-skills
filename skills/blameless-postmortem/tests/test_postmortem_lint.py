import importlib.util
import pathlib
import subprocess
import sys
import unittest

SCRIPT = (
    pathlib.Path(__file__).resolve().parent.parent / "scripts" / "postmortem_lint.py"
)
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

GOOD = (
    pathlib.Path(__file__)
    .resolve()
    .parent.parent.joinpath("examples", "postmortem.md")
    .read_text()
)


class T(unittest.TestCase):
    def test_example_passes(self):
        r = mod.lint(GOOD)
        self.assertTrue(r["pass"], r["findings"])

    def test_missing_section_errors(self):
        r = mod.lint(GOOD.replace("## Timeline", "## Sequence"))
        self.assertFalse(r["pass"])
        self.assertIn("missing_timeline", {f["code"] for f in r["findings"]})

    def test_action_without_owner_errors(self):
        r = mod.lint(GOOD.replace("owner: @platform, ", ""))
        self.assertIn("action_no_owner", {f["code"] for f in r["findings"]})

    def test_action_without_date_errors(self):
        r = mod.lint(GOOD.replace(", due 2026-03-27", ""))
        self.assertIn("action_no_date", {f["code"] for f in r["findings"]})

    def test_human_error_root_cause_errors(self):
        r = mod.lint(
            GOOD.replace(
                "The timeout was lowered", "Human error: the timeout was lowered"
            )
        )
        self.assertIn("human_error_root_cause", {f["code"] for f in r["findings"]})

    def test_blame_word_warns(self):
        r = mod.lint(GOOD + "\nThe on-call was careless.\n")
        self.assertIn("blame_language", {f["code"] for f in r["findings"]})

    def test_impact_without_numbers_errors(self):
        bad = GOOD.replace(
            "~30% of checkout requests failed for 38 minutes; roughly 12,000 failed\ncheckouts.",
            "Checkout was badly affected for a while.",
        )
        self.assertIn(
            "impact_no_numbers", {f["code"] for f in mod.lint(bad)["findings"]}
        )

    def test_too_many_actions_warns(self):
        extra = "".join(
            f"- Item {i} — owner: @x, due 2026-05-0{i}\n" for i in range(1, 5)
        )
        r = mod.lint(GOOD + extra)
        self.assertIn("too_many_action_items", {f["code"] for f in r["findings"]})

    def test_placeholder_warns(self):
        r = mod.lint(GOOD + "\nTODO: fill in\n")
        self.assertIn("placeholder", {f["code"] for f in r["findings"]})

    def test_cli_exit_codes(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPT)], input=GOOD, capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 0)
        p = subprocess.run(
            [sys.executable, str(SCRIPT)], input="# x\n", capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
