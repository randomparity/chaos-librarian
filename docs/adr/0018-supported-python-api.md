# ADR 0018: Supported Python API

## Status

Accepted (2026-12-24, issue #271). The operator approved the scope, the exclusions
and the dependency ranges; merging the pull request approves the other decisions.

## Context

The package root exported only `__version__`, and the plan and step sequences
lived in the CLI. Python consumers had to run subprocesses or import internals
that the design spec told them not to depend on. Exact `==` runtime pins also
stopped the package from sharing an environment with a consumer.

## Decision

1. The supported Python names are those in `chaos_librarian.__all__`: five
   functions (`plan`, `step`, `materialize`, `run`, `compare`), the `LibraryRun`
   handle, the types they take or return, and the exceptions a caller handles.
   The spec holds the exact list and a test enforces it. Every submodule,
   including `chaos_librarian.api` and `chaos_librarian.adapter`, stays internal.
2. Contract models (`Manifest`, `ObservedState`, `DivergenceReport`, and the journal
   entries and replay bundle inside `StepResult`) follow their schema versions. Callers build `ObservedState` with `model_validate`, so nested
   model classes need no export. For `StepResult`, the supported attributes are
   `new_entries`, `new_current_manifest`, `new_replay_bundle`, `steps_applied`,
   `steps_remaining` and `done`; `new_report_set` is internal.
3. Functions take scenario paths, not `Scenario` objects. A run records the source
   bytes, `plan` derives its run id from their hash, and import assets resolve
   beside the scenario file. `materialize` and `run` use a random run id.
4. Failures raise typed exceptions. Exit codes and JSON envelopes stay in the CLI.
   Importing the package does not load Typer.
5. Core dependencies declare tested ranges; `uv.lock` pins what CI runs.

## Consequences

- Renaming or removing an exported name, or changing its behavior, is a breaking
  change that needs a release note. Adding a name is not.
- Importing any submodule now also imports the engine and materializer.
- `plan` raises `ScenarioValidationError`, which subclasses `MaterializationError`,
  so all three run-creating functions report an invalid scenario the same way.
- `plan` and `step` report failed writes as `MaterializationWriteError`, the type
  `materialize` and `run` already use, so one rule for `out` has one exception.
- The design spec called `chaos_librarian.adapter` a consumer package. It is now
  internal, and `chaos_librarian.compare` replaces it. The package has not been
  published, so no deprecation period is needed.
- `engine.SentinelInvalidError` is the only class of that name; the adapter's
  duplicate is gone.
- CI tests the locked versions only. The lower bounds were tested once, by hand,
  when they were chosen.

## Considered & rejected

- **Do nothing.** judgment: leaves consumers copying CLI logic.
- **`Plan`, `Materializer` and `Comparator` classes.** judgment: state holders for
  operations that are single calls; excluded by the operator.
- **Accept a `Scenario` object.** verified: `compute_plan_only_run_id` in
  `contract/replay_bundle.py` takes a hash of the source bytes, and `materialize_scenario`
  passes `scenario_path.resolve().parent` as the import root (commit 5bcae43). A
  parsed object carries neither.
- **Support every submodule.** judgment: freezes internals that sprints still move.
- **Lazy exports through module `__getattr__`.** judgment: hides names from type
  checkers unless every import is written twice.
