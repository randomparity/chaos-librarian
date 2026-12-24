# ADR 0019: Entity ids are safe file names

## Status

Accepted (2026-12-24, issue #273). The operator approved the id rule, the `step`
behavior and the lack of a migration; merging the pull request approves the rest.

## Context

Report files are named after entity ids: `reports/<kind>/<id>.json`. Ids were
unrestricted strings, so an id could name a file outside the run directory.
[ADR 0012](0012-import-file-reference-assets.md) already treats scenario authors as
untrusted for import paths.

## Decision

1. Every movie, series, season, episode, artist, album, disc, track, podcast, podcast
   episode, variant, bundle and asset id must be safe as one file name. An id is
   rejected when it is empty, `.` or `..`, when it contains `/`, `\` or a control
   character (U+0000 to U+001F), or when it cannot be encoded in UTF-8 or takes more
   than 246 bytes.
2. Validation enforces this with the error code `E_ID_UNSAFE`. The limit leaves room
   in a 255-byte file name for `.json` and the `.tmp` suffix of an atomic write.
3. `step` refuses a run whose stored scenario fails validation, as `plan`,
   `materialize`, `run` and `replay` do. The check follows the tamper check and comes
   before any write.

## Consequences

- Scenarios, saved run directories and replay bundles with an unsafe id stop
  validating, stepping and replaying. There is no migration: rename the id and plan
  again.
- A run directory planned by an older version can now fail `step` for any validation
  rule added since, not only this one.
- Report writers trust validated ids. New code that writes reports must validate first.
- The loader now gives the semantic rules the text of a YAML binary scalar, which is
  what the engine already used. Existing rules can reject such values where they
  skipped them before.
- Root, event and scenario ids stay unrestricted. No report is named after them, and the
  one temporary file name that uses an event id replaces unsafe characters.
- Ids that differ only by case or Unicode form can still share a report file on some
  file systems.

## Considered & rejected

- **Do nothing.** judgment: a scenario could keep overwriting files outside its run.
- **Check in the report writers.** judgment: there are three write sites, and the
  failure would come after `materialize` has spent minutes creating media.
- **Escape unsafe ids in file names.** judgment: consumers look reports up by id, so
  every reader would need the same escaping.
- **A `pattern` in the JSON Schema.** judgment: it needs a schema version bump and
  cannot express a limit in UTF-8 bytes.
