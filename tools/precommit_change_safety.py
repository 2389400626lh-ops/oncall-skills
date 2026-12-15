#!/usr/bin/env python3
"""pre-commit hook entry point for the change-safety checker.

Checks the change you are about to commit with the same deterministic
rules as the GitHub Action: staged changes if anything is staged,
otherwise the working tree against HEAD (so `pre-commit run
--all-files` still checks something real instead of passing vacuously).

Usage (via .pre-commit-config.yaml, see docs/pre-commit.md):
    - id: change-safety
      args: [--fail-on, high]   # optional; default high

Filenames passed by pre-commit scope the diff to those paths.
Exit codes mirror risk_check.py: 0 = below --fail-on (or no changes),
2 = risk at/above --fail-on, 1 = input error. Read-only; no network.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "skills" / "change-safety" / "scripts" / "risk_check.py"
SEVERITIES = ("low", "medium", "high", "critical")


def git_diff(args):
    result = subprocess.run(
        ["git", "diff", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git diff failed")
    return result.stdout


def staged_or_worktree_diff(filenames):
    pathspec = ["--", *filenames] if filenames else []
    staged = git_diff(["--cached", *pathspec])
    if staged.strip():
        return staged
    # Nothing staged (e.g. `pre-commit run --all-files`): check the
    # working tree against HEAD. Before the first commit there is no
    # HEAD; diff against the empty tree so new files are still checked.
    try:
        return git_diff(["HEAD", *pathspec])
    except RuntimeError:
        empty_tree = subprocess.run(
            ["git", "hash-object", "-t", "tree", "/dev/null"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        return git_diff([empty_tree, *pathspec]) if empty_tree else ""


def run_checker(diff, fail_on):
    return subprocess.run(
        [sys.executable, str(CHECKER), "--diff", "-", "--fail-on", fail_on],
        input=diff,
        capture_output=True,
        text=True,
        check=False,
    )


def summarize(report):
    lines = [
        f"change-safety: risk_level={report.get('risk_level', 'none')} "
        f"gate={report.get('gate', '')} "
        f"findings={len(report.get('findings', []))}"
    ]
    for finding in report.get("findings", []):
        lines.append(
            f"  [{finding.get('severity', '')}] {finding.get('rule', '')}: "
            f"{finding.get('evidence', '')}"
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gate the staged change with the change-safety checker."
    )
    parser.add_argument(
        "--fail-on",
        choices=SEVERITIES,
        default="high",
        help="exit 2 if risk is at or above this level (default high)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the checker's full JSON report instead of a summary",
    )
    parser.add_argument(
        "filenames",
        nargs="*",
        help="paths passed by pre-commit; scope the diff to them",
    )
    args = parser.parse_args(argv)

    try:
        diff = staged_or_worktree_diff(args.filenames)
    except (OSError, RuntimeError) as exc:
        print(f"change-safety: {exc}", file=sys.stderr)
        return 1
    if not diff.strip():
        print("change-safety: no changes to check")
        return 0

    result = run_checker(diff, args.fail_on)
    if result.returncode == 1:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        return 1
    if args.json:
        sys.stdout.write(result.stdout)
    else:
        try:
            print(summarize(json.loads(result.stdout)))
        except ValueError:
            sys.stdout.write(result.stdout)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
