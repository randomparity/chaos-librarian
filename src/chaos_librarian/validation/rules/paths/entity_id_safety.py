"""Rule: E_ID_UNSAFE — reject entity ids that are not safe as one file name.

Reports are written to ``reports/<kind>/<id>.json``, and the writers trust
validated ids (ADR 0019).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

from chaos_librarian.contract.paths import is_safe_path_component
from chaos_librarian.validation.codes import E_ID_UNSAFE
from chaos_librarian.validation.rules.core.raw_helpers import Reporter
from chaos_librarian.validation.rules.hierarchy.walkers import iter_global_namespaces

if TYPE_CHECKING:
    from chaos_librarian.validation.reporting import IssueCollector
    from chaos_librarian.validation.scenario_io import LineIndex

__all__ = ["rule_entity_id_safe"]

# A file name holds 255 bytes, and an atomic report write creates ``<id>.json.tmp``.
_MAX_ID_BYTES: Final = 255 - len(".json.tmp")
_MAX_QUOTED_CHARS: Final = 40


def rule_entity_id_safe(
    raw: Mapping[str, object],
    line_index: LineIndex,
    collector: IssueCollector,
) -> None:
    """Reject entity ids that cannot be used as one file name."""
    reporter = Reporter(collector=collector, line_index=line_index)
    for namespace, value, loc in iter_global_namespaces(raw):
        if not is_safe_path_component(value):
            problem = "must not be empty, '.' or '..', or contain '/', '\\' or control characters"
        elif not _fits_file_name(value):
            problem = f"must take at most {_MAX_ID_BYTES} bytes of valid UTF-8"
        else:
            continue
        reporter.error(
            code=E_ID_UNSAFE,
            message=f"{namespace} {value[:_MAX_QUOTED_CHARS]!r} {problem}",
            loc=loc,
        )


def _fits_file_name(value: str) -> bool:
    try:
        return len(value.encode("utf-8")) <= _MAX_ID_BYTES
    except UnicodeEncodeError:  # a YAML escape can produce a lone surrogate
        return False
