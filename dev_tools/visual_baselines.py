"""Visual baselines and their manifest (docs/design/references/manifest.yaml).

Every screenshot baseline Playwright compares against (e2e/tests/__screenshots__/) is listed in the manifest with the
route, viewport and design reference it shows, its sha256, and who reviewed it and why. `check` fails when a baseline
has no entry, an entry has no baseline, a file's hash differs from the reviewed one, or an entry lacks its review: a
baseline can therefore not change without a person approving the new image.

    python -m dev_tools.visual_baselines check
    python -m dev_tools.visual_baselines approve <id> --by "<name>" --reason "<why the new image is right>"
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/design/references/manifest.yaml"
SNAPSHOTS = ROOT / "e2e/tests/__screenshots__"
REQUIRED = (
    "id",
    "route",
    "element",
    "viewport",
    "test",
    "file",
    "reference",
    "sha256",
    "reviewed_by",
    "reviewed_on",
    "reason",
)
HEADER = """\
# Visual baselines: one entry per screenshot Playwright compares against (e2e/tests/__screenshots__/).
# Written by `python -m dev_tools.visual_baselines approve`; checked by `... check` and dev_tools/tests.
# A baseline changes only after a person has looked at the new image and approved it here (ADR-0003).
"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(manifest: Path = MANIFEST) -> dict[str, Any]:
    return (yaml.safe_load(manifest.read_text()) or {}) if manifest.exists() else {}


def check(
    manifest: Path = MANIFEST, snapshots: Path = SNAPSHOTS, root: Path = ROOT
) -> list[str]:
    """Every problem found, empty when the baselines and the manifest agree."""
    entries = load(manifest).get("baselines") or []
    problems: list[str] = []
    listed: set[Path] = set()
    ids = [e.get("id") for e in entries]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"{dup}: listed twice")
    for e in entries:
        name = e.get("id", "?")
        missing = [k for k in REQUIRED if not e.get(k)]
        if missing:
            problems.append(f"{name}: missing {', '.join(missing)}")
        if not e.get("file"):
            continue
        f = (root / e["file"]).resolve()
        listed.add(f)
        if not f.exists():
            problems.append(f"{name}: baseline {e['file']} does not exist")
        elif e.get("sha256") and _sha(f) != e["sha256"]:
            problems.append(
                f"{name}: {e['file']} changed since it was reviewed; look at it, then approve it"
            )
    for f in sorted(snapshots.rglob("*.png")) if snapshots.exists() else []:
        if f.resolve() not in listed:
            problems.append(f"{f.relative_to(root)}: baseline without a manifest entry")
    return problems


def approve(
    entry_id: str, by: str, reason: str, manifest: Path = MANIFEST, root: Path = ROOT
) -> dict[str, Any]:
    """Record that `by` reviewed the current image of `entry_id`: its hash, the day and the reason."""
    if not by.strip() or not reason.strip():
        raise ValueError("an approval needs the reviewer and the reason")
    data = load(manifest)
    entry = next(
        (e for e in data.get("baselines") or [] if e.get("id") == entry_id), None
    )
    if entry is None:
        raise KeyError(
            f"{entry_id}: no such entry; add its route, element, viewport, test, file and reference first"
        )
    f = root / entry["file"]
    if not f.exists():
        raise FileNotFoundError(
            f"{entry['file']}: run `npm run visual:update` in e2e/ first"
        )
    entry.update(
        sha256=_sha(f),
        reviewed_by=by.strip(),
        reviewed_on=dt.date.today().isoformat(),
        reason=reason.strip(),
    )
    manifest.write_text(
        HEADER + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120)
    )
    return entry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dev_tools.visual_baselines")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    a = sub.add_parser("approve")
    a.add_argument("id")
    a.add_argument("--by", required=True)
    a.add_argument("--reason", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "approve":
        e = approve(args.id, args.by, args.reason)
        print(f"approved {e['id']} ({e['sha256'][:12]})")
        return 0
    problems = check()
    for p in problems:
        print(p)
    print(
        "visual baselines: ok"
        if not problems
        else f"visual baselines: {len(problems)} problem(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
