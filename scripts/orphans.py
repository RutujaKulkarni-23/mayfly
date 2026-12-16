#!/usr/bin/env python3
"""Detect (and optionally delete) orphaned pr-* namespaces whose GitHub PR is closed."""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("MAYFLY_REPO", "RutujaKulkarni-23/mayfly")
PR_NS_PATTERN = re.compile(r"^pr-(\d+)$")


def list_preview_namespaces() -> list[tuple[str, int]]:
    out = subprocess.check_output(["kubectl", "get", "ns", "-o", "json"], text=True)
    data = json.loads(out)
    results: list[tuple[str, int]] = []
    for item in data.get("items", []):
        name = item.get("metadata", {}).get("name", "")
        match = PR_NS_PATTERN.match(name)
        if match:
            results.append((name, int(match.group(1))))
    return sorted(results, key=lambda pair: pair[1])


def fetch_pr_state(pr_number: int, token: str | None) -> str:
    url = f"https://api.github.com/repos/{REPO}/pulls/{pr_number}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "mayfly-orphan-detector"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return str(payload.get("state", "unknown"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "not_found"
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Find orphaned Mayfly preview namespaces.")
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Delete orphaned namespaces (default is report-only).",
    )
    args = parser.parse_args()

    token = os.environ.get("MAYFLY_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    namespaces = list_preview_namespaces()
    if not namespaces:
        print("No pr-* namespaces found.")
        return 0

    orphans: list[str] = []
    for ns, pr_number in namespaces:
        state = fetch_pr_state(pr_number, token)
        if state != "open":
            orphans.append(ns)
            print(f"ORPHAN: {ns} (PR #{pr_number} state={state})")
        else:
            print(f"OK:     {ns} (PR #{pr_number} state=open)")

    if not orphans:
        print("No orphaned preview namespaces.")
        return 0

    if not args.delete:
        print(f"\nFound {len(orphans)} orphan(s). Re-run with --delete to remove them.")
        return 0

    for ns in orphans:
        print(f"Deleting orphaned namespace {ns}...")
        subprocess.run(["kubectl", "delete", "ns", ns, "--wait=false"], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
