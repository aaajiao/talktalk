#!/usr/bin/env python3
"""List published security advisories that cover the pinned upstreams. Needs the network.

    .venv/bin/python3 -I -B scripts/check-advisories.py

Asks OSV about every package in the two engine locks, and GitHub about Sparkle, whose newest
advisories OSV does not carry. Sends only public package names and versions. Not part of check.sh,
which stays offline: run it before a release (docs/releases.md) and judge each hit against how
TalkTalk uses the package. Exit: 0 none, 1 advisories found, 2 a source could not be read.
"""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCKS = ("engine/requirements-engine.lock", "engine/requirements-build.lock")
SPARKLE = "sparkle-project/Sparkle"


def fetch(url, body=None):
    command = ["/usr/bin/curl", "-fsSL", "--proto", "=https", "--retry", "2", "--max-time", "60", url]
    if body is not None:
        command += ["-H", "Content-Type: application/json", "--data-binary", "@-"]
    result = subprocess.run(command, input=None if body is None else json.dumps(body).encode(), capture_output=True)
    if result.returncode:
        raise OSError(f"{url}: curl exit {result.returncode} {result.stderr.decode(errors='replace').strip()}")
    return json.loads(result.stdout)


def locked_packages():
    for lock in LOCKS:
        yield from re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)", (ROOT / lock).read_text(encoding="utf-8"), re.MULTILINE)


def release(version):
    return tuple(int(part) for part in re.match(r"\d+(?:\.\d+)*", version).group().split("."))


def covers(version_range, version):
    """GitHub ranges look like ">= 2.0.0, < 2.11.1". True when unreadable: a person has to look."""
    compare = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
               ">=": lambda a, b: a >= b, "=": lambda a, b: a == b}
    clauses = [re.fullmatch(r"\s*(<=|>=|<|>|=)\s*v?(\d+(?:\.\d+)*(?:[-+][\w.+-]*)?)\s*", part) for part in (version_range or "").split(",")]
    return not all(clauses) or all(compare[c[1]](release(version), release(c[2])) for c in clauses)


def main():
    packages = sorted(set(locked_packages()))
    if not packages:
        raise ValueError("no pinned packages found in the locks")
    hits = []
    answers = fetch("https://api.osv.dev/v1/querybatch", {"queries": [
        {"package": {"name": name, "ecosystem": "PyPI"}, "version": version} for name, version in packages]})["results"]
    if len(answers) != len(packages) or any(answer.get("next_page_token") for answer in answers):
        raise ValueError("OSV returned an incomplete answer")
    for (name, version), answer in zip(packages, answers):
        hits += [f"{name} {version}: https://osv.dev/vulnerability/{entry['id']}" for entry in answer.get("vulns", [])]

    sparkle = re.search(r'^TT_SPARKLE_VERSION="([^"]+)"$', (ROOT / "scripts/lib/updates.sh").read_text(), re.MULTILINE)[1]
    for advisory in fetch(f"https://api.github.com/repos/{SPARKLE}/security-advisories?state=published&per_page=100"):
        ranges = [entry.get("vulnerable_version_range") for entry in advisory.get("vulnerabilities") or [{}]]
        if any(covers(value, sparkle) for value in ranges):
            hits.append(f"Sparkle {sparkle}: {advisory['html_url']} ({', '.join(map(str, ranges))})")

    for hit in hits:
        print(hit)
    print(f"check-advisories: {len(hits)} advisories cover the {len(packages)} locked packages and Sparkle {sparkle}")
    return 1 if hits else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"check-advisories: {error}", file=sys.stderr)
        sys.exit(2)
