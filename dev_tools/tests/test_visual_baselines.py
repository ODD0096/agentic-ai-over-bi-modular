"""Visual baselines change only with a reviewed manifest entry (dev_tools/visual_baselines.py, ADR-0003)."""

from pathlib import Path

import pytest
import yaml

from dev_tools import visual_baselines as vb


def test_the_repository_baselines_match_their_reviewed_entries():
    assert vb.check() == []
    assert vb.load()["baselines"], "the manifest lists at least the catalogue baselines"


@pytest.fixture
def repo(tmp_path: Path):
    shots = tmp_path / "e2e/tests/__screenshots__/a.spec.ts"
    shots.mkdir(parents=True)
    (shots / "a-darwin.png").write_bytes(b"first image")
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        yaml.safe_dump(
            {
                "baselines": [
                    {
                        "id": "a",
                        "route": "/a",
                        "element": "region A",
                        "viewport": "1440x900",
                        "test": "e2e/tests/a.spec.ts",
                        "file": "e2e/tests/__screenshots__/a.spec.ts/a-darwin.png",
                        "reference": "SKILL.md",
                        "sha256": "",
                        "reviewed_by": "",
                        "reviewed_on": "",
                        "reason": "",
                    }
                ]
            }
        )
    )
    return {
        "manifest": manifest,
        "snapshots": tmp_path / "e2e/tests/__screenshots__",
        "root": tmp_path,
    }


def test_an_unreviewed_entry_fails_until_a_person_approves_it(repo):
    assert any(
        "missing sha256, reviewed_by, reviewed_on, reason" in p
        for p in vb.check(**repo)
    )
    vb.approve(
        "a",
        "A. Reviewer",
        "first baseline",
        manifest=repo["manifest"],
        root=repo["root"],
    )
    assert vb.check(**repo) == []


def test_a_silently_updated_baseline_fails(repo):
    vb.approve(
        "a",
        "A. Reviewer",
        "first baseline",
        manifest=repo["manifest"],
        root=repo["root"],
    )
    (repo["snapshots"] / "a.spec.ts/a-darwin.png").write_bytes(
        b"updated by --update-snapshots"
    )
    assert vb.check(**repo) == [
        "a: e2e/tests/__screenshots__/a.spec.ts/a-darwin.png changed since it was reviewed; "
        "look at it, then approve it"
    ]


def test_a_baseline_without_an_entry_fails(repo):
    vb.approve(
        "a",
        "A. Reviewer",
        "first baseline",
        manifest=repo["manifest"],
        root=repo["root"],
    )
    (repo["snapshots"] / "a.spec.ts/b-darwin.png").write_bytes(b"new")
    assert vb.check(**repo) == [
        "e2e/tests/__screenshots__/a.spec.ts/b-darwin.png: baseline without a manifest entry"
    ]


def test_an_approval_needs_a_reviewer_and_a_reason(repo):
    with pytest.raises(ValueError):
        vb.approve(
            "a", " ", "first baseline", manifest=repo["manifest"], root=repo["root"]
        )
    with pytest.raises(KeyError):
        vb.approve(
            "nope", "A. Reviewer", "x", manifest=repo["manifest"], root=repo["root"]
        )
