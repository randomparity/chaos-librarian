"""Tests for ``rule_ffmpeg_output_format`` (E_MATERIALIZE_UNSUPPORTED, #291)."""

from __future__ import annotations

import pytest

from chaos_librarian.validation.codes import E_MATERIALIZE_UNSUPPORTED
from chaos_librarian.validation.reporting import IssueCollector
from chaos_librarian.validation.rules.media.ffmpeg_output_format import rule_ffmpeg_output_format
from chaos_librarian.validation.scenario_io import LineIndex


def _paths(raw: dict[str, object]) -> list[str | None]:
    collector = IssueCollector()
    rule_ffmpeg_output_format(raw, LineIndex(), collector)
    assert all(issue.code == E_MATERIALIZE_UNSUPPORTED for issue in collector.issues)
    return [issue.path for issue in collector.issues]


def _event(action: str, target: object = "a", **fields: object) -> dict[str, object]:
    return {"id": f"e_{action}", "at": "1s", "action": action, "target": target, **fields}


def _poster(to: str) -> dict[str, object]:
    return _event("create_sidecar", kind="poster", to=to)


@pytest.mark.parametrize("container", ["mka", "nut", "MKV", "ts"])
def test_listed_remux_container_accepted(minimal_scenario, container: str) -> None:
    raw = minimal_scenario(timeline=[_event("remux_container", to_container=container)])
    assert _paths(raw) == []


@pytest.mark.parametrize("container", ["zzz", "m3u8", "mpd"])
def test_unlisted_remux_container_rejected(minimal_scenario, container: str) -> None:
    raw = minimal_scenario(timeline=[_event("remux_container", to_container=container)])
    assert _paths(raw) == ["$.timeline[0].to_container"]


@pytest.mark.parametrize("to", ["r/p.avif", "r/p.JXL", "r/p%d.png", "r/p.mkv"])
def test_listed_poster_path_accepted(minimal_scenario, to: str) -> None:
    assert _paths(minimal_scenario(timeline=[_poster(to)])) == []


@pytest.mark.parametrize("to", ["r/p.zzz", "r/p", "r/.png"])
def test_unlisted_poster_path_rejected(minimal_scenario, to: str) -> None:
    assert _paths(minimal_scenario(timeline=[_poster(to)])) == ["$.timeline[0].to"]


def test_sidecar_that_ffmpeg_does_not_write_is_ignored(minimal_scenario) -> None:
    raw = minimal_scenario(
        timeline=[_event("create_sidecar", kind=kind, to="r/x.zzz") for kind in ("nfo", "cue")]
    )
    assert _paths(raw) == []


@pytest.mark.parametrize(
    "action",
    [
        "reencode_video",
        "reencode_audio",
        "edit_metadata",
        "embed_subtitle",
        "write_invalid_duration_metadata",
    ],
)
def test_in_place_event_checks_the_current_path(minimal_scenario, action: str) -> None:
    raw = minimal_scenario(
        timeline=[
            _event("rename_file", to="r/a.bin"),
            _event(action),
            _event("rename_file", to="r/a.MKV"),
            _event(action),
        ]
    )
    assert _paths(raw) == ["$.timeline[1].target"]


@pytest.mark.parametrize("container", ["avi", "webm"])
def test_embed_subtitle_needs_a_subtitle_container(minimal_scenario, container: str) -> None:
    """WHY: ffmpeg can write these, but the materializer has no subtitle codec for them."""
    raw = minimal_scenario(
        timeline=[
            _event("remux_container", to_container=container),
            _event("edit_metadata"),
            _event("embed_subtitle"),
        ]
    )
    assert _paths(raw) == ["$.timeline[2].target"]


def test_slow_copy_changes_the_path_at_commit(minimal_scenario) -> None:
    copy = _event("slow_copy_start", to="r/a.bin", temp_path="r/a.part")
    commit = {"id": "c", "at": "1s", "action": "slow_copy_commit", "for": copy["id"]}
    raw = minimal_scenario(
        timeline=[copy, _event("edit_metadata"), commit, _event("edit_metadata")]
    )
    assert _paths(raw) == ["$.timeline[3].target"]


def test_hierarchy_event_restores_the_rendered_extension(series_scenario) -> None:
    """WHY: the engine renders the path again, so the asset is an mkv file once more."""
    raw = series_scenario(
        timeline=[
            _event("rename_file", target="asset_episode", to="TV/a.bin"),
            _event("rename_season", target="season_one", title="New"),
            _event("edit_metadata", target="asset_episode"),
        ]
    )
    assert _paths(raw) == []


def test_asset_without_a_path_is_left_to_other_rules(minimal_scenario) -> None:
    raw = minimal_scenario(
        timeline=[
            _event("delete_file"),
            _event("remux_container", to_container="zzz"),
            _event("edit_metadata", target="unknown"),
            _event("edit_metadata", target=None),
        ]
    )
    assert _paths(raw) == []
