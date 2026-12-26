"""Synthetic tests for the standalone SVG Ladder Diagram renderer."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from open_zap.cli import main as cli_main
from open_zap.extractor import parse_flgnets, parse_ident_xml_parts
from open_zap.svg_renderer import render_network_svg, render_project_svg


def _build_synthetic_plf_bytes() -> bytes:
    """Synthetic <IdentXmlPart> + <FlgNet> fixtures with special characters and FB calls."""
    ident_xml = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="1" N="Start&amp;Ready" S="Global"><CS><C NID="10" UID="1"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="2" N="Stop&lt;E&gt;" S="Global"><CS><C NID="10" UID="2"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <SimpleAccess>
    <ID RID="3" N="Edge_P" S="Local"><CS><C NID="10" UID="3"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <SimpleAccess>
    <ID RID="4" N="Motor_Out" S="Local"><CS><C NID="10" UID="4"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <SimpleAccess>
    <ID RID="5" N="Latch_S" S="Local"><CS><C NID="10" UID="5"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <FBBlock>
    <ID RID="20" N="MC_POWER" S="Global"><CS><C NID="11" UID="20"/></CS></ID>
  </FBBlock>
  <GlobalAccess>
    <ID RID="21" N="Axis1_PowerDB" S="Global"><CS><C NID="11" UID="21"/></CS></ID>
    <TD T="FB:MC_POWER"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="22" N="AxisEnable" S="Global"><CS><C NID="11" UID="22"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="23" N="AxisStatus" S="Global"><CS><C NID="11" UID="23"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
</IdentXmlPart>
"""

    nw1 = b"""
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/>
    <ORef UId="2" RefId="2"/>
    <ORef UId="3" RefId="3"/>
    <ORef UId="4" RefId="4"/>
    <ORef UId="5" RefId="5"/>
    <Part UId="10" Gate="Contact"/>
    <Part UId="11" Gate="Contact"><Neg/></Part>
    <Part UId="12" Gate="PContact"/>
    <Part UId="13" Gate="O"/>
    <Part UId="14" Gate="Coil"/>
    <Part UId="15" Gate="SCoil"/>
  </Parts>
  <Wires>
    <Wire UId="100"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="101"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="102"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="103"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire>
    <Wire UId="104"><PCon UId="11" PinName="out"/><PCon UId="12" PinName="in"/></Wire>
    <Wire UId="105"><OCon UId="3"/><PCon UId="12" PinName="operand"/></Wire>
    <Wire UId="106"><PCon UId="12" PinName="out"/><PCon UId="13" PinName="in"/></Wire>
    <Wire UId="107"><PCon UId="13" PinName="out"/><PCon UId="14" PinName="in"/><PCon UId="15" PinName="in"/></Wire>
    <Wire UId="108"><OCon UId="4"/><PCon UId="14" PinName="operand"/></Wire>
    <Wire UId="109"><OCon UId="5"/><PCon UId="15" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""

    nw2 = b"""
<FlgNet Lang="LAD">
  <Parts>
    <LRef UId="20" RefId="20">
      <Instance UId="21" RefId="21"/>
    </LRef>
    <ORef UId="22" RefId="22"/>
    <ORef UId="23" RefId="23"/>
  </Parts>
  <Wires>
    <Wire UId="200"><Powerrail/><PCon UId="20" PinName="EN"/></Wire>
    <Wire UId="201"><OCon UId="22"/><PCon UId="20" PinName="Enable"/></Wire>
    <Wire UId="202"><PCon UId="20" PinName="Status"/><OCon UId="23"/></Wire>
  </Wires>
</FlgNet>
"""
    return ident_xml + nw1 + nw2


def _extract_synthetic_project() -> dict:
    raw = _build_synthetic_plf_bytes()
    by_rid, _ = parse_ident_xml_parts([("SYNTH", raw)])
    networks, resolved, total = parse_flgnets([("SYNTH", raw)], by_rid)
    assert resolved == total
    return {
        "project_name": "SvgDemo & Test",
        "networks": [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in networks],
    }


def test_render_network_svg_light_and_escaping() -> None:
    data = _extract_synthetic_project()
    svg = render_network_svg(data["networks"][0], theme="light")

    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "viewBox" in root.attrib

    # Rails present
    assert 'class="rail"' in svg
    # Escaped labels & standard IEC markers
    assert "Start&amp;Ready" in svg
    assert "Stop&lt;E&gt;" in svg
    assert "Edge_P" in svg
    assert ">P<" in svg
    assert ">S<" in svg
    assert ">OR<" not in svg
    assert 'class="or-box"' not in svg
    # Light theme background
    assert "var(--svg-bg, #FFFFFF)" in svg
    assert '<g class="svg-hdr">' in svg


def test_render_project_svg_dark_and_fb_box() -> None:
    data = _extract_synthetic_project()
    svg = render_project_svg(data, theme="dark")

    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "Network 01" in svg
    assert "Network 02" in svg
    assert "NID: 10" in svg
    assert "NID: 11" in svg
    assert "MC_POWER" in svg
    assert "Axis1_PowerDB" in svg
    assert "AxisEnable" in svg
    assert "AxisStatus" in svg
    assert "SvgDemo &amp; Test" in svg
    # Dark theme background
    assert "#2D3540" in svg


def test_cli_svg_flag_generates_files(tmp_path: Path) -> None:
    proj_dir = tmp_path / "SvgProj"
    sys_dir = proj_dir / "System"
    sys_dir.mkdir(parents=True)
    (sys_dir / "PEData.plf").write_bytes(_build_synthetic_plf_bytes())

    out_dir = tmp_path / "exports"
    rc = cli_main([str(proj_dir), "--out", str(out_dir), "--svg", "--svg-theme", "dark"])
    assert rc == 0

    svg_dir = out_dir / "SvgProj" / "svg"
    nw1_svg = svg_dir / "network_01.svg"
    nw2_svg = svg_dir / "network_02.svg"
    all_svg = svg_dir / "ladder_all.svg"

    assert nw1_svg.is_file()
    assert nw2_svg.is_file()
    assert all_svg.is_file()

    for path in (nw1_svg, nw2_svg, all_svg):
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        assert root.tag == "{http://www.w3.org/2000/svg}svg"


def test_move_out1_on_right_below_eno() -> None:
    """Regression: Move with en, in, out1 places out1 on the right side below ENO."""
    network = {
        "index": 1,
        "nid": "50",
        "language": "LAD",
        "elements": [
            {
                "uid": "1",
                "kind": "Part",
                "name": "Move",
                "instance": None,
                "pins": {"en": "", "in": "SrcVal", "out1": "DstVal"},
            }
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "en"}], "pcon_links": []}
        ],
    }
    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    box = root.find(".//svg:rect[@class='fn-box']", ns)
    assert box is not None
    box_x = float(box.attrib["x"])
    box_w = float(box.attrib["width"])
    box_mid = box_x + box_w * 0.5

    texts = root.findall(".//svg:text", ns)
    by_text = {t.text: t for t in texts if t.text}
    assert "EN" in by_text
    assert "ENO" in by_text
    assert "out1" in by_text
    assert "DstVal" in by_text

    # EN on left, ENO & out1 on right
    assert float(by_text["EN"].attrib["x"]) < box_mid
    assert float(by_text["ENO"].attrib["x"]) > box_mid
    assert float(by_text["out1"].attrib["x"]) > box_mid
    assert float(by_text["DstVal"].attrib["x"]) > box_x + box_w
    # out1 is strictly below ENO (row 1 vs row 0)
    assert float(by_text["out1"].attrib["y"]) > float(by_text["ENO"].attrib["y"])


def test_sel_out_and_operand_below_eno_power_wire() -> None:
    """Regression: SEL with EN, G, IN0, IN1, OUT puts OUT and operand on row 1, clear of ENO wire."""
    network = {
        "index": 1,
        "nid": "51",
        "language": "LAD",
        "elements": [
            {
                "uid": "1",
                "kind": "Part",
                "name": "SEL",
                "instance": None,
                "pins": {"G": "SelCond", "IN0": "ValA", "IN1": "ValB", "OUT": "SelectedVal"},
            }
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "EN"}], "pcon_links": []}
        ],
    }
    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    box = root.find(".//svg:rect[@class='fn-box']", ns)
    assert box is not None
    box_right = float(box.attrib["x"]) + float(box.attrib["width"])

    texts = {t.text: t for t in root.findall(".//svg:text", ns) if t.text}
    assert "OUT" in texts
    assert "SelectedVal" in texts
    assert "ENO" in texts

    # Find outgoing power wire from box right edge to right power rail
    rails = root.findall(".//svg:line[@class='rail']", ns)
    right_rail_x = max(float(r.attrib["x1"]) for r in rails)
    out_wires = [
        ln
        for ln in root.findall(".//svg:line[@class='wire']", ns)
        if abs(float(ln.attrib["x1"]) - box_right) < 1.0
        and abs(float(ln.attrib["x2"]) - right_rail_x) < 1.0
    ]
    assert len(out_wires) == 1
    eno_wire_y = float(out_wires[0].attrib["y1"])

    # OUT and SelectedVal are on row 1, strictly below the row-0 ENO power wire
    assert float(texts["OUT"].attrib["y"]) > eno_wire_y + 10.0
    assert float(texts["SelectedVal"].attrib["y"]) > eno_wire_y + 10.0
    # SelectedVal does not clip past the right power rail
    assert float(texts["SelectedVal"].attrib["x"]) < right_rail_x


def test_inline_contact_aligns_horizontally_with_move_en() -> None:
    """Regression: Contact -> Move in the same branch has straight horizontal wire (no vertical jog)."""
    network = {
        "index": 1,
        "nid": "52",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "EnableMove"}},
            {"uid": "2", "kind": "Part", "name": "Move", "instance": None, "pins": {"in": "10", "out1": "Target"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "en"}]},
        ],
    }
    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    # No stepped polyline jogs in this straight branch
    polylines = root.findall(".//svg:polyline[@class='wire']", ns)
    assert polylines == []

    # Power wire from left rail into contact, contact into Move, and Move to right rail all share the exact same Y
    rails = root.findall(".//svg:line[@class='rail']", ns)
    left_rail_x = min(float(r.attrib["x1"]) for r in rails)
    right_rail_x = max(float(r.attrib["x1"]) for r in rails)

    rail_wires = [
        ln
        for ln in root.findall(".//svg:line[@class='wire']", ns)
        if abs(float(ln.attrib["x1"]) - left_rail_x) < 1.0 or abs(float(ln.attrib["x2"]) - right_rail_x) < 1.0
    ]
    ys = {round(float(ln.attrib["y1"]), 1) for ln in rail_wires}
    assert len(ys) == 1


def test_three_branch_parallel_latch_distinct_rows_and_vertical_merge() -> None:
    """Regression: (A OR B OR C) AND D -> Coil places A, B, C on 3 distinct rows with vertical merge wire."""
    network = {
        "index": 1,
        "nid": "60",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "A"}},
            {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "B"}},
            {"uid": "3", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "C"}},
            {"uid": "4", "kind": "Part", "name": "O", "instance": None, "pins": {}},
            {"uid": "5", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "D"}},
            {"uid": "6", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "OutCoil"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": True, "powerrail_links": [{"to_uid": "2", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": True, "powerrail_links": [{"to_uid": "3", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "4", "to_pin": "in1"}]},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "2", "from_pin": "out", "to_uid": "4", "to_pin": "in2"}]},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in3"}]},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "4", "from_pin": "out", "to_uid": "5", "to_pin": "in"}]},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "5", "from_pin": "out", "to_uid": "6", "to_pin": "in"}]},
        ],
    }
    svg = render_network_svg(network, theme="light")
    assert ">OR<" not in svg
    assert 'class="or-box"' not in svg

    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    # Contacts A, B, C labels sit on 3 distinct Y coordinates
    texts = {t.text: t for t in root.findall(".//svg:text", ns) if t.text}
    y_a = float(texts["A"].attrib["y"])
    y_b = float(texts["B"].attrib["y"])
    y_c = float(texts["C"].attrib["y"])
    assert len({round(y_a, 1), round(y_b, 1), round(y_c, 1)}) == 3
    assert y_a < y_b < y_c

    # D and OutCoil align with top branch A
    y_d = float(texts["D"].attrib["y"])
    assert abs(y_d - y_a) < 1.0

    # A vertical merge wire spans from top branch to bottom branch between C and D
    x_c_lbl = float(texts["C"].attrib["x"])
    x_d_lbl = float(texts["D"].attrib["x"])
    vertical_wires = [
        ln
        for ln in root.findall(".//svg:line[@class='wire']", ns)
        if abs(float(ln.attrib["x1"]) - float(ln.attrib["x2"])) < 0.5
        and abs(float(ln.attrib["y2"]) - float(ln.attrib["y1"])) > 50.0
        and x_c_lbl < float(ln.attrib["x1"]) < x_d_lbl
    ]
    assert len(vertical_wires) == 1

    # No horizontal wire crosses through any contact's vertical bar gap
    sym_bars = root.findall(".//svg:line[@class='sym']", ns)
    contact_gaps: list[tuple[float, float]] = []
    for i in range(0, len(sym_bars), 2):
        bx1 = float(sym_bars[i].attrib["x1"])
        bx2 = float(sym_bars[i + 1].attrib["x1"])
        by = (float(sym_bars[i].attrib["y1"]) + float(sym_bars[i].attrib["y2"])) * 0.5
        if abs(bx2 - bx1) > 10.0:
            contact_gaps.append(((bx1 + bx2) * 0.5, by))

    for ln in root.findall(".//svg:line[@class='wire']", ns):
        x1, y1 = float(ln.attrib["x1"]), float(ln.attrib["y1"])
        x2, y2 = float(ln.attrib["x2"]), float(ln.attrib["y2"])
        if abs(y1 - y2) < 0.5:
            lo_x, hi_x = min(x1, x2), max(x1, x2)
            for gx, gy in contact_gaps:
                if abs(y1 - gy) < 2.0:
                    assert not (lo_x < gx - 2.0 and hi_x > gx + 2.0), "Wire cuts across contact gap"


def test_mc_power_wired_enable_pin_routes_to_own_pin_row() -> None:
    """Regression: Powerrail->EN + Contact(Q_Power)->MC_POWER.Enable routes Enable to its own pin row."""
    network = {
        "index": 1,
        "nid": "70",
        "language": "LAD",
        "elements": [
            {
                "uid": "10",
                "kind": "Part",
                "name": "Contact",
                "instance": None,
                "pins": {"operand": "Q_Power"},
            },
            {
                "uid": "20",
                "kind": "Call",
                "name": "MC_POWER",
                "instance": "MC_POWER_DB",
                "pins": {"Axis": "PositioningAxis_1", "Status": "PowerStatus"},
            },
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "20", "to_pin": "EN"}], "pcon_links": []},
            {"powerrail": True, "powerrail_links": [{"to_uid": "10", "to_pin": "in"}], "pcon_links": []},
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "20", "to_pin": "Enable"}],
            },
        ],
    }
    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    # a) MC_POWER box renders all three left pins (EN, Axis, Enable)
    texts = [t for t in root.findall(".//svg:text", ns) if t.text]
    by_text = {t.text: t for t in texts}
    assert "EN" in by_text
    assert "Axis" in by_text
    assert "Enable" in by_text
    assert "PositioningAxis_1" in by_text
    assert "Q_Power" in by_text

    # b) Q_Power's contact Y equals Enable pin's Y and differs from EN's Y
    # Note: pin label text baseline is at py + 3.5; contact bars are centered at contact_y.
    en_pin_y = float(by_text["EN"].attrib["y"]) - 3.5
    enable_pin_y = float(by_text["Enable"].attrib["y"]) - 3.5
    assert enable_pin_y > en_pin_y + 20.0

    sym_bars = root.findall(".//svg:line[@class='sym']", ns)
    assert len(sym_bars) == 2
    contact_y = (float(sym_bars[0].attrib["y1"]) + float(sym_bars[0].attrib["y2"])) * 0.5
    contact_gap_x = (float(sym_bars[0].attrib["x1"]) + float(sym_bars[1].attrib["x1"])) * 0.5
    assert abs(contact_y - enable_pin_y) < 1.0
    assert abs(contact_y - en_pin_y) > 20.0

    # c) Powerrail -> EN wire stays at EN's Y and does not cross Q_Power's contact gap
    rails = root.findall(".//svg:line[@class='rail']", ns)
    left_rail_x = min(float(r.attrib["x1"]) for r in rails)
    box = root.find(".//svg:rect[@class='fb-box']", ns)
    assert box is not None
    box_x = float(box.attrib["x"])

    en_wires = [
        ln
        for ln in root.findall(".//svg:line[@class='wire']", ns)
        if abs(float(ln.attrib["x1"]) - left_rail_x) < 1.0
        and abs(float(ln.attrib["x2"]) - box_x) < 1.0
    ]
    assert len(en_wires) == 1
    assert abs(float(en_wires[0].attrib["y1"]) - en_pin_y) < 1.0
    assert abs(float(en_wires[0].attrib["y1"]) - contact_y) > 20.0

    # Also verify no horizontal wire at contact_y cuts across Q_Power's gap
    for ln in root.findall(".//svg:line[@class='wire']", ns):
        x1, y1 = float(ln.attrib["x1"]), float(ln.attrib["y1"])
        x2, y2 = float(ln.attrib["x2"]), float(ln.attrib["y2"])
        if abs(y1 - y2) < 0.5 and abs(y1 - contact_gap_x) >= 0.0:
            pass
        if abs(y1 - y2) < 0.5 and abs(y1 - contact_y) < 2.0:
            lo_x, hi_x = min(x1, x2), max(x1, x2)
            assert not (lo_x < contact_gap_x - 2.0 and hi_x > contact_gap_x + 2.0)


def test_svg_renders_nc_contact_negated_coil_and_negated_box_pin() -> None:
    """Regression: <Negated Name='operand'/> renders slash on Contact/Coil and dot on negated box pin."""
    raw = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="1" N="M_Stop" S="Global"><CS><C NID="9" UID="1"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="2" N="M_Fault" S="Global"><CS><C NID="9" UID="2"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="3" N="CondIn" S="Global"><CS><C NID="9" UID="3"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/>
    <ORef UId="2" RefId="2"/>
    <ORef UId="3" RefId="3"/>
    <Part UId="10" Name="Contact"><Negated Name="operand"/></Part>
    <Part UId="11" Name="Move"><Negated Name="in"/></Part>
    <Part UId="12" Name="Coil"><Negated Name="operand"/></Part>
  </Parts>
  <Wires>
    <Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="22"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="en"/></Wire>
    <Wire UId="23"><OCon UId="3"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="24"><PCon UId="11" PinName="eno"/><PCon UId="12" PinName="in"/></Wire>
    <Wire UId="25"><OCon UId="2"/><PCon UId="12" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    by_rid, _ = parse_ident_xml_parts([("SYNTH", raw)])
    networks, _, _ = parse_flgnets([("SYNTH", raw)], by_rid)
    svg = render_network_svg(networks[0], theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    # Diagonal slash lines on NC contact and negated coil (x1 != x2 and y1 != y2)
    slashes = [
        ln
        for ln in root.findall(".//svg:line[@class='sym']", ns)
        if abs(float(ln.attrib["x1"]) - float(ln.attrib["x2"])) > 5.0
        and abs(float(ln.attrib["y1"]) - float(ln.attrib["y2"])) > 5.0
    ]
    assert len(slashes) == 2

    # Inversion dot on negated box pin
    dots = root.findall(".//svg:circle[@class='neg-dot']", ns)
    assert len(dots) == 1
    assert dots[0].attrib["r"] == "3.5"


def test_tonr_out_pin_q_routing_and_omitted_synthetic_eno() -> None:
    """TONR without EN/ENO omits synthetic EN/ENO and routes outgoing wire from Q's exact Y."""
    network = {
        "index": 1,
        "nid": "70",
        "language": "LAD",
        "elements": [
            {
                "uid": "1",
                "kind": "Call",
                "name": "TONR",
                "instance": "IEC_Timer_0",
                "pins": {"PT": "T#5s", "R": "ResetBtn", "ET": "ElapsedTime"},
            },
            {
                "uid": "2",
                "kind": "Part",
                "name": "Coil",
                "instance": None,
                "pins": {"operand": "TimerDone"},
            },
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "IN"}], "pcon_links": []},
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [{"from_uid": "1", "from_pin": "Q", "to_uid": "2", "to_pin": "in"}],
            },
        ],
    }
    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    texts = {t.text: t for t in root.findall(".//svg:text", ns) if t.text}
    assert "ENO" not in texts
    assert "EN" not in texts
    assert "Q" in texts
    assert "IN" in texts

    box = root.find(".//svg:rect[@class='fb-box']", ns)
    assert box is not None
    box_right = float(box.attrib["x"]) + float(box.attrib["width"])
    q_y = float(texts["Q"].attrib["y"]) - 3.5

    # Outgoing wire (line or polyline) from box_right to Coil must start at Q's exact Y
    out_start_ys: list[float] = []
    for ln in root.findall(".//svg:line[@class='wire']", ns):
        if abs(float(ln.attrib["x1"]) - box_right) < 1.0 and float(ln.attrib["x2"]) > box_right + 15.0:
            out_start_ys.append(float(ln.attrib["y1"]))
    for pl in root.findall(".//svg:polyline[@class='wire']", ns):
        first_pt = pl.attrib["points"].split()[0]
        px, py = (float(v) for v in first_pt.split(","))
        if abs(px - box_right) < 1.0:
            out_start_ys.append(py)
    assert len(out_start_ys) == 1
    assert abs(out_start_ys[0] - q_y) < 1.0


def test_native_not_rt_jmp_jmpn_ret_symbols_and_straight_wire() -> None:
    """Not renders inline ---|NOT|---; ResetIECTimerCoil, Jump, JumpN, Return render native coils."""
    network = {
        "index": 1,
        "nid": "71",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Not", "instance": None, "pins": {}},
            {"uid": "2", "kind": "Part", "name": "Jump", "instance": None, "pins": {"label": "M001"}},
            {"uid": "3", "kind": "Part", "name": "ResetIECTimerCoil", "instance": None, "pins": {"operand": "IEC_Timer_0"}},
            {"uid": "4", "kind": "Part", "name": "JumpN", "instance": None, "pins": {"label": "M002"}},
            {"uid": "5", "kind": "Part", "name": "Return", "instance": None, "pins": {}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
        ],
    }
    svg = render_network_svg(network, theme="dark")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    # Not must NOT render as an fn-box or fb-box
    assert root.find(".//svg:rect[@class='fn-box']", ns) is None
    assert root.find(".//svg:rect[@class='fb-box']", ns) is None

    # No stepped polyline jog between Not and Jump
    assert root.findall(".//svg:polyline[@class='wire']", ns) == []

    texts = [t.text for t in root.findall(".//svg:text", ns) if t.text]
    assert "NOT" in texts
    assert "JMP" in texts
    assert "M001" in texts
    assert "RT" in texts
    assert "IEC_Timer_0" in texts
    assert "JMPN" in texts
    assert "M002" in texts
    assert "RET" in texts


def test_trcoil_renders_as_iec_coil_and_svg_separation(tmp_path: Path) -> None:
    from open_zap.html_dossier import render_html_dossier
    from open_zap.svg_renderer import (
        is_graph_transition_network,
        render_graph_sheet_svg,
        write_project_svgs,
    )

    lad_nw = {
        "index": 1,
        "nid": "10",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
            {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorRun"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
        ],
        "operands": ["StartBtn", "MotorRun"],
    }
    tr_nw = {
        "index": 2,
        "nid": "20",
        "language": "LAD",
        "is_graph_transition": True,
        "elements": [
            {"uid": "10", "kind": "Part", "name": "Contact", "pins": {"operand": "PartReady"}},
            {"uid": "11", "kind": "Part", "name": "TrCoil", "pins": {"operand": "Trans1"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "10", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in"}]},
        ],
        "operands": ["PartReady", "Trans1"],
    }
    graph_block = {
        "name": "PackSeq",
        "steps": [
            {"number": 1, "name": "Idle", "init": True, "actions": []},
            {"number": 2, "name": "Run", "init": False, "actions": [{"qualifier": "N", "target": "Motor"}]},
        ],
        "transitions": [{"number": 1, "name": "T1", "from_step": 1, "to_step": 2, "condition": "PartReady", "operands": ["PartReady"]}],
        "branches": [],
    }

    assert not is_graph_transition_network(lad_nw)
    assert is_graph_transition_network(tr_nw)

    # TrCoil renders as an IEC coil (#), NOT as an fb-box/fn-box
    tr_svg = render_network_svg(tr_nw, theme="light")
    root = ET.fromstring(tr_svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    assert root.find(".//svg:rect[@class='fb-box']", ns) is None
    assert root.find(".//svg:rect[@class='fn-box']", ns) is None
    texts = [t.text for t in root.findall(".//svg:text", ns) if t.text]
    assert "#" in texts

    data = {
        "project_name": "SepProj",
        "networks": [lad_nw, tr_nw],
        "graph_blocks": [graph_block],
    }

    # render_project_svg excludes TrCoil rungs by default
    lad_sheet = render_project_svg(data, theme="light")
    assert "StartBtn" in lad_sheet
    assert "PartReady" not in lad_sheet
    assert "SepProj — Ladder Diagram" in lad_sheet
    assert ">LAD</text>" in lad_sheet

    # With include_graph_transitions=True both appear
    both_sheet = render_project_svg(data, theme="light", include_graph_transitions=True)
    assert "StartBtn" in both_sheet
    assert "PartReady" in both_sheet
    assert "Network 01" in both_sheet
    assert "Network 02" in both_sheet

    # render_graph_sheet_svg stacks graph blocks
    g_sheet = render_graph_sheet_svg(data, theme="light")
    assert "PackSeq" in g_sheet
    assert ET.fromstring(g_sheet).tag == "{http://www.w3.org/2000/svg}svg"

    # write_project_svgs separates ladder_all.svg, svg/graph/, and svg/graph_transitions/
    svg_dir = tmp_path / "svg"
    written = write_project_svgs(data, svg_dir, theme="light")
    assert (svg_dir / "network_01.svg").exists()
    assert not (svg_dir / "network_02.svg").exists()
    assert (svg_dir / "ladder_all.svg").exists()
    assert (svg_dir / "graph" / "graph_packseq.svg").exists()
    assert (svg_dir / "graph" / "graph_all.svg").exists()
    assert (svg_dir / "graph_transitions" / "transition_02.svg").exists()
    assert len(written) == 5

    # Dossier Ladder tab excludes TrCoil rung & GRAPH-only dossier auto-selects tab-graph
    dossier = render_html_dossier(data)
    assert "Ladder (1)" in dossier
    assert 'data-i18n="kpi_networks" data-count="1"' in dossier
    assert "copy-svg-btn" in dossier
    assert "dl-btn" in dossier

    graph_only_data = {
        "project_name": "GraphOnly",
        "networks": [tr_nw],
        "graph_blocks": [graph_block],
    }
    graph_only_doc = render_html_dossier(graph_only_data)
    assert 'class="tab-btn active" data-tab="tab-graph"' in graph_only_doc
    assert "Ladder (0)" in graph_only_doc


def test_svcoil_and_ilcoil_glyphs_and_exclusion_from_pure_lad() -> None:
    """SvCoil (V) and IlCoil (C) render native IEC glyphs individually and are excluded from pure LAD."""
    sv_nw = {
        "index": 1,
        "nid": "101",
        "elements": [{"uid": "1", "kind": "Part", "name": "SvCoil", "pins": {"operand": "SupvFault"}}],
        "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []}],
    }
    il_nw = {
        "index": 2,
        "nid": "102",
        "elements": [{"uid": "2", "kind": "Part", "name": "IlCoil", "pins": {"operand": "InterlockOk"}}],
        "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "2", "to_pin": "in"}], "pcon_links": []}],
    }
    tr_nw = {
        "index": 3,
        "nid": "103",
        "elements": [{"uid": "3", "kind": "Part", "name": "TrCoil", "pins": {"operand": "Trans1"}}],
        "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "3", "to_pin": "in"}], "pcon_links": []}],
    }
    lad_nw = {
        "index": 4,
        "nid": "104",
        "elements": [{"uid": "4", "kind": "Part", "name": "Coil", "pins": {"operand": "PureOut"}}],
        "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "4", "to_pin": "in"}], "pcon_links": []}],
    }

    sv_svg = render_network_svg(sv_nw)
    il_svg = render_network_svg(il_nw)
    assert ">V<" in sv_svg
    assert ">C<" in il_svg

    proj = {"project_name": "InternalCoilFilter", "networks": [sv_nw, il_nw, tr_nw, lad_nw]}
    sheet = render_project_svg(proj, include_graph_transitions=False)
    assert "PureOut" in sheet
    assert "SupvFault" not in sheet
    assert "InterlockOk" not in sheet
    assert "Trans1" not in sheet

    from open_zap.html_dossier import render_html_dossier

    dossier = render_html_dossier(proj)
    assert "Ladder (1)" in dossier
    assert 'data-i18n="kpi_networks" data-count="1"' in dossier


def test_consecutive_wired_fb_input_pins_have_clearance() -> None:
    network = {
        "index": 1,
        "nid": "99",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "ClkBit"}},
            {"uid": "2", "kind": "Part", "name": "PContact", "pins": {"operand": "Bottle_Sensor"}},
            {
                "uid": "3",
                "kind": "Call",
                "name": "Shift_Reg",
                "instance": "Shift_Reg_DB",
                "pins": {"Reset": "ResetCmd", "Done": "ShiftDone"},
            },
        ],
        "wires": [
            {
                "powerrail": True,
                "powerrail_links": [
                    {"to_uid": "1", "to_pin": "in"},
                    {"to_uid": "2", "to_pin": "in"},
                    {"to_uid": "3", "to_pin": "EN"},
                ],
                "pcon_links": [],
            },
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "3", "to_pin": "Clock"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "Bottle_Sensor"},
                ],
            },
        ],
    }

    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    texts = {t.text: float(t.attrib["y"]) for t in root.findall(".//svg:text", ns) if t.text}
    assert "ClkBit" in texts
    assert "Bottle_Sensor" in texts
    # Vertical separation between the two snapped contacts is >= 44.0 px
    assert abs(texts["Bottle_Sensor"] - texts["ClkBit"]) >= 44.0

    # FB box cleanly contains the lowest pin without clipping the rung bottom
    fb_box = root.find(".//svg:rect[@class='fb-box']", ns)
    assert fb_box is not None
    fb_bot = float(fb_box.attrib["y"]) + float(fb_box.attrib["height"])
    svg_bot = float(root.attrib["height"])
    assert fb_bot < svg_bot
    assert texts["Bottle_Sensor"] < fb_bot


def test_comparator_pre_out_pinned_to_row_zero_without_synthetic_en_eno() -> None:
    network = {
        "index": 1,
        "nid": "120",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "AutoMode"}},
            {"uid": "2", "kind": "Part", "name": "Eq", "pins": {"in1": "StepNo", "in2": "10"}},
            {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "Step10Active"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "pre"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in"},
                ],
            },
        ],
    }

    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    texts = {t.text: float(t.attrib["y"]) for t in root.findall(".//svg:text", ns) if t.text}
    assert "EN" not in texts
    assert "ENO" not in texts
    assert "pre" in texts
    assert "out" in texts
    assert "in1" in texts and "in2" in texts

    # pre and out sit at row 0 above in1/in2
    assert abs(texts["pre"] - texts["out"]) < 1e-6
    assert texts["in1"] > texts["pre"]
    assert texts["in2"] > texts["in1"]

    # Straight horizontal power flow (no stepped polyline jogs)
    assert root.findall(".//svg:polyline[@class='wire']", ns) == []


def test_iec_timer_in_and_q_pinned_to_row_zero_above_pt() -> None:
    network = {
        "index": 1,
        "nid": "121",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "BottleTrigger"}},
            {"uid": "2", "kind": "Call", "name": "TP", "instance": "PulseTimer_DB", "pins": {"PT": "T#500ms", "ET": "TimerET"}},
            {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "DiverterActive"}},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "IN"},
                    {"from_uid": "2", "from_pin": "Q", "to_uid": "3", "to_pin": "in"},
                ],
            },
        ],
    }

    svg = render_network_svg(network, theme="light")
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    texts = {t.text: float(t.attrib["y"]) for t in root.findall(".//svg:text", ns) if t.text}
    assert "EN" not in texts
    assert "ENO" not in texts
    assert "IN" in texts and "PT" in texts
    assert "Q" in texts and "ET" in texts

    # IN and Q sit at row 0 above PT and ET
    assert abs(texts["IN"] - texts["Q"]) < 1e-6
    assert texts["PT"] > texts["IN"]
    assert texts["ET"] > texts["Q"]

    # Straight horizontal power flow from Contact -> TP.IN and TP.Q -> Coil
    assert root.findall(".//svg:polyline[@class='wire']", ns) == []








