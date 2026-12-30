"""Focused unit tests for Z9.1 security hardening guards."""

from __future__ import annotations

import io
import zipfile

import pytest

from open_zap.limits import (
    check_zip_limits,
    parse_xml_safe,
    sanitize_csv_cell,
    validate_zip_member_path,
)


def _make_zip_bytes(names: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            zf.writestr(name, b"ok")
    return buf.getvalue()


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "../evil.xml",
        "dir/../../evil.xml",
        "/etc/passwd",
        "\\windows\\system32\\cmd.exe",
        "C:\\evil.xml",
        "good\x00evil.xml",
    ],
)
def test_validate_zip_member_path_rejects_traversal_and_absolute(bad_path: str) -> None:
    with pytest.raises(ValueError):
        validate_zip_member_path(bad_path)


def test_check_zip_limits_rejects_traversal_member() -> None:
    data = _make_zip_bytes(["ok.xml", "../escape.xml"])
    with (
        zipfile.ZipFile(io.BytesIO(data), "r") as zf,
        pytest.raises(ValueError, match="traversal"),
    ):
        check_zip_limits(zf)


def test_check_zip_limits_accepts_valid_relative_members() -> None:
    data = _make_zip_bytes(["project.ap18", "System/PEData.idx"])
    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        check_zip_limits(zf)


@pytest.mark.parametrize(
    "payload",
    [
        '<!DOCTYPE foo [<!ENTITY xxe "boom">]><root/>',
        "<!doctype html><root/>",
        '<?xml version="1.0"?><!ENTITY test "x"><root/>',
        b'<!DOCTYPE foo [<!ENTITY xxe "boom">]><root/>',
    ],
)
def test_parse_xml_safe_rejects_dtd_and_entity(payload: str | bytes) -> None:
    with pytest.raises(ValueError, match="DTD/ENTITY"):
        parse_xml_safe(payload)


def test_parse_xml_safe_accepts_valid_xml() -> None:
    root = parse_xml_safe('<Document><SW.Blocks.FC><AttributeList><Name>Main</Name></AttributeList></SW.Blocks.FC></Document>')
    assert root.tag == "Document"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=SUM(A1:A2)", "'=SUM(A1:A2)"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        ("-cmd|' /C calc'!A0", "'-cmd|' /C calc'!A0"),
        ("@SUM(1+1)", "'@SUM(1+1)"),
        ("\t=1+1", "'\t=1+1"),
        ("\r=1+1", "'\r=1+1"),
        ("-42", "-42"),
        ("-3.14", "-3.14"),
        ("-1.5e-3", "-1.5e-3"),
        ("normal_tag", "normal_tag"),
        (-12, -12),
        (3.5, 3.5),
    ],
)
def test_sanitize_csv_cell(raw: object, expected: object) -> None:
    assert sanitize_csv_cell(raw) == expected
