"""Tests for tools/validate_oncall.py. Run: python3 -m unittest discover tools/tests"""

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))

from validate_oncall import validate  # noqa: E402

TODAY = date(2026, 12, 14)

VALID = """---
service: widget-api
owner: widget-team
last_reviewed: 2026-12-01
spec_version: "0.1"
---

# ONCALL — widget-api

## Service

Serves widgets. If down, the widget page is blank.

## SLOs

| Indicator | Target | Window |
|---|---|---|
| Availability | 99.9% | 30 days |

## Dashboards

- [Overview](https://grafana.acme.internal/d/widgets)

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| WidgetErrors | errors spiking | page |

## Runbooks

- [Errors spiking](https://runbooks.acme.internal/widgets/errors)

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| Postgres | data-team | writes fail |

## Rollback

Redeploy the previous release from the pipeline; takes 5 minutes.

## Escalation

- On-call: [widget rotation](https://paging.acme.internal/rotations/widget)
- No ack in 15 minutes: page the secondary.

## Known failure modes

- Cache stampede after deploy: watch Redis CPU first.
"""


def codes(issues):
    return [i["code"] for i in issues]


class TestExamples(unittest.TestCase):
    def test_sample_service_is_valid_and_clean(self):
        text = (REPO_DIR / "examples/sample-service/ONCALL.md").read_text()
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["last_reviewed"], "2026-12-01")

    def test_worker_service_is_valid_and_clean(self):
        text = (REPO_DIR / "examples/worker-service/ONCALL.md").read_text()
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["last_reviewed"], "2026-12-01")
        self.assertIn("Known failure modes", result["sections_present"])

    def test_minimal_is_valid(self):
        text = (REPO_DIR / "examples/minimal/ONCALL.md").read_text()
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        # Minimal omits Known failure modes: exactly one warning.
        self.assertEqual(codes(result["warnings"]), ["missing_recommended_section"])


class TestValidBaseline(unittest.TestCase):
    def test_baseline_valid_no_warnings(self):
        result = validate(VALID, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["warnings"], [])
        for section in (
            "Service",
            "SLOs",
            "Dashboards",
            "Alerts",
            "Runbooks",
            "Dependencies",
            "Rollback",
            "Escalation",
            "Known failure modes",
        ):
            self.assertIn(section, result["sections_present"])

    def test_alias_headings_accepted(self):
        text = VALID.replace("## SLOs", "## Service level objectives").replace(
            "## Escalation", "## Owners and escalation"
        )
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])

    def test_relative_and_anchor_links_ok(self):
        text = VALID.replace(
            "https://runbooks.acme.internal/widgets/errors", "docs/runbooks/errors.md"
        )
        text += "\nSee [rollback](#rollback) and [spec](ONCALL.md).\n"
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])

    def test_headings_inside_code_fences_ignored(self):
        text = VALID + "\n```\n## Not a real section\nTODO in a code sample\n```\n"
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertNotIn("Not a real section", result["sections_present"])


class TestBrokenVariants(unittest.TestCase):
    def test_missing_rollback_is_error(self):
        text = VALID.replace(
            "## Rollback\n\nRedeploy the previous release "
            "from the pipeline; takes 5 minutes.\n",
            "",
        )
        result = validate(text, today=TODAY)
        self.assertFalse(result["valid"])
        self.assertIn("missing_section", codes(result["errors"]))
        self.assertTrue(any("Rollback" in e["message"] for e in result["errors"]))

    def test_missing_escalation_is_error(self):
        start = VALID.index("## Escalation")
        end = VALID.index("## Known failure modes")
        result = validate(VALID[:start] + VALID[end:], today=TODAY)
        self.assertFalse(result["valid"])
        self.assertTrue(any("Escalation" in e["message"] for e in result["errors"]))

    def test_empty_required_section_is_error(self):
        text = VALID.replace(
            "Redeploy the previous release from the pipeline; takes 5 minutes.\n", ""
        )
        result = validate(text, today=TODAY)
        self.assertFalse(result["valid"])
        self.assertIn("empty_section", codes(result["errors"]))

    def test_missing_title_is_error(self):
        result = validate(VALID.replace("# ONCALL — widget-api\n", ""), today=TODAY)
        self.assertFalse(result["valid"])
        self.assertIn("missing_title", codes(result["errors"]))

    def test_todo_placeholder_is_error_with_line(self):
        text = VALID.replace("Serves widgets.", "TODO: describe the service.")
        result = validate(text, today=TODAY)
        self.assertFalse(result["valid"])
        placeholders = [e for e in result["errors"] if e["code"] == "placeholder"]
        self.assertEqual(len(placeholders), 1)
        self.assertIsInstance(placeholders[0]["line"], int)

    def test_angle_bracket_placeholder_is_error(self):
        text = VALID.replace("widget-api\n\n## Service", "<service-name>\n\n## Service")
        result = validate(text, today=TODAY)
        self.assertFalse(result["valid"])
        self.assertIn("placeholder", codes(result["errors"]))

    def test_malformed_links_are_errors(self):
        for bad in (
            "[Overview]()",
            "[Overview](https://grafana.acme.internal/d/my dashboard)",
            "[Overview](grafana.acme.internal/d/widgets)",
            "[Overview](https:/grafana.acme.internal/d/widgets)",
            "[Overview](https://grafana.acme.internal/d/widgets",
        ):
            text = VALID.replace(
                "[Overview](https://grafana.acme.internal/d/widgets)", bad
            )
            result = validate(text, today=TODAY)
            self.assertFalse(result["valid"], bad)
            self.assertIn("malformed_link", codes(result["errors"]), bad)

    def test_stale_last_reviewed_is_warning_not_error(self):
        text = VALID.replace("2026-12-01", "2025-01-01")
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIn("stale_last_reviewed", codes(result["warnings"]))

    def test_exactly_180_days_is_not_stale(self):
        text = VALID.replace("2026-12-01", "2026-06-17")  # 180 days before TODAY
        result = validate(text, today=TODAY)
        self.assertNotIn("stale_last_reviewed", codes(result["warnings"]))
        text = VALID.replace("2026-12-01", "2026-06-16")  # 181 days
        result = validate(text, today=TODAY)
        self.assertIn("stale_last_reviewed", codes(result["warnings"]))

    def test_missing_last_reviewed_warns(self):
        text = VALID.replace("last_reviewed: 2026-12-01\n", "")
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIn("missing_last_reviewed", codes(result["warnings"]))

    def test_last_reviewed_in_body_accepted(self):
        text = VALID.replace("last_reviewed: 2026-12-01\n", "")
        text = text.replace("## Service", "- Last reviewed: 2026-12-01\n\n## Service")
        result = validate(text, today=TODAY)
        self.assertEqual(result["last_reviewed"], "2026-12-01")
        self.assertNotIn("missing_last_reviewed", codes(result["warnings"]))

    def test_no_front_matter_warns_but_can_pass(self):
        text = VALID.split("---\n", 2)[2]
        text = text.replace("## Service", "- Last reviewed: 2026-12-01\n\n## Service")
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIn("missing_front_matter", codes(result["warnings"]))

    def test_dashboards_without_links_warns(self):
        text = VALID.replace(
            "- [Overview](https://grafana.acme.internal/d/widgets)",
            "- The usual dashboard.",
        )
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIn("no_dashboard_links", codes(result["warnings"]))

    def test_slo_without_numeric_target_warns(self):
        text = VALID.replace(
            "| Availability | 99.9% | 30 days |",
            "| Availability | very high | always |",
        )
        result = validate(text, today=TODAY)
        self.assertIn("slo_without_target", codes(result["warnings"]))

    def test_no_formal_slo_statement_does_not_warn(self):
        text = VALID.replace(
            "| Indicator | Target | Window |\n|---|---|---|\n"
            "| Availability | 99.9% | 30 days |",
            "No formal SLO yet; page on sustained errors.",
        )
        result = validate(text, today=TODAY)
        self.assertNotIn("slo_without_target", codes(result["warnings"]))

    def test_example_domain_link_warns(self):
        text = VALID.replace("grafana.acme.internal", "grafana.example.com")
        result = validate(text, today=TODAY)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIn("example_link", codes(result["warnings"]))

    def test_empty_file_reports_all_required_sections(self):
        result = validate("", today=TODAY)
        self.assertFalse(result["valid"])
        missing = [e for e in result["errors"] if e["code"] == "missing_section"]
        self.assertEqual(len(missing), 8)


class TestCli(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, str(TOOLS_DIR / "validate_oncall.py"), *args],
            capture_output=True,
            text=True,
            input=stdin,
        )

    def test_cli_valid_file_exit_0_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ONCALL.md"
            path.write_text(VALID)
            proc = self.run_cli(str(path), "--today", "2026-12-14")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["file"], str(path))

    def test_cli_broken_file_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ONCALL.md"
            path.write_text("# ONCALL — broken\n\n## Service\n\nTODO\n")
            proc = self.run_cli(str(path), "--today", "2026-12-14")
        self.assertEqual(proc.returncode, 1)
        payload = json.loads(proc.stdout)
        self.assertFalse(payload["valid"])
        self.assertTrue(payload["errors"])

    def test_cli_strict_turns_warnings_into_failure(self):
        stale = VALID.replace("2026-12-01", "2025-01-01")
        proc = self.run_cli("-", "--today", "2026-12-14", "--strict", stdin=stale)
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(json.loads(proc.stdout)["valid"])
        proc = self.run_cli("-", "--today", "2026-12-14", stdin=stale)
        self.assertEqual(proc.returncode, 0)

    def test_cli_missing_file_exit_2_json(self):
        proc = self.run_cli("/nonexistent/ONCALL.md")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(json.loads(proc.stdout)["valid"])


if __name__ == "__main__":
    unittest.main()


class CheckVersions(unittest.TestCase):
    def test_repo_versions_consistent(self):
        import importlib.util

        root = REPO_DIR
        spec = importlib.util.spec_from_file_location(
            "check_versions", root / "tools" / "check_versions.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.check(root), [])

    def test_changelog_version_parsing(self):
        import importlib.util

        root = REPO_DIR
        spec = importlib.util.spec_from_file_location(
            "check_versions", root / "tools" / "check_versions.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        text = "# Changelog\n\n## [Unreleased]\n\n## [1.2.3] - 2026-01-01\n"
        self.assertEqual(mod.changelog_version(text), "1.2.3")
