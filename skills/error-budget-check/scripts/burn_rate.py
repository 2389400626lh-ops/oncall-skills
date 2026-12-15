#!/usr/bin/env python3
"""Error-budget / burn-rate check with multi-window alerting. JSON in/out.

Usage: burn_rate.py [input.json|-]   (default: stdin)
Exit: 0 = verdict produced, 2 = invalid input.

Input:
  slo_target       0.999 or 99.9
  window_days      SLO window, e.g. 30
  windows[]        {label, hours, good, total}  e.g. 1h/6h/24h/72h slices
  consumed_fraction_of_budget  0..>1, if known; OR
  slo_window_events {good, total, projected_total} to derive it.
  policy (optional) {freeze_below_remaining_fraction: 0.25,
                     caution_below_remaining_fraction: 0.5}

Multi-window thresholds follow the Google SRE Workbook alerting table
(burn rate, long+short window, budget consumed, severity):
  14.4x  1h/5m   2%  page    6x  6h/30m  5%  page
   3x    24h/2h 10%  ticket  1x  72h/6h  10%  ticket
With only long windows supplied, classification uses the long window and
says so; add the short window before paging a human on it.
"""

import json
import sys

ALERT_TABLE = [
    # burn threshold, long window hours, severity, budget % consumed in window
    (14.4, 1, "page", 2),
    (6.0, 6, "page", 5),
    (3.0, 24, "ticket", 10),
    (1.0, 72, "ticket", 10),
]


def _target(value):
    if not isinstance(value, (int, float)):
        raise ValueError("slo_target must be a number like 0.999 or 99.9")
    target = value / 100 if value > 1 else value
    if not 0 < target < 1:
        raise ValueError("slo_target must be between 0 and 1 (or 0 and 100)")
    return target


def burn_rate(inp):
    if not isinstance(inp, dict):
        raise ValueError("input must be a JSON object")
    target = _target(inp.get("slo_target"))
    allowed = 1 - target
    window_days = inp.get("window_days", 30)
    if not isinstance(window_days, (int, float)) or window_days <= 0:
        raise ValueError("window_days must be positive")
    policy = inp.get("policy") or {}
    freeze_below = policy.get("freeze_below_remaining_fraction", 0.25)
    caution_below = policy.get("caution_below_remaining_fraction", 0.5)

    windows, findings = [], []
    for w in inp.get("windows") or []:
        good, total, hours = w.get("good"), w.get("total"), w.get("hours")
        if (
            not all(isinstance(x, (int, float)) for x in (good, total, hours))
            or total <= 0
            or hours <= 0
        ):
            raise ValueError(
                f"window {w.get('label')!r} needs numeric good, total>0, hours>0"
            )
        if good < 0 or good > total:
            raise ValueError(
                f"window {w.get('label')!r}: good must be within [0, total]"
            )
        error_ratio = (total - good) / total
        windows.append(
            {
                "label": w.get("label", f"{hours}h"),
                "hours": hours,
                "error_ratio": round(error_ratio, 6),
                "burn_rate": round(error_ratio / allowed, 3),
            }
        )
    if not windows:
        findings.append(
            "no burn windows supplied: budget remaining alone cannot separate fast burn from slow burn"
        )

    alerts = []
    for threshold, hours, severity, pct in ALERT_TABLE:
        match = next((w for w in windows if w["hours"] == hours), None)
        if match and match["burn_rate"] >= threshold:
            alerts.append(
                {
                    "severity": severity,
                    "burn_rate": match["burn_rate"],
                    "window_hours": hours,
                    "threshold": threshold,
                    "budget_consumed_in_window_pct": pct,
                    "note": "long window only; confirm the paired short window before paging"
                    if severity == "page"
                    else "ticket-level: owner + date, not a page",
                }
            )

    consumed = inp.get("consumed_fraction_of_budget")
    if consumed is None and isinstance(inp.get("slo_window_events"), dict):
        ev = inp["slo_window_events"]
        good, total = ev.get("good"), ev.get("total")
        projected = ev.get("projected_total", total)
        if (
            not all(isinstance(x, (int, float)) for x in (good, total, projected))
            or projected <= 0
        ):
            raise ValueError(
                "slo_window_events needs numeric good, total, projected_total>0"
            )
        consumed = (total - good) / (allowed * projected)
    remaining = None
    if isinstance(consumed, (int, float)):
        remaining = 1 - consumed
    else:
        findings.append(
            "budget remaining unknown: supply consumed_fraction_of_budget or slo_window_events"
        )

    budget_minutes = allowed * window_days * 24 * 60
    remaining_minutes = (
        round(remaining * budget_minutes, 1) if remaining is not None else None
    )
    slow = next((w for w in windows if w["hours"] == 72), None) or (
        windows[-1] if windows else None
    )
    days_to_zero = None
    if remaining is not None and slow and slow["burn_rate"] > 0:
        days_to_zero = round(max(remaining, 0) * window_days / slow["burn_rate"], 1)

    page = any(a["severity"] == "page" for a in alerts)
    if page:
        call, why = (
            "PAGE_INCIDENT",
            "fast burn at page threshold: this is incident response, not a freeze debate",
        )
    elif remaining is not None and remaining <= 0:
        call, why = (
            "FREEZE_FEATURE_DEPLOYS",
            "budget exhausted: feature deploys freeze; bug/security/rollback-enabling fixes still ship",
        )
    elif (
        remaining is not None
        and remaining < freeze_below
        and slow
        and slow["burn_rate"] >= 1
    ):
        call, why = (
            "FREEZE_FEATURE_DEPLOYS",
            (
                f"only {remaining:.0%} of budget left and still burning at "
                f"{slow['burn_rate']}x on the slow window"
            ),
        )
    elif (remaining is not None and remaining < caution_below) or alerts:
        call, why = (
            "SHIP_WITH_CAUTION",
            "budget or burn rate is in the caution zone: ship, but the burn gets an owner and a date",
        )
    elif remaining is None:
        call, why = (
            "SHIP_WITH_CAUTION",
            "remaining budget unknown: do not claim SHIP on missing data",
        )
    else:
        call, why = "SHIP", "budget healthy and no burn-rate alert threshold crossed"

    return {
        "slo_target": round(target, 6),
        "window_days": window_days,
        "budget_minutes_total": round(budget_minutes, 1),
        "budget_remaining_fraction": round(remaining, 4)
        if remaining is not None
        else None,
        "budget_remaining_minutes": remaining_minutes,
        "windows": windows,
        "alerts": alerts,
        "days_to_zero_at_slow_burn": days_to_zero,
        "call": call,
        "reason": why,
        "findings": findings,
        "policy_applied": {
            "freeze_below_remaining_fraction": freeze_below,
            "caution_below_remaining_fraction": caution_below,
        },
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
        result = burn_rate(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
