"""Tests for the supported Python API exported from ``chaos_librarian``.

WHY: consumers import these names directly, so their behavior and the exact set
of names are a compatibility contract (ADR 0018).
"""

from __future__ import annotations

import subprocess
import sys
import uuid
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

import chaos_librarian
from chaos_librarian import (
    AdapterInputError,
    CompareMode,
    JournalCorruptError,
    LibraryRun,
    Manifest,
    MaterializationWriteError,
    ObservedState,
    ReplayBundleInvalidError,
    ScenarioLoadError,
    ScenarioTamperedError,
    ScenarioValidationError,
    SentinelInProgressError,
    SentinelInvalidError,
    api,
)
from chaos_librarian.cli.app import app
from chaos_librarian.validation.codes import E_FIELD_LITERAL, E_ID_UNSAFE
from tests.support.stored_runs import replace_stored_scenario

SCENARIOS = Path(__file__).parent / "fixtures" / "scenarios"
SCENARIO = SCENARIOS / "identity-move-rename.yaml"  # two timeline events

SUPPORTED_NAMES = {
    "__version__",
    "plan",
    "step",
    "materialize",
    "run",
    "compare",
    "LibraryRun",
    "StepResult",
    "Manifest",
    "ObservedState",
    "DivergenceReport",
    "CompareMode",
    "ChaosLibrarianError",
    "ScenarioLoadError",
    "ScenarioValidationError",
    "MaterializationError",
    "MaterializationWriteError",
    "CapabilityGateError",
    "AdapterInputError",
    "SentinelInvalidError",
    "SentinelInProgressError",
    "ScenarioTamperedError",
    "JournalCorruptError",
    "ReplayBundleInvalidError",
    "StepUnsupportedModeError",
}


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _observed(run: LibraryRun) -> ObservedState:
    """Build an observed state that matches the run's current manifest."""
    return ObservedState.model_validate(
        {
            "schema_version": 6,
            "consumer": {"name": "test-scanner", "version": "1"},
            "run_id": str(run.run_id),
            "observed_at": datetime(2026, 1, 1, tzinfo=UTC),
            "assets": [
                {"observed_ref": str(index), "current_path": location.path}
                for index, location in enumerate(run.manifest.locations)
            ],
        }
    )


class TestPackageSurface:
    def test_exports_exactly_the_supported_names(self) -> None:
        assert set(chaos_librarian.__all__) == SUPPORTED_NAMES
        assert all(hasattr(chaos_librarian, name) for name in SUPPORTED_NAMES)

    def test_package_ships_a_typing_marker(self) -> None:
        assert files("chaos_librarian").joinpath("py.typed").is_file()

    @pytest.mark.parametrize("module", ["typer", "pytest"])
    def test_import_does_not_load_the_cli_or_pytest(self, module: str) -> None:
        code = f"import sys, chaos_librarian; sys.exit({module!r} in sys.modules)"
        assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


class TestPlan:
    def test_writes_the_same_bytes_as_the_cli(self, tmp_path: Path) -> None:
        cli_out = tmp_path / "cli"
        result = CliRunner().invoke(app, ["plan", str(SCENARIO), "--out", str(cli_out)])
        assert result.exit_code == 0

        run = chaos_librarian.plan(str(SCENARIO), tmp_path / "missing" / "parent" / "api")

        assert _tree(run.run_dir) == _tree(cli_out)
        assert not run.path.exists()

    @pytest.mark.parametrize(
        ("scenario_text", "error"),
        [("42\n", ScenarioValidationError), ("a: [\n", ScenarioLoadError)],
    )
    def test_invalid_scenario_writes_nothing(
        self, tmp_path: Path, scenario_text: str, error: type[Exception]
    ) -> None:
        scenario = tmp_path / "bad.yaml"
        scenario.write_text(scenario_text)
        with pytest.raises(error):
            chaos_librarian.plan(scenario, tmp_path / "parent" / "run")
        assert not (tmp_path / "parent").exists()

    def test_validation_error_carries_the_report(self, tmp_path: Path) -> None:
        scenario = tmp_path / "bad.yaml"
        scenario.write_text("42\n")
        with pytest.raises(ScenarioValidationError) as caught:
            chaos_librarian.plan(scenario, tmp_path / "run")
        assert not caught.value.validation_report.ok
        assert caught.value.validation_report.issues

    def test_negative_steps_is_a_value_error(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="steps must be >= 0"):
            chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=-1)
        assert not (tmp_path / "run").exists()

    def test_existing_out_is_left_alone(self, tmp_path: Path) -> None:
        out = tmp_path / "run"
        out.mkdir()
        (out / "keep.txt").write_text("mine")
        with pytest.raises(MaterializationWriteError) as caught:
            chaos_librarian.plan(SCENARIO, out)
        assert caught.value.operation == "write_fixture"
        assert caught.value.path == out
        assert _tree(out) == {"keep.txt": b"mine"}


class TestStep:
    def test_stepping_to_the_end_equals_a_full_plan(self, tmp_path: Path) -> None:
        full = chaos_librarian.plan(SCENARIO, tmp_path / "full")
        run = chaos_librarian.plan(SCENARIO, tmp_path / "stepped", steps=0)
        before = run.manifest

        first = chaos_librarian.step(run.run_dir)
        assert (first.steps_applied, first.steps_remaining, first.done) == (1, 1, False)
        assert run.manifest == first.new_current_manifest != before

        assert chaos_librarian.step(str(run.run_dir), count=5).done
        assert run.run_id == full.run_id
        assert _tree(run.run_dir) == _tree(full.run_dir)

    def test_zero_count_is_a_value_error(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=0)
        with pytest.raises(ValueError, match="must be >= 1"):
            chaos_librarian.step(run.run_dir, count=0)

    def test_compare_and_step_raise_the_same_sentinel_error(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        observed = _observed(run)
        (run.run_dir / ".chaos-librarian-run").unlink()
        with pytest.raises(SentinelInvalidError):
            chaos_librarian.step(run.run_dir)
        with pytest.raises(SentinelInvalidError):
            run.compare(observed)

    def test_unfinished_run_is_rejected(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=0)
        sentinel = run.run_dir / ".chaos-librarian-run"
        text = sentinel.read_text()
        assert '"complete"' in text
        sentinel.write_text(text.replace('"complete"', '"in_progress"'))
        with pytest.raises(SentinelInProgressError):
            chaos_librarian.step(run.run_dir)

    @pytest.mark.parametrize(
        ("name", "content", "error"),
        [
            ("replay.json", "{}", ReplayBundleInvalidError),
            ("scenario.yaml", "42\n", ScenarioTamperedError),
            ("journal.jsonl", "{not json\n", JournalCorruptError),
        ],
    )
    def test_damaged_run_is_rejected(
        self, tmp_path: Path, name: str, content: str, error: type[Exception]
    ) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=1)
        (run.run_dir / name).write_text(content)
        before = _tree(run.run_dir)
        with pytest.raises(error):
            chaos_librarian.step(run.run_dir)
        assert _tree(run.run_dir) == before

    @pytest.mark.parametrize(
        ("old", "new", "code"),
        [
            ("- id: variant_hd\n", "- id: ../../../escaped\n", E_ID_UNSAFE),
            ("schema_version: 37\n", "schema_version: 36\n", E_FIELD_LITERAL),
        ],
    )
    def test_invalid_stored_scenario_writes_nothing(
        self, tmp_path: Path, old: str, new: str, code: str
    ) -> None:
        """A run planned by an older version can hold a scenario that is refused now."""
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=0)
        replace_stored_scenario(run.run_dir, old, new)
        before = _tree(tmp_path)
        with pytest.raises(ScenarioValidationError) as caught:
            chaos_librarian.step(run.run_dir)
        assert [issue.code for issue in caught.value.validation_report.issues] == [code]
        assert _tree(tmp_path) == before

    def test_missing_replay_bundle_names_the_file(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=0)
        (run.run_dir / "replay.json").unlink()
        with pytest.raises(ReplayBundleInvalidError) as caught:
            chaos_librarian.step(run.run_dir)
        assert caught.value.path == run.run_dir / "replay.json"
        assert isinstance(caught.value.cause, FileNotFoundError)

    def test_write_failure_is_typed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run", steps=0)

        def fail(*_args: object, **_kwargs: object) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(api, "append_step", fail)
        with pytest.raises(MaterializationWriteError) as caught:
            chaos_librarian.step(run.run_dir)
        assert caught.value.operation == "append_step"
        assert str(caught.value.cause) == "disk full"


@pytest.mark.parametrize("entity_id", ["../../../escaped", "{tmp}/absolute", "nested/id", ".."])
@pytest.mark.parametrize("command", ["plan", "materialize", "run"])
def test_unsafe_entity_id_writes_nothing(tmp_path: Path, command: str, entity_id: str) -> None:
    """Report files are named after ids, so no command may start with an unsafe one."""
    scenario = tmp_path / "scenario.yaml"
    text = SCENARIO.read_text()
    scenario.write_text(
        text.replace("- id: variant_hd\n", f"- id: {entity_id.format(tmp=tmp_path)}\n")
    )
    before = _tree(tmp_path)
    options = {"duration": "1s"} if command == "run" else {}
    with pytest.raises(ScenarioValidationError) as caught:
        getattr(chaos_librarian, command)(scenario, tmp_path / "parent" / "run", **options)
    assert [issue.code for issue in caught.value.validation_report.issues] == [E_ID_UNSAFE]
    assert _tree(tmp_path) == before
    assert not (tmp_path / "parent").exists()


class TestCompare:
    def test_accepts_an_object_or_a_path(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        observed = _observed(run)
        exported = tmp_path / "observed.json"
        exported.write_text(observed.model_dump_json())

        report = run.compare(observed)
        assert report.ok
        assert chaos_librarian.compare(str(run.run_dir), str(exported)) == report

    def test_reports_a_wrong_path(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        observed = _observed(run)
        observed.assets[0].current_path = "elsewhere.mkv"
        assert not run.compare(observed).ok

    def test_forwards_the_mode(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        report = run.compare(_observed(run), mode=CompareMode.IDENTITY_HISTORY)
        assert not report.ok  # the observed state has no history

    def test_mode_accepts_its_string_value(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        observed = _observed(run)
        history: Any = "identity-history"
        unknown: Any = "bogus"
        assert run.compare(observed, mode=history) == run.compare(
            observed, mode=CompareMode.IDENTITY_HISTORY
        )
        with pytest.raises(ValueError, match="bogus"):
            run.compare(observed, mode=unknown)

    def test_unreadable_observed_state(self, tmp_path: Path) -> None:
        run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
        with pytest.raises(AdapterInputError):
            run.compare(tmp_path / "missing.json")


class TestMediaRuns:
    """``materialize`` and ``run`` need media tools, so the runners are replaced here.

    The real path is covered by ``tests/integration/test_python_api_real.py``.
    """

    def test_materialize_returns_a_handle(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[tuple[Path, Path]] = []
        run_id = uuid.uuid4()

        def fake(scenario: Path, out: Path) -> SimpleNamespace:
            calls.append((scenario, out))
            return SimpleNamespace(replay_bundle=SimpleNamespace(run_id=run_id))

        monkeypatch.setattr(api, "materialize_scenario", fake)
        out = tmp_path / "run"

        assert chaos_librarian.materialize(str(SCENARIO), str(out)) == LibraryRun(out, run_id)
        assert calls == [(SCENARIO, out)]

    def test_run_forwards_duration_and_speed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[dict[str, str]] = []
        run_id = uuid.uuid4()

        def fake(_scenario: Path, _out: Path, **kwargs: str) -> SimpleNamespace:
            calls.append(kwargs)
            return SimpleNamespace(replay_bundle=SimpleNamespace(run_id=run_id))

        monkeypatch.setattr(api, "run_wall_clock_scenario", fake)
        out = tmp_path / "run"

        assert chaos_librarian.run(SCENARIO, out, duration="2s").run_id == run_id
        chaos_librarian.run(SCENARIO, out, duration="2s", speed="10x")
        assert calls == [{"duration": "2s", "speed": "1x"}, {"duration": "2s", "speed": "10x"}]


def test_handle_manifest_is_the_exported_model(tmp_path: Path) -> None:
    run = chaos_librarian.plan(SCENARIO, tmp_path / "run")
    assert isinstance(run.manifest, Manifest)
    assert run.path == run.run_dir / "library"
