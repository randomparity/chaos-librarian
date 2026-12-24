"""``step`` command: advance a step-mode run by ``--next`` resolved events."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from chaos_librarian import api
from chaos_librarian.cli._envelope import (
    E_JOURNAL_CORRUPT,
    E_REPLAY_BUNDLE_INVALID,
    E_SCENARIO_TAMPERED,
    E_SENTINEL_IN_PROGRESS,
    E_SENTINEL_INVALID,
    E_STEP_UNSUPPORTED_MODE,
    E_STEP_WRITE_FAILED,
    emit_cli_error,
    emit_cli_operation_error,
    emit_failure,
)
from chaos_librarian.cli.app import app
from chaos_librarian.contract.replay_bundle import ExecutionMode
from chaos_librarian.engine import (
    JournalCorruptError,
    ScenarioTamperedError,
    SentinelInvalidError,
    StepResult,
)
from chaos_librarian.materializer import MaterializationWriteError, ScenarioValidationError


@app.command()
def step(
    run_dir: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    next_count: Annotated[int, typer.Option("--next", min=1)] = 1,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Advance a step-mode run by ``--next`` resolved events (default 1)."""
    try:
        result = api.step(run_dir, count=next_count)
    except api.SentinelInProgressError as exc:
        emit_cli_error(error_code=E_SENTINEL_IN_PROGRESS, message=str(exc), json_output=json_output)
        raise typer.Exit(code=7) from exc
    except SentinelInvalidError as exc:
        emit_cli_error(error_code=E_SENTINEL_INVALID, message=str(exc), json_output=json_output)
        raise typer.Exit(code=7) from exc
    except api.ReplayBundleInvalidError as exc:
        emit_cli_error(
            error_code=E_REPLAY_BUNDLE_INVALID,
            message=str(exc),
            json_output=json_output,
            extra_top_level={"bundle_path": str(exc.path)},
        )
        raise typer.Exit(code=1) from exc
    except api.StepUnsupportedModeError as exc:
        emit_cli_error(
            error_code=E_STEP_UNSUPPORTED_MODE,
            message=str(exc),
            json_output=json_output,
            details={
                "execution_mode": exc.execution_mode.value,
                "supported_execution_mode": ExecutionMode.PLAN_ONLY.value,
            },
        )
        raise typer.Exit(code=1) from exc
    except ScenarioTamperedError as exc:
        emit_cli_error(
            error_code=E_SCENARIO_TAMPERED,
            message=str(exc),
            json_output=json_output,
            details={"recorded_run_id": exc.recorded, "recomputed_run_id": exc.recomputed},
        )
        raise typer.Exit(code=7) from exc
    except ScenarioValidationError as exc:
        emit_failure(exc.validation_report, json_output=json_output)
        raise typer.Exit(code=3) from exc
    except JournalCorruptError as exc:
        emit_cli_error(
            error_code=E_JOURNAL_CORRUPT,
            message=str(exc),
            json_output=json_output,
            details={"kind": exc.kind, "line": exc.line, "detail": exc.detail},
        )
        raise typer.Exit(code=1) from exc
    except MaterializationWriteError as exc:
        emit_cli_operation_error(
            error_code=E_STEP_WRITE_FAILED,
            message=f"step failed to publish fixture updates in {run_dir}: {exc.cause}",
            json_output=json_output,
            operation=exc.operation,
            path=run_dir,
            exc=exc.cause,
        )
        raise typer.Exit(code=1) from exc

    if json_output:
        typer.echo(_step_summary_json(result))
    else:
        typer.echo(f"step: applied {result.steps_applied}, remaining {result.steps_remaining}")


def _step_summary_json(result: StepResult) -> str:
    payload = {
        "run_id": str(result.new_replay_bundle.run_id),
        "steps_applied": result.steps_applied,
        "steps_remaining": result.steps_remaining,
        "applied_events": result.new_replay_bundle.applied_events,
        "done": result.done,
    }
    return json.dumps(payload, sort_keys=True)
