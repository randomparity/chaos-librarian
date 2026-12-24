# Pytest plugin (issue #272)

## Problem

Teams that test scanners with pytest write their own setup, cleanup and error handling
around the Python API. The scope is frozen in the
[WORK:SCOPE comment](https://github.com/randomparity/chaos-librarian/issues/272#issuecomment-8035561725).
[ADR 0020](../../adr/0020-opt-in-pytest-plugin.md) records the public decisions.

## Design

New module `src/chaos_librarian/testing.py`, using only names from `chaos_librarian`:

- `chaos_library(scenario)`: context manager. Calls `materialize` into a new temporary
  directory, yields the `LibraryRun`, and deletes the directory on exit. A relative
  `scenario` starts at the current directory, as for `materialize`.
- `chaos_run`: function-scoped fixture that yields the `LibraryRun` for the closest
  `chaos_library` marker. Suites that share one library between tests write a
  wider-scoped fixture with the context manager.
- `chaos_library(scenario)` marker: takes exactly one positional path. A relative path
  starts at the directory of the test file. `pytest_configure` registers it.

Errors reach the test unchanged. For `ScenarioValidationError`, the context manager adds
each validation issue as an exception note, because the message alone does not say what
is wrong. `chaos_run` without a usable marker fails with a message showing the correct form.

The module docstring contains `PYTEST_DONT_REWRITE`. Without it, a `conftest.py` that
both enables the plugin and imports `chaos_library` gets a `PytestAssertRewriteWarning`.

`pyproject.toml` gains `testing = ["pytest>=8,<10"]`. The design spec, the package
docstring and the Python API guide name the one supported submodule.
The user guide and the container recipe belong to #283.

## Success

1. A consumer project whose `conftest.py` has only the line in ADR 0020 runs a marked
   test under `--strict-markers` and `-W error` when pytest loads it as a top-level
   `conftest.py`. The marker path does not depend on the current directory. Importing
   `chaos_library` in that `conftest.py` as well adds no warning.
2. The temporary directory is gone after a passing test, a failing test, an invalid
   scenario and a missing media tool.
3. An invalid scenario reports its validation issue codes; a missing tool reports
   `CapabilityGateError`; a missing marker reports the correct form. None is a skip.
4. `import chaos_librarian` does not load pytest.
5. The plugin tests pass on pytest 8.0.0 and on the locked version.

## Failure model

- **Actors and deployments:** developers and CI jobs running pytest on their own
  scenarios.
- **Invariants and assets:** no leftover media on disk; no silent skip; no pytest import
  from the core package; the public names above.
- **Accepted failure classes:** a killed process leaves its temporary directory, as
  with any temporary file; the marker does nothing on a test that does
  not request `chaos_run`.
- **Covered elsewhere:** late watchers with `run` (#282); podcast scenarios (#275);
  unsafe entity ids (#273); the user guide and containers (#283).

**Threat model.** No new trust boundary: scenarios are trusted input, as the Python API
guide states. The one new dependency, pytest, is optional and already in the development
group.

## Validation

Plugin tests run a small consumer project with `pytester` in a subprocess, so the outer
run and its coverage stay unaffected. They replace `materialize` with `plan`, because the
CI unit job has no media tools; the missing-tool test uses the real function with an
empty `PATH`. One `tests/integration/*_real.py` test runs the plugin with real media.
