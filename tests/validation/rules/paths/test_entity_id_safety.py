"""Per-rule tests for ``rule_entity_id_safe`` (E_ID_UNSAFE).

WHY: report files are named ``<id>.json``. An id that is not one file name could
make a report overwrite a file outside the run directory (ADR 0019).
"""

from __future__ import annotations

from typing import Any

import pytest

from chaos_librarian.contract.scenario import Scenario
from chaos_librarian.validation.codes import E_ID_UNSAFE, format_jsonpath
from chaos_librarian.validation.reporting import IssueCollector
from chaos_librarian.validation.rules.hierarchy.walkers import entity_ids_by_kind
from chaos_librarian.validation.rules.paths.entity_id_safety import rule_entity_id_safe
from chaos_librarian.validation.semantic import run_semantic_pass

_VARIANT = ("movies", 0, "variants", 0)
_ENTITY_LOCS: dict[str, tuple[str | int, ...]] = {
    "movie": ("movies", 0),
    "series": ("series", 0),
    "season": ("series", 0, "seasons", 0),
    "episode": ("series", 0, "seasons", 0, "episodes", 0),
    "artist": ("artists", 0),
    "album": ("artists", 0, "albums", 0),
    "disc": ("artists", 0, "albums", 0, "discs", 0),
    "track": ("artists", 0, "albums", 0, "discs", 0, "tracks", 0),
    "podcast": ("podcasts", 0),
    "podcast_episode": ("podcasts", 0, "episodes", 0),
    "variant": _VARIANT,
    "bundle": (*_VARIANT, "bundle"),
    "asset": (*_VARIANT, "bundle", "assets", 0),
}


def _at(raw: Any, loc: tuple[str | int, ...]) -> Any:
    for part in loc:
        raw = raw[part]
    return raw


@pytest.fixture
def every_kind(minimal_scenario, series_scenario, music_scenario, podcast_scenario):
    """One valid-shape scenario that holds every entity kind."""
    raw = minimal_scenario(
        series=series_scenario()["series"],
        artists=music_scenario()["artists"],
        podcasts=podcast_scenario()["podcasts"],
    )
    Scenario.model_validate(raw)
    return raw


def _unsafe_paths(raw, empty_index) -> list[str | None]:
    collector = IssueCollector()
    run_semantic_pass(raw, empty_index, collector)
    return [issue.path for issue in collector.issues if issue.code == E_ID_UNSAFE]


def test_locations_cover_every_entity_kind(every_kind) -> None:
    """A new entity kind must be added here, so that its ids are tested too."""
    assert set(_ENTITY_LOCS) == set(entity_ids_by_kind(every_kind))


@pytest.mark.parametrize("kind", _ENTITY_LOCS)
def test_every_entity_kind_is_checked(kind: str, every_kind, empty_index) -> None:
    assert _unsafe_paths(every_kind, empty_index) == []
    loc = _ENTITY_LOCS[kind]
    _at(every_kind, loc)["id"] = "../escaped"
    assert _unsafe_paths(every_kind, empty_index) == [format_jsonpath((*loc, "id"))]


@pytest.mark.parametrize(
    "entity_id",
    [
        "",
        ".",
        "..",
        "../escaped",
        "/absolute",
        "nested/id",
        "trailing/",
        "back\\slash",
        "nul\x00",
        "line\nbreak",
        "\ud800",  # no UTF-8 form, so no report could be written
        "a" * 247,
        "é" * 124,  # 248 bytes, but only 124 characters
    ],
)
def test_unsafe_id_is_rejected(entity_id: str, minimal_scenario, empty_index) -> None:
    raw = minimal_scenario(asset_id=entity_id)
    path = format_jsonpath((*_ENTITY_LOCS["asset"], "id"))
    assert _unsafe_paths(raw, empty_index) == [path]


@pytest.mark.parametrize(
    "entity_id", ["asset_hd_main", "a.b", "...", "..a", "with space", "é" * 123, "a" * 246]
)
def test_safe_id_is_accepted(entity_id: str, minimal_scenario, empty_index) -> None:
    assert _unsafe_paths(minimal_scenario(asset_id=entity_id), empty_index) == []


def test_longest_id_fits_the_temporary_report_name(tmp_path) -> None:
    """The limit exists for the longest name an atomic report write creates."""
    (tmp_path / ("a" * 246 + ".json.tmp")).touch()
    with pytest.raises(OSError, match="name too long"):
        (tmp_path / ("a" * 247 + ".json.tmp")).touch()


def test_message_shortens_a_long_id(minimal_scenario, empty_index) -> None:
    collector = IssueCollector()
    rule_entity_id_safe(minimal_scenario(asset_id="a" * 5000), empty_index, collector)
    [issue] = collector.issues
    assert "asset_id" in issue.message
    assert len(issue.message) < 200
