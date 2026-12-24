"""Moved links in real runs: the plan, ``materialize``, ``run`` and replay must agree."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

import chaos_librarian
from chaos_librarian import LibraryRun
from chaos_librarian.cli.app import app
from chaos_librarian.materializer.tooling.capabilities import detect_capabilities

pytestmark = pytest.mark.skipif(
    not detect_capabilities().ready_for.materialize_static,
    reason="symlink move proof requires ffmpeg/ffprobe >=7",
)

_VIDEO = (
    "role: main, container: mkv, duration_seconds: 1, "
    "video: {source: color_bars, codec: h264, resolution: sd}, "
    "audio: [{source: sine, codec: aac, channels: stereo, language: eng}]"
)
_AUDIO = (
    "role: main, container: flac, duration_seconds: 1, "
    "audio: [{source: sine, codec: flac, channels: stereo, language: eng}]"
)


def _variant(name: str, asset: str) -> str:
    bundle = f"{{id: b_{name}, assets: [{{id: {name}, {asset}}}]}}"
    return f"[{{id: v_{name}, label: HD, bundle: {bundle}}}]"


_SCENARIO = f"""\
schema_version: 37
scenario_id: symlink-moves
seed: 287
duration_scale: short
library: {{roots: [{{id: root, path: media}}]}}
movies:
  - {{id: m1, title: Original, layout: movie_flat, variants: {_variant("original", _VIDEO)}}}
  - id: m2
    title: Link
    layout: movie_flat
    variants: {_variant("movie_link", _VIDEO + ", symlink: {to_asset: original}")}
series:
  - id: show
    title: Show
    layout: season_folders
    episode_naming: sxxexx_title
    seasons:
      - id: season
        season_number: 1
        title: Season 1
        episodes:
          - id: e1
            episode_number: 1
            title: One
            variants: {_variant("episode", _VIDEO)}
          - id: e2
            episode_number: 2
            title: Two
            variants: {_variant("episode_link", _VIDEO + ", symlink: {to_asset: episode}")}
      - {{id: season_2, season_number: 2, title: Season 2, episodes: []}}
artists:
  - id: artist
    name: Artist
    layout: artist_album_disc
    track_naming: disc_track_number_title
    albums:
      - id: album
        title: Album
        release_year: 2026
        discs:
          - id: disc
            disc_number: 1
            tracks:
              - id: t1
                track_number: 1
                title: One
                performers: [Artist]
                variants: {_variant("track", _AUDIO)}
              - id: t2
                track_number: 2
                title: Two
                performers: [Artist]
                variants: {_variant("track_link", _AUDIO + ", symlink: {to_asset: track}")}
timeline:
  - {{id: deeper, at: 100ms, action: move_asset, target: movie_link, to: a/b/c/link.mkv}}
  - {{id: shallower, at: 200ms, action: rename_file, target: movie_link, to: link.mkv}}
  - {{id: swap, at: 300ms, action: swap_episode_numbers, target: e1, with_episode: e2}}
  - {{id: reseason, at: 400ms, action: move_episode_to_season, target: e2,
     to_season: season_2, episode_number: 5}}
  - {{id: redisc, at: 500ms, action: renumber_disc, target: disc, disc_number: 2}}
"""

_LINKS = {"movie_link": "original", "episode_link": "episode", "track_link": "track"}


def _locations(run: LibraryRun) -> dict[str, str]:
    return {location.asset_id: location.path for location in run.manifest.locations}


def _assert_links_keep_their_targets(library: Path, locations: dict[str, str]) -> None:
    for link_asset, target_asset in _LINKS.items():
        link = library / locations[link_asset]
        target = library / locations[target_asset]
        assert link.is_symlink(), link_asset
        assert not link.readlink().is_absolute()
        assert link.resolve() == target.resolve(), link_asset
        assert target.is_file()
        assert not target.is_symlink()


def test_moved_links_keep_their_targets(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text(_SCENARIO, encoding="utf-8")

    planned = _locations(chaos_librarian.plan(scenario, tmp_path / "planned"))
    chaos_librarian.materialize(scenario, tmp_path / "made")
    chaos_librarian.run(scenario, tmp_path / "timed", duration="1s")
    replay = CliRunner().invoke(
        app,
        ["replay", str(tmp_path / "timed/replay.json"), "--out", str(tmp_path / "replayed")],
    )
    assert replay.exit_code == 0, replay.stdout + replay.stderr

    assert planned["movie_link"] == "link.mkv"
    assert "/Season 02/" in planned["episode_link"]
    assert "/Disc 02/" in planned["track_link"]
    for name in ("made", "timed", "replayed"):
        _assert_links_keep_their_targets(tmp_path / name / "library", planned)
