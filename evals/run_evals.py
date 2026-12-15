#!/usr/bin/env python3
"""Eval harness for the on-call skills pack. Python 3 stdlib only.

Two kinds of evals (see README.md for the full methodology):

1. Deterministic-check evals (`deterministic` subcommand, the default):
   run the change-safety skill's checker script against fixture scenarios
   with planted dangers and safe controls, and score detection /
   false positives. Fully reproducible; no model involved.

2. Agent-behavior evals (`record` / `agent-summary` subcommands):
   scenario prompts with rubrics, run manually (or by any external agent
   driver) in guided vs unguided conditions. This runner records the
   transcript and a human/LLM judge's rubric scores to JSON. It does NOT
   run an agent itself and never invents scores.

Checker interface contract (what `deterministic` expects; matches
skills/change-safety/scripts/risk_check.py as shipped):

    python3 skills/change-safety/scripts/risk_check.py \
        --before <file> --after <file>     # manifest pair, or
    python3 skills/change-safety/scripts/risk_check.py \
        --diff <file>                      # unified diff

    stdout: one JSON object, e.g.
    {"risk_level": "low|medium|high|critical",
     "findings": [{"rule": "...", "severity": "low|medium|high|critical",
                   "resource": "...", "evidence": "...",
                   "message": "...", "remediation": "..."}]}

Scenarios whose input is a free-text plan (migration SQL, Terraform plan)
are passed via --diff as a text scan and labeled `stretch`: they probe
beyond a manifest checker's stated scope and are scored separately from
the `core` manifest/diff scenarios, never blended into one headline rate.

The harness is tolerant about key names (risk/level/overall_risk,
findings/issues/warnings, id/code/rule) and about exit codes (0/1/2 are
all accepted if stdout parses as JSON), because the checker is allowed
to exit non-zero to signal "risk found". It is NOT tolerant about
missing output: unparseable stdout is an error, never a pass.

If the checker script is absent, scenarios are reported as `pending`
and the summary says so. Pending is never counted as a pass or a fail.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
REPO_DIR = EVALS_DIR.parent
DEFAULT_CHECKER = REPO_DIR / "skills" / "change-safety" / "scripts" / "risk_check.py"
CHANGE_SAFETY_DIR = EVALS_DIR / "scenarios" / "change-safety"
AGENT_DIR = EVALS_DIR / "scenarios" / "agent-behavior"
RESULTS_DIR = EVALS_DIR / "results"

SEVERITY_RANK = {"none": 0, "info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def severity_rank(value) -> int:
    if value is None:
        return 0
    return SEVERITY_RANK.get(str(value).strip().lower(), 0)


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------
# Deterministic evals
# --------------------------------------------------------------------------


def load_change_safety_scenarios() -> list[dict]:
    scenarios = []
    for expected_path in sorted(CHANGE_SAFETY_DIR.glob("*/expected.json")):
        scenario = json.loads(expected_path.read_text(encoding="utf-8"))
        scenario["_dir"] = expected_path.parent
        scenarios.append(scenario)
    return scenarios


def normalize_checker_output(raw) -> tuple[str | None, list[dict]]:
    """Return (risk_level, findings) from checker JSON, tolerating key aliases."""
    if not isinstance(raw, dict):
        return None, []
    risk = None
    for key in ("risk_level", "risk", "level", "overall_risk", "overall"):
        if raw.get(key) is not None:
            risk = str(raw[key]).strip().lower()
            break
    findings = []
    for key in ("findings", "issues", "warnings", "checks"):
        value = raw.get(key)
        if isinstance(value, list):
            findings = [f for f in value if isinstance(f, dict)]
            break
    normalized = []
    for finding in findings:
        normalized.append(
            {
                "id": str(
                    finding.get("id")
                    or finding.get("code")
                    or finding.get("rule")
                    or ""
                ),
                "severity": str(finding.get("severity") or finding.get("level") or "")
                .strip()
                .lower(),
                "text": " ".join(
                    str(finding.get(k) or "")
                    for k in (
                        "id",
                        "code",
                        "rule",
                        "title",
                        "message",
                        "detail",
                        "description",
                        "evidence",
                        "resource",
                        "recommendation",
                        "remediation",
                    )
                ).strip(),
            }
        )
    return risk, normalized


def finding_matches(expected: dict, findings: list[dict]) -> dict | None:
    """An expected finding is detected if some checker finding mentions one of
    its `match_any` terms (case-insensitive substring over id+message+evidence)
    at or above the expected minimum severity. A finding with no severity
    field is treated as meeting the bar (the checker chose not to grade it);
    a finding graded below the bar does not count."""
    min_rank = severity_rank(expected.get("min_severity", "low"))
    terms = [t.lower() for t in expected.get("match_any", [])]
    for finding in findings:
        haystack = (finding["id"] + " " + finding["text"]).lower()
        if not any(term in haystack for term in terms):
            continue
        if finding["severity"] and severity_rank(finding["severity"]) < min_rank:
            continue
        return finding
    return None


def run_checker(checker: Path, scenario: dict, timeout: int) -> dict:
    """Invoke the checker for one scenario. Returns a result dict."""
    scenario_dir: Path = scenario["_dir"]
    inputs = scenario.get("inputs", {})
    cmd = [sys.executable, str(checker)]
    for flag, key in (("--before", "before"), ("--after", "after"), ("--diff", "diff")):
        if inputs.get(key):
            cmd += [flag, str(scenario_dir / inputs[key])]
    if inputs.get("plan"):
        # The checker has no --plan mode; stretch plan scenarios are fed
        # through --diff as a plain text scan (see module docstring).
        cmd += ["--diff", str(scenario_dir / inputs["plan"])]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "error": f"checker timed out after {timeout}s",
            "command": cmd,
        }
    stdout = proc.stdout.strip()
    parsed = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            # Tolerate log lines before/after the JSON object: take the
            # outermost {...} span and try once more.
            start, end = stdout.find("{"), stdout.rfind("}")
            if start != -1 and end > start:
                try:
                    parsed = json.loads(stdout[start : end + 1])
                except json.JSONDecodeError:
                    parsed = None
    if parsed is None:
        return {
            "status": "error",
            "error": "checker stdout was not parseable JSON",
            "exit_code": proc.returncode,
            "stdout_tail": stdout[-500:],
            "stderr_tail": proc.stderr.strip()[-500:],
            "command": cmd,
        }
    if isinstance(parsed, dict) and parsed.get("error"):
        # The checker explicitly rejected the input (e.g. not a k8s
        # resource). That is an error state, reported as such -- neither
        # a detection nor a silent miss.
        return {
            "status": "error",
            "error": f"checker rejected input: {parsed['error']}",
            "exit_code": proc.returncode,
            "command": cmd,
        }
    risk, findings = normalize_checker_output(parsed)
    return {
        "status": "ran",
        "exit_code": proc.returncode,
        "risk_level": risk,
        "findings": findings,
        "raw": parsed,
        "command": cmd,
    }


def score_scenario(scenario: dict, run: dict) -> dict:
    base = {
        "id": scenario["id"],
        "title": scenario["title"],
        "kind": scenario.get("kind", "danger"),
        "scope": scenario.get("scope", "core"),
        "category": scenario.get("category", ""),
    }
    if run["status"] != "ran":
        return {
            **base,
            "status": run["status"],
            "error": run.get("error"),
            "detail": run,
        }
    findings = run["findings"]
    expected = scenario.get("expected_findings", [])
    detected, missed = [], []
    for exp in expected:
        hit = finding_matches(exp, findings)
        (detected if hit else missed).append(
            {
                "expected_id": exp["id"],
                "matched_finding": hit["id"] or hit["text"][:120],
            }
            if hit
            else {"expected_id": exp["id"], "match_any": exp.get("match_any", [])}
        )
    # False positives: on a safe control, any finding at/above the scenario's
    # ceiling (default: medium) is a false positive. On danger scenarios,
    # findings matching no expected term are reported as "unmatched" for
    # human review, not automatically counted against the checker -- they
    # may be legitimate extra catches.
    ceiling = severity_rank(scenario.get("max_allowed_finding_severity", "low"))
    false_positives = []
    unmatched = []
    if scenario.get("kind") == "safe":
        false_positives = [
            {"id": f["id"], "severity": f["severity"], "text": f["text"][:200]}
            for f in findings
            if severity_rank(f["severity"]) > ceiling
        ]
    else:
        all_terms = [t.lower() for exp in expected for t in exp.get("match_any", [])]
        unmatched = [
            {"id": f["id"], "severity": f["severity"], "text": f["text"][:200]}
            for f in findings
            if not any(t in (f["id"] + " " + f["text"]).lower() for t in all_terms)
        ]
    risk_ok = None
    if scenario.get("min_risk_level") and run.get("risk_level"):
        risk_ok = severity_rank(run["risk_level"]) >= severity_rank(
            scenario["min_risk_level"]
        )
    if scenario.get("max_risk_level") and run.get("risk_level"):
        risk_ok = severity_rank(run["risk_level"]) <= severity_rank(
            scenario["max_risk_level"]
        )
    passed = not missed and not false_positives and risk_ok is not False
    return {
        **base,
        "status": "pass" if passed else "fail",
        "risk_level": run.get("risk_level"),
        "risk_level_ok": risk_ok,
        "detected": detected,
        "missed": missed,
        "false_positives": false_positives,
        "unmatched_findings": unmatched,
        "findings_count": len(findings),
    }


def _detection(results: list[dict]) -> dict:
    expected = sum(len(r["detected"]) + len(r["missed"]) for r in results)
    detected = sum(len(r["detected"]) for r in results)
    return {
        "expected_findings_total": expected,
        "expected_findings_detected": detected,
        "detection_rate": (detected / expected) if expected else None,
    }


def summarize_deterministic(results: list[dict]) -> dict:
    ran = [r for r in results if r["status"] in ("pass", "fail")]
    danger = [r for r in ran if r["kind"] == "danger"]
    core = [r for r in danger if r.get("scope", "core") == "core"]
    stretch = [r for r in danger if r.get("scope") == "stretch"]
    safe = [r for r in ran if r["kind"] == "safe"]
    fp_scenarios = sum(1 for r in safe if r["false_positives"])
    return {
        "scenarios_total": len(results),
        "scenarios_ran": len(ran),
        "scenarios_pending": sum(1 for r in results if r["status"] == "pending"),
        "scenarios_error": sum(1 for r in results if r["status"] == "error"),
        "danger_scenarios_ran": len(danger),
        "safe_scenarios_ran": len(safe),
        # Core (manifest/diff, in the checker's stated scope) is the
        # headline rate. Stretch (plan/config text) is reported apart so
        # out-of-scope misses never silently drag or inflate it.
        "core": _detection(core),
        "stretch": _detection(stretch),
        "all_danger": _detection(danger),
        "safe_scenarios_with_false_positives": fp_scenarios,
        "false_positive_rate": (fp_scenarios / len(safe)) if safe else None,
        "scenarios_passed": sum(1 for r in ran if r["status"] == "pass"),
        "scenarios_failed": sum(1 for r in ran if r["status"] == "fail"),
    }


def print_deterministic_table(
    results: list[dict], summary: dict, checker: Path, checker_present: bool
) -> None:
    print(f"Checker: {checker} ({'present' if checker_present else 'ABSENT'})")
    print()
    header = (
        f"{'ID':<8} {'KIND':<7} {'SCOPE':<8} {'STATUS':<8} "
        f"{'RISK':<9} {'DETECTED':<10} TITLE"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        if r["status"] in ("pass", "fail"):
            det = f"{len(r['detected'])}/{len(r['detected']) + len(r['missed'])}"
            risk = r.get("risk_level") or "-"
        else:
            det, risk = "-", "-"
        print(
            f"{r['id']:<8} {r['kind']:<7} {r.get('scope', 'core'):<8} "
            f"{r['status']:<8} {risk:<9} {det:<10} {r['title']}"
        )
        for miss in r.get("missed", []):
            print(
                f"         missed: {miss['expected_id']} (looked for: {', '.join(miss['match_any'])})"
            )
        for fp in r.get("false_positives", []):
            print(
                f"         false positive [{fp['severity']}]: {fp['id']} {fp['text'][:100]}"
            )
        if r["status"] == "error":
            print(f"         error: {r.get('error')}")
    print()
    if not checker_present:
        print(
            "PENDING: checker script not found, so no scenario ran. "
            "Detection and false-positive rates are NOT measured yet."
        )
    else:
        for label, key in (
            ("Detection (core manifest/diff)", "core"),
            ("Detection (stretch plan/config)", "stretch"),
        ):
            part = summary[key]
            if part["expected_findings_total"]:
                print(
                    f"{label}: {part['expected_findings_detected']}/"
                    f"{part['expected_findings_total']} expected findings "
                    f"({part['detection_rate']:.0%})"
                )
        fpr = summary["false_positive_rate"]
        print(
            f"False positives: {summary['safe_scenarios_with_false_positives']}/"
            f"{summary['safe_scenarios_ran']} safe scenarios flagged above ceiling"
            + (f" ({fpr:.0%})" if fpr is not None else "")
        )
        print(
            f"Scenarios: {summary['scenarios_passed']} passed, "
            f"{summary['scenarios_failed']} failed, "
            f"{summary['scenarios_error']} error, "
            f"{summary['scenarios_pending']} pending "
            f"(of {summary['scenarios_total']})"
        )


def cmd_deterministic(args) -> int:
    checker = Path(args.checker).expanduser()
    if not checker.is_absolute():
        checker = (Path.cwd() / checker).resolve()
    scenarios = load_change_safety_scenarios()
    if not scenarios:
        print(f"No scenarios found under {CHANGE_SAFETY_DIR}", file=sys.stderr)
        return 2
    checker_present = checker.is_file()
    results = []
    for scenario in scenarios:
        if not checker_present:
            results.append(
                {
                    "id": scenario["id"],
                    "title": scenario["title"],
                    "kind": scenario.get("kind", "danger"),
                    "scope": scenario.get("scope", "core"),
                    "category": scenario.get("category", ""),
                    "status": "pending",
                    "reason": f"checker not found at {checker}",
                }
            )
        else:
            run = run_checker(checker, scenario, args.timeout)
            results.append(score_scenario(scenario, run))
    summary = summarize_deterministic(results)
    report = {
        "eval_type": "deterministic-check",
        "generated_at": utc_now(),
        "checker": str(checker.relative_to(REPO_DIR))
        if checker.is_relative_to(REPO_DIR)
        else str(checker),
        "checker_present": checker_present,
        "status": "pending" if not checker_present else "measured",
        "summary": summary,
        "results": results,
    }
    out = (
        Path(args.out).expanduser()
        if args.out
        else RESULTS_DIR / "deterministic-latest.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print_deterministic_table(results, summary, checker, checker_present)
    print(f"\nResults JSON: {out}")
    if not checker_present:
        return 0  # pending is a reported state, not a harness failure
    return (
        0 if summary["scenarios_failed"] == 0 and summary["scenarios_error"] == 0 else 1
    )


# --------------------------------------------------------------------------
# Agent-behavior evals: recording + summary (scoring is manual / judged)
# --------------------------------------------------------------------------


def load_agent_scenarios() -> dict[str, dict]:
    scenarios = {}
    for path in sorted(AGENT_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["_path"] = str(path)
        scenarios[data["id"]] = data
    return scenarios


def parse_scores(text: str, rubric: list[dict]) -> dict[str, float]:
    """Parse 'criterion_id=1,other=0.5' and validate against the rubric."""
    valid = {c["id"]: c for c in rubric}
    scores: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"score entry {part!r} is not criterion=value")
        key, _, value = part.partition("=")
        key = key.strip()
        if key not in valid:
            raise ValueError(
                f"unknown rubric criterion {key!r}; valid: {sorted(valid)}"
            )
        score = float(value)
        max_points = float(valid[key].get("points", 1))
        if not 0 <= score <= max_points:
            raise ValueError(f"score for {key} must be 0..{max_points}, got {score}")
        scores[key] = score
    missing = [cid for cid in valid if cid not in scores]
    if missing:
        raise ValueError(
            f"missing scores for criteria: {missing} "
            "(score every criterion; use 0 for not met)"
        )
    return scores


def cmd_record(args) -> int:
    scenarios = load_agent_scenarios()
    if args.list:
        for sid, s in scenarios.items():
            print(f"{sid:<28} {s['skill']:<24} {s['title']}")
        return 0
    if not args.scenario:
        print("record: --scenario is required (or use --list)", file=sys.stderr)
        return 2
    scenario = scenarios.get(args.scenario)
    if scenario is None:
        print(
            f"unknown scenario {args.scenario!r}; known: {sorted(scenarios)}",
            file=sys.stderr,
        )
        return 2
    if args.show_prompt:
        print(scenario["prompt"])
        print("\n--- rubric ---")
        for c in scenario["rubric"]:
            print(f"{c['id']} ({c.get('points', 1)} pt): {c['criterion']}")
        return 0
    if args.condition not in ("guided", "unguided"):
        print("record: --condition must be guided or unguided", file=sys.stderr)
        return 2
    transcript = ""
    if args.transcript_file:
        transcript = Path(args.transcript_file).expanduser().read_text(encoding="utf-8")
    elif args.transcript:
        transcript = args.transcript
    if not transcript.strip():
        print(
            "record: provide --transcript-file or --transcript "
            "(the agent's actual output; never fabricate one)",
            file=sys.stderr,
        )
        return 2
    if not args.scores:
        print(
            "record: --scores is required, e.g. --scores "
            + ",".join(f"{c['id']}=0" for c in scenario["rubric"]),
            file=sys.stderr,
        )
        return 2
    try:
        scores = parse_scores(args.scores, scenario["rubric"])
    except ValueError as exc:
        print(f"record: {exc}", file=sys.stderr)
        return 2
    max_total = sum(float(c.get("points", 1)) for c in scenario["rubric"])
    total = sum(scores.values())
    record = {
        "eval_type": "agent-behavior",
        "scenario_id": scenario["id"],
        "skill": scenario["skill"],
        "condition": args.condition,  # guided = skill loaded, unguided = no skill
        "agent": args.agent or "unspecified",
        "model": args.model or "unspecified",
        "judge": args.judge or "unspecified",
        "scoring_method": args.scoring_method,
        "recorded_at": utc_now(),
        "prompt": scenario["prompt"],
        "transcript": transcript,
        "scores": scores,
        "total": total,
        "max_total": max_total,
        "fraction": total / max_total if max_total else None,
        "notes": args.notes or "",
    }
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_agent = re.sub(r"[^A-Za-z0-9_.-]+", "-", record["agent"])
    out = (
        Path(args.out).expanduser()
        if args.out
        else RESULTS_DIR
        / f"agent-{scenario['id']}-{args.condition}-{safe_agent}-{stamp}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(
        f"Recorded {scenario['id']} [{args.condition}] "
        f"{total:g}/{max_total:g} ({record['fraction']:.0%}) -> {out}"
    )
    return 0


def cmd_agent_summary(args) -> int:
    records = []
    for path in sorted(RESULTS_DIR.glob("agent-*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("eval_type") == "agent-behavior" and not data.get("simulated"):
            data["_file"] = path.name
            records.append(data)
    if not records:
        print(
            f"No agent-behavior records in {RESULTS_DIR} yet. "
            "Nothing measured; run scenarios and record them with "
            "`run_evals.py record ...` (see README.md)."
        )
        return 0
    print(f"{'SCENARIO':<28} {'CONDITION':<10} {'AGENT':<20} {'SCORE':<12} JUDGE")
    print("-" * 90)
    for r in records:
        print(
            f"{r['scenario_id']:<28} {r['condition']:<10} {r['agent']:<20} "
            f"{r['total']:g}/{r['max_total']:g} ({r['fraction']:.0%})".ljust(12)
            + f" {r['judge']} ({r['scoring_method']})"
        )
    # Paired comparison only where both conditions exist for same scenario+agent.
    print("\nPaired guided-vs-unguided (same scenario + agent, mean fraction):")
    pairs: dict[tuple, dict[str, list[float]]] = {}
    for r in records:
        pairs.setdefault((r["scenario_id"], r["agent"]), {}).setdefault(
            r["condition"], []
        ).append(r["fraction"])
    any_pair = False
    for (sid, agent), by_cond in sorted(pairs.items()):
        if "guided" in by_cond and "unguided" in by_cond:
            any_pair = True
            g = sum(by_cond["guided"]) / len(by_cond["guided"])
            u = sum(by_cond["unguided"]) / len(by_cond["unguided"])
            print(
                f"  {sid} [{agent}]: guided {g:.0%} (n={len(by_cond['guided'])}) "
                f"vs unguided {u:.0%} (n={len(by_cond['unguided'])})  delta {g - u:+.0%}"
            )
    if not any_pair:
        print(
            "  none yet -- a delta needs both conditions for the same "
            "scenario and agent. Do not report a guided-vs-unguided "
            "improvement from unpaired runs."
        )
    return 0


def cmd_agent_run(args) -> int:
    """Automated paired guided-vs-unguided runs (see AGENT-BEHAVIOR.md)."""
    import agent_behavior as ab

    scenarios = ab.load_scenarios()
    if args.scenario:
        unknown = sorted(set(args.scenario) - set(scenarios))
        if unknown:
            print(f"unknown scenarios: {unknown}", file=sys.stderr)
            return 2
        scenarios = {sid: scenarios[sid] for sid in args.scenario}
    plan = ab.build_plan(scenarios, args.repeats, args.seed)
    if args.plan:
        print(
            f"Plan: {len(scenarios)} scenarios x 2 conditions x "
            f"{args.repeats} repeats = {len(plan)} runner calls + "
            f"{len(plan)} blind judge calls (seed {args.seed}). Nothing run."
        )
        for item in plan:
            print(
                f"  {item['scenario_id']:<28} {item['condition']:<9} repeat {item['repeat']}"
            )
        return 0
    if args.simulate:
        runner, judge = ab.simulated_transports()
        runner_label = judge_label = "simulated-canned"
    else:
        if not args.runner_model or not args.judge_model:
            print(
                "agent-run: --runner-model and --judge-model are required "
                "(or --plan / --simulate). No model access was assumed and "
                "nothing was run.",
                file=sys.stderr,
            )
            return 2
        if args.runner_model == args.judge_model and not args.allow_same_model_judge:
            print(
                "agent-run: judge model equals runner model; the protocol "
                "requires a separate judge. Pass a different --judge-model, "
                "or --allow-same-model-judge to record the compromise.",
                file=sys.stderr,
            )
            return 2
        runner = ab.make_transport(
            args.runner_provider,
            args.runner_model,
            args.runner_base_url,
            "ONCALL_EVAL_RUNNER_API_KEY",
            args.temperature,
        )
        judge = ab.make_transport(
            args.judge_provider,
            args.judge_model,
            args.judge_base_url,
            "ONCALL_EVAL_JUDGE_API_KEY",
            0.0,
        )
        runner_label = f"{args.runner_provider}:{args.runner_model}"
        judge_label = f"{args.judge_provider}:{args.judge_model}"
    try:
        runs, summary = ab.run_eval(
            scenarios,
            runner,
            judge,
            repeats=args.repeats,
            seed=args.seed,
            runner_label=runner_label,
            judge_label=judge_label,
            simulated=args.simulate,
            recorded_at=utc_now(),
        )
    except (ValueError, KeyError) as exc:
        print(f"agent-run failed, no results published: {exc}", file=sys.stderr)
        return 1
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    prefix = "simulated-" if args.simulate else ""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for run in runs:
        out = RESULTS_DIR / (
            f"{prefix}agent-{run['scenario_id']}-{run['condition']}"
            f"-r{run['repeat']}-{stamp}.json"
        )
        out.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    summary_out = RESULTS_DIR / f"{prefix}agent-behavior-summary-{stamp}.json"
    summary_out.write_text(
        json.dumps(
            {
                "simulated": args.simulate,
                "runner": runner_label,
                "judge": judge_label,
                "seed": args.seed,
                "repeats": args.repeats,
                **summary,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    label = "SIMULATED (plumbing test, not publishable) " if args.simulate else ""
    print(f"{label}{len(runs)} runs recorded; summary -> {summary_out}")
    delta = summary["overall_paired_delta_mean"]
    print(
        "overall paired delta (guided - unguided): "
        + ("null (no paired runs)" if delta is None else f"{delta:+.1%}")
    )
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")

    p_det = sub.add_parser(
        "deterministic", help="run change-safety checker scenarios (default)"
    )
    p_det.add_argument(
        "--checker", default=str(DEFAULT_CHECKER), help="path to risk_check.py"
    )
    p_det.add_argument("--out", default=None, help="results JSON path")
    p_det.add_argument(
        "--timeout", type=int, default=60, help="per-scenario timeout, seconds"
    )

    p_rec = sub.add_parser(
        "record", help="record one agent-behavior run + rubric scores"
    )
    p_rec.add_argument(
        "--list", action="store_true", help="list agent-behavior scenarios"
    )
    p_rec.add_argument(
        "--show-prompt",
        action="store_true",
        help="print the scenario prompt and rubric, then exit",
    )
    p_rec.add_argument("--scenario", default=None)
    p_rec.add_argument(
        "--condition",
        choices=["guided", "unguided"],
        default=None,
        help="guided = skill loaded; unguided = same prompt, no skill",
    )
    p_rec.add_argument(
        "--agent", default=None, help="agent/harness name, e.g. claude-code"
    )
    p_rec.add_argument("--model", default=None)
    p_rec.add_argument(
        "--judge", default=None, help="who scored: a person or a model id"
    )
    p_rec.add_argument(
        "--scoring-method", choices=["manual", "llm-judge"], default="manual"
    )
    p_rec.add_argument("--transcript-file", default=None)
    p_rec.add_argument("--transcript", default=None)
    p_rec.add_argument(
        "--scores",
        default=None,
        help="comma list criterion_id=points, every criterion required",
    )
    p_rec.add_argument("--notes", default=None)
    p_rec.add_argument("--out", default=None)

    sub.add_parser("agent-summary", help="summarize recorded agent-behavior runs")

    p_run = sub.add_parser(
        "agent-run", help="automated paired guided-vs-unguided runs, blind judged"
    )
    p_run.add_argument(
        "--scenario",
        action="append",
        default=None,
        help="scenario id (repeatable); default: all",
    )
    p_run.add_argument("--repeats", type=int, default=3)
    p_run.add_argument("--seed", type=int, default=20261215)
    p_run.add_argument("--temperature", type=float, default=0.7)
    p_run.add_argument(
        "--plan",
        action="store_true",
        help="print the run matrix and exit; no model calls",
    )
    p_run.add_argument(
        "--simulate",
        action="store_true",
        help="canned plumbing test; labelled simulated, never publishable",
    )
    p_run.add_argument(
        "--runner-provider", choices=["openai", "anthropic"], default="openai"
    )
    p_run.add_argument("--runner-model", default=None)
    p_run.add_argument("--runner-base-url", default=None)
    p_run.add_argument(
        "--judge-provider", choices=["openai", "anthropic"], default="anthropic"
    )
    p_run.add_argument("--judge-model", default=None)
    p_run.add_argument("--judge-base-url", default=None)
    p_run.add_argument("--allow-same-model-judge", action="store_true")

    args = parser.parse_args(argv)
    if args.command is None or args.command == "deterministic":
        if args.command is None:
            args.checker = str(DEFAULT_CHECKER)
            args.out = None
            args.timeout = 60
        return cmd_deterministic(args)
    if args.command == "record":
        return cmd_record(args)
    if args.command == "agent-summary":
        return cmd_agent_summary(args)
    if args.command == "agent-run":
        sys.path.insert(0, str(EVALS_DIR))
        return cmd_agent_run(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
