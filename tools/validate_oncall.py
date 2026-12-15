#!/usr/bin/env python3
"""Validate an ONCALL.md file against spec v0.1 (see ../spec/ONCALL.md).

Usage:
    python3 validate_oncall.py path/to/ONCALL.md [--today YYYY-MM-DD]
                               [--max-stale-days N] [--strict]

Output is JSON on stdout:
    {"file": ..., "valid": bool, "errors": [...], "warnings": [...],
     "sections_present": [...], "last_reviewed": "YYYY-MM-DD" | null}

Each error/warning is {"code": str, "message": str, "line": int | null}.

Exit codes: 0 = valid, 1 = invalid, 2 = could not read/parse arguments.
With --strict, warnings also make the file invalid (exit 1).

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date

# Canonical required sections and accepted aliases (lowercased headings).
REQUIRED_SECTIONS = {
    "Service": ["service", "overview", "about"],
    "SLOs": ["slos", "slo", "service level objectives", "service-level objectives"],
    "Dashboards": ["dashboards", "dashboard", "observability"],
    "Alerts": ["alerts", "alerting"],
    "Runbooks": ["runbooks", "runbook"],
    "Dependencies": ["dependencies", "dependency", "upstream dependencies"],
    "Rollback": ["rollback", "roll back", "reverting", "undoing a deploy"],
    "Escalation": [
        "escalation",
        "owners and escalation",
        "on-call and escalation",
        "contacts",
        "on-call",
        "oncall",
    ],
}

RECOMMENDED_SECTIONS = {
    "Known failure modes": ["known failure modes", "failure modes", "known issues"],
}

ALIAS_TO_CANONICAL = {}
for _canonical, _aliases in {**REQUIRED_SECTIONS, **RECOMMENDED_SECTIONS}.items():
    for _alias in _aliases:
        ALIAS_TO_CANONICAL[_alias] = _canonical

PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|lorem ipsum", re.IGNORECASE)
# Angle-bracket placeholders like <service-name>, excluding autolinks and
# common HTML tags.
ANGLE_PLACEHOLDER_RE = re.compile(r"<([a-z][a-z0-9 _-]{1,40})>")
HTML_TAGS = {
    "br",
    "hr",
    "p",
    "b",
    "i",
    "em",
    "strong",
    "code",
    "pre",
    "a",
    "img",
    "details",
    "summary",
    "sub",
    "sup",
    "kbd",
    "table",
    "tr",
    "td",
    "th",
}
LINK_RE = re.compile(r"!?\[(?P<text>[^\]]*)\]\((?P<url>[^)]*)\)")
UNCLOSED_LINK_RE = re.compile(r"!?\[[^\]]*\]\([^)]*$")
BARE_URL_RE = re.compile(r"(?<![(\[<\"'])\bhttps?://[^\s)\]]+")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
LAST_REVIEWED_RE = re.compile(
    r"last[_ ]reviewed\s*[:=]\s*\"?(\d{4}-\d{2}-\d{2})", re.IGNORECASE
)
SLO_NUMBER_RE = re.compile(r"\d+(\.\d+)?\s*(%|ms|s\b|sec|seconds|minutes|min\b)")
SEVERITY_RE = re.compile(
    r"\b(page|ticket|critical|warning|sev[0-9]|p[0-9])\b", re.IGNORECASE
)


def _issue(code, message, line=None):
    return {"code": code, "message": message, "line": line}


def strip_code_fences(lines):
    """Blank out fenced code blocks so headings/links inside are ignored."""
    out, in_fence = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append("")
        elif in_fence:
            out.append("")
        else:
            out.append(line)
    return out


def parse_front_matter(lines):
    """Return (dict, end_index). Empty dict if no front matter."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta = {}
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return meta, i + 1
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*$", lines[i])
        if m:
            meta[m.group(1).lower()] = m.group(2).strip().strip("\"'")
    return {}, 0  # unterminated front matter: treat as body


def parse_sections(lines, start):
    """Return (title_line_no or None, {canonical_or_raw_heading: (line_no, body_lines)})."""
    title_line = None
    sections = {}
    current = None
    for i in range(start, len(lines)):
        line = lines[i]
        h1 = re.match(r"^#\s+(.+?)\s*$", line)
        h2 = re.match(r"^##\s+(.+?)\s*$", line)
        if h1 and title_line is None:
            title_line = i + 1
            current = None
        elif h2:
            raw = h2.group(1).strip().rstrip("#").strip()
            key = ALIAS_TO_CANONICAL.get(raw.lower(), raw)
            current = key
            sections.setdefault(key, (i + 1, []))
        elif current is not None:
            sections[current][1].append((i + 1, line))
    return title_line, sections


def check_link(url, line_no, errors, warnings):
    url = url.strip()
    if not url:
        errors.append(_issue("malformed_link", "Link with empty URL", line_no))
        return
    if any(c.isspace() for c in url):
        errors.append(
            _issue("malformed_link", f"Link URL contains whitespace: {url!r}", line_no)
        )
        return
    if url.startswith(("#", "/", "./", "../", "mailto:")):
        return
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        if re.search(r"example\.(com|org|net)\b", url):
            warnings.append(
                _issue(
                    "example_link",
                    f"Link points at an example domain, likely a placeholder: {url}",
                    line_no,
                )
            )
        return
    if re.match(r"^https?:/[^/]", url) or url.startswith(("www.", "http:", "https:")):
        errors.append(_issue("malformed_link", f"Malformed URL: {url!r}", line_no))
        return
    first_segment = url.split("/")[0]
    if (
        "/" in url
        and re.fullmatch(r"[\w-]+(\.[\w-]+)+", first_segment)
        and not first_segment.endswith((".md", ".txt", ".yaml", ".yml", ".json"))
    ):
        # Looks like a bare domain/path with no scheme, e.g. grafana.internal/d/x
        errors.append(
            _issue(
                "malformed_link",
                f"Link URL has no scheme (add https:// or make it a relative path): {url!r}",
                line_no,
            )
        )
        return
    # Otherwise treat as a relative path into the repo: fine.


def validate(text, today=None, max_stale_days=180):
    today = today or date.today()
    errors, warnings = [], []
    raw_lines = text.splitlines()
    lines = strip_code_fences(raw_lines)

    meta, body_start = parse_front_matter(lines)
    title_line, sections = parse_sections(lines, body_start)

    if title_line is None:
        errors.append(
            _issue(
                "missing_title", "Missing level-1 title heading (# ONCALL — <service>)"
            )
        )

    # --- metadata / staleness ---
    last_reviewed = None
    reviewed_raw = meta.get("last_reviewed")
    if not reviewed_raw:
        m = LAST_REVIEWED_RE.search(text)
        reviewed_raw = m.group(1) if m else None
    if not meta:
        warnings.append(
            _issue(
                "missing_front_matter",
                "No YAML front matter; spec asks for service, owner, last_reviewed, spec_version",
            )
        )
    else:
        for field in ("service", "owner", "spec_version"):
            if not meta.get(field):
                warnings.append(
                    _issue("missing_metadata", f"Front matter is missing '{field}'")
                )
        version = meta.get("spec_version", "")
        if version and version != "0.1":
            warnings.append(
                _issue(
                    "unknown_spec_version",
                    f"spec_version is {version!r}; this validator implements spec 0.1",
                )
            )
    if not reviewed_raw:
        warnings.append(
            _issue(
                "missing_last_reviewed",
                "No last_reviewed date found (front matter or 'Last reviewed: YYYY-MM-DD')",
            )
        )
    else:
        try:
            last_reviewed = date.fromisoformat(reviewed_raw)
        except ValueError:
            errors.append(
                _issue(
                    "invalid_last_reviewed",
                    f"last_reviewed is not a valid ISO date: {reviewed_raw!r}",
                )
            )
        else:
            age = (today - last_reviewed).days
            if age < 0:
                warnings.append(
                    _issue(
                        "future_last_reviewed",
                        f"last_reviewed {reviewed_raw} is in the future",
                    )
                )
            elif age > max_stale_days:
                warnings.append(
                    _issue(
                        "stale_last_reviewed",
                        f"last_reviewed {reviewed_raw} is {age} days old "
                        f"(> {max_stale_days}); verify the file and bump the date",
                    )
                )

    # --- required sections ---
    for canonical in REQUIRED_SECTIONS:
        if canonical not in sections:
            errors.append(
                _issue("missing_section", f"Missing required section: ## {canonical}")
            )
        else:
            line_no, body = sections[canonical]
            if not any(text_line.strip() for _, text_line in body):
                errors.append(
                    _issue(
                        "empty_section",
                        f"Required section ## {canonical} is empty",
                        line_no,
                    )
                )

    for canonical in RECOMMENDED_SECTIONS:
        if canonical not in sections:
            warnings.append(
                _issue(
                    "missing_recommended_section",
                    f"Missing recommended section: ## {canonical}",
                )
            )

    # --- section content quality ---
    def section_text(name):
        if name not in sections:
            return ""
        return "\n".join(t for _, t in sections[name][1])

    if "Dashboards" in sections and not LINK_RE.search(section_text("Dashboards")):
        warnings.append(
            _issue(
                "no_dashboard_links",
                "Dashboards section contains no links",
                sections["Dashboards"][0],
            )
        )
    if "Runbooks" in sections and not LINK_RE.search(section_text("Runbooks")):
        warnings.append(
            _issue(
                "no_runbook_links",
                "Runbooks section contains no links (if none exist yet, say so explicitly)",
                sections["Runbooks"][0],
            )
        )
    if "SLOs" in sections:
        slo_text = section_text("SLOs")
        if (
            slo_text.strip()
            and not SLO_NUMBER_RE.search(slo_text)
            and "no formal slo" not in slo_text.lower()
        ):
            warnings.append(
                _issue(
                    "slo_without_target",
                    "SLOs section has no numeric target (e.g. 99.9%, p95 < 300 ms) "
                    "and does not say there is no formal SLO yet",
                    sections["SLOs"][0],
                )
            )
    if "Alerts" in sections:
        alert_text = section_text("Alerts")
        if alert_text.strip() and not SEVERITY_RE.search(alert_text):
            warnings.append(
                _issue(
                    "alerts_without_severity",
                    "Alerts section does not mention severity (page / ticket / sev)",
                    sections["Alerts"][0],
                )
            )

    # --- placeholders and links, line by line ---
    for i, line in enumerate(lines, start=1):
        if PLACEHOLDER_RE.search(line):
            errors.append(
                _issue(
                    "placeholder", f"Placeholder text left in file: {line.strip()!r}", i
                )
            )
        for m in ANGLE_PLACEHOLDER_RE.finditer(line):
            if m.group(1).lower() not in HTML_TAGS and "://" not in m.group(0):
                errors.append(
                    _issue(
                        "placeholder",
                        f"Angle-bracket placeholder left in file: <{m.group(1)}>",
                        i,
                    )
                )
        for m in LINK_RE.finditer(line):
            check_link(m.group("url"), i, errors, warnings)
        # A [text](url with no closing paren on the line.
        remainder = LINK_RE.sub("", line)
        if UNCLOSED_LINK_RE.search(remainder):
            errors.append(_issue("malformed_link", "Unclosed Markdown link", i))
        if BARE_URL_RE.search(remainder):
            warnings.append(
                _issue(
                    "bare_url", "Bare URL; use a Markdown link with descriptive text", i
                )
            )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "sections_present": sorted(sections.keys()),
        "last_reviewed": last_reviewed.isoformat() if last_reviewed else None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate an ONCALL.md file (spec v0.1)."
    )
    parser.add_argument("path", help="Path to ONCALL.md, or - for stdin")
    parser.add_argument(
        "--today", help="Override today's date (YYYY-MM-DD), for testing"
    )
    parser.add_argument(
        "--max-stale-days",
        type=int,
        default=180,
        help="Warn if last_reviewed is older than this (default 180)",
    )
    parser.add_argument(
        "--strict", action="store_true", help="Treat warnings as failures"
    )
    args = parser.parse_args(argv)

    today = None
    if args.today:
        try:
            today = date.fromisoformat(args.today)
        except ValueError:
            print(
                json.dumps(
                    {
                        "file": args.path,
                        "valid": False,
                        "errors": [
                            _issue(
                                "bad_argument",
                                f"--today is not YYYY-MM-DD: {args.today!r}",
                            )
                        ],
                        "warnings": [],
                    }
                )
            )
            return 2

    try:
        if args.path == "-":
            text = sys.stdin.read()
        else:
            with open(args.path, encoding="utf-8") as fh:
                text = fh.read()
    except OSError as exc:
        print(
            json.dumps(
                {
                    "file": args.path,
                    "valid": False,
                    "errors": [_issue("unreadable", str(exc))],
                    "warnings": [],
                }
            )
        )
        return 2

    result = validate(text, today=today, max_stale_days=args.max_stale_days)
    result = {"file": args.path, **result}
    if args.strict and result["warnings"]:
        result["valid"] = False
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
