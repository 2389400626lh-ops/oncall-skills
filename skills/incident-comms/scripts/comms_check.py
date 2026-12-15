#!/usr/bin/env python3
"""Check an incident update before sending it; cadence helper included. JSON in/out.

Usage: comms_check.py [update.json|-]   (default: stdin)
Exit: 0 = ready to send, 1 = not ready / overdue, 2 = invalid input.

Input:
  impact            what users experience, quantified if known (str)
  status            investigating|identified|mitigating|monitoring|resolved
  next_update_at    ISO-8601 (a time, not "soon"); required unless resolved
  workaround        str, or "none known" stated explicitly
  known, unknown    facts vs open questions (str or list)
  audience          responders|leadership|users (default users: strictest)
  severity          sev1|sev2|sev3 (cadence default 30/60/120m)
  declared_at, last_update_at, now   ISO-8601, for cadence math
  cadence_min       override
  text              optional draft text, scanned for ETA promises and
                    unproven-cause claims (non-responder audiences)
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone

STATUSES = {"investigating", "identified", "mitigating", "monitoring", "resolved"}
CADENCE = {"sev1": 30, "sev2": 60, "sev3": 120}
FIRST_UPDATE_MIN = 15
ETA_RE = re.compile(
    r"\b(eta|will be (fixed|resolved|restored) (by|in)|fixed by \d|back (up|online) by)\b",
    re.I,
)
CAUSE_RE = re.compile(r"\b(caused by|root cause is|because of the deploy)\b", re.I)


def _parse_ts(value, field):
    if value is None:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} is not ISO-8601: {value!r}") from None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def check(inp):
    if not isinstance(inp, dict):
        raise ValueError("input must be a JSON object")
    findings = []

    def add(code, severity, message):
        findings.append({"code": code, "severity": severity, "message": message})

    status = str(inp.get("status", "")).lower() or None
    audience = str(inp.get("audience", "users")).lower()
    if status not in STATUSES:
        add(
            "bad_status",
            "error",
            f"status {status!r} must be one of {sorted(STATUSES)}",
        )
    impact = inp.get("impact")
    if not impact or not str(impact).strip():
        add(
            "no_impact",
            "error",
            "no impact statement: say what users experience, or 'impact still being assessed'",
        )
    elif re.search(r"no (user )?impact", str(impact), re.I) and not inp.get("known"):
        add(
            "no_impact_unproven",
            "warn",
            "'no impact' claimed with no supporting facts in 'known': unknown is not none",
        )
    elif not re.search(r"\d|%|all|some|most", str(impact), re.I):
        add(
            "impact_unquantified",
            "warn",
            "impact has no quantity (how many / how much): add one or say it is being assessed",
        )
    if not inp.get("known"):
        add(
            "no_known_facts",
            "warn",
            "'known' is empty: separate facts from open questions explicitly",
        )
    if not inp.get("unknown") and status not in ("resolved", None):
        add(
            "no_unknowns",
            "warn",
            "'unknown' is empty mid-incident: naming open questions prevents speculation filling the gap",
        )
    if inp.get("workaround") is None and status not in ("resolved", None):
        add(
            "workaround_unstated",
            "warn",
            "workaround not stated: write the workaround or 'none known'",
        )

    now = _parse_ts(inp.get("now"), "now") or datetime.now(timezone.utc)
    next_update = _parse_ts(inp.get("next_update_at"), "next_update_at")
    if status != "resolved":
        if next_update is None:
            add(
                "no_next_update",
                "error",
                "no next_update_at: promise the next update time, never a fix ETA",
            )
        elif next_update <= now:
            add("next_update_in_past", "error", "next_update_at is not in the future")

    text = inp.get("text") or ""
    if text and ETA_RE.search(text):
        add(
            "eta_promised",
            "error",
            "draft promises a resolution ETA: replace it with the next update time",
        )
    if text and audience != "responders" and CAUSE_RE.search(text):
        add(
            "unproven_cause",
            "error",
            f"draft states a cause to a {audience} audience: hypotheses stay in the responder channel until proven",
        )

    cadence = inp.get("cadence_min") or CADENCE.get(
        str(inp.get("severity", "")).lower(), 30
    )
    declared = _parse_ts(inp.get("declared_at"), "declared_at")
    last = _parse_ts(inp.get("last_update_at"), "last_update_at")
    overdue_by = None
    if status != "resolved":
        if last is not None:
            overdue_by = (now - last).total_seconds() / 60 - cadence
        elif declared is not None:
            overdue_by = (now - declared).total_seconds() / 60 - FIRST_UPDATE_MIN
            if overdue_by > 0:
                add(
                    "first_update_late",
                    "error",
                    f"first update is {overdue_by:.0f}m past the {FIRST_UPDATE_MIN}m target",
                )
        if last is not None and overdue_by is not None and overdue_by > 0:
            add(
                "cadence_overdue",
                "error",
                f"{overdue_by:.0f}m past the {cadence}m cadence: 'still investigating' on schedule beats silence",
            )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "ready": errors == 0,
        "status": status,
        "audience": audience,
        "cadence_min": cadence,
        "suggested_next_update_at": (now + timedelta(minutes=cadence)).isoformat()
        if status != "resolved"
        else None,
        "overdue_by_min": round(overdue_by, 1)
        if overdue_by is not None and overdue_by > 0
        else 0,
        "findings": findings,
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
        result = check(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
