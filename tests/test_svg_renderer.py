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
    assert ">OR<" in svg
    # Light theme background
    assert "#f8fafc" in svg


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
    assert "#0b1120" in svg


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
