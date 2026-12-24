# Entity id safety (issue #273)

Decision record: [ADR 0019](../../adr/0019-entity-ids-are-safe-file-names.md).

## Problem

Report files are named after entity ids, and nothing checks that an id is safe as a
file name. `step` also computes a validation report for the stored scenario and
ignores it.

## Design

- `validation/rules/paths/entity_id_safety.py` adds `rule_entity_id_safe`. It walks the
  13 id kinds with the existing `iter_global_namespaces` and reuses
  `is_safe_path_component`, adding the 246-byte limit (255 − `.json` − `.tmp`).
  An id that UTF-8 cannot encode also fails, because no report could be written. It
  reports `E_ID_UNSAFE` at the id. The message quotes at most 40 characters of the id.
- `scenario_io` turns a YAML binary scalar into its UTF-8 text while loading. The
  scenario model already reads such a value as text, so without this the semantic
  rules, which look at the raw tree, skip a value that the engine then uses. Bytes that
  are not UTF-8 stay as they are and fail the shape check.
- `api.step` calls the engine's tamper check, then raises `ScenarioValidationError` if
  the stored scenario's report is not `ok`, then calls `step_fixture`. It is not
  after `step_fixture`, which would fail with an untyped error on a scenario that no
  longer fits the model, and not inside it, because the exception belongs to the
  materializer, which imports the engine. `step_fixture` keeps its own
  tamper check. `verify_scenario_integrity` becomes public in the engine for this.
- The `step` command prints the validation report and exits 3, as `plan` does.

## Success

1. Validation rejects an unsafe id of each of the 13 kinds with `E_ID_UNSAFE`, and
   still accepts the shipped scenarios and recipes.
2. `plan`, `step`, `materialize` and `run` refuse a scenario with an unsafe id and
   change no file inside or outside the run directory. `replay` refuses it with its
   existing integrity error (exit 6).
3. A changed stored scenario that still parses reports `ScenarioTamperedError`, valid or
   not.
4. The Python API guide says what the checks now guarantee and what they do not.

## Failure model

- **Actors and deployments:** a developer or CI job on Linux or macOS that runs a
  scenario, run directory or replay bundle written by someone else.
- **Invariants and assets:** files outside the run directory; the public error code,
  exit code and exceptions.
- **Accepted failure classes:** ids that differ only by case or Unicode form share a
  report file on some file systems (operator exclusion); Windows device names, because
  Windows is not a target; a hand-edited run directory, beyond the tamper check.
- **Covered elsewhere:** planted symlinks (#274); podcast crash (#275); missing journal
  (#276); untyped read errors (#278).

**Threat model.** The boundary is scenario text from another author. Actor: that author.
Asset: files the operator can write. Mitigation: ids are checked on the same text the
engine uses, before any command writes. No new dependency, permission or secret.
