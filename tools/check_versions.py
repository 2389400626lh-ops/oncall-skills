#!/usr/bin/env python3
"""Fail if version metadata drifts between the changelog and manifests.

The latest released version in CHANGELOG.md is the source of truth.
plugin.json, .claude-plugin/plugin.json, and both version fields in
.claude-plugin/marketplace.json must match it. (Marketplace metadata
advertised 0.1.0 after the 0.2.0 release; this check exists so that
class of drift fails CI instead of shipping.)

Exit: 0 = consistent, 1 = drift found, 2 = could not read/parse.
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def changelog_version(text):
    match = re.search(r"^## \[(\d+\.\d+\.\d+)\]", text, re.MULTILINE)
    return match.group(1) if match else None


def manifest_versions(root):
    versions = {}
    for rel in ("plugin.json", ".claude-plugin/plugin.json"):
        versions[rel] = json.loads((root / rel).read_text())["version"]
    marketplace = json.loads((root / ".claude-plugin/marketplace.json").read_text())
    versions[".claude-plugin/marketplace.json metadata"] = marketplace["metadata"][
        "version"
    ]
    for plugin in marketplace["plugins"]:
        versions[f".claude-plugin/marketplace.json plugin {plugin['name']}"] = plugin[
            "version"
        ]
    return versions


def check(root):
    expected = changelog_version((root / "CHANGELOG.md").read_text())
    if expected is None:
        return ["CHANGELOG.md has no released version heading"]
    problems = []
    for where, version in manifest_versions(root).items():
        if version != expected:
            problems.append(f"{where}: {version} != changelog {expected}")
    return problems


def main():
    try:
        problems = check(ROOT)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    if problems:
        for problem in problems:
            print(f"version drift: {problem}", file=sys.stderr)
        return 1
    print("versions consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
