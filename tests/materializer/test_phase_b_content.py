"""Shared phase-B content helper tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from chaos_librarian.materializer.phase_b import content as content_module
from chaos_librarian.materializer.phase_b.content import (
    create_temp_sibling,
    hash_bytes,
    hash_file,
    single_file_output_args,
)


def test_hash_bytes_returns_sha256_uri() -> None:
    assert hash_bytes(b"abc") == "sha256:" + hashlib.sha256(b"abc").hexdigest()


def test_hash_file_returns_sha256_uri(tmp_path: Path) -> None:
    path = tmp_path / "asset.mkv"
    path.write_bytes(b"abc")

    assert hash_file(path) == "sha256:" + hashlib.sha256(b"abc").hexdigest()


def test_create_temp_sibling_keeps_media_suffix_at_the_end(tmp_path: Path) -> None:
    temp = create_temp_sibling(tmp_path / "new" / "asset.mkv", 42)

    assert temp == tmp_path / "new" / "asset.tmp.42.mkv"
    assert temp.read_bytes() == b""


def test_create_temp_sibling_skips_names_already_taken(tmp_path: Path) -> None:
    """WHY: the first name is predictable, so an asset or a link can already have it."""
    other = tmp_path / "other.mkv"
    other.write_bytes(b"other")
    asset = tmp_path / "asset.tmp.42.mkv"
    asset.write_bytes(b"asset")
    live_link = tmp_path / "asset.tmp.42-1.mkv"
    live_link.symlink_to(other.name)
    dangling_link = tmp_path / "asset.tmp.42-2.mkv"
    dangling_link.symlink_to("missing.mkv")

    temp = create_temp_sibling(tmp_path / "asset.mkv", 42)
    temp.write_bytes(b"new")

    assert temp.name == "asset.tmp.42-3.mkv"
    assert (asset.read_bytes(), other.read_bytes()) == (b"asset", b"other")
    assert live_link.is_symlink()
    assert dangling_link.is_symlink()
    assert not (tmp_path / "missing.mkv").exists()


def test_create_temp_sibling_fails_when_every_name_is_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(content_module, "_TEMP_SIBLING_ATTEMPTS", 1)
    (tmp_path / "asset.tmp.42.mkv").touch()

    with pytest.raises(FileExistsError, match=r"beside asset\.mkv"):
        create_temp_sibling(tmp_path / "asset.mkv", 42)


@pytest.mark.parametrize("name", ["a.mkv", "a.MP4", "a.flac", "a.ts", "a.mka", "a.NUT"])
def test_container_output_is_named_without_extra_options(name: str) -> None:
    assert single_file_output_args(Path(name)) == [name]


@pytest.mark.parametrize("name", ["a.png", "a.JPG", "a.webp", "a.avif", "a.jxl"])
def test_image_output_name_is_literal(name: str) -> None:
    assert single_file_output_args(Path(name)) == ["-update", "1", name]


@pytest.mark.parametrize("name", ["a.m3u8", "a.mpd", "a"])
def test_output_that_is_not_a_single_file_format_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="unsupported ffmpeg output extension"):
        single_file_output_args(Path(name))
