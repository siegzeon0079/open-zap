"""Synthetic clean-room unit tests for 1-to-1 HMI widget-to-caption linking (Z6.12.2)."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
import zlib

from open_zap.extractor import (
    _extract_pe_caption_by_widget_handle,
    _extract_pe_screen_layouts,
    _extract_rt_screen_layouts,
    extract_hmi_inventory,
    render_markdown_report,
)
from open_zap.hmi_svg import render_hmi_screen_wireframes, render_hmi_wireframe_svg
from open_zap.html_dossier import render_html_dossier


def _wrap_plf_blob(blob_bytes: bytes) -> bytes:
    """Wrap blob_bytes with LEB128 varint length + zlib level-5 stream for reconstruct_plf_blobs()."""
    comp = zlib.compress(blob_bytes, level=5)
    n = len(comp)
    varint = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            varint.append(b | 0x80)
        else:
            varint.append(b)
            break
    return bytes(varint) + comp


def _build_rt_table(tname: str, tid: int, recs: list[bytes]) -> bytes:
    hdr = bytearray(0x34)
    struct.pack_into("<HHHHH", hdr, 0, len(recs), 0x0064, 0x0001, tid, len(tname))
    enc = tname.encode("utf-16-le")
    hdr[10 : 10 + len(enc)] = enc
    offs = bytearray()
    body = bytearray()
    for r in recs:
        offs += struct.pack("<I", len(body))
        body += r
    return bytes(hdr) + bytes(offs) + bytes(body)


def _make_rt_widget_rec(
    name: str,
    marker: bytes,
    left: int,
    top: int,
    right: int,
    bottom: int,
    extra_tail: bytes = b"",
) -> bytes:
    nu = name.encode("utf-16-le")
    return (
        struct.pack("<HH", 0x0003, len(name))
        + nu
        + b"\x00\x00\x00\x00"
        + marker
        + struct.pack("<HHHH", left, top, right, bottom)
        + extra_tail
    )


def _make_rt_screen_rec(name: str, w: int, h: int, children: list[tuple[int, int]]) -> bytes:
    nu = name.encode("utf-16-le")
    rec = bytearray(struct.pack("<HH", 0x0003, len(name)) + nu)
    while len(rec) % 4 != 0:
        rec.append(0)
    rec += b"\x01\x00\x00\x00\x28\x00\x01\x00"
    rec += b"\x39\x00\x39\x80\x40\x00\x00\x40\x00\x00\x00\x00"
    rec += struct.pack("<HH", w, h)
    rec += b"\x00\x00\x00\x00\x00\x00"
    rec += struct.pack("<H", len(children))
    for ridx, tid in children:
        rec += struct.pack("<HH", ridx, tid)
    return bytes(rec)


def _make_rt_start_stream(
    entries: list[tuple[str, int, list[tuple[int, bytes]]]],
    payloads: list[tuple[bytes, str, int]],
) -> bytes:
    """Build a synthetic '\\x05Start' text store with exact directory + payload framing.

    Payload records use: <byte_len:u32> <UTF-16LE> <ref_count:u32> <glen:u8=0x2f> <47-char GUID>.
    """
    buf = bytearray(0x10)
    buf += b"\x05Start\x1a"
    buf += struct.pack("<I", len(entries))
    for key, text_id, langs in entries:
        kb = key.encode("ascii")
        buf.append(len(kb))
        buf += kb
        buf += struct.pack("<II", text_id, len(langs))
        for lcid, guid in langs:
            assert len(guid) == 47
            buf += struct.pack("<I", lcid)
            buf.append(len(guid))
            buf += guid
    buf += struct.pack("<I", len(payloads))
    for guid, text, ref_count in payloads:
        assert len(guid) == 47
        enc = text.encode("utf-16-le")
        buf += struct.pack("<I", len(enc))
        buf += enc
        buf += struct.pack("<I", ref_count)
        buf.append(len(guid))
        buf += guid
    struct.pack_into("<I", buf, 0, len(buf))
    return bytes(buf)


def _pe_screen(name: str, oid: int, author: str = "ops") -> bytes:
    hdr = b"\x00\x00\x05\x10\xcb\x00" + struct.pack("<I", oid) + b"\x00\x00\x00\x00"
    ab = author.encode("utf-8")
    sb = name.encode("utf-8")
    after = bytearray(48)
    after[:12] = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
    after[32] = len(sb) + 1
    after[33 : 33 + len(sb)] = sb
    return (
        hdr
        + struct.pack("<II", 0x58, 0x2C)
        + bytes([len(ab) + 1]) + ab
        + bytes([len(b"ScreenView") + 1]) + b"ScreenView!"
        + bytes(after)
    )


def _pe_widget(
    name: str,
    cls_name: str,
    left: int,
    top: int,
    width: int,
    height: int,
    parent_oid: int,
    widget_oid: int,
    author: str = "ops",
) -> bytes:
    self_hdr = b"\x00\x00\x0a\x10\xcb\x00" + struct.pack("<I", widget_oid) + b"\x00\x00\x00\x00"
    ab = author.encode("utf-8")
    nb = name.encode("utf-8")
    cb = cls_name.encode("utf-8")
    after = bytearray(64)
    after[:12] = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
    struct.pack_into("<I", after, 36, height)
    struct.pack_into("<I", after, 44, left)
    struct.pack_into("<I", after, 48, top)
    struct.pack_into("<I", after, 52, width)
    parent_ref = b"\x02\x20\xb0\x00\x05\x10\xcb\x00" + struct.pack("<I", parent_oid)
    return (
        self_hdr
        + struct.pack("<II", 0x2C, 0x35)
        + bytes([len(ab) + 1]) + ab
        + bytes([len(nb) + 1]) + nb
        + bytes([len(cb) + 1]) + cb + b"!"
        + bytes(after)
        + parent_ref
    )


def _pe_caption(text: str, kind: bytes, widget_oid: int) -> bytes:
    tb = text.encode("utf-8")
    tag = b"\x0d\x00\x00\x00TextFieldText" if kind == b"TextFieldText" else b"\x0f\x00\x00\x00FormattedText01"
    return (
        struct.pack("<I", len(tb))
        + tb
        + b"\x04\x00\x00\x00Text"
        + b"\x01\x00\x00\x00"
        + tag
        + b"\x00" * 12
        + b"\x05\x20\x01\x00\x0a\x10\xcb\x00"
        + struct.pack("<I", widget_oid)
    )


def test_pe_caption_handle_join_and_revision_overwrite() -> None:
    """PEData 0a 10 cb 00 self-handle joins to 05 20 01 00 0a 10 cb 00 caption; last revision wins."""
    plf = b"".join(
        [
            _pe_screen("Main_Screen", 0x7101),
            _pe_widget("Button_1", "Button", 10, 20, 120, 44, 0x7101, 0x8001),
            _pe_widget("Text field_1", "TextField", 150, 20, 200, 32, 0x7101, 0x8002),
            # Older revision of Button_1 caption
            _pe_caption("OLD START", b"FormattedText01", 0x8001),
            # Newer revision of Button_1 caption (must win)
            _pe_caption("CYCLE\r\nSTART", b"FormattedText01", 0x8001),
            # TextFieldText caption
            _pe_caption("CONVEYOR STATUS", b"TextFieldText", 0x8002),
        ]
    )

    cap_map = _extract_pe_caption_by_widget_handle(plf)
    h1 = b"\x0a\x10\xcb\x00" + struct.pack("<I", 0x8001)
    h2 = b"\x0a\x10\xcb\x00" + struct.pack("<I", 0x8002)
    assert cap_map[h1] == "CYCLE START"
    assert cap_map[h2] == "CONVEYOR STATUS"

    layouts = _extract_pe_screen_layouts(plf)
    assert len(layouts) == 1
    by_name = {w["name"]: w for w in layouts[0]["widgets"]}
    assert by_name["Button_1"]["caption"] == "CYCLE START"
    assert by_name["Text field_1"]["caption"] == "CONVEYOR STATUS"

    inv = extract_hmi_inventory(plf, None)
    wd_by_name = {w["name"]: w for w in inv["widget_details"]}
    assert wd_by_name["Button_1"]["caption"] == "CYCLE START"
    assert wd_by_name["Text field_1"]["caption"] == "CONVEYOR STATUS"


def test_rt_text_directory_lcid_preference_and_payload_join() -> None:
    """RtData \\x05Start multi-page stream prefers 0x0409 en-US, handles ref_count>1, and joins VIEW_BUTTONS & VIEW_OUT."""
    g_diag = b"00000000000000000000000000000000000000000000000"
    g_btn_de = b"00000000000000000000000000000000000000000000001"
    g_btn_en = b"00000000000000000000000000000000000000000000002"
    g_lbl_es = b"00000000000000000000000000000000000000000000003"

    start_stream = _make_rt_start_stream(
        entries=[
            ("{15732786-1000}", 99, [(0x0409, g_diag)]),
            ("{15732786-1001}", 101, [(0x0407, g_btn_de), (0x0409, g_btn_en)]),
            ("{15732786-1002}", 202, [(0x0C0A, g_lbl_es)]),
        ],
        payloads=[
            (g_diag, "System diagnostic message\x00", 4),
            (g_btn_de, "STARTEN\x00", 1),
            (g_btn_en, "POWER\nON\x00", 2),
            (g_lbl_es, "ESTADO MOTOR\x00", 1),
        ],
    )
    # Split the \x05Start stream across two consecutive r_blobs to test multi-page reassembly.
    mid = len(start_stream) // 2
    page1 = start_stream[:mid]
    page2 = start_stream[mid:]

    btn_extra = b"\x04\x00\x00\x00" + struct.pack("<I", 101) + b"\x03\x00\x00\x00" + struct.pack("<I", 0)
    out_extra = b"\xfa\xfd\xff\x0f" + struct.pack("<I", 202)

    btn_tbl = _build_rt_table(
        "VIEW_BUTTONS",
        0x0017,
        [_make_rt_widget_rec("Button_1", b"\x01\x50", 10, 20, 110, 60, btn_extra)],
    )
    out_tbl = _build_rt_table(
        "VIEW_OUT",
        0x0003,
        [_make_rt_widget_rec("Text field_1", b"\x00\x50", 130, 20, 310, 52, out_extra)],
    )
    scr_tbl = _build_rt_table(
        "SCREEN",
        0x0007,
        [_make_rt_screen_rec("Main_View", 800, 480, [(0, 0x0017), (0, 0x0003)])],
    )

    rt_plf = (
        b"\x00" * 16
        + _wrap_plf_blob(page1)
        + b"\x00" * 8
        + _wrap_plf_blob(page2)
        + b"\x00" * 8
        + _wrap_plf_blob(btn_tbl)
        + b"\x00" * 8
        + _wrap_plf_blob(out_tbl)
        + b"\x00" * 8
        + _wrap_plf_blob(scr_tbl)
    )

    layouts = _extract_rt_screen_layouts(rt_plf)
    assert len(layouts) == 1
    by_name = {w["name"]: w for w in layouts[0]["widgets"]}
    assert by_name["Button_1"]["caption"] == "POWER ON"
    assert by_name["Text field_1"]["caption"] == "ESTADO MOTOR"

    inv = extract_hmi_inventory(b"", rt_plf)
    wd_by_name = {w["name"]: w for w in inv["widget_details"]}
    assert wd_by_name["Button_1"]["caption"] == "POWER ON"
    assert wd_by_name["Text field_1"]["caption"] == "ESTADO MOTOR"


def test_paired_rt_with_pe_caption_backfill() -> None:
    """When RT layout lacks a widget caption, backfill from paired PEData layout."""
    btn_tbl = _build_rt_table(
        "VIEW_BUTTONS",
        0x0017,
        [_make_rt_widget_rec("Button_1", b"\x01\x50", 10, 20, 110, 60)],
    )
    scr_tbl = _build_rt_table(
        "SCREEN",
        0x0007,
        [_make_rt_screen_rec("Main_View", 800, 480, [(0, 0x0017)])],
    )
    rt_plf = b"\x00" * 16 + _wrap_plf_blob(btn_tbl) + b"\x00" * 8 + _wrap_plf_blob(scr_tbl)

    pe_plf = b"".join(
        [
            _pe_screen("Main_View", 0x7101),
            _pe_widget("Button_1", "Button", 10, 20, 100, 40, 0x7101, 0x9001),
            _pe_caption("RESET FAULT", b"FormattedText01", 0x9001),
        ]
    )

    inv = extract_hmi_inventory(pe_plf, rt_plf)
    assert len(inv["screen_layouts"]) == 1
    # RT layout is selected (preserves exact 800x480 panel bounds) and backfills PE caption.
    assert inv["screen_layouts"][0]["width"] == 800
    assert inv["screen_layouts"][0]["widgets"][0]["caption"] == "RESET FAULT"
    assert inv["widget_details"][0]["caption"] == "RESET FAULT"


def test_hmi_svg_renders_captions_and_fallback() -> None:
    """hmi_svg renders caption text inside boxes and '\"caption\" — name' in <title>, falling back to name."""
    hmi_inv = {
        "screens": ["Main_View"],
        "screen_layouts": [
            {
                "name": "Main_View",
                "width": 800,
                "height": 480,
                "widgets": [
                    {
                        "name": "Button_1",
                        "class": "Button",
                        "left": 20,
                        "top": 30,
                        "width": 160,
                        "height": 48,
                        "caption": "START & RUN",
                    },
                    {
                        "name": "Circle_1",
                        "class": "Circle",
                        "left": 220,
                        "top": 30,
                        "width": 80,
                        "height": 80,
                    },
                ],
            }
        ],
    }

    svg = render_hmi_wireframe_svg(hmi_inv)
    assert svg is not None
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    titles = [el.text or "" for el in root.findall(".//svg:title", ns)]
    texts = [el.text or "" for el in root.findall(".//svg:text", ns)]

    assert '"START & RUN" — Button_1 (Button) — 20,30 160×48' in titles
    assert "Circle_1 (Circle) — 220,30 80×80" in titles
    assert "START & RUN" in texts
    assert "Circle_1" in texts

    wfs = render_hmi_screen_wireframes(hmi_inv)
    assert len(wfs) == 1
    assert "START &amp; RUN" in wfs[0]["svg"]


def test_dossier_and_markdown_caption_column_toggle() -> None:
    """HTML dossier and Markdown report include Caption column only when captions exist."""
    base_data = {
        "project_name": "CaptionDemo",
        "source": "synthetic.zap18",
        "metadata": {"tia_version": "V18", "ap_file": "CaptionDemo.ap18"},
        "plf_stats": {
            "plf_bytes": 100,
            "chained_blobs": 1,
            "zlib_chunks": 1,
            "resolved_refs": 0,
            "total_refs": 0,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [],
        "tag_addresses": [],
        "technology_objects": {"types": [], "instances": []},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
        "symbols": {},
        "hmi_inventory": {
            "has_hmi_runtime_file": False,
            "screens": ["Main_View"],
            "widgets": ["Button_1"],
            "widget_details": [
                {"name": "Button_1", "class": "Button", "left": 10, "top": 20, "width": 100, "height": 40}
            ],
            "screen_layouts": [],
            "captions": [],
            "text_field_captions": [],
            "button_captions": [],
            "hmi_tags": [],
            "popup_screens": 0,
            "plc_tag_links": [],
        },
    }

    md_no_cap = render_markdown_report(base_data)
    assert "| Widget | Class | Bounds (L, T, W×H) |" in md_no_cap
    assert "| Caption |" not in md_no_cap

    html_no_cap = render_html_dossier(base_data)
    assert 'data-i18n="hw_col_caption"' not in html_no_cap

    base_data["hmi_inventory"]["widget_details"][0]["caption"] = "STOP"
    md_with_cap = render_markdown_report(base_data)
    assert "| Widget | Class | Caption | Bounds (L, T, W×H) |" in md_with_cap
    assert "| `Button_1` | `Button` | `STOP` | `10, 20, 100×40` |" in md_with_cap

    html_with_cap = render_html_dossier(base_data)
    assert 'data-i18n="hw_col_caption"' in html_with_cap
    assert "<code>STOP</code>" in html_with_cap
