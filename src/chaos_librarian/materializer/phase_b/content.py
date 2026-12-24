"""Shared phase-B content helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Final

_SHA256_PREFIX: Final = "sha256:"
_TEMP_SIBLING_ATTEMPTS: Final = 100


def hash_bytes(data: bytes) -> str:
    return _SHA256_PREFIX + hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> str:
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return _SHA256_PREFIX + digest


def create_temp_sibling(output_path: Path, resolved_seed: int) -> Path:
    """Create an empty temporary file beside ``output_path`` and return its path.

    The name is predictable, so a file or link of the same run can already have
    it. Exclusive creation never opens such an entry; the next name is tried.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(_TEMP_SIBLING_ATTEMPTS):
        token = str(resolved_seed) if attempt == 0 else f"{resolved_seed}-{attempt}"
        candidate = output_path.with_name(f"{output_path.stem}.tmp.{token}{output_path.suffix}")
        try:
            candidate.touch(exist_ok=False)
        except FileExistsError:
            continue
        return candidate
    raise FileExistsError(f"no free temporary name beside {output_path.name}")
