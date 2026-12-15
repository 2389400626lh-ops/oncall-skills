#!/usr/bin/env python3
"""Lint a postmortem markdown file for structure and blameless language. JSON out.

Usage: postmortem_lint.py [postmortem.md|-]   (default: stdin)
Exit: 0 = no errors (warnings allowed), 1 = errors found, 2 = invalid input.

Checks: required sections, timestamped timeline, impact with numbers,
action items each carrying an owner and a date (max 5 recommended),
blame language, "human error" as a root cause, leftover placeholders.
A linter cannot judge honesty; it catches the omissions that make a
postmortem useless.
"""

import json
import re
import sys

REQUIRED = {
    "summary": r"summary",
    "impact": r"impact",
    "timeline": r"timeline",
    "root_causes": r"root causes?|contributing factors",
    "what_went_well": r"what went well|went well",
    "what_went_badly": r"what went (badly|wrong)|went (badly|wrong)",
    "action_items": r"action items?",
}
BLAME_WORDS = [
    "blame",
    "fault of",
    "negligent",
    "careless",
    "stupid",
    "incompetent",
    "should have known",
    "failed to notice",
    "human error",
]
OWNER_RE = re.compile(r"(@[\w.-]+|owner\s*[:=]\s*\S+)", re.I)
DATE_RE = re.compile(
    r"(\b\d{4}-\d{2}-\d{2}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b|\bdue\s+\S+)",
    re.I,
)
TIMESTAMP_RE = re.compile(r"\b\d{1,2}:\d{2}\b")
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|XXX|<[^>\n]+>)\b")


def _sections(text):
    """Map lowercased heading -> body text (until next heading of any level)."""
    parts = re.split(r"(?m)^#{1,6}\s+(.*)$", text)
    sections = {}
    for i in range(1, len(parts) - 1, 2):
        sections[parts[i].strip().lower()] = parts[i + 1]
    return sections


def _find(sections, pattern):
    for heading, body in sections.items():
        if re.search(pattern, heading):
            return body
    return None


def lint(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("postmortem text is empty")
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
                f"no '{name.replace('_', ' ')}' section heading found",
            )
        elif len(bodies[name].strip()) < 20:
            add(
                f"thin_{name}",
                "warn",
                f"'{name.replace('_', ' ')}' section is nearly empty",
            )

    if bodies.get("impact") and not re.search(r"\d", bodies["impact"]):
        add(
            "impact_no_numbers",
            "error",
            "impact section has no numbers: error rate, minutes, users, or % — adjectives are not impact",
        )
    if bodies.get("timeline"):
        stamps = TIMESTAMP_RE.findall(bodies["timeline"])
        if len(stamps) < 3:
            add(
                "timeline_thin",
                "warn",
                f"timeline has {len(stamps)} timestamp(s); a real timeline has detection, mitigation, and resolution at minimum",
            )

    action_count = 0
    if bodies.get("action_items"):
        items = [
            ln.strip()
            for ln in bodies["action_items"].splitlines()
            if re.match(r"\s*[-*]\s+\S", ln)
        ]
        action_count = len(items)
        if action_count == 0:
            add("no_action_items", "error", "action-items section lists no items")
        if action_count > 5:
            add(
                "too_many_action_items",
                "warn",
                f"{action_count} action items: cap at 5 — fifteen actions means zero get done",
            )
        for item in items:
            if not OWNER_RE.search(item):
                add(
                    "action_no_owner",
                    "error",
                    f"action item has no owner (@name or owner:): {item[:80]}",
                )
            if not DATE_RE.search(item):
                add("action_no_date", "error", f"action item has no date: {item[:80]}")

    lowered = text.lower()
    for word in BLAME_WORDS:
        if word in lowered:
            if (
                word == "human error"
                and bodies.get("root_causes")
                and "human error" in bodies["root_causes"].lower()
            ):
                add(
                    "human_error_root_cause",
                    "error",
                    "'human error' in root causes: it labels a system that let a human make an unrecoverable mistake — keep digging",
                )
            else:
                add(
                    "blame_language",
                    "warn",
                    f"blame language found: {word!r} — rewrite as a system problem",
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
        "action_items": action_count,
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
