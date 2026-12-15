#!/usr/bin/env python3
"""Roll back / roll forward / hold / escalate, with a reasoning trace. JSON in/out.

Usage: rollback_decision.py [input.json|-]   (default: stdin)
Exit: 0 = recommendation produced, 2 = invalid input.

Input fields (booleans may be null = unknown; unknown is never treated as safe):
  correlation: likely|possible|coincidence
  slo_breaching, data_corruption_risk, security_exposure,
  blast_radius_growing, previous_known_good, rollback_path_tested,
  forward_only_migration            (bool|null)
  error_rate_pct, baseline_error_rate_pct, duration_min,
  rollback_eta_min,
  fix_forward {written, eta_min, pipeline_healthy}
This script recommends; a human approves and executes.
"""

import json
import sys


def decide(inp):
    if not isinstance(inp, dict):
        raise ValueError("input must be a JSON object")
    correlation = str(inp.get("correlation", "")).lower() or None
    if correlation not in (None, "likely", "possible", "coincidence"):
        raise ValueError("correlation must be likely|possible|coincidence")
    fix = inp.get("fix_forward") or {}
    trace, risks = [], []

    def rule(name, fired, detail):
        trace.append({"rule": name, "fired": bool(fired), "detail": detail})
        return bool(fired)

    hard = rule(
        "hard_trigger",
        inp.get("data_corruption_risk") or inp.get("security_exposure"),
        "data-corruption or security exposure: minutes matter more than certainty",
    )
    growing = rule(
        "blast_radius_growing",
        inp.get("blast_radius_growing"),
        "more hosts/regions/error types over minutes",
    )
    breaching = rule(
        "slo_breaching_now",
        inp.get("slo_breaching"),
        "user-facing errors/latency breaching SLO right now",
    )
    coincidence = rule(
        "correlation_coincidence",
        correlation == "coincidence",
        "deploy-correlation cleared this change",
    )
    forward_only = rule(
        "forward_only_migration",
        inp.get("forward_only_migration"),
        "rollback would strand data the old version cannot read",
    )
    prev_good = inp.get("previous_known_good")
    path_tested = inp.get("rollback_path_tested")
    rule(
        "previous_known_good",
        prev_good is True,
        "previous version verified healthy on the same metric"
        if prev_good is True
        else "previous version NOT verified known-good",
    )
    rule(
        "rollback_path_tested",
        path_tested is True,
        "rollback path exercised before"
        if path_tested is True
        else "rollback path untested or unknown: it may be a second incident",
    )
    if prev_good is not True:
        risks.append("previous version not verified known-good")
    if path_tested is not True:
        risks.append("rollback path untested/unknown")

    rollback_eta, fix_eta = inp.get("rollback_eta_min"), fix.get("eta_min")
    fix_ready = rule(
        "fix_forward_ready",
        fix.get("written") is True
        and fix.get("pipeline_healthy") is True
        and isinstance(fix_eta, (int, float))
        and isinstance(rollback_eta, (int, float))
        and fix_eta < rollback_eta,
        "fix written, pipeline healthy, and faster than rollback"
        if fix.get("written")
        else "no written fix in hand: 'fix forward' would just delay the rollback",
    )

    if coincidence and not hard:
        call, why = (
            "HOLD",
            "correlation says coincidence: rolling back breaks a healthy service and keeps the incident",
        )
    elif forward_only and (hard or breaching or growing):
        trigger = (
            "hard trigger"
            if hard
            else "SLO breaching"
            if breaching
            else "blast radius growing"
        )
        call, why = (
            "ESCALATE",
            trigger
            + " but a forward-only migration makes rollback a data decision, not a deploy decision — incident commander + data owner, now",
        )
    elif (
        hard
        or (breaching and correlation == "likely")
        or (growing and correlation == "likely")
    ):
        call = "ROLL_BACK"
        why = (
            "hard trigger present"
            if hard
            else "SLO breaching now and the deploy is the likely cause"
            if breaching
            else "blast radius growing and the deploy is the likely cause"
        )
        if risks:
            why += (
                "; proceed despite: "
                + "; ".join(risks)
                + " — mitigation speed wins, verify the watch metric at +10m"
            )
    elif fix_ready and not breaching and correlation in ("likely", "possible"):
        call, why = (
            "ROLL_FORWARD",
            "fix is written, pipeline healthy, faster than rollback, and SLO is not breaching now",
        )
    elif correlation == "likely" and breaching is False and not growing:
        call, why = (
            "HOLD",
            "likely cause but stable and within SLO: you have time to be right instead of fast — set a decision deadline",
        )
    else:
        call, why = (
            "HOLD",
            "cause not pinned or key facts unknown: investigate against a deadline, do not guess a rollback",
        )

    return {
        "call": call,
        "reason": why,
        "trace": trace,
        "risks": risks,
        "watch": "name the exact metric + threshold that proves this worked, checked 10m after it completes",
        "if_wrong": {
            "ROLL_BACK": "metric does not recover in 10m => the deploy was not (only) the cause; reopen correlation",
            "ROLL_FORWARD": "fix does not land by its ETA => roll back immediately, no second fix-forward attempt",
            "HOLD": "SLO starts breaching or blast radius grows => re-run this decision at once",
            "ESCALATE": "no decision in 15m => default to stopping the bleeding (shed load / disable the path) while owners decide",
        }[call],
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
        result = decide(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
