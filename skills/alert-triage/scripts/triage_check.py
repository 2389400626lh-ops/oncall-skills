#!/usr/bin/env python3
"""Triage a firing alert from structured facts. Stdlib only, JSON in/out.

Usage: triage_check.py [alert.json|-]   (default: stdin)
Exit: 0 = verdict produced, 2 = invalid input.

Input fields (all optional except name; missing facts become findings,
never guesses):
  name, severity (critical|warning|info), firing_duration_min,
  labels {service, team, runbook}, annotations {summary, runbook_url},
  user_facing (bool|null), scope {affected, total},
  trend (step|drift|flat|unknown),
  history {fires_7d, self_resolved_7d}
"""

import json
import sys

SEVERITIES = {"critical", "warning", "info"}


def _finding(code, severity, message):
    return {"code": code, "severity": severity, "message": message}


def triage(alert):
    if not isinstance(alert, dict) or not alert.get("name"):
        raise ValueError("input must be a JSON object with a non-empty 'name'")
    labels = alert.get("labels") or {}
    annotations = alert.get("annotations") or {}
    history = alert.get("history") or {}
    scope = alert.get("scope") or {}
    severity = str(alert.get("severity", "")).lower() or None
    duration = alert.get("firing_duration_min")
    user_facing = alert.get("user_facing")
    trend = str(alert.get("trend", "unknown")).lower()
    fires = history.get("fires_7d")
    self_resolved = history.get("self_resolved_7d")
    affected, total = scope.get("affected"), scope.get("total")
    scope_frac = (
        (affected / total)
        if (
            isinstance(affected, (int, float))
            and isinstance(total, (int, float))
            and total > 0
        )
        else None
    )

    findings, reasons, checklist = [], [], []

    def check(item, status, detail):
        checklist.append({"item": item, "status": status, "detail": detail})

    # --- completeness: an alert you cannot act on is itself a finding ---
    if severity not in SEVERITIES:
        findings.append(
            _finding(
                "unknown_severity",
                "error",
                f"severity {severity!r} is not critical|warning|info",
            )
        )
    check(
        "severity_known",
        "ok" if severity in SEVERITIES else "missing",
        severity or "not provided",
    )
    runbook = labels.get("runbook") or annotations.get("runbook_url")
    if not runbook:
        findings.append(
            _finding(
                "no_runbook",
                "warn",
                "no runbook link: the responder must improvise; file a ticket to add one",
            )
        )
    check("runbook_linked", "ok" if runbook else "missing", runbook or "none")
    owner = labels.get("team") or labels.get("owner")
    if not owner:
        findings.append(
            _finding(
                "no_owner",
                "warn",
                "no team/owner label: nobody clearly owns this alert",
            )
        )
    if not labels.get("service"):
        findings.append(
            _finding(
                "no_service_label",
                "warn",
                "no service label: blast radius cannot be scoped from the alert alone",
            )
        )
    if not annotations.get("summary"):
        findings.append(
            _finding(
                "no_summary",
                "warn",
                "no summary annotation: alert name is carrying all the meaning",
            )
        )
    if user_facing is None:
        findings.append(
            _finding(
                "impact_unknown",
                "error",
                "user_facing not stated: PAGE vs WATCH cannot be decided honestly without it",
            )
        )
    check(
        "user_impact_known",
        "ok" if user_facing is not None else "missing",
        "user-facing"
        if user_facing
        else "not user-facing"
        if user_facing is False
        else "unknown",
    )
    if scope_frac is None:
        findings.append(
            _finding(
                "scope_unknown",
                "warn",
                "scope.affected/total not provided: 1 canary host and a full outage look identical",
            )
        )
    check(
        "blast_radius_scoped",
        "ok" if scope_frac is not None else "missing",
        f"{affected}/{total} affected" if scope_frac is not None else "unknown",
    )
    if trend not in {"step", "drift", "flat"}:
        findings.append(
            _finding(
                "trend_unknown",
                "warn",
                "trend unknown: check the last 60m — step points at a change, drift at capacity/leak",
            )
        )
    check(
        "trend_classified",
        "ok" if trend in {"step", "drift", "flat"} else "missing",
        trend,
    )
    if fires is None:
        findings.append(
            _finding(
                "history_unknown",
                "warn",
                "fires_7d not provided: cannot tell a new incident from a flapping threshold",
            )
        )

    flapping = (
        isinstance(fires, (int, float))
        and fires >= 3
        and isinstance(self_resolved, (int, float))
        and self_resolved >= max(2, fires - 1)
    )

    # --- decision: page only on urgent, actionable, user-facing impact ---
    if user_facing and severity == "critical":
        verdict = "PAGE"
        reasons.append("critical and user-facing: this is what paging is for")
    elif user_facing and scope_frac is not None and scope_frac >= 0.5:
        verdict = "PAGE"
        reasons.append(
            f"user-facing with {scope_frac:.0%} of scope affected, whatever the severity label says"
        )
    elif flapping and not user_facing:
        verdict = "NOISE"
        reasons.append(
            f"fired {fires}x in 7d and self-resolved {self_resolved}x with no user impact: "
            "flapping or a bad threshold — fix the alert, do not page on it again"
        )
    elif severity == "info" and not user_facing:
        verdict = "NOISE"
        reasons.append(
            "info severity with no user impact belongs in a ticket/dashboard, not a page"
        )
    elif isinstance(duration, (int, float)) and duration < 2 and severity != "critical":
        verdict = "WATCH"
        reasons.append(
            "firing <2m at non-critical severity: give the alert's own `for:` window a chance before waking anyone"
        )
    elif user_facing is None and severity == "critical":
        verdict = "WATCH"
        reasons.append(
            "critical but user impact unknown: one check (is it user-facing?) decides PAGE vs WATCH — do that check now, in minutes"
        )
    elif severity == "critical" or user_facing:
        verdict = "WATCH"
        reasons.append(
            "real signal, but not (yet) urgent user-facing impact: watch with a named re-check, do not page"
        )
    else:
        verdict = "WATCH"
        reasons.append(
            "insufficient evidence for PAGE or NOISE: watch and gather the missing facts below"
        )

    if trend == "step":
        reasons.append(
            "step change: correlate with deploys/config pushes (deploy-correlation skill)"
        )
    elif trend == "drift":
        reasons.append(
            "slow drift: check capacity/leak before hunting deploys (capacity-check skill)"
        )
    if scope_frac is not None and scope_frac <= 0.05 and verdict == "PAGE":
        reasons.append(
            f"note: only {scope_frac:.0%} of scope affected — confirm this is not a canary/single host before declaring an outage"
        )

    next_check = {
        "PAGE": "declare/scope user impact and start incident comms; triage is done, mitigation is next",
        "WATCH": "re-check the underlying signal in 10m; escalate to PAGE if user impact appears or scope grows",
        "NOISE": "file/update the alert-quality ticket (threshold, runbook, or deletion); never silence without a ticket and an expiry",
    }[verdict]
    if user_facing is None:
        next_check = "determine user impact first (query the user-facing signal, not the alerting metric)"

    return {
        "alert": alert["name"],
        "verdict": verdict,
        "reasons": reasons,
        "findings": findings,
        "checklist": checklist,
        "scope_fraction": round(scope_frac, 4) if scope_frac is not None else None,
        "flapping": flapping,
        "next_check": next_check,
    }


def main(argv):
    if len(argv) > 2 or (len(argv) == 2 and argv[1] in ("-h", "--help")):
        print(__doc__)
        return 0 if len(argv) == 2 else 2
    try:
        raw = (
            sys.stdin.read()
            if len(argv) == 1 or argv[1] == "-"
            else open(argv[1]).read()
        )
        result = triage(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
