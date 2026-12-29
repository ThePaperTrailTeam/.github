"""Sync the version tags in profile/PROJECTS.md with each project's latest GitHub release.

A project line ends with its version, such as `v1.2`. The tag is vX.Y when the
patch is 0, and the full tag otherwise. A tag that is already shown in full,
such as `v1.1.0`, stays in full. A pre-release keeps its label, such as
`v0.4-alpha`, and is used only while the project has no full release.
A book released by edition, such as `edition-2`, is shown as `Edition 2`.
The name of a project links to its repository. When the name links to a store
page, the line has a `[source code]` link to the repository instead.
Projects with no release, and projects of other owners, are left alone.

Usage, from the repository root:

    python3 scripts/sync_versions.py

Set GITHUB_TOKEN to raise the API rate limit. Only the Python standard
library is needed. It prints each change and writes profile/PROJECTS.md in place.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECTS = Path(__file__).resolve().parent.parent / "profile" / "PROJECTS.md"
OWNERS = ("ThePaperTrailTeam", "Stiven-Gjekaj")

REPO = rf"https://github\.com/(?P<repo>(?:{'|'.join(OWNERS)})/[^)/]+)"
LINES = (
    re.compile(rf"^- \*\*.*?\[(?P<name>[^\]]+)\]\({REPO}\)\*\*.*$"),
    re.compile(rf"^- \*\*.*?\[(?P<name>[^\]]+)\]\([^)]+\)\*\* .*\[source code\]\({REPO}\).*$"),
)
TAG = re.compile(r" `(v\d+(?:\.\d+)*(?:-[0-9A-Za-z.]+)?)`$")
VERSION = re.compile(r"^v?(\d+(?:\.\d+)*)(-[0-9A-Za-z.]+)?$")
EDITION_RELEASE = re.compile(r"^edition-(\d+)$")
EDITION_TAG = re.compile(r" `(Edition \d+)`$")


def api(path):
    """The parsed JSON of a GitHub API path under /repos/, or None on a 404."""
    req = urllib.request.Request(f"https://api.github.com/repos/{path}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "sync_versions"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == 3:
                raise
        except OSError:
            if attempt == 3:
                raise
        time.sleep(2 * (attempt + 1))


def latest(repo):
    """The tag of the latest full release, else of the newest pre-release, or None."""
    release = api(f"{repo}/releases/latest")
    if release:
        return release["tag_name"]
    newest = api(f"{repo}/releases?per_page=1")
    return newest[0]["tag_name"] if newest else None


def key(tag):
    """What a tag means, so `v1.2` and `v1.2.0` compare equal but `v1.2-alpha` does not."""
    m = VERSION.match(tag)
    parts = [int(p) for p in m.group(1).split(".")]
    while len(parts) > 2 and parts[-1] == 0:
        parts.pop()
    return parts, m.group(2) or ""


def shown(release, current):
    """How the release tag is written, given the tag shown now (or None)."""
    m = VERSION.match(release)
    parts = m.group(1).split(".")
    full = current is not None and VERSION.match(current).group(1).count(".") >= 2
    if not full and len(parts) > 2 and all(p == "0" for p in parts[2:]):
        parts = parts[:2]
    return "v" + ".".join(parts) + (m.group(2) or "")


def main():
    lines = PROJECTS.read_text(encoding="utf-8").split("\n")
    changed = False
    for i, line in enumerate(lines):
        m = next(filter(None, (pattern.match(line) for pattern in LINES)), None)
        if not m:
            continue
        release = latest(m["repo"])
        edition = EDITION_RELEASE.match(release or "")
        if edition:
            t = EDITION_TAG.search(line)
            new = f"Edition {edition.group(1)}"
            if not t or t.group(1) != new:
                lines[i] = (line[:t.start()] if t else line) + f" `{new}`"
                print(f"{m['name']}: {t.group(1) if t else 'no tag'} -> {new}")
                changed = True
            continue
        if not release or not VERSION.match(release):
            continue
        t = TAG.search(line)
        current = t.group(1) if t else None
        if current and key(current) == key(release):
            continue
        new = shown(release, current)
        lines[i] = (line[:t.start()] if t else line) + f" `{new}`"
        print(f"{m['name']}: {current or 'no tag'} -> {new}")
        changed = True
    if changed:
        PROJECTS.write_text("\n".join(lines), encoding="utf-8")
    else:
        print("All versions are up to date.")


if __name__ == "__main__":
    main()
