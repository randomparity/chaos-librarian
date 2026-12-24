# Python API

Use the Python API to create a library and check a consumer from a test, without
running the CLI in a subprocess. With pytest, the [plugin](pytest.md) does the setup and
cleanup. [Integration](integration.md) explains what a consumer exports and which
comparison mode to choose.

## Example

This checks a scanner that reads real files. `materialize` needs the media tools
listed in [Installation](installation.md).

```python
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import chaos_librarian
from chaos_librarian import LibraryRun, ObservedState


def scan(run: LibraryRun) -> ObservedState:
    """Replace the body with a call to your scanner."""
    files = sorted(path for path in run.path.rglob("*") if path.is_file())
    return ObservedState.model_validate(
        {
            "schema_version": 6,
            "consumer": {"name": "my-scanner"},
            "run_id": str(run.run_id),
            "observed_at": datetime.now(UTC),
            "assets": [
                {
                    "observed_ref": str(index),
                    "current_path": path.relative_to(run.path).as_posix(),
                    "content_hash": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
                }
                for index, path in enumerate(files)
            ],
        }
    )


def test_scanner(tmp_path: Path) -> None:
    run = chaos_librarian.materialize("scenario.yaml", tmp_path / "run")
    report = run.compare(scan(run))
    assert report.ok, report.findings
```

The sample scan reports every file as an asset, so it suits scenarios without
sidecars. When a scenario has subtitles, artwork or other sidecar files, report each
one in its asset's `sidecars` list; see the
[observed-state contract](../contract/observed-state.md).

## Functions

| Function | Result |
| --- | --- |
| `plan(scenario, out, *, steps=None)` | Writes the expected state without media. `steps` limits how much of the timeline is applied. |
| `step(run_dir, *, count=1)` | Applies more timeline steps to a run written by `plan`. |
| `materialize(scenario, out)` | Creates real media and applies the whole timeline. |
| `run(scenario, out, *, duration, speed="1x")` | Creates real media, then applies the timeline in real time. It blocks, so start a watcher first, in another thread or process. |
| `compare(run_dir, observed, *, mode=CompareMode.FINAL_STATE)` | Returns a `DivergenceReport`. `observed` is an `ObservedState` or the path of a JSON export. |

`out` must not exist. Missing parent directories are created. If `materialize` or
`run` fails, remove `out` and any `.<name>.staging` directory beside it before you
use the same path again.

`plan`, `materialize` and `run` return a `LibraryRun`:

- `run_dir`: the [run directory](run-artifacts.md).
- `path`: the media tree to scan, `run_dir / "library"`. `plan` does not create it.
- `run_id`: the id that `ObservedState` must carry.
- `manifest`: the current expected state, read from disk each time.
- `compare(observed, *, mode=...)`: `compare` for this run.

`step` returns a `StepResult`. Use `steps_applied`, `steps_remaining`, `done`,
`new_entries`, `new_current_manifest` and `new_replay_bundle`.

## Errors

Findings do not raise; check `report.ok`. These failures raise a
`ChaosLibrarianError`:

| Exception | Cause |
| --- | --- |
| `ScenarioLoadError` | The scenario cannot be read or parsed. |
| `ScenarioValidationError` | The scenario is invalid. Read `validation_report`. `step` raises it when the stored scenario is invalid, for example because an older version planned it. |
| `CapabilityGateError` | A media tool is missing or lacks a feature. |
| `MaterializationWriteError` | Files cannot be written, or `out` already exists. |
| `MaterializationError` | Base class of the three above and of the other typed media failures. |
| `AdapterInputError` | `compare` got an invalid run or observed state, or their run ids differ. |
| `SentinelInvalidError` | The directory is not a run directory. `SentinelInProgressError` is the case where `step` finds a run that never finished. |
| `ScenarioTamperedError`, `JournalCorruptError`, `ReplayBundleInvalidError` | `step` found files changed since they were written. A stored scenario that no longer parses raises `ScenarioLoadError`. |
| `StepUnsupportedModeError` | `step` was given a run that `plan` did not write. |

Two kinds of failure raise built-in exceptions instead:

- `ValueError`: a bad `steps`, `count`, `duration`, `speed` or `mode`; a stored file
  that is damaged or not UTF-8, including when you read `manifest`; or a scenario that
  the loader or engine cannot handle. Some unusual encodings and malformed values, such
  as an impossible date, raise this instead of `ScenarioLoadError`.
- `OSError`: `materialize` or `run` cannot read or write a media file, or `step`
  or `manifest` cannot read a stored file.

## Trusted Input

Use only scenarios and run directories that you or your team created. Validation
rejects entity ids that would put a report outside the run directory. A symlinked asset
that a timeline moves keeps its target inside the run directory, and the timeline does
not write file content through it. The other checks catch mistakes and damage. They are
not a defense against a hostile scenario or run directory. For example, `step` can still
follow a symlink that someone put in a run directory. The CLI has the same limit.

## What Is Supported

The supported names are those in `chaos_librarian.__all__`. Import them from
`chaos_librarian`. The one supported submodule is `chaos_librarian.testing`, the opt-in
[pytest plugin](pytest.md). Every other submodule is internal and can change without
notice. The package includes type information. Data models follow the
[schema versions](../contract/schema-reference.md).
