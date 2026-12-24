"""Rule: reject events whose ffmpeg output extension the materializer cannot write."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Final

from chaos_librarian.contract.scenario import SidecarKind, TimelineActionName
from chaos_librarian.media_matrix import (
    SINGLE_FILE_CONTAINER_EXTENSIONS,
    SINGLE_FILE_IMAGE_EXTENSIONS,
    SUBTITLE_CODEC_BY_CONTAINER,
    ffmpeg_output_extension,
)
from chaos_librarian.validation.codes import E_MATERIALIZE_UNSUPPORTED
from chaos_librarian.validation.rules.core.raw_helpers import (
    Reporter,
    _iter_timeline_events,
)
from chaos_librarian.validation.rules.hierarchy.projection import (
    build_hierarchy_projection,
    is_hierarchy_action,
)

if TYPE_CHECKING:
    from chaos_librarian.validation.reporting import IssueCollector
    from chaos_librarian.validation.scenario_io import LineIndex

__all__ = ["rule_ffmpeg_output_format"]

_SINGLE_FILE_EXTENSIONS: Final = SINGLE_FILE_CONTAINER_EXTENSIONS | SINGLE_FILE_IMAGE_EXTENSIONS

# Events that write the asset's current path: the field to report and the accepted extensions.
_ASSET_OUTPUTS: Final[dict[object, tuple[str, Collection[str]]]] = {
    TimelineActionName.REMUX_CONTAINER: ("to_container", _SINGLE_FILE_EXTENSIONS),
    TimelineActionName.EMBED_SUBTITLE: ("target", SUBTITLE_CODEC_BY_CONTAINER),
    TimelineActionName.REENCODE_VIDEO: ("target", _SINGLE_FILE_EXTENSIONS),
    TimelineActionName.REENCODE_AUDIO: ("target", _SINGLE_FILE_EXTENSIONS),
    TimelineActionName.EDIT_METADATA: ("target", _SINGLE_FILE_EXTENSIONS),
    TimelineActionName.WRITE_INVALID_DURATION_METADATA: ("target", _SINGLE_FILE_EXTENSIONS),
}


def rule_ffmpeg_output_format(
    raw: Mapping[str, object],
    line_index: LineIndex,
    collector: IssueCollector,
) -> None:
    """Check each ffmpeg output path against the list the materializer uses.

    Asset paths are projected through the timeline, because a rename, move or
    remux can change the extension that a later event writes to.
    """
    reporter = Reporter(collector=collector, line_index=line_index)
    projection = build_hierarchy_projection(raw)
    pending_slow_copies: dict[str, tuple[str, str]] = {}
    for idx, event in _iter_timeline_events(raw):
        action = event.get("action")
        if is_hierarchy_action(action):
            projection.apply(event)
            continue
        projection.project_non_hierarchy_event(event, pending_slow_copies)
        if action == TimelineActionName.CREATE_SIDECAR:
            if event.get("kind") == SidecarKind.POSTER:
                _check_output(reporter, idx, event.get("to"), "to", _SINGLE_FILE_EXTENSIONS)
        elif action in _ASSET_OUTPUTS:
            field, accepted = _ASSET_OUTPUTS[action]
            target = event.get("target")
            path = projection.current_paths.get(target) if isinstance(target, str) else None
            _check_output(reporter, idx, path, field, accepted)


def _check_output(
    reporter: Reporter, idx: int, path: object, field: str, accepted: Collection[str]
) -> None:
    if not isinstance(path, str) or ffmpeg_output_extension(PurePosixPath(path)) in accepted:
        return
    reporter.error(
        code=E_MATERIALIZE_UNSUPPORTED,
        message=(
            f"this event cannot write {path!r}; "
            f"supported output extensions: {', '.join(sorted(accepted))}"
        ),
        loc=("timeline", idx, field),
    )
