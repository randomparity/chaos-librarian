"""Real ffmpeg output for each format that has its own writer (#291)."""

from __future__ import annotations

from pathlib import Path

import pytest

import chaos_librarian
from chaos_librarian.materializer.tooling.capabilities import detect_capabilities
from chaos_librarian.materializer.tooling.probe import probe_file

pytestmark = pytest.mark.skipif(
    not detect_capabilities().ready_for.materialize_media_mutations,
    reason="output format proof requires ffmpeg/ffprobe >=7 and mkvmerge",
)

_SCENARIO = """\
schema_version: 37
scenario_id: output-formats
seed: 291
duration_scale: short
library: {{roots: [{{id: root, path: media}}]}}
movies:
  - id: movie
    title: Movie
    layout: movie_flat
    variants:
      - id: variant
        label: HD
        bundle:
          id: bundle
          assets:
            - id: asset
              role: main
              container: mkv
              duration_seconds: 1
              video: {{source: color_bars, codec: h264, resolution: sd}}
              audio: [{{source: sine, codec: aac, channels: stereo, language: eng}}]
series: []
artists: []
timeline:
  - {{id: rename, at: 1s, action: rename_file, target: asset, to: media/clip%d.mkv}}
  - {event}
"""


def _library_after(tmp_path: Path, event: str) -> tuple[Path, set[str]]:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text(_SCENARIO.format(event=event), encoding="utf-8")
    chaos_librarian.materialize(scenario, tmp_path / "made")
    library = tmp_path / "made/library"
    return library, {p.relative_to(library).as_posix() for p in library.rglob("*") if p.is_file()}


@pytest.mark.parametrize("container", ["mka", "nut", "MKV"])
def test_remux_writes_only_the_given_file(tmp_path: Path, container: str) -> None:
    """WHY: `%d` in a name must stay literal; ffmpeg must not number the output."""
    library, files = _library_after(
        tmp_path,
        f"{{id: remux, at: 2s, action: remux_container, target: asset, to_container: {container}}}",
    )

    assert files == {f"media/clip%d.{container}"}
    assert probe_file(library / f"media/clip%d.{container}").duration_seconds > 0


@pytest.mark.parametrize("extension", ["avif", "jxl"])
def test_poster_writes_only_the_given_file(tmp_path: Path, extension: str) -> None:
    """WHY: without `-update 1` the image writer turns `%d` into a number."""
    library, files = _library_after(
        tmp_path,
        "{id: poster, at: 2s, action: create_sidecar, kind: poster, target: asset, "
        f"to: media/poster%d.{extension}}}",
    )

    assert files == {"media/clip%d.mkv", f"media/poster%d.{extension}"}
    assert (library / f"media/poster%d.{extension}").stat().st_size > 0
