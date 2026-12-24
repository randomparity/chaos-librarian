# Supported Python API (issue #271)

Decision record: [ADR 0018](../../adr/0018-supported-python-api.md).

## Problem

Python consumers have no supported entry point. Materialize, run and compare are
callable functions, but plan and step sequencing exists only in the CLI, the
package has no `py.typed`, and exact pins block shared environments.

## Design

`src/chaos_librarian/api.py` holds a thin facade; `chaos_librarian/__init__.py`
re-exports the supported names. `StrPath` is `str | os.PathLike[str]`.

| Name | Behavior |
| --- | --- |
| `plan(scenario, out, *, steps=None) -> LibraryRun` | Load, validate, plan, write. `steps < 0` raises `ValueError`. |
| `step(run_dir, *, count=1) -> StepResult` | Check the sentinel and mode, advance, write. Plan-only runs only. |
| `materialize(scenario, out) -> LibraryRun` | Calls `materialize_scenario`. |
| `run(scenario, out, *, duration, speed="1x") -> LibraryRun` | Calls `run_wall_clock_scenario`. |
| `compare(run_dir, observed, *, mode=FINAL_STATE) -> DivergenceReport` | `observed` is an `ObservedState` or a JSON path. |

`LibraryRun` is a frozen dataclass with `run_dir` and `run_id`. Its `path` property
is `run_dir / "library"`, the tree a scanner reads (plan-only runs do not create
it). Its `manifest` property reads `manifest.current.json` on each access, so it is
current after `step`. Its `compare` method calls `compare`. `run_id` is needed
because `ObservedState` requires it.

`plan`, `materialize` and `run` share one rule for `out`: it must not exist, and
missing parents are created. The CLI keeps its stricter check that the parent exists.
A failed `materialize` leaves `out` for diagnosis, and a failed `run` can leave
`.<name>.staging` beside it; either must be removed before a retry, as with the CLI.

### Supported names

`chaos_librarian.__all__` holds exactly these names, and a test compares the set:

- `__version__`, `plan`, `step`, `materialize`, `run`, `compare`, `LibraryRun`
- `StepResult`, `Manifest`, `ObservedState`, `DivergenceReport`, `CompareMode`
- `ChaosLibrarianError`, `ScenarioLoadError`, `ScenarioValidationError`,
  `MaterializationError`, `MaterializationWriteError`, `CapabilityGateError`,
  `AdapterInputError`, `SentinelInvalidError`, `SentinelInProgressError`,
  `ScenarioTamperedError`, `JournalCorruptError`, `ReplayBundleInvalidError`,
  `StepUnsupportedModeError`

### Errors

The facade adds three exceptions, each a `ChaosLibrarianError`:

- `SentinelInProgressError`, a `SentinelInvalidError`: the run never finished.
- `ReplayBundleInvalidError` (`path`, `cause`): `replay.json` is unreadable.
- `StepUnsupportedModeError` (`execution_mode`): the run is not plan-only.

It reuses `ScenarioValidationError` for a `plan` of an invalid scenario and
`MaterializationWriteError` (`operation`, `path`, `cause`) for a failed write in
`plan` or `step`. Other existing exceptions pass through, including `OSError` for
media files that cannot be read or written, and `ValueError` for run files that are
not UTF-8 and scenarios the loader or engine cannot handle. Bad `steps`, `count`, `duration`, `speed` or `mode` values raise
`ValueError`.
A missing or unreadable `scenario.yaml`, or an unreadable `journal.jsonl`, raises
`OSError` from `step`, as today. A missing `journal.jsonl` still counts as empty.

### CLI

`step` calls `api.step`. `plan` calls `api.plan_fixture`, the internal function
that `api.plan` wraps, because its JSON summary needs the plan artifacts. Both
commands keep only argument handling, error mapping and output.

### Ownership

| Responsibility | Now | After | Callers |
| --- | --- | --- | --- |
| Plan and step sequence | `cli/commands/{plan,step}.py` | `api.py` | both commands; old code removed |
| `SentinelInvalidError` | `engine/step.py` and `adapter/fixture.py` | `engine/step.py` | `adapter/fixture.py` imports it, so `cli/commands/compare.py` is unchanged |

### Dependencies

| Package | Range | Why |
| --- | --- | --- |
| packaging | `>=24.0` | Calendar versions, stable `Version` API; a cap would only cause conflicts. |
| pydantic | `>=2.12.0,<3` | Major version is the compatibility boundary. |
| typer | `>=0.16.0,<1` | Used by the CLI only. |
| ruamel.yaml | `>=0.18.6,<0.20` | 0.x minor releases can break. |

The unit suite and schema check passed at all four lower bounds together and the
unit suite passed at the newest releases (Python 3.13, commit 5bcae43). Dependabot
needs no change for releases inside a range: for the existing dev ranges it updates
`uv.lock` and leaves the range alone (commit 5bcae43, ruff and pytest). Raising an
upper bound needs the suite run at the new version.

### Failure model

1. Actors and deployments: a developer or CI job running Python 3.13+ on a local
   POSIX filesystem, calling the API or CLI in one process per run directory.
2. Invariants: CLI commands, options, exit codes and JSON; run-directory bytes;
   the names in `chaos_librarian.__all__`; paths contained in `library/`.
3. Accepted: two processes stepping one directory (excluded from scope); a step
   interrupted between file writes (existing recovery rule: step again); a future
   dependency release inside a range breaking us (bounded: CI uses the lock);
   dependency versions between the tested bounds that were not run.
4. Covered elsewhere: pytest fixtures (#272); reports (#109); schema drift
   (`schema_export --check`).

### Threat model

- Boundaries added: none. The API runs with the caller's own privileges. Widened:
  the dependency versions an installer may choose.
- Actors: a compromised dependency release. This spec trusts the author of a scenario
  or run directory, because existing checks do not contain a hostile one. The user
  guide says so. ADR 0012 treats the author as untrusted for `import_source` paths;
  those checks stay in force.
- Controls: CI installs hashed versions from `uv.lock` while the lock is current. It
  does not pass `--locked`, so a stale lock is updated rather than rejected.
- Out of scope: caller-chosen `out` and `run_dir` values, which are trusted as the
  CLI's are; consumer lock files; containing hostile input, which would change what
  validation and the CLI accept.

## Success

1. The five functions and `LibraryRun` work when imported from `chaos_librarian`.
2. Existing CLI tests pass; only two monkeypatch targets move with the code.
3. A built wheel contains `chaos_librarian/py.typed`.
4. `uv.lock` changes only this package's `requires-dist` specifiers and the lock
   format revision that uv writes; no locked version moves.
5. ADR 0018 and the design spec name the supported surface.
6. A real-media test imports only `chaos_librarian`, scans files, and sees `ok`
   for a correct scan and findings after a file is changed.
