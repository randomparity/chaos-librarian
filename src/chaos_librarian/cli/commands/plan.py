"""``plan`` command: write the plan-only replay fixture for a scenario."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from chaos_librarian.api import plan_fixture
from chaos_librarian.cli._envelope import (
    E_PLAN_WRITE_FAILED,
    emit_cli_operation_error,
    emit_failure,
    synthesize_yaml_parse_report,
)
from chaos_librarian.cli._render import validate_new_out_path
from chaos_librarian.cli.app import app
from chaos_librarian.engine import PlanArtifacts
from chaos_librarian.materializer import MaterializationWriteError, ScenarioValidationError
from chaos_librarian.validation.scenario_io import ScenarioLoadError


@app.command()
def plan(
    scenario: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", callback=validate_new_out_path)],
    steps: Annotated[int | None, typer.Option("--steps", min=0)] = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Plan a scenario without creating media."""
    try:
        artifacts = plan_fixture(scenario, out, steps=steps)
    except ScenarioLoadError as exc:
        report = synthesize_yaml_parse_report(scenario, exc)
        emit_failure(report, json_output=json_output)
        raise typer.Exit(code=3) from exc
    except ScenarioValidationError as exc:
        emit_failure(exc.validation_report, json_output=json_output)
        raise typer.Exit(code=3) from exc
    except MaterializationWriteError as exc:
        emit_cli_operation_error(
            error_code=E_PLAN_WRITE_FAILED,
            message=f"plan failed to write fixture {out}: {exc.cause}",
            json_output=json_output,
            operation=exc.operation,
            path=out,
            exc=exc.cause,
        )
        raise typer.Exit(code=1) from exc

    if json_output:
        typer.echo(_plan_summary_json(artifacts, out))
    else:
        typer.echo(f"plan: wrote {out}")


def _plan_summary_json(artifacts: PlanArtifacts, out: Path) -> str:
    summary = {
        "run_id": str(artifacts.replay_bundle.run_id),
        "scenario_id": artifacts.validation_report.scenario_id,
        "schema_version": 1,
        "out": str(out.resolve()),
        "journal_entries": len(artifacts.journal),
        "ok": artifacts.validation_report.ok,
    }
    return json.dumps(summary, sort_keys=True)
