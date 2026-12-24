# One list of ffmpeg output formats

Issue: #291. The error code follows [ADR 0003](../../adr/0003-authorable-sidecar-content.md),
decision 4: a request that cannot be synthesized is `E_MATERIALIZE_UNSUPPORTED`.

## Problem

Since #289, ffmpeg writes only to a known extension, because ffmpeg derives other file names
from some image names and playlist formats. That list lacks `mka`, `nut`, `avif` and `jxl`,
which worked before. `validate` does not know the list, so an affected scenario validates and
then fails in `materialize` with exit code 5.

## Scope

### The list

`media_matrix.py` holds two sets and one helper:

- `SINGLE_FILE_CONTAINER_EXTENSIONS`: today's containers plus `mka` and `nut`. ffmpeg gets the
  output name with no extra option.
- `SINGLE_FILE_IMAGE_EXTENSIONS`: today's image types plus `avif` and `jxl`. ffmpeg also gets
  `-update 1`, which makes the image writer take the name literally.
- `ffmpeg_output_extension(path)`: the lower-case extension, without the dot. Validation and
  the materializer both use it, so they agree on case and on names without an extension.

The table that selects a subtitle codec for `embed_subtitle` moves there from the media
handler. It is the shorter list of containers that event can write. Its `webm` entry goes: it
selects SRT, and ffmpeg accepts only WebVTT subtitles in `webm`, so that event always failed. The private tables in
`phase_b/content.py` and `phase_b/media/handler.py` are removed.

With ffmpeg 8.1.3, a file-open trace shows one created file, the given name, for each added
format and for a name that contains `%d`. `mka` and `nut` have their own writers. `jxl` uses the
image writer, and needs `-update 1`: without it, `p%d.jxl` creates `p1.jxl`. `avif` has its
own writer and is also an image writer extension; both accept the option.

### The rule

A new semantic rule walks the timeline with the existing path projection. It reports
`E_MATERIALIZE_UNSUPPORTED` when the output extension is not in the list for that event:

| Event | Path checked | Field reported |
|---|---|---|
| `remux_container` | current path with the new extension | `to_container` |
| `create_sidecar`, kind `poster` | `to` | `to` |
| `embed_subtitle` | current path, against the subtitle containers | `target` |
| `reencode_video`, `reencode_audio`, `edit_metadata`, `write_invalid_duration_metadata` | current path | `target` |

The message names the path and the accepted extensions. An asset without a current path is
skipped; other rules report that. `update_sidecar` is not checked, because a poster keeps the
path that `create_sidecar` was checked for. `extract_subtitle` is not checked: it names its
format explicitly and accepts any extension.

A codec that does not fit an accepted container still fails in ffmpeg, as today.

### Other formats

Other extensions that ffmpeg can write, such as `m2ts`, `flv` or `ogg`, already fail in
`materialize` since #289. The issue does not ask for them, so they stay out of the list.

## Failure model

- **Actors and deployments:** a developer or a CI job runs the command line tool or the Python
  API on a scenario it trusts, on Linux or macOS with ffmpeg 7 or later.
- **Invariants:** ffmpeg creates no file except the one it was given. The rule rejects no
  scenario that `materialize` can complete.
- **Accepted:** an ffmpeg build without an AV1 or JPEG XL encoder fails in `materialize`, as any
  missing encoder does. One wrong extension can be reported again by later events on the same
  path; one correction removes them all.
- **Covered elsewhere:** path syntax in `to_container` is `E_PATH_CONTAINMENT`.

### Threat model

- **Boundary:** a scenario path becomes an ffmpeg output argument. This design widens that
  boundary by four extensions and adds no other.
- **Actors:** the scenario author, who is trusted by the documented contract. The control
  protects against mistakes, not against a hostile author.
- **Control:** the list, `-update 1` for images, the exclusive temporary file, and the folder
  check from #289. The materializer keeps its own check, so it does not rely on validation.
- **Out of scope:** untrusted scenarios and links planted between commands (#274).

## Success

1. The four formats materialize, and the library holds exactly the expected files, also for a
   name that contains `%d`.
2. Each event in the table is rejected for an extension that is not listed, at the named field,
   and accepted for a listed one in either case. The current path follows earlier renames,
   moves, slow copies, remuxes and hierarchy changes.
3. Both sides import the same sets; no second copy remains in `src/`.
4. The shipped scenario fixtures and recipes validate without changes.

## Compatibility

There is no schema, command line or journal change, and no new error code. Scenarios that
`materialize` could not complete now fail in `validate`. Every command runs the same
validation, so these also stop working with such a scenario:

- `plan`, and `run` when its duration ends before the event;
- `step` and `replay` for an existing plan-only run or bundle; and
- `visualize` for an existing run of any kind, including one that completed before #289.
