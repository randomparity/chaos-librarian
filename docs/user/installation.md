# Installation

## Prerequisites

- Python 3.13 or newer.
- `uv`.
- ffmpeg 7.0+ and ffprobe 7.0+ for `materialize` and `run`.
- mkvmerge from MKVToolNix 80+ for full media-mutation readiness.

## Project Setup

```bash
uv sync
uv run chaos-librarian --help
```

## Use As A Dependency

```bash
uv add "chaos-librarian @ git+https://github.com/randomparity/chaos-librarian"
```

The package declares version ranges for its runtime dependencies, so it can share an
environment with your application. CI tests the versions in `uv.lock`; other versions
inside the ranges are expected to work but are not tested on each change.

## Capability Check

```bash
uv run chaos-librarian capabilities --json
```

Read `ready_for.materialize_static`,
`ready_for.materialize_filesystem_mutations`, and
`ready_for.materialize_media_mutations` before enabling media-heavy tests in CI.

## Plan-Only Setup

Plan-only workflows require only Python dependencies. Use `plan` when the
machine does not have media tools or when authoring scenario behavior before
generating real files.
