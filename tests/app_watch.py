#!/usr/bin/env python3
"""Has the app itself changed what can be colored?

Catppuccin's ports are watched in upstream.yml; this watches the apps. Each
line of tests/app-watch.txt names one upstream file (tab-separated):

    name  url  pattern  [section]

The url may hold {gh-release:owner/repo} or {codeberg-release:owner/repo},
filled with that project's newest stable release. pattern is a regular
expression whose first group is one name (a color setting, a theme variable,
a line); section, when given, is a regular expression that cuts the file down
to the part to read first.

tests/app-watch/<name>.txt keeps the names we built and tested against. A
name that appears or disappears fails the run and is listed, so somebody
looks: color the new setting, or note it's fine as is. Then

    python3 tests/app_watch.py --update

writes the new lists, to commit with the change. Synced from Chroma's
tools/app_watch.py (tools/sync-shared.sh); edit it there.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
LISTS = HERE / "app-watch"


def fetch(url: str) -> str:
    headers = {"User-Agent": "app-watch"}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def release(kind: str, repo: str) -> str:
    api = {"gh-release": f"https://api.github.com/repos/{repo}/releases/latest",
           "codeberg-release": f"https://codeberg.org/api/v1/repos/{repo}/releases/latest"}[kind]
    return json.loads(fetch(api))["tag_name"]


def names(url: str, pattern: str, section: str | None) -> tuple[str, set[str]]:
    url = re.sub(r"\{(gh-release|codeberg-release):([\w.-]+/[\w.-]+)\}",
                 lambda m: release(m.group(1), m.group(2)), url)
    text = fetch(url)
    if section:
        cut = re.search(section, text)
        if not cut:
            raise SystemExit(f"section not found in {url}")
        text = cut.group(0)
    found = {m.group(1).strip() for m in re.finditer(pattern, text)}
    if not found:  # a moved file or a pattern that no longer fits is a failure, not "nothing new"
        raise SystemExit(f"no names found in {url}")
    return url, found


def main() -> int:
    update = "--update" in sys.argv[1:]
    news = False
    summary = []
    for line in (HERE / "app-watch.txt").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, url, pattern, *rest = line.split("\t")
        url, found = names(url, pattern, rest[0] if rest else None)
        known_file = LISTS / f"{name}.txt"
        lines = known_file.read_text().splitlines() if known_file.exists() else []
        known = {k for k in lines[1:] if k}  # line 1 says where the list came from
        added, gone = sorted(found - known), sorted(known - found)
        if added or gone:
            news = True
            summary.append(f"- **{name}** changed ({url}):")
            summary += [f"  - new: `{n}`" for n in added[:40]]
            summary += [f"  - gone: `{n}`" for n in gone[:40]]
            if len(added) > 40 or len(gone) > 40:
                summary.append(f"  - ... {len(added)} new, {len(gone)} gone in all")
        else:
            summary.append(f"- {name}: unchanged ({len(found)} names)")
        if update:
            LISTS.mkdir(exist_ok=True)
            known_file.write_text(f"# From {url}\n" + "\n".join(sorted(found)) + "\n")
    report = "\n".join(summary) + "\n"
    print(report)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a") as out:
            out.write(report)
    return 1 if news and not update else 0


if __name__ == "__main__":
    sys.exit(main())
