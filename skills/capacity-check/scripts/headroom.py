#!/usr/bin/env python3
"""Capacity headroom / days-to-saturation. Stdlib only, JSON in/out.

Usage: headroom.py [input.json|-]   (default: stdin)
Exit: 0 = verdict produced, 2 = invalid input.

Input:
  resource                 name of the limiting resource
  peak_util_pct            utilization at PEAK (average is rejected as a basis
                           only by convention here — the field name is the guard)
  saturation_pct           util where it degrades (default 85; queueing delay
                           is already ~6x at 85% and ~10x at 90%)
  growth_pct_points_per_week   linear growth, OR
  growth_relative_pct_per_week exponential growth
  projected_load_multiplier    expected load / current load (default 1.0)
  lead_time_days           time to add capacity (procure/raise a limit/ship)
"""

import json
import math
import sys


def headroom(inp):
    if not isinstance(inp, dict):
        raise ValueError("input must be a JSON object")
    peak = inp.get("peak_util_pct")
    if not isinstance(peak, (int, float)) or not 0 <= peak <= 100:
        raise ValueError(
            "peak_util_pct must be a number in [0, 100] (peak, not average)"
        )
    saturation = inp.get("saturation_pct", 85)
    if not isinstance(saturation, (int, float)) or not 0 < saturation <= 100:
        raise ValueError("saturation_pct must be in (0, 100]")
    multiplier = inp.get("projected_load_multiplier", 1.0)
    lead = inp.get("lead_time_days")
    linear = inp.get("growth_pct_points_per_week")
    relative = inp.get("growth_relative_pct_per_week")
    findings = []

    projected_util = peak * multiplier
    max_multiplier = saturation / peak if peak > 0 else None

    days_to_saturation = None
    if peak >= saturation:
        days_to_saturation = 0.0
    elif isinstance(linear, (int, float)) and linear > 0:
        days_to_saturation = (saturation - peak) / (linear / 7)
    elif isinstance(relative, (int, float)) and relative > 0 and peak > 0:
        days_to_saturation = (
            7 * math.log(saturation / peak) / math.log(1 + relative / 100)
        )
    if days_to_saturation is None:
        findings.append(
            "no positive growth rate supplied: days-to-saturation unknown, verdict rests on projected load only"
        )
    if lead is None:
        findings.append(
            "lead_time_days not supplied: cannot tell whether you can react in time"
        )

    # M/M/1 queueing intuition: mean delay scales ~ rho/(1-rho).
    def delay_factor(util_pct):
        rho = min(util_pct, 99.9) / 100
        return round(rho / (1 - rho), 1) if rho > 0 else 0.0

    reasons = []
    if projected_util >= saturation:
        verdict = "AT_RISK"
        reasons.append(
            f"projected peak util {projected_util:.0f}% >= saturation {saturation:.0f}%"
        )
    elif (
        days_to_saturation is not None
        and isinstance(lead, (int, float))
        and days_to_saturation < lead
    ):
        verdict = "AT_RISK"
        reasons.append(
            f"saturates in {days_to_saturation:.0f}d but capacity lead time is {lead:.0f}d: already too late to react"
        )
    elif projected_util >= saturation - 10:
        verdict = "TIGHT"
        reasons.append(
            f"projected peak util {projected_util:.0f}% within 10 points of saturation {saturation:.0f}%"
        )
    elif (
        days_to_saturation is not None
        and isinstance(lead, (int, float))
        and days_to_saturation < 2 * lead
    ):
        verdict = "TIGHT"
        reasons.append(
            f"saturates in {days_to_saturation:.0f}d, under 2x the {lead:.0f}d lead time: start the capacity work now"
        )
    elif days_to_saturation is not None and days_to_saturation < 90:
        verdict = "TIGHT"
        reasons.append(f"saturates in {days_to_saturation:.0f}d at current growth")
    else:
        verdict = "SAFE"
        reasons.append(
            f"projected peak util {projected_util:.0f}% vs saturation {saturation:.0f}%"
            + (
                f", {days_to_saturation:.0f}d to saturation"
                if days_to_saturation is not None
                else ""
            )
        )

    return {
        "resource": inp.get("resource", "unnamed"),
        "peak_util_pct": peak,
        "saturation_pct": saturation,
        "headroom_pct_points": round(saturation - peak, 1),
        "projected_load_multiplier": multiplier,
        "projected_peak_util_pct": round(projected_util, 1),
        "max_load_multiplier_before_saturation": round(max_multiplier, 2)
        if max_multiplier
        else None,
        "days_to_saturation": round(days_to_saturation, 1)
        if days_to_saturation is not None
        else None,
        "lead_time_days": lead,
        "queueing_delay_factor_now": delay_factor(peak),
        "queueing_delay_factor_projected": delay_factor(projected_util),
        "verdict": verdict,
        "reasons": reasons,
        "findings": findings,
        "caveats": [
            "linear util-vs-load assumption: caches, retries, and downstream limits break it, usually for the worse",
            "this is one resource; the limiting resource is often a dependency's limit, not your CPU",
            "headroom is a measurement with an expiry date (the growth rate), not a property",
        ],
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
        result = headroom(json.loads(raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
