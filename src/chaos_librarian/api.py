"""Implementation of the supported Python API.

Import these names from ``chaos_librarian``; this module is internal. The CLI
``plan`` and ``step`` commands call it too, so it returns values and raises typed
exceptions and leaves exit codes and output to the CLI.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from chaos_librarian.adapter import (
    compare_fixture_to_observed,
    load_fixture,
    load_observed_state,
)
from chaos_librarian.contract.divergence import CompareMode, DivergenceReport
from chaos_librarian.contract.manifest import Manifest
from chaos_librarian.contract.observed_state import ObservedState
from chaos_librarian.contract.replay_bundle import (
    ExecutionMode,
    PlanOnlyReplayBundle,
    ReplayBundle,
)
from chaos_librarian.contract.run_sentinel import RunSentinelState
from chaos_librarian.engine import (
    PlanArtifacts,
    SentinelInvalidError,
    StepResult,
    append_step,
    run_plan,
    step_fixture,
    verify_scenario_integrity,
    verify_sentinel,
    write_fixture,
)
from chaos_librarian.errors import ChaosLibrarianError, ChaosLibrarianValueError
from chaos_librarian.materializer import (
    MaterializationWriteError,
    ScenarioValidationError,
    materialize_scenario,
    run_wall_clock_scenario,
)
from chaos_librarian.validation import (
    prepare_replay_input_from_bytes,
    prepare_run_input,
    run_validation,
)

type StrPath = str | os.PathLike[str]

_REPLAY_BUNDLE_ADAPTER: TypeAdapter[ReplayBundle] = TypeAdapter(ReplayBundle)


class SentinelInProgressError(SentinelInvalidError):
    """The run directory belongs to a run that never finished."""


class ReplayBundleInvalidError(ChaosLibrarianError):
    """``replay.json`` is missing, unreadable, or does not match its schema."""

    def __init__(self, *, path: Path, cause: OSError | ValidationError) -> None:
        super().__init__(f"replay bundle is not parseable: {cause}")
        self.path = path
        self.cause = cause


class StepUnsupportedModeError(ChaosLibrarianError):
    """The run is not plan-only, so ``step`` cannot advance it."""

    def __init__(self, execution_mode: ExecutionMode) -> None:
        super().__init__(f"step supports plan_only replay bundles only; got {execution_mode.value}")
        self.execution_mode = execution_mode


@dataclass(frozen=True)
class LibraryRun:
    """A run directory written by ``plan``, ``materialize`` or ``run``."""

    run_dir: Path
    run_id: uuid.UUID

    @property
    def path(self) -> Path:
        """Root of the media tree to scan. ``plan`` does not create it."""
        return self.run_dir / "library"

    @property
    def manifest(self) -> Manifest:
        """Current expected state, read from disk on each access."""
        return Manifest.model_validate_json((self.run_dir / "manifest.current.json").read_text())

    def compare(
        self, observed: ObservedState | StrPath, *, mode: CompareMode = CompareMode.FINAL_STATE
    ) -> DivergenceReport:
        """Compare this run with what a consumer observed; see ``compare``."""
        return compare(self.run_dir, observed, mode=mode)


def plan(scenario: StrPath, out: StrPath, *, steps: int | None = None) -> LibraryRun:
    """Write the expected state for a scenario without creating media.

    Args:
        scenario: Scenario YAML file.
        out: Run directory to create. It must not exist; missing parents are created.
        steps: Number of timeline steps to apply; all of them by default. Use
            ``step`` to apply the rest later.

    Raises:
        ScenarioLoadError: The scenario cannot be read or parsed.
        ScenarioValidationError: The scenario is invalid; see ``validation_report``.
        MaterializationWriteError: ``out`` exists or cannot be written.
        ValueError: ``steps`` is negative, or the scenario has an encoding,
            value or feature that the loader or engine cannot handle.
    """
    run_dir = Path(out)
    artifacts = plan_fixture(Path(scenario), run_dir, steps=steps)
    return LibraryRun(run_dir, artifacts.replay_bundle.run_id)


def plan_fixture(scenario: Path, out: Path, *, steps: int | None) -> PlanArtifacts:
    """Do the work of ``plan`` and return the artifacts the CLI summarizes."""
    if steps is not None and steps < 0:
        raise ChaosLibrarianValueError("steps must be >= 0")
    run_input = prepare_run_input(scenario)
    report = run_validation(run_input)
    if not report.ok:
        raise ScenarioValidationError(
            "scenario failed semantic validation; refusing to plan", validation_report=report
        )
    artifacts = run_plan(run_input=run_input, validation_report=report, steps_limit=steps)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_fixture(out, artifacts, run_input.raw_bytes)
    except OSError as exc:
        raise MaterializationWriteError(operation="write_fixture", path=out, cause=exc) from exc
    return artifacts


def step(run_dir: StrPath, *, count: int = 1) -> StepResult:
    """Apply up to ``count`` more timeline steps to a run written by ``plan``.

    Raises:
        SentinelInvalidError: ``run_dir`` is not a run directory, or its run never
            finished (``SentinelInProgressError``).
        ReplayBundleInvalidError: ``replay.json`` cannot be read.
        StepUnsupportedModeError: The run was not written by ``plan``.
        ScenarioTamperedError: The stored scenario changed after planning. If it no
            longer parses, ``ScenarioLoadError`` is raised instead.
        ScenarioValidationError: The stored scenario is invalid, for example because an
            older version planned it; see ``validation_report``. Nothing is written.
        JournalCorruptError: The stored journal does not match the scenario.
        MaterializationWriteError: The updated files cannot be written.
        ValueError: ``count`` is less than 1, or a stored file is not UTF-8.
        OSError: A stored file cannot be read.
    """
    path = Path(run_dir)
    if verify_sentinel(path).state is RunSentinelState.IN_PROGRESS:
        raise SentinelInProgressError(
            f"sentinel state is in_progress; clean the run-dir before stepping: {path}"
        )
    bundle = _require_plan_only(path / "replay.json")
    prepared_input = prepare_replay_input_from_bytes(
        scenario_bytes=(path / "scenario.yaml").read_bytes(), source_label=f"step:{path}"
    )
    verify_scenario_integrity(prepared_input.run_input.raw_bytes, bundle)
    if not prepared_input.validation_report.ok:
        raise ScenarioValidationError(
            "stored scenario failed semantic validation; refusing to step",
            validation_report=prepared_input.validation_report,
        )
    result = step_fixture(path, n_steps=count, prepared_input=prepared_input)
    try:
        append_step(
            path,
            new_entries=result.new_entries,
            new_current_manifest=result.new_current_manifest,
            new_report_set=result.new_report_set,
            new_replay_bundle=result.new_replay_bundle,
        )
    except OSError as exc:
        raise MaterializationWriteError(operation="append_step", path=path, cause=exc) from exc
    return result


def _require_plan_only(bundle_path: Path) -> PlanOnlyReplayBundle:
    try:
        bundle = _REPLAY_BUNDLE_ADAPTER.validate_json(bundle_path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise ReplayBundleInvalidError(path=bundle_path, cause=exc) from exc
    if not isinstance(bundle, PlanOnlyReplayBundle):
        raise StepUnsupportedModeError(bundle.execution_mode)
    return bundle


def materialize(scenario: StrPath, out: StrPath) -> LibraryRun:
    """Create a scenario's real media files and apply its whole timeline.

    Args:
        scenario: Scenario YAML file. Import assets are read from beside it.
        out: Run directory to create. It must not exist; missing parents are created.

    Raises:
        ScenarioLoadError: The scenario cannot be read or parsed.
        MaterializationError: Base of the other typed failures, including
            ``ScenarioValidationError``, ``CapabilityGateError`` (a media tool is
            missing) and ``MaterializationWriteError``.
        OSError: A media file cannot be read or written, such as an unreadable
            import asset.
        ValueError: As for ``plan``, about the scenario.
    """
    run_dir = Path(out)
    artifacts = materialize_scenario(Path(scenario), run_dir)
    return LibraryRun(run_dir, artifacts.replay_bundle.run_id)


def run(scenario: StrPath, out: StrPath, *, duration: str, speed: str = "1x") -> LibraryRun:
    """Create real media files, then apply the timeline in real time.

    Blocks until the run ends, so start a watcher from another thread or process.

    Args:
        scenario: Scenario YAML file. Import assets are read from beside it.
        out: Run directory to create. It must not exist; missing parents are created.
        duration: How long to run, such as ``"30s"``.
        speed: Timeline speed, such as ``"10x"``.

    Raises:
        ValueError: ``duration`` or ``speed`` is invalid, or as for ``plan``.
        ScenarioLoadError: The scenario cannot be read or parsed.
        MaterializationError: As for ``materialize``.
        OSError: As for ``materialize``.
    """
    run_dir = Path(out)
    artifacts = run_wall_clock_scenario(Path(scenario), run_dir, duration=duration, speed=speed)
    return LibraryRun(run_dir, artifacts.replay_bundle.run_id)


def compare(
    run_dir: StrPath,
    observed: ObservedState | StrPath,
    *,
    mode: CompareMode = CompareMode.FINAL_STATE,
) -> DivergenceReport:
    """Compare a run directory with what a consumer observed.

    Args:
        run_dir: Run directory to use as the expected state.
        observed: An ``ObservedState``, or the path of one exported as JSON.
        mode: Compare final state only, or identity history too.

    Returns:
        A report whose ``ok`` is false when there are findings. Findings do not raise.

    Raises:
        SentinelInvalidError: ``run_dir`` is not a run directory.
        AdapterInputError: Either input is invalid, or they are for different runs.
        ValueError: ``mode`` is not a ``CompareMode`` value.
    """
    # Untyped callers may pass the string, which the comparison would misread.
    mode = CompareMode(mode)
    if not isinstance(observed, ObservedState):
        observed = load_observed_state(Path(observed))
    return compare_fixture_to_observed(load_fixture(Path(run_dir)), observed, mode=mode)
