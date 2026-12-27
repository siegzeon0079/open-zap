"""Clean-room tests for bounded ZIP, nested ZIP depth, and zlib decompression caps."""

from __future__ import annotations

import io
import zipfile
import zlib

import pytest

from open_zap.extractor import _load_from_zipfile
from open_zap.limits import (
    MAX_ZIP_DEPTH,
    check_zip_limits,
    decompress_zlib_bounded,
    read_zip_member_bounded,
)


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_read_zip_member_bounded_rejects_oversized() -> None:
    raw = _make_zip_bytes({"big.bin": b"A" * 2048})
    with (
        zipfile.ZipFile(io.BytesIO(raw), "r") as zf,
        pytest.raises(ValueError, match="exceeds maximum decompressed size"),
    ):
        read_zip_member_bounded(zf, "big.bin", max_bytes=1024)


def test_check_zip_limits_rejects_excessive_members() -> None:
    raw = _make_zip_bytes({f"f{i}.bin": b"x" for i in range(6)})
    with (
        zipfile.ZipFile(io.BytesIO(raw), "r") as zf,
        pytest.raises(ValueError, match="exceeding limit"),
    ):
        check_zip_limits(zf, max_members=5)


def test_decompress_zlib_bounded_rejects_oversized() -> None:
    payload = zlib.compress(b"B" * 4096)
    with pytest.raises(ValueError, match="exceeds maximum decompressed size"):
        decompress_zlib_bounded(payload, max_bytes=1024)


def test_nested_zip_depth_rejected() -> None:
    # Build MAX_ZIP_DEPTH + 2 nested zip archives (0..MAX_ZIP_DEPTH+1)
    blob = _make_zip_bytes({"inner.txt": b"leaf"})
    for level in range(MAX_ZIP_DEPTH + 1):
        blob = _make_zip_bytes({f"lvl{level}.zip": blob})
    with (
        zipfile.ZipFile(io.BytesIO(blob), "r") as zf,
        pytest.raises(ValueError, match="depth"),
    ):
        _load_from_zipfile(zf, "nested.zip", "nested")
