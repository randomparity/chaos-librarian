# CLI Reference

```text
chaos-librarian validate scenario.yaml --json
chaos-librarian generate --profile fuzz-smoke --seed 123 --out scenario.yaml --json
chaos-librarian generate --profile fuzz-regression --lane core-fs --seed 456 --out scenario.yaml --json
chaos-librarian generate --profile fuzz-regression --count 9 --seed 42 --out ./generated/
chaos-librarian import ./media-library --out imported/scenario.yaml --json
chaos-librarian plan scenario.yaml --out fixtures/run-001 --steps 3 --json
chaos-librarian materialize scenario.yaml --out fixtures/run-001 --json
chaos-librarian run scenario.yaml --out fixtures/run-001 --duration 90s --speed 10x --json
chaos-librarian step fixtures/run-001 --next 1 --json
chaos-librarian replay fixtures/run-001/replay.json --out fixtures/replay-001 --json
chaos-librarian inspect fixtures/run-001 --json
chaos-librarian capabilities --json
chaos-librarian clean fixtures/run-001 --json
chaos-librarian compare fixtures/run-001 observed-state.json --mode final-state --json
```

All commands support `--json`. Exit codes:

| code | meaning                                                       |
|------|---------------------------------------------------------------|
| `0`  | success                                                       |
| `1`  | generic failure or adapter input error                        |
| `2`  | usage error                                                   |
| `3`  | scenario validation failed                                    |
| `4`  | required external tool missing or version too low             |
| `5`  | materialization failed                                        |
| `6`  | replay or compare diverged                                    |
| `7`  | filesystem safety violation (containment or sentinel)         |

## Commands

`validate` checks a scenario and exits `3` when YAML, shape, or semantic
validation fails.

`generate` writes deterministic fuzz scenario YAML. `--profile` accepts
`fuzz-smoke` or `fuzz-regression`; `--seed` must be a non-negative integer.
`--lane` defaults to `smoke` for `fuzz-smoke` and is required for
`fuzz-regression` when `--count` is 1. `--out` must point to a new file whose
parent directory already exists. `--count N` (default `1`, max `1000`) generates
a batch: with `N > 1`, `--out` is an existing directory and `N` scenarios are
written as `<scenario_id>.yaml`, with seeds `seed .. seed+N-1` and (for
`fuzz-regression` without `--lane`) lanes cycling the canonical order. A failed
batch removes the files it wrote (exit `1`); a usage error such as a target-name
collision exits `2` before writing.

`import` turns an existing media library into a self-contained scenario
bundle: it scans the input directory, probes video/audio files with ffprobe,
classifies works (series episodes under `Season NN` directories, movies,
music), attaches subtitle/NFO/poster sidecars, and copies accepted media into
a content-addressed `media/` bundle beside a new scenario YAML. `--mode`
accepts `full` (default), `sample` (files per container capped by `--max-works`), or `dedup`
(deduplicate by content hash). `--mode sample` alone adds no cap. `--max-works`, `--max-variants`, and
`--max-duration-s` cap what gets imported; trimmed items are recorded as
skips with reasons. Exit codes: `0` success, `1` operational failure
(`E_IMPORT_FAILED`, including an empty import or missing ffprobe output),
`2` usage error (bad `--mode` or unusable `--out`), `4` ffprobe missing or
below minimum.

`import --mapping-out sources.json` optionally writes a UTF-8 JSON object mapping
source media paths relative to the input directory (POSIX separators) to emitted
asset ID strings. Keys are sorted and JSON-escaped; only media surviving the
selected mode and caps appears. Distinct sources can share bundled bytes while
retaining distinct IDs in full mode. Skipped files and sidecar events are omitted.
The normal report and scenario formats do not change. Filenames may be private;
the mapping intentionally includes them, but omits the absolute source root.

The mapping parent must already be a directory. Existing destinations (including
dangling symlinks), the scenario path, and paths inside the input or `media/`
bundle directory are refused with usage exit `2`, including symlink aliases.
Mapping publication follows scenario validation and uses atomic no-overwrite
publication. A publication error exits `1` (`E_IMPORT_FAILED`) and rolls back
this attempt's new outputs, preserving pre-existing files. As with existing import,
this is exception rollback, not a cross-file transaction for process/power loss.

`import --add-chaos` appends a bounded deterministic timeline to the imported
snapshot: `--chaos-seed` defaults to `0` (nonnegative), and `--chaos-events` defaults
to `12` (`1..1000`). Tuning options require `--add-chaos`; invalid values or
combinations exit `2` before scanning. Without opt-in the seed remains `0` and
the timeline contains only detected sidecar creation.

Added events start after the initial sidecars: a seeded rename first, then seeded
rename, move or positive-one-second mtime updates on surviving imported media.
Generated IDs and paths avoid existing entity/sidecar reservations. The emitted
scenario records the seed and declares the existing `filesystem-artifacts`
profile when mtime events require it. Fixed final topology, seed and count yield
the same mutation sequence; the existing scenario ID still contains a timestamp.
No imported track rewrites are generated. Report and optional mapping semantics
stay unchanged; validate, plan and materialize use the existing commands.

`plan` writes an oracle-only fixture. `--steps N` applies a prefix of
user-visible step units.

`materialize` writes real media files under `library/` and records
`materialization.json`.

`run` is the wall-clock materialization command; it applies the same logical
timeline as step mode over elapsed wall-clock time.

`run --duration` sets the wall-clock run length. `run --speed` scales logical
time, defaults to `1x`, and accepts multiplier values such as `10x`.

`step` advances a plan-only fixture by `--next N` user-visible step units.
Materialize and run directories are rejected with `E_STEP_UNSUPPORTED_MODE`
until materialized stepping is implemented. If the stored scenario does not pass
validation, for example because an older version planned it, `step` prints the
validation report, changes nothing and exits `3`.

`replay` reproduces a recorded plan or run replay bundle. `--against` compares
the replayed output with an existing original run directory.

`inspect` reports fixture metadata and sentinel state without mutating the run.

`capabilities` reports local ffmpeg, ffprobe, mkvmerge, and readiness status.

`clean` removes a run directory only when the sentinel validates.

`compare` validates a consumer `observed-state.json` export and emits a
`divergence.schema.json` report. It exits `6` when comparison completes and
finds differences.

See [`chaos-librarian-design.md` "CLI Contract"](../specs/chaos-librarian-design.md)
for the historical design context.
