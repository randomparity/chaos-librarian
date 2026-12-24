"""Check a dummy scanner against real media through the public API only.

WHY: this is what a consumer's own test looks like, so it may import nothing
from Chaos Librarian except the package root (ADR 0018).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

import chaos_librarian
from chaos_librarian import LibraryRun, ObservedState

SCENARIO = Path(__file__).parents[1] / "fixtures" / "scenarios" / "identity-move-rename.yaml"


def _scan(run: LibraryRun) -> ObservedState:
    """Act as a scanner: report the path and hash of every file under the library."""
    media = sorted(path for path in run.path.rglob("*") if path.is_file())
    return ObservedState.model_validate(
        {
            "schema_version": 6,
            "consumer": {"name": "dummy-scanner", "version": "1"},
            "run_id": str(run.run_id),
            "observed_at": datetime.now(UTC),
            "assets": [
                {
                    "observed_ref": f"file-{index}",
                    "current_path": path.relative_to(run.path).as_posix(),
                    "content_hash": f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}",
                }
                for index, path in enumerate(media)
            ],
        }
    )


def test_dummy_scanner_against_real_files(tmp_path: Path) -> None:
    """One run serves every check because creating the media takes several seconds."""
    try:
        run = chaos_librarian.materialize(SCENARIO, tmp_path / "run")
    except chaos_librarian.CapabilityGateError as exc:
        pytest.skip(f"media tools are not available: {exc}")

    observed = _scan(run)
    report = run.compare(observed)
    assert observed.assets
    assert report.ok, report.findings

    with pytest.raises(chaos_librarian.StepUnsupportedModeError):
        chaos_librarian.step(run.run_dir)

    changed = next(path for path in run.path.rglob("*") if path.is_file())
    with changed.open("ab") as stream:
        stream.write(b"\0")
    report = run.compare(_scan(run))
    assert not report.ok
    assert [finding.code for finding in report.findings] == ["D_HASH_MISMATCH"]
