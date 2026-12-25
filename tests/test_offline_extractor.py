"""Synthetic unit and integration tests for the core offline PLF extractor."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

from open_zap.cli import main as cli_main
from open_zap.extractor import (
    load_project_inputs,
    parse_ap_metadata,
    parse_flgnets,
    parse_ident_xml_parts,
    parse_v13_binary_idents,
    process_loaded_project,
    reconstruct_plf_blobs,
)
from open_zap.plcopen import TC6_NS


def _encode_leb128(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def _zlib_785e(payload: bytes) -> bytes:
    comp = zlib.compress(payload, level=1)
    assert comp[:2] == b"\x78\x5e" or comp[0] == 0x78
    # Ensure exact 0x78 0x5E zlib header (level=1..5 on CPython uses 0x78 0x9C or 0x78 0x5E depending on window/level)
    if comp[:2] != b"\x78\x5e":
        # Re-encode with level=2/3 or explicit FLEVEL=1 (0x78 0x5E) + adjusted Adler/CMF-FLG
        # Level 2-5 in zlib uses FLEVEL=1 (0x5E) when CMF=0x78.
        for lvl in (2, 3, 4, 5, 1):
            c = zlib.compress(payload, level=lvl)
            if c[:2] == b"\x78\x5e":
                return c
    return comp


def _build_plf_from_pages(pages: list[bytes]) -> bytes:
    """Build a synthetic PEData.plf with LEB128-framed 0x78 0x5E zlib pages."""
    buf = bytearray(b"PLF_HDR\x00\x01\x02")
    for page in pages:
        comp = _zlib_785e(page)
        assert comp[:2] == b"\x78\x5e"
        buf.extend(_encode_leb128(len(comp)))
        buf.extend(comp)
    buf.extend(b"\x00\x00PLF_END")
    return bytes(buf)


def _build_synthetic_zap_bytes(
    *,
    ap_name: str = "SynthProj.ap18",
    project_name: str = "SynthProj",
) -> bytes:
    ident_page = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="50" N="WatchTag_Wrong" S="Global"><CS><C NID="-2147483648" UID="10"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="50" N="OtherFB_Tag" S="Global"><CS><C NID="999" UID="10"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="50" N="Actual_Start" S="Global"><CS><C NID="42" UID="10"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <StructuredTagAccess>
    <ID RID="51" S="Global"><CS><C NID="42" UID="11"/></CS></ID>
    <AO N="PID_Compact_1"/><AO N="Retain"/><AO N="CtrlParams"/><AO N="DeadZone"/>
    <TD T="Elementary:REAL"/>
  </StructuredTagAccess>
  <SimpleAccess>
    <ID RID="52" N="Done_Coil" S="Local"><CS><C NID="42" UID="12"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
</IdentXmlPart>
"""
    flg_page = b"""
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="10" RefId="50"/>
    <ORef UId="11" RefId="51"/>
    <ORef UId="12" RefId="52"/>
    <Part UId="20" Gate="Contact"/>
    <Part UId="21" Gate="Move"/>
    <Part UId="22" Gate="Coil"/>
  </Parts>
  <Wires>
    <Wire UId="30"><Powerrail/><PCon UId="20" PinName="in"/></Wire>
    <Wire UId="31"><OCon UId="10"/><PCon UId="20" PinName="operand"/></Wire>
    <Wire UId="32"><PCon UId="20" PinName="out"/><PCon UId="21" PinName="en"/></Wire>
    <Wire UId="33"><OCon UId="11"/><PCon UId="21" PinName="in"/></Wire>
    <Wire UId="34"><PCon UId="21" PinName="eno"/><PCon UId="22" PinName="in"/></Wire>
    <Wire UId="35"><OCon UId="12"/><PCon UId="22" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    plf = _build_plf_from_pages([ident_page, flg_page])
    ap_xml = f"<Document><ProductName>TIA Portal {project_name}</ProductName></Document>".encode("utf-8")

    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as zf:
        zf.writestr(ap_name, ap_xml)
        zf.writestr("System/PEData.plf", plf)
    return bio.getvalue()


def test_reconstruct_plf_blobs_multipage_chain() -> None:
    p1 = b"<IdentXmlPart><GlobalAccess>" + b"A" * 120
    p2 = b"<ID RID='1' N='Tag1'/></GlobalAccess></IdentXmlPart>"
    plf = _build_plf_from_pages([p1, p2])

    blobs, n_chunks = reconstruct_plf_blobs(plf)
    assert n_chunks == 2
    assert len(blobs) == 1
    _offset, page_count, combined = blobs[0]
    assert page_count == 2
    assert combined == p1 + p2


def test_rid_uid_nid_resolution_and_dotted_paths() -> None:
    zap_bytes = _build_synthetic_zap_bytes()
    with zipfile.ZipFile(io.BytesIO(zap_bytes), "r") as zf:
        plf = zf.read("System/PEData.plf")

    blobs, _ = reconstruct_plf_blobs(plf)
    sources = [("RAW", plf)] + [(f"BLOB@{hex(s)}", d) for s, _, d in blobs]
    by_rid, _ = parse_ident_xml_parts(sources)
    networks, resolved, total = parse_flgnets(sources, by_rid)

    assert resolved == total == 3
    assert len(networks) == 1
    nw = networks[0]
    assert nw["nid"] == "42"

    els = {el["uid"]: el for el in nw["elements"]}
    # Watch-table NID -2147483648 and cross-FB NID 999 did NOT collide with NID 42
    assert els["20"]["pins"]["operand"] == "Actual_Start"
    # Multi-level <StructuredTagAccess> dotted path resolved
    assert els["21"]["pins"]["in"] == "PID_Compact_1.Retain.CtrlParams.DeadZone"
    assert els["22"]["pins"]["operand"] == "Done_Coil"


def test_archive_loader_minor_version_and_nested_decoy_zip(tmp_path: Path) -> None:
    # 1. Direct .zap15_1 with .ap15_1 inside
    zap15_1 = tmp_path / "LineControl.zap15_1"
    zap15_1.write_bytes(_build_synthetic_zap_bytes(ap_name="LineControl.ap15_1", project_name="LineControl"))

    loaded = load_project_inputs(zap15_1)
    assert len(loaded) == 1
    meta = parse_ap_metadata(loaded[0]["ap_file"], loaded[0]["ap_xml"])
    assert meta["tia_version"] == "V15.1"

    # 2. Nested .zip bundle containing one valid .zap18 and one unrelated decoy .zip
    decoy_bio = io.BytesIO()
    with zipfile.ZipFile(decoy_bio, "w") as dzf:
        dzf.writestr("readme.txt", b"not a TIA project")

    bundle_path = tmp_path / "Bundle.zip"
    with zipfile.ZipFile(bundle_path, "w") as bzf:
        bzf.writestr("decoy.zip", decoy_bio.getvalue())
        bzf.writestr("ServoDemo.zap18", _build_synthetic_zap_bytes(ap_name="ServoDemo.ap18", project_name="ServoDemo"))

    bundle_loaded = load_project_inputs(bundle_path)
    assert len(bundle_loaded) == 1
    assert bundle_loaded[0]["project_name"] == "ServoDemo"
    assert bundle_loaded[0]["out_slug"] == "Bundle/ServoDemo"


def test_cli_end_to_end_plcopen_and_dark_svg(tmp_path: Path) -> None:
    zap_path = tmp_path / "DemoServo.zap18"
    zap_path.write_bytes(_build_synthetic_zap_bytes(ap_name="DemoServo.ap18", project_name="DemoServo"))
    out_dir = tmp_path / "out"

    rc = cli_main([str(zap_path), "--out", str(out_dir), "--plcopen", "--svg", "--svg-theme", "dark"])
    assert rc == 0

    proj_out = out_dir / "DemoServo"
    plcopen_file = proj_out / "plcopen.xml"
    svg_file = proj_out / "svg" / "ladder_all.svg"
    assert plcopen_file.is_file()
    assert svg_file.is_file()

    plc_root = ET.parse(plcopen_file).getroot()
    assert plc_root.tag == f"{{{TC6_NS}}}project"

    svg_root = ET.parse(svg_file).getroot()
    assert svg_root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "#0b1120" in svg_file.read_text(encoding="utf-8")


def test_parse_flgnets_cref_user_fb_call_and_svg() -> None:
    from open_zap.svg_renderer import render_network_svg

    ident_page = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="10" N="Start_Cmd" S="Global"><CS><C NID="7" UID="1"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <FBBlock>
    <ID RID="20" N="FB_Conveyor" S="Global"><CS><C NID="7" UID="11"/></CS></ID>
  </FBBlock>
  <GlobalAccess>
    <ID RID="21" N="FB_Conveyor_DB" S="Global"><CS><C NID="7" UID="12"/></CS></ID>
    <TD T="Block:FB_Conveyor"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="30" N="Speed_SP" S="Global"><CS><C NID="7" UID="2"/></CS></ID>
    <TD T="Elementary:REAL"/>
  </GlobalAccess>
</IdentXmlPart>
"""
    flg_page = b"""
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="10"/>
    <ORef UId="2" RefId="30"/>
    <Part UId="5" Gate="Contact"/>
    <CRef UId="10">
      <CodeBlock UId="11" RefId="20"/>
      <Instance UId="12" RefId="21"/>
    </CRef>
  </Parts>
  <Wires>
    <Wire UId="40"><Powerrail/><PCon UId="5" PinName="in"/></Wire>
    <Wire UId="41"><OCon UId="1"/><PCon UId="5" PinName="operand"/></Wire>
    <Wire UId="42"><PCon UId="5" PinName="out"/><PCon UId="10" PinName="en"/></Wire>
    <Wire UId="43"><OCon UId="2"/><PCon UId="10" PinName="Speed"/></Wire>
  </Wires>
</FlgNet>
"""
    sources = [("IDENT", ident_page), ("FLG", flg_page)]
    by_rid, _ = parse_ident_xml_parts(sources)
    networks, resolved, total = parse_flgnets(sources, by_rid)

    assert len(networks) == 1
    assert resolved == total == 4
    nw = networks[0]
    els = {el["uid"]: el for el in nw["elements"]}
    assert "10" in els
    call_el = els["10"]
    assert call_el["kind"] == "Call"
    assert call_el["name"] == "FB_Conveyor"
    assert call_el["instance"] == "FB_Conveyor_DB"
    assert call_el["pins"]["Speed"] == "Speed_SP"

    # Verify Contact.out -> CRef.en wire is preserved
    has_en_wire = any(
        any(c.get("kind") == "PCon" and c.get("uid") == "5" and c.get("pin") == "out" for c in w["connections"])
        and any(c.get("kind") == "PCon" and c.get("uid") == "10" and c.get("pin") == "en" for c in w["connections"])
        for w in nw["wires"]
    )
    assert has_en_wire

    svg = render_network_svg(nw)
    svg_root = ET.fromstring(svg)
    assert svg_root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "FB_Conveyor" in svg
    assert "FB_Conveyor_DB" in svg


def test_v13_sp1_binary_ident_block_call_resolution() -> None:
    """TIA V13 SP1 PEData.plf binary Ident records resolve LRef/CRef block calls without Block# fallbacks."""
    import struct

    def _v13_fmt_a(rid: int, kind: int, name: str, trail: tuple[int, int] = (8, 0)) -> bytes:
        raw = name.encode("utf-8")
        return struct.pack("<IIIII", 1, 0, 29, rid, kind) + bytes([len(raw) + 1]) + raw + struct.pack("<II", *trail)

    def _v13_fmt_b(rid: int, kind: int, name: str) -> bytes:
        raw = name.encode("utf-8")
        return struct.pack("<IIIIIIII", 29, 1, 0, 37, rid, kind, 8, 0) + bytes([len(raw) + 1]) + raw

    # Synthetic V13 SP1 binary Ident table (no <IdentXmlPart> XML):
    # - RID 38 has both a CompileUnit (kind=3, ignored) and Instruction (kind=15, MB_SERVER)
    # - RID 39 is its instance DB (kind=1, MB_SERVER_DB)
    # - RID 14 is Format B Instruction (TONR)
    # - RID 25 / RID 85 are GlobalCall target FB (PID_Loop) and instance DB (PID_Loop_DB)
    bin_table = b"".join([
        b"\x00\x00V13_HDR\x00",
        _v13_fmt_a(38, 3, "CompileUnit 38"),
        _v13_fmt_a(38, 15, "MB_SERVER"),
        _v13_fmt_a(39, 1, "MB_SERVER_DB", trail=(12, 1)),
        _v13_fmt_b(14, 15, "TONR"),
        _v13_fmt_a(25, 1, "PID_Loop", trail=(12, 1)),
        _v13_fmt_b(85, 1, "PID_Loop_DB"),
        b"\x00\x00V13_END\x00",
    ])

    flg_page = b"""
<FlgNet Lang="LAD_CLASSIC">
  <Parts>
    <LRef UId="10" RefId="38" EN="true" ENO="true"><ORef UId="11" RefId="39"/></LRef>
    <LRef UId="20" RefId="14" EN="false" ENO="false"/>
    <CRef UId="30" CallType="GlobalCall" RefId="86">
      <ORef UId="31" RefId="25"/>
      <ORef UId="32" RefId="85"/>
    </CRef>
    <LRef UId="40" RefId="999"/>
  </Parts>
  <Wires>
    <Wire UId="50"><Powerrail/><PCon UId="10" PinName="EN"/></Wire>
  </Wires>
</FlgNet>
"""
    plf = _build_plf_from_pages([flg_page]) + bin_table
    loaded = {
        "source": "synthetic://v13.zap13",
        "out_slug": "v13_synth",
        "project_name": "V13Synth",
        "ap_file": "V13Synth.ap13",
        "ap_xml": b"<Document><ProductName>TIA Portal V13</ProductName></Document>",
        "plf": plf,
        "rt_plf": None,
    }

    # Direct helper check
    v13_map = parse_v13_binary_idents([("RAW", plf)])
    assert any(e["symbol"] == "MB_SERVER" and e["kind"] == "Instruction" for e in v13_map["38"])
    assert all(e["symbol"] != "CompileUnit 38" for e in v13_map["38"])
    assert any(e["symbol"] == "TONR" and e["kind"] == "Instruction" for e in v13_map["14"])

    # Full pipeline check
    proj = process_loaded_project(loaded, None)
    assert len(proj["networks"]) == 1
    els = {el["uid"]: el for el in proj["networks"][0]["elements"]}
    assert els["10"]["kind"] == "Call"
    assert els["10"]["name"] == "MB_SERVER"
    assert els["10"]["instance"] == "MB_SERVER_DB"
    assert els["20"]["name"] == "TONR"
    assert els["30"]["name"] == "PID_Loop"
    assert els["30"]["instance"] == "PID_Loop_DB"
    # Genuine unknown RefId still falls back honestly to Block#999
    assert els["40"]["name"] == "Block#999"


def test_standalone_rtdata_hmi_backup_zip(tmp_path: Path) -> None:
    """Standalone RtData.plf-only .zip loads cleanly as HMI-only without raising FileNotFoundError."""
    from open_zap.extractor import load_project_inputs
    from open_zap.html_dossier import render_html_dossier

    rt_bytes = b"HDR\x00Screen_1\x00Button_1\x00IO field_2\x00END"
    zip_path = tmp_path / "hmi_runtime_backup.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("RtData.idx", b"\x00\x01\x02")
        zf.writestr("RtData.plf", rt_bytes)

    loaded_list = load_project_inputs(zip_path)
    assert len(loaded_list) == 1
    loaded = loaded_list[0]
    assert loaded["is_hmi_only"] is True
    assert loaded["plf"] == b""
    assert loaded["rt_plf"] == rt_bytes

    proj = process_loaded_project(loaded, None)
    assert proj["metadata"]["hmi_only"] is True
    assert proj["metadata"]["tia_version"] == "unknown (HMI runtime backup)"
    assert proj["networks"] == []
    assert proj["hmi_inventory"]["has_hmi_runtime_file"] is True
    assert "Screen_1" in proj["hmi_inventory"]["screens"]
    assert "Button_1" in proj["hmi_inventory"]["widgets"]
    assert "IO field_2" in proj["hmi_inventory"]["widgets"]

    dossier = render_html_dossier(proj, theme="light", lang="en")
    assert "hmi_runtime_backup" in dossier
    assert "<html" in dossier.lower()


def test_open_oref_vs_dangling_ocon_ref_accounting() -> None:
    """Empty <ORef UId='...'/> becomes OpenCon (no fake Ref#), while dangling <OCon> counts as unresolved."""
    ident_page = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="1" N="Start_PB" S="Global"><CS><C NID="1" UID="10"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
</IdentXmlPart>
"""
    flg_page = b"""
<FlgNet Lang="LAD_CLASSIC">
  <Parts>
    <Part UId="20" Name="Contact"/>
    <ORef UId="10" RefId="1"/>
    <ORef UId="26"/>
  </Parts>
  <Wires>
    <Wire UId="30"><Powerrail/><PCon UId="20" PinName="in"/></Wire>
    <Wire UId="31"><OCon UId="10"/><PCon UId="20" PinName="operand"/></Wire>
    <Wire UId="32"><OCon UId="26"/><PCon UId="20" PinName="opt_pin"/></Wire>
    <Wire UId="33"><OCon UId="99"/><PCon UId="20" PinName="dangling_pin"/></Wire>
  </Wires>
</FlgNet>
"""
    sources = [("RAW", ident_page + flg_page)]
    by_rid, _ = parse_ident_xml_parts(sources)
    networks, resolved, total = parse_flgnets(sources, by_rid)

    assert len(networks) == 1
    nw = networks[0]
    wires_by_uid = {w["uid"]: w for w in nw["wires"]}

    # UId 10 resolved normally
    assert any(c.get("symbol") == "Start_PB" for c in wires_by_uid["31"]["connections"])
    # Empty <ORef UId="26"/> becomes OpenCon with NO fake Ref#26 token
    assert any(c.get("kind") == "OpenCon" and c.get("uid") == "26" for c in wires_by_uid["32"]["connections"])
    assert "Ref#26" not in str(wires_by_uid["32"])
    # Genuinely dangling <OCon UId="99"/> keeps honest Ref#99 and increments total_refs
    assert any(c.get("symbol") == "Ref#99" for c in wires_by_uid["33"]["connections"])
    assert resolved == 1
    assert total == 2


def test_extract_hmi_inventory_structured_pedata_and_rtdata() -> None:
    """extract_hmi_inventory extracts custom ScreenView! names, widget classes, captions, popup counts, and RtData tags."""
    from open_zap.extractor import extract_hmi_inventory, render_markdown_report

    def _lp_obj(name: str, cls_name: str, author: str = "engineer") -> bytes:
        ab = author.encode("utf-8")
        nb = name.encode("utf-8")
        cb = cls_name.encode("utf-8")
        return (
            (0x2C).to_bytes(4, "little")
            + (0x35).to_bytes(4, "little")
            + bytes([len(ab) + 1]) + ab
            + bytes([len(nb) + 1]) + nb
            + bytes([len(cb) + 1]) + cb + b"!"
        )

    def _caption(text: str) -> bytes:
        tb = text.encode("utf-8")
        return (
            len(tb).to_bytes(4, "little")
            + tb
            + (4).to_bytes(4, "little")
            + b"Text"
            + b"\x08\x10\xc8\x00"
            + (13).to_bytes(4, "little")
            + b"TextFieldText"
        )

    def _gen_tag(tag: str) -> bytes:
        tb = tag.encode("utf-8")
        return b"\x0fGeneratorHmiTag\x0cInvalidCycle\x01\x00\x00\x00\x00" + bytes([len(tb)]) + tb

    plf = b"".join([
        b"HDR\x00",
        _lp_obj("Menú_Principal", "ScreenView"),
        _lp_obj("Alarm_Screen", "ScreenView"),
        _lp_obj("Confirm_Popup", "PopupScreen"),
        _lp_obj("Start_PB", "Button"),
        _lp_obj("Speed_Label", "TextField"),
        _lp_obj("Setpoint_IO", "IOField"),
        _caption("Cycle Start"),
        _caption("   "),
        _caption("Alarm Active"),
        b"\x00END",
    ])
    rt_plf = b"".join([
        b"RT\x00",
        "Button_9".encode("utf-16le"),
        b"\x00\x00",
        _gen_tag("SystemStartPB"),
        b"\x00",
        _gen_tag("ConveyorSpeed"),
        b"\x00",
        _gen_tag("SystemStartPB"),
        b"\x00END",
    ])

    # Paired PEData + RtData
    inv = extract_hmi_inventory(plf, rt_plf)
    assert inv["has_hmi_runtime_file"] is True
    assert "Menú_Principal" in inv["screens"]
    assert "Alarm_Screen" in inv["screens"]
    assert inv["popup_screens"] == 1
    assert {"name": "Start_PB", "class": "Button"} in inv["widget_details"]
    assert {"name": "Speed_Label", "class": "TextField"} in inv["widget_details"]
    assert {"name": "Setpoint_IO", "class": "IOField"} in inv["widget_details"]
    assert "Button_9" in inv["widgets"]
    assert inv["captions"] == ["Alarm Active", "Cycle Start"]
    assert inv["hmi_tags"] == ["ConveyorSpeed", "SystemStartPB"]

    # Standalone RtData-only
    inv_rt = extract_hmi_inventory(b"", rt_plf)
    assert inv_rt["has_hmi_runtime_file"] is True
    assert inv_rt["screens"] == []
    assert "Button_9" in inv_rt["widgets"]
    assert inv_rt["widget_details"] == []
    assert inv_rt["captions"] == []
    assert inv_rt["hmi_tags"] == ["ConveyorSpeed", "SystemStartPB"]
    assert inv_rt["popup_screens"] == 0

    # Markdown report rendering
    data = {
        "project_name": "HmiCell",
        "source": "synthetic://hmi.zap18",
        "metadata": {"tia_version": "V18", "ap_file": "HmiCell.ap18"},
        "plf_stats": {"plf_bytes": len(plf), "chained_blobs": 0, "zlib_chunks": 0, "resolved_refs": 0, "total_refs": 0, "resolution_pct": 100.0},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": inv,
        "tag_addresses": [],
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
    }
    md = render_markdown_report(data)
    assert "Menú_Principal" in md
    assert "**Popup Screens:** `1`" in md
    assert "| `Start_PB` | `Button` |" in md
    assert "`Cycle Start`" in md
    assert "`SystemStartPB`" in md


def test_hmi_filters_author_only_screenview_and_toolbox_defaults() -> None:
    """Author usernames from unnamed ScreenView! records and un-numbered toolbox defaults are excluded."""
    from open_zap.extractor import extract_hmi_inventory

    def _named_obj(name: str, cls_name: str, author: str = "opsuser") -> bytes:
        ab = author.encode("utf-8")
        nb = name.encode("utf-8")
        cb = cls_name.encode("utf-8")
        return (
            (0x2C).to_bytes(4, "little")
            + (0x35).to_bytes(4, "little")
            + bytes([len(ab) + 1]) + ab
            + bytes([len(nb) + 1]) + nb
            + bytes([len(cb) + 1]) + cb + b"!"
        )

    def _unnamed_screenview(author: str) -> bytes:
        ab = author.encode("utf-8")
        cb = b"ScreenView"
        return (
            (0x58).to_bytes(4, "little")
            + (0x2C).to_bytes(4, "little")
            + bytes([len(ab) + 1]) + ab
            + bytes([len(cb) + 1]) + cb + b"!"
        )

    plf = b"".join([
        _named_obj("Main_Screen", "ScreenView"),
        _unnamed_screenview("author_only_user"),
        _named_obj("I/O field", "IOField"),
        _named_obj("Text field", "TextField"),
        _named_obj("Alarm view", "AlarmView"),
        _named_obj("Recipe view", "RecipeView"),
        _named_obj("Symbolic I/O field", "SymbolicIOField"),
        _named_obj("Trend view", "TrendView"),
        _named_obj("I/O field_1", "IOField"),
        _named_obj("Text field_2", "TextField"),
    ])

    inv = extract_hmi_inventory(plf, None)
    assert inv["screens"] == ["Main_Screen"]
    assert "author_only_user" not in inv["screens"]
    assert inv["widgets"] == ["I/O field_1", "Text field_2"]
    assert inv["widget_details"] == [
        {"name": "I/O field_1", "class": "IOField"},
        {"name": "Text field_2", "class": "TextField"},
    ]


def test_hmi_button_captions_geometry_variant_b_and_plc_links() -> None:
    """Verify FormattedText01 captions, PEData/RtData widget geometry, variant-B ScreenView!, and plc_tag_links."""
    import struct
    from open_zap.extractor import (
        extract_hmi_inventory,
        link_hmi_tags_to_plc_networks,
        render_markdown_report,
    )

    def _named_obj_geom(name: str, cls_name: str, left: int, top: int, width: int, height: int, author: str = "ops") -> bytes:
        ab = author.encode("utf-8")
        nb = name.encode("utf-8")
        cb = cls_name.encode("utf-8")
        after = bytearray(56)
        after[:12] = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
        struct.pack_into("<I", after, 36, height)
        struct.pack_into("<I", after, 44, left)
        struct.pack_into("<I", after, 48, top)
        struct.pack_into("<I", after, 52, width)
        return (
            struct.pack("<II", 0x2C, 0x35)
            + bytes([len(ab) + 1]) + ab
            + bytes([len(nb) + 1]) + nb
            + bytes([len(cb) + 1]) + cb + b"!"
            + bytes(after)
        )

    def _variant_b_screenview(screen_name: str, author: str = "ops") -> bytes:
        ab = author.encode("utf-8")
        sb = screen_name.encode("utf-8")
        after = bytearray(48)
        after[:12] = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
        after[32] = len(sb) + 1
        after[33 : 33 + len(sb)] = sb
        return (
            struct.pack("<II", 0x58, 0x2C)
            + bytes([len(ab) + 1]) + ab
            + bytes([len(b"ScreenView") + 1]) + b"ScreenView!"
            + bytes(after)
        )

    def _cap(text: str, prop: bytes) -> bytes:
        tb = text.encode("utf-8")
        return (
            struct.pack("<I", len(tb)) + tb
            + struct.pack("<I", 4) + b"Text"
            + b"\x08\x10\xc8\x00"
            + struct.pack("<I", len(prop)) + prop
        )

    def _gen_tag(tag: str) -> bytes:
        tb = tag.encode("utf-8")
        return b"\x0fGeneratorHmiTag\x0cInvalidCycle\x01\x00\x00\x00\x00" + bytes([len(tb)]) + tb

    plf = b"".join([
        _variant_b_screenview("Pump_Overview"),
        _named_obj_geom("Button_1", "Button", left=214, top=57, width=130, height=54),
        _cap("SERVO 1", b"TextFieldText"),
        _cap("POWER", b"FormattedText01"),
        _cap("RUN", b"FormattedText01"),
        _cap("", b"FormattedText01"),
    ])
    rt_plf = b"".join([
        "Button_2".encode("utf-16le"),
        b"\x00\x00\x01\x50",
        struct.pack("<HHHH", 423, 129, 423 + 134, 129 + 55),
        _gen_tag("M_Reset"),
        b"\x00",
        _gen_tag("Unused_Tag"),
    ])

    inv = extract_hmi_inventory(plf, rt_plf)
    assert "Pump_Overview" in inv["screens"]
    assert "ops" not in inv["screens"]
    assert inv["text_field_captions"] == ["SERVO 1"]
    assert inv["button_captions"] == ["POWER", "RUN"]
    assert inv["captions"] == ["POWER", "RUN", "SERVO 1"]

    by_name = {wd["name"]: wd for wd in inv["widget_details"]}
    assert by_name["Button_1"] == {
        "name": "Button_1",
        "class": "Button",
        "left": 214,
        "top": 57,
        "width": 130,
        "height": 54,
    }
    assert by_name["Button_2"] == {
        "name": "Button_2",
        "class": "Button",
        "left": 423,
        "top": 129,
        "width": 134,
        "height": 55,
    }

    # Standalone RtData-only geometry check
    inv_rt = extract_hmi_inventory(b"", rt_plf)
    assert inv_rt["widget_details"] == [
        {"name": "Button_2", "class": "Button", "left": 423, "top": 129, "width": 134, "height": 55}
    ]

    # HMI <-> PLC cross-reference (exact & DB suffix case-insensitive match)
    fake_networks = [
        {"index": 1, "source": "RAW", "elements": [{"name": "Contact", "instance": None, "pins": {"operand": '"DB_HMI".m_reset'}}]},
        {"index": 3, "source": "RAW", "elements": [{"name": "Coil", "instance": None, "pins": {"operand": "M_Reset"}}]},
    ]
    links = link_hmi_tags_to_plc_networks(inv["hmi_tags"], fake_networks)
    assert links == [{"tag": "M_Reset", "networks": [1, 3]}]
    inv["plc_tag_links"] = links

    md = render_markdown_report(
        {
            "project_name": "GeomCell",
            "source": "synthetic://geom.zap18",
            "metadata": {"tia_version": "V18", "ap_file": "GeomCell.ap18"},
            "plf_stats": {"plf_bytes": len(plf), "chained_blobs": 0, "zlib_chunks": 0, "resolved_refs": 0, "total_refs": 0, "resolution_pct": 100.0},
            "hardware_mlfbs": [],
            "technology_objects": {"types": [], "instances": []},
            "hmi_inventory": inv,
            "tag_addresses": [],
            "networks": fake_networks,
            "scl_blocks": [],
            "graph_blocks": [],
        }
    )
    assert "Bounds (L, T, W×H)" in md
    assert "214, 57, 130×54" in md
    assert "**Button Captions:** `POWER`, `RUN`" in md
    assert "| `M_Reset` | `NW01, NW03` |" in md


def test_rt_screen_layouts_relational_tables() -> None:
    """Verify RtData.plf SCREEN (0x0007) + VIEW_BUTTONS (0x0017) + VIEW_OUT (0x0003) table grouping."""
    import struct
    import zlib
    from open_zap.extractor import _extract_rt_screen_layouts, extract_hmi_inventory

    def _build_rt_table(table_name: str, type_id: int, records: list[bytes]) -> bytes:
        hdr = bytearray(0x34)
        struct.pack_into("<HHHHH", hdr, 0, len(records), 0x0064, 0x0001, type_id, len(table_name))
        name_u16 = table_name.encode("utf-16-le")
        hdr[10 : 10 + len(name_u16)] = name_u16
        offs = bytearray()
        body = bytearray()
        for rec in records:
            offs += struct.pack("<I", len(body))
            body += rec
        return bytes(hdr) + bytes(offs) + bytes(body)

    def _make_widget_rec(name: str, marker: bytes, left: int, top: int, right: int, bottom: int) -> bytes:
        nu = name.encode("utf-16-le")
        return (
            struct.pack("<HH", 0x0003, len(name))
            + nu
            + b"\x00\x00\x00\x00"
            + marker
            + struct.pack("<HHHH", left, top, right, bottom)
        )

    def _make_screen_rec(name: str, w: int, h: int, children: list[tuple[int, int]]) -> bytes:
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

    btn_tbl = _build_rt_table(
        "VIEW_BUTTONS",
        0x0017,
        [
            _make_widget_rec("Button_1", b"\x01\x50", 10, 20, 110, 60),
            _make_widget_rec("Button_1", b"\x01\x50", 15, 25, 135, 75),
        ],
    )
    out_tbl = _build_rt_table(
        "VIEW_OUT",
        0x0003,
        [
            _make_widget_rec("Text field_1", b"\x00\x50", 200, 30, 360, 60),
        ],
    )
    scr_tbl = _build_rt_table(
        "SCREEN",
        0x0007,
        [
            _make_screen_rec("Main_View", 800, 480, [(0, 0x0017), (0, 0x0003)]),
            _make_screen_rec("Alarm_View", 800, 480, [(1, 0x0017)]),
            _make_screen_rec("Empty_View", 800, 480, []),
        ],
    )

    def _wrap_plf_blob(blob_bytes: bytes) -> bytes:
        # Encode compressed chunk with 0x78 0x5e header + LEB128 varint length for reconstruct_plf_blobs().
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

    # Separate chunks with padding bytes so reconstruct_plf_blobs() keeps each table as its own logical blob.
    rt_plf = (
        b"\x00" * 16
        + _wrap_plf_blob(btn_tbl)
        + b"\x00" * 8
        + _wrap_plf_blob(out_tbl)
        + b"\x00" * 8
        + _wrap_plf_blob(scr_tbl)
    )
    layouts = _extract_rt_screen_layouts(rt_plf)
    assert len(layouts) == 2
    by_scr = {s["name"]: s for s in layouts}
    assert by_scr["Alarm_View"]["width"] == 800
    assert by_scr["Alarm_View"]["height"] == 480
    assert by_scr["Alarm_View"]["widgets"] == [
        {"name": "Button_1", "class": "Button", "left": 15, "top": 25, "width": 120, "height": 50}
    ]
    assert by_scr["Main_View"]["widgets"] == [
        {"name": "Button_1", "class": "Button", "left": 10, "top": 20, "width": 100, "height": 40},
        {"name": "Text field_1", "class": "TextField", "left": 200, "top": 30, "width": 160, "height": 30},
    ]

    inv = extract_hmi_inventory(b"", rt_plf)
    assert {"Alarm_View", "Empty_View", "Main_View"}.issubset(set(inv["screens"]))
    assert len(inv["screen_layouts"]) == 2


def test_pe_screen_layouts_parent_handles_and_revision_dedup() -> None:
    """Verify PEData.plf 05 10 cb 00 parent-handle grouping and dedup preserving same-named widgets."""
    import struct
    from open_zap.extractor import _extract_pe_screen_layouts, extract_hmi_inventory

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
        tag: bytes = b"\x02\x20\xb0\x00",
        author: str = "ops",
    ) -> bytes:
        ab = author.encode("utf-8")
        nb = name.encode("utf-8")
        cb = cls_name.encode("utf-8")
        after = bytearray(64)
        after[:12] = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
        struct.pack_into("<I", after, 36, height)
        struct.pack_into("<I", after, 44, left)
        struct.pack_into("<I", after, 48, top)
        struct.pack_into("<I", after, 52, width)
        parent_ref = tag + b"\x05\x10\xcb\x00" + struct.pack("<I", parent_oid)
        return (
            struct.pack("<II", 0x2C, 0x35)
            + bytes([len(ab) + 1]) + ab
            + bytes([len(nb) + 1]) + nb
            + bytes([len(cb) + 1]) + cb + b"!"
            + bytes(after)
            + parent_ref
        )

    plf = b"".join([
        _pe_screen("Screen_A", 0x7101),
        _pe_screen("Screen_B", 0x7102),
        # Older revision of Button_1 on Screen_A (should be replaced by later revision)
        _pe_widget("Button_1", "Button", 10, 10, 80, 40, 0x7101, tag=b"\x02\x20\xb0\x00"),
        # Newer revision of Button_1 on Screen_A
        _pe_widget("Button_1", "Button", 20, 30, 100, 50, 0x7101, tag=b"\x02\x20\xb0\x00"),
        # Distinct Button_1 on Screen_B (must be preserved!)
        _pe_widget("Button_1", "Button", 40, 60, 120, 45, 0x7102, tag=b"\x27\x20\xcb\x00"),
    ])

    layouts = _extract_pe_screen_layouts(plf)
    assert len(layouts) == 2
    by_scr = {s["name"]: s for s in layouts}
    assert by_scr["Screen_A"]["width"] is None
    assert by_scr["Screen_A"]["widgets"] == [
        {"name": "Button_1", "class": "Button", "left": 20, "top": 30, "width": 100, "height": 50}
    ]
    assert by_scr["Screen_B"]["widgets"] == [
        {"name": "Button_1", "class": "Button", "left": 40, "top": 60, "width": 120, "height": 45}
    ]

    inv = extract_hmi_inventory(plf, None)
    assert len(inv["screen_layouts"]) == 2
    assert set(inv["screens"]) == {"Screen_A", "Screen_B"}
