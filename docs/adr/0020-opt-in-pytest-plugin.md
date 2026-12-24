# ADR 0020: Opt-in pytest plugin

## Status

Accepted (2026-12-24, issue #272). The operator approved the scope and the
exclusions; merging the pull request approves the other decisions.

## Context

Consumers who test with pytest each write the same setup, cleanup and error handling
around the Python API. [ADR 0018](0018-supported-python-api.md) keeps every submodule
internal, so a plugin module needs its own decision.

## Decision

1. `chaos_librarian.testing` is the one supported submodule. Its contract is the
   `chaos_library` context manager, the `chaos_run` fixture and the `chaos_library`
   marker. This amends decision 1 of ADR 0018; its other submodules stay internal.
2. Consumers enable the plugin in their top-level `conftest.py` with
   `pytest_plugins = ["chaos_librarian.testing"]`. There is no `pytest11` entry point.
3. pytest stays optional. The `[testing]` extra declares the supported range, and
   `chaos_librarian` does not import the plugin.
4. Both entry points call `materialize`. A missing media tool fails the test; it does
   not skip it.
5. A relative path in the marker starts at the directory of the test file.

## Consequences

- Changing a plugin name or its behavior is a breaking change, as in ADR 0018.
- A machine without media tools gets errors, not skips. A suite that wants skips
  catches `CapabilityGateError` in its own fixture.
- The run directory is deleted when the test ends, even if the test failed.
- CI tests the locked pytest only. The lower bound was tested by hand when chosen.

## Considered & rejected

- **Do nothing.** judgment: every consumer keeps rewriting the same fixture.
- **Load through a `pytest11` entry point.** verified: the issue records a trial in
  which measured coverage fell from 50% to 24%, because entry points are imported
  before coverage starts.
- **Skip when a media tool is missing.** judgment: a CI job that lost ffmpeg would
  pass without testing anything.
- **Wrap `plan` or `run`.** judgment: `plan` creates no media and is one call with
  `tmp_path`. `run` blocks until the timeline ends, so a fixture would hand over the
  same finished library as `materialize`.
- **Export the context manager from `chaos_librarian`.** judgment: gives one feature
  two homes, and the fixture still needs a plugin module.
