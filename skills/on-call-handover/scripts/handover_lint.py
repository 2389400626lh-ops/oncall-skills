#!/usr/bin/env python3
"""Lint an on-call handover note for completeness. Stdlib only, JSON out.

Usage: handover_lint.py [handover.md|-]   (default: stdin)
Exit: 0 = no errors (warnings allowed), 1 = errors found, 2 = invalid input.

Required sections (write "none" explicitly rather than omitting):
open incidents, watch items, recent deploys, known-flaky alerts,
pending actions, context. Pending actions need owner + time; watch
items need a threshold or a check time; an in-flight sev-1 needs a
live-call note.
"""

import json
import re
import sys

REQUIRED = {
    "open_incidents": r"open incidents?",
    "watch_items": r"watch items?",
    "recent_deploys": r"recent deploys?",
    "known_flaky_alerts": r"(known[- ]?flaky|flaky alerts?)",
    "pending_actions": r"pending actions?",
    "context": r"context",
}
OWNER_RE = re.compile(r"(@[\w.-]+|owner\s*[:=]\s*\S+)", re.I)
TIME_RE = re.compile(
    r"(\b\d{1,2}:\d{2}\b|\b\d{4}-\d{2}-\d{2}\b|\bdue\s+\S+|\bby\s+\S+)", re.I
)
THRESHOLD_RE = re.compile(r"(>|<|above|below|exceeds?|threshold|page|escalate)", re.I)
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|XXX|<[^>\n]+>)\b")


def _sections(text):
    parts = re.split(r"(?m)^#{1,6}\s+(.*)$", text)
    return {parts[i].strip().lower(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def _find(sections, pattern):
    for heading, body in sections.items():
        if re.search(pattern, heading):
            return body
    return None


def _bullets(body):
    return [
        ln.strip() for ln in (body or "").splitlines() if re.match(r"\s*[-*]\s+\S", ln)
    ]


def _is_none(body):
    return bool(re.search(r"(?im)^\s*[-*]?\s*none\b", body or ""))


def lint(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("handover text is empty")
    sections = _sections(text)
    findings = []

    def add(code, severity, message):
        findings.append({"code": code, "severity": severity, "message": message})

    bodies = {}
    for name, pattern in REQUIRED.items():
        bodies[name] = _find(sections, pattern)
        if bodies[name] is None:
            add(
                f"missing_{name}",
                "error",
                f"no '{name.replace('_', ' ')}' section: write it, even if the answer is 'none'",
            )
        elif not bodies[name].strip():
            add(
                f"empty_{name}",
                "error",
                f"'{name.replace('_', ' ')}' section is empty: write 'none' explicitly if there is nothing",
            )

    watch = _bullets(bodies.get("watch_items"))
    for item in watch:
        if _is_none(item):
            continue
        if not TIME_RE.search(item):
            add(
                "watch_no_check_time",
                "warn",
                f"watch item has no check time: {item[:80]}",
            )
        if not THRESHOLD_RE.search(item):
            add(
                "watch_no_threshold",
                "warn",
                f"watch item has no escalation threshold ('page if above X'): {item[:80]}",
            )

    for item in _bullets(bodies.get("pending_actions")):
        if _is_none(item):
            continue
        if not OWNER_RE.search(item):
            add("action_no_owner", "error", f"pending action has no owner: {item[:80]}")
        if not TIME_RE.search(item):
            add(
                "action_no_time",
                "error",
                f"pending action has no due time: {item[:80]}",
            )

    incidents = bodies.get("open_incidents") or ""
    if re.search(r"sev[- ]?1", incidents, re.I) and not re.search(
        r"(live call|phone call|video call|call with|huddle|walkthrough|walked through)",
        text,
        re.I,
    ):
        add(
            "sev1_no_live_handover",
            "error",
            "sev-1 in flight but no live-call handover mentioned: a note alone is not a sev-1 handover",
        )

    if (
        re.search(r"everything is fine|all (is )?quiet|nothing to report", text, re.I)
        and watch
        and not _is_none(bodies.get("watch_items"))
    ):
        add(
            "fine_but_watch_items",
            "warn",
            "'everything is fine' while watch items exist: list them as the headline, not a footnote",
        )

    for m in PLACEHOLDER_RE.finditer(text):
        add("placeholder", "warn", f"leftover placeholder: {m.group(0)}")

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "pass": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "sections_found": sorted(k for k, v in bodies.items() if v is not None),
        "watch_items": len([w for w in watch if not _is_none(w)]),
        "pending_actions": len(
            [a for a in _bullets(bodies.get("pending_actions")) if not _is_none(a)]
        ),
        "findings": findings,
    }


def main(argv):
    if len(argv) > 2 or (len(argv) == 2 and argv[1] in ("-h", "--help")):
        print(__doc__)
        return 0 if len(argv) == 2 else 2
    try:
        text = (
            sys.stdin.read()
            if len(argv) == 1 or argv[1] == "-"
            else open(argv[1]).read()
        )
        result = lint(text)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
