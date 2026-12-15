#!/usr/bin/env python3
"""Correlate a regression start time with deploys/config pushes. JSON in/out.

Usage: correlate.py [input.json|-]   (default: stdin)
Exit: 0 = verdict produced, 2 = invalid input.

Input:
  anomaly_start  ISO-8601 timestamp, pinned from the metric (not the deploy)
  candidates[]   {id, service, kind: deploy|config, serving_at (ISO-8601,
                  when the new version/config started serving traffic),
                  touches_signal_path: bool|null,
                  canary_regressed: bool|null, dependency: bool}
"""

import json
import sys
from datetime import datetime, timezone

# A change that started serving after the anomaly cannot have caused it,
# beyond a small allowance for clock skew / timestamp rounding.
CLOCK_SKEW_MIN = 2
LIKELY_WINDOW_MIN = 15  # step within 15m of serving + diff touches the path
POSSIBLE_WINDOW_MIN = 60  # wider window: suspect, needs the diff read


def _parse_ts(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 string")
    try:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} is not ISO-8601: {value!r}") from None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def assess_candidate(anomaly, cand):
    if not isinstance(cand, dict) or not cand.get("id") or not cand.get("serving_at"):
        raise ValueError("each candidate needs 'id' and 'serving_at'")
    delta = (anomaly - _parse_ts(cand["serving_at"], "serving_at")).total_seconds() / 60
    touches = cand.get("touches_signal_path")
    canary = cand.get("canary_regressed")
    reasons = []
    if delta < -CLOCK_SKEW_MIN:
        verdict = "COINCIDENCE"
        reasons.append(
            f"started serving {-delta:.0f}m AFTER the anomaly: cannot be the cause"
        )
    elif touches is False:
        verdict = "COINCIDENCE"
        reasons.append(
            "diff does not touch the signal path, its dependency, or its config"
        )
    elif delta <= LIKELY_WINDOW_MIN and touches is True:
        verdict = "LIKELY"
        reasons.append(
            f"anomaly {max(delta, 0):.0f}m after serving and the diff touches the signal path"
        )
        if canary is True:
            reasons.append(
                "canary regressed the same way: strongest correlation short of a revert test"
            )
    elif delta <= POSSIBLE_WINDOW_MIN:
        verdict = "POSSIBLE"
        reasons.append(
            f"anomaly {max(delta, 0):.0f}m after serving, inside the {POSSIBLE_WINDOW_MIN}m suspect window"
        )
        if touches is None:
            reasons.append("diff not read yet: timing alone never convicts")
        if canary is False:
            reasons.append(
                "canary was clean: argues against this candidate — check traffic/dependencies/platform"
            )
    else:
        verdict = "COINCIDENCE"
        reasons.append(
            f"anomaly {delta:.0f}m after serving, outside the {POSSIBLE_WINDOW_MIN}m window"
        )
    if cand.get("kind") == "config" and verdict != "COINCIDENCE":
        reasons.append("config push: counts as a deploy; historically under-suspected")
    if cand.get("dependency"):
        reasons.append(
            "dependency of the regressed service: its regression looks like your service's problem"
        )
    return {
        "id": cand["id"],
        "service": cand.get("service"),
        "kind": cand.get("kind", "deploy"),
        "delta_min": round(delta, 1),
        "verdict": verdict,
        "reasons": reasons,
    }


_RANK = {"LIKELY": 3, "POSSIBLE": 2, "COINCIDENCE": 1}


def correlate(payload):
    if not isinstance(payload, dict) or not payload.get("anomaly_start"):
        raise ValueError("input must be an object with 'anomaly_start'")
    anomaly = _parse_ts(payload["anomaly_start"], "anomaly_start")
    candidates = [assess_candidate(anomaly, c) for c in payload.get("candidates") or []]
    candidates.sort(key=lambda c: (-_RANK[c["verdict"]], abs(c["delta_min"])))
    verdict = candidates[0]["verdict"] if candidates else "NO_CANDIDATES"
    next_check = {
        "LIKELY": "hand the top candidate to rollback-call; do not roll back on correlation alone",
        "POSSIBLE": "read the top candidate's diff (touches_signal_path) and check its canary; that settles it",
        "COINCIDENCE": "stop suspecting these changes; look at traffic, dependencies, and the platform",
        "NO_CANDIDATES": "list deploys AND config pushes for the service and its direct dependencies in the 60m before the anomaly",
    }[verdict]
    return {
        "anomaly_start": payload["anomaly_start"],
        "verdict": verdict,
        "top_candidate": candidates[0]["id"] if candidates else None,
        "candidates": candidates,
        "caveats": [
            "correlation is not causation: LIKELY means 'worth a rollback decision', not 'proven'",
            "timestamps must be serving times, not deploy start times",
            "an unlisted config push or dependency deploy invalidates a COINCIDENCE verdict",
        ],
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
        result = correlate(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
