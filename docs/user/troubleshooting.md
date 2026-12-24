# Troubleshooting

## `E_YAML_PARSE`

Read the reported scenario path and YAML parser message. Fix indentation,
quoting, and collection syntax before checking field-level errors.

## Shape Errors

`E_FIELD_MISSING`, `E_FIELD_UNKNOWN`, `E_FIELD_LITERAL`, and `E_FIELD_TYPE`
mean the scenario shape does not match the contract. Compare the reported path
with `docs/user/scenario-authoring.md` and the JSON Schema artifact.

## `E_PATH_CONTAINMENT`

Keep all scenario paths under `<run-dir>/library/`. Avoid absolute paths,
`..` traversal, and symlink escapes.

## `E_ID_UNSAFE`

Report files are named after entity ids, so each id must be safe as one file name.
Rename the id at the reported path, and every timeline `target` that uses it. The
rule is in [Scenario authoring](scenario-authoring.md#entity-ids).

An older version accepted these ids. A run directory or replay bundle that holds one
can no longer be stepped or replayed: fix the scenario and plan it again.

## `E_MATERIALIZE_UNSUPPORTED`

The scenario asks for media that `materialize` cannot make, such as an unsupported codec or
output format. The message names the problem. For an output extension, change the reported
field, or the earlier event that gave the asset that extension. The accepted extensions are in
[Scenario authoring](scenario-authoring.md#output-formats).

An older version did not check output extensions. An existing run or replay bundle that holds
an unsupported one can no longer be stepped, replayed or visualized.

## `E_LIFECYCLE_INVALID`

Check event ordering for `add_file`, `delete_file`, `move_asset`, and
slow-copy events. Examples include adding an already placed asset, operating on
an asset after delete, or committing a slow copy without a matching start.

## Exit `4`

Install or upgrade ffmpeg or ffprobe. Run:

```bash
uv run chaos-librarian capabilities --json
```

If `ready_for.materialize_media_mutations` is false, install or upgrade
mkvmerge before enabling media-mutation jobs.

If `ready_for.materialize_hevc_video` is false, install an FFmpeg build with
the `libx265` encoder before materializing HEVC or H.265 scenarios.

## Exit `5`

Inspect `materialization.json` and the recorded external tool invocation
details. This usually points to a synthesis, probe, filesystem, or media
mutation failure.

## Exit `6`

Inspect replay or compare divergence output. Replay divergence means the
recorded bundle did not reproduce the expected oracle. Compare divergence means
the consumer export differs from the run oracle.

## Exit `7`

Verify the run directory has a valid `.chaos-librarian-run` sentinel and that
all paths remain within the protected library root.
