"""Phase-B materializer support for hierarchy journal path moves."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from chaos_librarian.contract.journal import JournalEntry
from chaos_librarian.contract.materialization import FilesystemAction
from chaos_librarian.contract.scenario import TimelineActionName
from chaos_librarian.materializer.errors import FilesystemActionError
from chaos_librarian.materializer.phase_b.filesystem import (
    apply_filesystem_action,
    make_filesystem_phase_b_context,
)
from tests.materializer.conftest import _atomic_entry
from tests.materializer.test_filesystem import _scenario, _scenario_assets


def _apply(library: Path, entry: JournalEntry) -> FilesystemAction | None:
    ctx = make_filesystem_phase_b_context(
        library_root=library,
        scenario_assets=_scenario_assets(_scenario()),
        resolved_seed=1234,
    )
    return apply_filesystem_action(ctx, entry)


def _temp_event_token(event_id: str) -> str:
    digest = hashlib.sha256(event_id.encode("utf-8")).hexdigest()[:8]
    return f"{event_id[:48]}-{digest}"


def _temp_name(event_id: str, index: int) -> str:
    return f".chaos-hierarchy-{_temp_event_token(event_id)}-{index}.tmp"


def test_hierarchy_move_rejects_destination_occupied_outside_move_set(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    source = library / "tv" / "Show - S01E01.mkv"
    occupied = library / "tv" / "Show - S01E02.mkv"
    source.write_bytes(b"source")
    occupied.write_bytes(b"occupied")
    entry = _atomic_entry(
        event_id="renumber_001",
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    with pytest.raises(FilesystemActionError) as exc_info:
        _apply(library, entry)

    assert exc_info.value.asset_id == "asset_hd_main"
    assert source.read_bytes() == b"source"
    assert occupied.read_bytes() == b"occupied"


def test_hierarchy_move_temp_collision_preserves_unstaged_sources(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "01 - First.flac"
    second = library / "music" / "02 - Second.flac"
    event_id = "renumber_disc_001"
    preexisting_temp = library / "music" / _temp_name(event_id, 1)
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    preexisting_temp.write_bytes(b"preexisting")
    entry = _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENUMBER_DISC,
        target="disc_1",
        state_delta={
            "metadata": {"disc_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/01 - First.flac",
                    "to_path": "music/02 - Second.flac",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/02 - Second.flac",
                    "to_path": "music/01 - First.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    with pytest.raises(FilesystemActionError):
        _apply(library, entry)

    assert first.read_bytes() == b"first"
    assert second.read_bytes() == b"second"
    assert preexisting_temp.read_bytes() == b"preexisting"
    assert not (library / "music" / _temp_name(event_id, 0)).exists()


def test_hierarchy_move_temp_name_is_reserved_against_destinations(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "01 - First.flac"
    second = library / "music" / "02 - Second.flac"
    event_id = "renumber_disc_001"
    first_destination = library / "music" / _temp_name(event_id, 1)
    second_destination = library / "music" / "03 - Third.flac"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    entry = _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENUMBER_DISC,
        target="disc_1",
        state_delta={
            "metadata": {"disc_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/01 - First.flac",
                    "to_path": f"music/{first_destination.name}",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/02 - Second.flac",
                    "to_path": "music/03 - Third.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    _apply(library, entry)

    assert not first.exists()
    assert not second.exists()
    assert first_destination.read_bytes() == b"first"
    assert second_destination.read_bytes() == b"second"


def test_hierarchy_move_temp_name_is_reserved_against_destination_parents(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "01 - First.flac"
    second = library / "music" / "02 - Second.flac"
    event_id = "renumber_disc_001"
    first_destination = library / "music" / _temp_name(event_id, 1) / "01 - First.flac"
    second_destination = library / "music" / "03 - Third.flac"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    entry = _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENUMBER_DISC,
        target="disc_1",
        state_delta={
            "metadata": {"disc_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/01 - First.flac",
                    "to_path": f"music/{_temp_name(event_id, 1)}/01 - First.flac",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/02 - Second.flac",
                    "to_path": "music/03 - Third.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    _apply(library, entry)

    assert not first.exists()
    assert not second.exists()
    assert first_destination.read_bytes() == b"first"
    assert second_destination.read_bytes() == b"second"


def test_hierarchy_move_blocked_destination_parent_preserves_source(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    source = library / "tv" / "Show - S01E01.mkv"
    blocked_parent = library / "tv" / "blocked"
    event_id = "renumber_001"
    source.write_bytes(b"source")
    blocked_parent.write_bytes(b"not-a-directory")
    entry = _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/blocked/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    with pytest.raises(FilesystemActionError):
        _apply(library, entry)

    assert source.read_bytes() == b"source"
    assert blocked_parent.read_bytes() == b"not-a-directory"
    assert not (library / "tv" / _temp_name(event_id, 0)).exists()


def test_hierarchy_move_swaps_paths_via_temporary_siblings(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "01 - First.flac"
    second = library / "music" / "02 - Second.flac"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    entry = _atomic_entry(
        event_id="renumber_disc_001",
        action=TimelineActionName.RENUMBER_DISC,
        target="disc_1",
        state_delta={
            "metadata": {"disc_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/01 - First.flac",
                    "to_path": "music/02 - Second.flac",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/02 - Second.flac",
                    "to_path": "music/01 - First.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert first.read_bytes() == b"second"
    assert second.read_bytes() == b"first"
    assert list((library / "music").glob("*.tmp")) == []


def test_hierarchy_move_with_path_separator_event_id_uses_safe_temp_sibling(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    source = library / "tv" / "Show - S01E01.mkv"
    destination = library / "tv" / "Show - S01E02.mkv"
    source.write_bytes(b"media")
    entry = _atomic_entry(
        event_id="renumber/001",
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert action.event_id == "renumber/001"
    assert not source.exists()
    assert destination.read_bytes() == b"media"
    assert list((library / "tv").glob("*.tmp")) == []


def test_hierarchy_move_with_long_safe_event_id_uses_bounded_temp_sibling(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    source = library / "tv" / "Show - S01E01.mkv"
    destination = library / "tv" / "Show - S01E02.mkv"
    event_id = "a" * 300
    source.write_bytes(b"media")
    entry = _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert action.event_id == event_id
    assert not source.exists()
    assert destination.read_bytes() == b"media"
    assert list((library / "tv").glob("*.tmp")) == []


def test_hierarchy_move_with_long_source_name_uses_bounded_temp_sibling(
    tmp_path: Path,
) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    source_name = f"{'a' * 236}.mkv"
    destination_name = f"{'b' * 236}.mkv"
    source = library / "tv" / source_name
    destination = library / "tv" / destination_name
    source.write_bytes(b"media")
    entry = _atomic_entry(
        event_id="renumber_001",
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": f"tv/{source_name}",
                    "to_path": f"tv/{destination_name}",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert not source.exists()
    assert destination.read_bytes() == b"media"
    assert list((library / "tv").glob("*.tmp")) == []


def test_hierarchy_move_moves_renderer_derived_sidecar(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    media = library / "tv" / "Show - S01E01.mkv"
    sidecar = library / "tv" / "Show - S01E01.eng.srt"
    media.write_bytes(b"media")
    sidecar.write_bytes(b"subtitle")
    entry = _atomic_entry(
        event_id="renumber_001",
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [
                {
                    "sidecar_id": "sidecar_asset_hd_main_eng",
                    "asset_id": "asset_hd_main",
                    "from_path": "tv/Show - S01E01.eng.srt",
                    "to_path": "tv/Show - S01E02.eng.srt",
                }
            ],
            "skipped_deleted_asset_ids": [],
        },
    )

    _apply(library, entry)

    assert not media.exists()
    assert not sidecar.exists()
    assert (library / "tv" / "Show - S01E02.mkv").read_bytes() == b"media"
    assert (library / "tv" / "Show - S01E02.eng.srt").read_bytes() == b"subtitle"


def test_hierarchy_move_leaves_explicit_timeline_sidecar_in_place(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "tv").mkdir(parents=True)
    (library / "custom").mkdir(parents=True)
    media = library / "tv" / "Show - S01E01.mkv"
    explicit = library / "custom" / "spanish.srt"
    media.write_bytes(b"media")
    explicit.write_bytes(b"explicit")
    entry = _atomic_entry(
        event_id="renumber_001",
        action=TimelineActionName.RENUMBER_EPISODE,
        target="episode_1",
        state_delta={
            "metadata": {"episode_number": {"before": 1, "after": 2}},
            "path_moves": [
                {
                    "asset_id": "asset_hd_main",
                    "location_id": "location_0001",
                    "from_path": "tv/Show - S01E01.mkv",
                    "to_path": "tv/Show - S01E02.mkv",
                }
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    _apply(library, entry)

    assert (library / "tv" / "Show - S01E02.mkv").read_bytes() == b"media"
    assert explicit.read_bytes() == b"explicit"


def test_hierarchy_entry_with_no_moves_is_noop(tmp_path: Path) -> None:
    library = tmp_path / "library"
    library.mkdir()
    entry = _atomic_entry(
        event_id="rename_season_001",
        action=TimelineActionName.RENAME_SEASON,
        target="season_1",
        state_delta={
            "metadata": {"title": {"before": "Old", "after": "New"}},
            "path_moves": [],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    assert _apply(library, entry) is None


def test_swap_disc_numbers_crosses_paths_collision_free(tmp_path: Path) -> None:
    """WHY: a swap_* action with mutually-crossed path_moves must round-trip on disk.

    Locks the design claim that the existing two-phase temp dance handles
    A.from == B.to and B.from == A.to with no collision and no temp residue,
    so swaps need no new materializer code.
    """
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "Disc 1 - 01 Song.flac"
    second = library / "music" / "Disc 2 - 01 Song.flac"
    first.write_bytes(b"disc-one-bytes")
    second.write_bytes(b"disc-two-bytes")
    assert first.read_bytes() != second.read_bytes()  # distinct sentinels pre-swap
    entry = _atomic_entry(
        event_id="swap_disc_001",
        action=TimelineActionName.SWAP_DISC_NUMBERS,
        target="disc_1",
        state_delta={
            "metadata": {
                "target": {"disc_number": {"before": 1, "after": 2}},
                "with": {"disc_number": {"before": 2, "after": 1}},
            },
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/Disc 1 - 01 Song.flac",
                    "to_path": "music/Disc 2 - 01 Song.flac",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/Disc 2 - 01 Song.flac",
                    "to_path": "music/Disc 1 - 01 Song.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert action.action == TimelineActionName.SWAP_DISC_NUMBERS
    assert first.read_bytes() == b"disc-two-bytes"  # exact exchange
    assert second.read_bytes() == b"disc-one-bytes"
    # directory holds exactly the two final names, no .chaos-hierarchy-* residue
    assert sorted(p.name for p in (library / "music").iterdir()) == [
        "Disc 1 - 01 Song.flac",
        "Disc 2 - 01 Song.flac",
    ]


def test_swap_track_numbers_crosses_paths_collision_free(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "music").mkdir(parents=True)
    first = library / "music" / "01 Song.flac"
    second = library / "music" / "02 Song.flac"
    first.write_bytes(b"track-one-bytes")
    second.write_bytes(b"track-two-bytes")
    assert first.read_bytes() != second.read_bytes()
    entry = _atomic_entry(
        event_id="swap_track_001",
        action=TimelineActionName.SWAP_TRACK_NUMBERS,
        target="track_1",
        state_delta={
            "metadata": {
                "target": {"track_number": {"before": 1, "after": 2}},
                "with": {"track_number": {"before": 2, "after": 1}},
            },
            "path_moves": [
                {
                    "asset_id": "asset_first",
                    "location_id": "location_0001",
                    "from_path": "music/01 Song.flac",
                    "to_path": "music/02 Song.flac",
                },
                {
                    "asset_id": "asset_second",
                    "location_id": "location_0002",
                    "from_path": "music/02 Song.flac",
                    "to_path": "music/01 Song.flac",
                },
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )

    action = _apply(library, entry)

    assert action is not None
    assert action.action == TimelineActionName.SWAP_TRACK_NUMBERS
    assert first.read_bytes() == b"track-two-bytes"
    assert second.read_bytes() == b"track-one-bytes"
    assert sorted(p.name for p in (library / "music").iterdir()) == [
        "01 Song.flac",
        "02 Song.flac",
    ]


def _hierarchy_entry(*moves: tuple[str, str], event_id: str = "rename_001") -> JournalEntry:
    return _atomic_entry(
        event_id=event_id,
        action=TimelineActionName.RENAME_SEASON,
        target="season_1",
        state_delta={
            "metadata": {},
            "path_moves": [
                {
                    "asset_id": f"asset_{index}",
                    "location_id": f"location_{index}",
                    "from_path": from_path,
                    "to_path": to_path,
                }
                for index, (from_path, to_path) in enumerate(moves)
            ],
            "sidecar_moves": [],
            "skipped_deleted_asset_ids": [],
        },
    )


def _library_with_target(root: Path) -> tuple[Path, Path]:
    library = root / "library"
    (library / "tv" / "S1").mkdir(parents=True)
    target = library / "tv" / "S1" / "target.mkv"
    target.write_bytes(b"target")
    return library, target


def test_hierarchy_move_moves_the_link_and_not_its_target(tmp_path: Path) -> None:
    library, target = _library_with_target(tmp_path)
    link = library / "tv" / "S1" / "link.mkv"
    link.symlink_to("target.mkv")

    _apply(library, _hierarchy_entry(("tv/S1/link.mkv", "tv/a/b/link.mkv")))

    moved = library / "tv/a/b/link.mkv"
    assert not link.is_symlink()
    assert str(moved.readlink()) == "../../S1/target.mkv"
    assert target.read_bytes() == b"target"


def test_hierarchy_move_of_link_and_target_keeps_them_together(tmp_path: Path) -> None:
    library, target = _library_with_target(tmp_path)
    (library / "links").mkdir()
    (library / "links" / "link.mkv").symlink_to("../tv/S1/target.mkv")

    _apply(
        library,
        _hierarchy_entry(
            ("links/link.mkv", "link.mkv"), ("tv/S1/target.mkv", "tv/Season/target.mkv")
        ),
    )

    assert not target.exists()
    assert str((library / "link.mkv").readlink()) == "tv/Season/target.mkv"
    assert (library / "link.mkv").read_bytes() == b"target"


def test_hierarchy_swap_of_link_and_target(tmp_path: Path) -> None:
    library, target = _library_with_target(tmp_path)
    link = library / "tv" / "S1" / "link.mkv"
    link.symlink_to("target.mkv")

    _apply(
        library,
        _hierarchy_entry(
            ("tv/S1/target.mkv", "tv/S1/link.mkv"), ("tv/S1/link.mkv", "tv/S1/target.mkv")
        ),
    )

    assert not link.is_symlink()
    assert link.read_bytes() == b"target"
    assert target.is_symlink()
    assert target.resolve() == link.resolve()


def test_hierarchy_move_works_through_a_symlinked_output_parent(tmp_path: Path) -> None:
    """WHY: the output path itself can go through a symlink, as ``/tmp`` does on macOS."""
    real = tmp_path / "real"
    library, _ = _library_with_target(real / "run")
    (library / "tv" / "S1" / "link.mkv").symlink_to("target.mkv")
    (tmp_path / "alias").symlink_to(real)

    _apply(
        tmp_path / "alias" / "run" / "library",
        _hierarchy_entry(("tv/S1/link.mkv", "tv/link.mkv")),
    )

    assert str((library / "tv" / "link.mkv").readlink()) == "S1/target.mkv"


def test_hierarchy_link_cannot_take_the_path_its_target_left(tmp_path: Path) -> None:
    library, target = _library_with_target(tmp_path)
    link = library / "tv" / "S1" / "link.mkv"
    link.symlink_to("target.mkv")
    target.rename(library / "elsewhere.mkv")

    with pytest.raises(FilesystemActionError) as exc_info:
        _apply(library, _hierarchy_entry(("tv/S1/link.mkv", "tv/S1/target.mkv")))

    assert isinstance(exc_info.value.cause, FileExistsError)
    assert str(link.readlink()) == "target.mkv"
    assert not target.is_symlink()


@pytest.mark.parametrize("occupied", ["tv/S1/new.mkv", f"tv/S1/{_temp_name('rename_001', 0)}"])
def test_hierarchy_move_treats_a_dangling_link_as_occupied(tmp_path: Path, occupied: str) -> None:
    library, target = _library_with_target(tmp_path)
    (library / occupied).symlink_to("missing.mkv")

    with pytest.raises(FilesystemActionError) as exc_info:
        _apply(library, _hierarchy_entry(("tv/S1/target.mkv", "tv/S1/new.mkv")))

    assert isinstance(exc_info.value.cause, FileExistsError)
    assert target.read_bytes() == b"target"
    assert (library / occupied).is_symlink()


def test_hierarchy_move_refuses_a_folder(tmp_path: Path) -> None:
    library, target = _library_with_target(tmp_path)

    with pytest.raises(FilesystemActionError) as exc_info:
        _apply(library, _hierarchy_entry(("tv/S1", "S1")))

    assert isinstance(exc_info.value.cause, IsADirectoryError)
    assert target.read_bytes() == b"target"
