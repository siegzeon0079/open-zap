"""Tests for clean-room TIA Portal GRAPH (SFC) reconstruction, CLI, and HTML dossier."""

from __future__ import annotations

import json
import zlib
from pathlib import Path

from open_zap.cli import main as cli_main
from open_zap.extractor import (
    parse_flgnets,
    parse_ident_xml_parts,
)
from open_zap.graph import (
    extract_graph_sequences_from_sources,
    parse_graph_structure_xml,
)
from open_zap.html_dossier import render_html_dossier
from open_zap.simaticml import load_simaticml_project


def _pack_plf_page(payload: bytes) -> bytes:
    comp = zlib.compress(payload)
    # Use 0x78 0x5E zlib header (standard level 6 or custom; reconstruct_plf_blobs scans for 78 5E)
    # Force wbits=15 level=1 or rewrite header if needed; actually zlib.compress(..., level=1) uses 78 01,
    # level=6 uses 78 9C. Let's encode LEB128 length + zlib stream starting with 78 5E if needed,
    # or test directly with extract_graph_sequences_from_sources + SimaticML + CLI on SimaticML.
    n = len(comp)
    leb = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            leb.append(b | 0x80)
        else:
            leb.append(b)
            break
    return bytes(leb) + comp


def test_parse_bom_and_nul_padded_graph_structure_with_ident_and_trcoil() -> None:
    ident_xml = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<IdentXmlPart xmlns="http://schemas.siemens.com/Simatic/ES/14/IdentManager/IdentXmlPart.xsd">'
        b'<InterfaceAccess><ID N="" S="Local" RID="1" IS="1">'
        b'<CS><C NID="2" UID="100001" AK="Definition" XH="1" /></CS></ID>'
        b'<OD S="384"><TD TDF="OST" T="Block_UDT:34078858:G7_StepPlus_V6" /></OD>'
        b'<SSD S="S" AO="0" RO="1" MID="1"><AOS><AO N="InitStep" RIDI="" BO="0" BS="384" /></AOS></SSD>'
        b"</InterfaceAccess>"
        b'<InterfaceAccess><ID N="" S="Local" RID="11" IS="1">'
        b'<CS><C NID="2" UID="100002" AK="Definition" XH="1" /></CS></ID>'
        b'<SSD S="S" AO="0" RO="1" MID="2"><AOS><AO N="MoveRight" RIDI="" BO="0" BS="384" /></AOS></SSD>'
        b"</InterfaceAccess>"
        b'<InterfaceAccess><ID N="" S="Local" RID="2" IS="1">'
        b'<CS><C NID="2" UID="200001" AK="Definition" XH="1" /></CS></ID>'
        b'<SSD S="S" AO="0" RO="1" MID="3"><AOS><AO N="StartCond" RIDI="" BO="0" BS="160" /></AOS></SSD>'
        b"</InterfaceAccess>"
        b'<InterfaceAccess><ID N="StartBtn" S="Global" RID="85" IS="1"><CS><C NID="2" UID="33" /></CS></ID></InterfaceAccess>'
        b'<InterfaceAccess><ID N="EStop" S="Global" RID="86" IS="1"><CS><C NID="2" UID="35" /></CS></ID></InterfaceAccess>'
        b"</IdentXmlPart>"
    )
    flgnet_xml = (
        b'<FlgNet xmlns="http://www.siemens.com/automation/2015/FunctionLadderDiagram" '
        b'Version="14.0.0.2" Lang="LAD_CLASSIC" Routed="true" RefId="2" UId="2">'
        b"<Parts>"
        b'<Part UId="32" Gate="Contact" />'
        b'<Part UId="34" Gate="Contact"><Negated Name="operand" /></Part>'
        b'<Part UId="21" Gate="TrCoil" />'
        b'<ORef UId="33" RefId="85" />'
        b'<ORef UId="35" RefId="86" />'
        b"</Parts>"
        b"<Wires>"
        b'<Wire UId="22"><Powerrail /><PCon UId="32" PinName="in" /></Wire>'
        b'<Wire UId="31"><OCon UId="33" /><PCon UId="32" PinName="operand" /></Wire>'
        b'<Wire UId="36"><PCon UId="32" PinName="out" /><PCon UId="34" PinName="in" /></Wire>'
        b'<Wire UId="37"><OCon UId="35" /><PCon UId="34" PinName="operand" /></Wire>'
        b'<Wire UId="38"><PCon UId="34" PinName="out" /><PCon UId="21" PinName="in" /></Wire>'
        b"</Wires>"
        b"</FlgNet>"
    )
    gs_xml = (
        "\ufeff"
        '<GraphStructure Version="11.0.0.0" AddInfoNetId="7">'
        "<Sequence>"
        "<Steps>"
        '<Step UId="100001" RefId="1" Init="true" />'
        '<Step UId="100002" RefId="11" />'
        '<Step UId="100003" RefId="13" />'
        "</Steps>"
        "<Transitions>"
        '<Transition UId="200001" RefId="2" />'
        '<Transition UId="200002" RefId="12" />'
        "</Transitions>"
        "<Branches>"
        '<Branch No="1" Type="AltBegin" Cardinality="2" />'
        '<Branch No="2" Type="SimBegin" Cardinality="2" />'
        "</Branches>"
        "<Structure>"
        '<Connection><StepRef No="1" /><TransitionRef No="1" /></Connection>'
        '<Connection><TransitionRef No="1" /><StepRef No="2" /></Connection>'
        '<Connection><StepRef No="2" /><BranchRef No="1" In="1" /></Connection>'
        '<Connection><BranchRef No="1" Out="1" /><TransitionRef No="2" /></Connection>'
        '<Connection><TransitionRef No="2" /><StepRef No="1" LinkType="Jump" /></Connection>'
        "</Structure>"
        "</Sequence>"
        "</GraphStructure>"
    ).encode("utf-8") + b"\x00" * 64 + b"\xde\xad\xbe\xef"

    sources = [
        ("BLOB@0x1000", flgnet_xml),
        ("BLOB@0x2000", gs_xml),
        ("BLOB@0x3000", ident_xml),
    ]
    by_rid, _ = parse_ident_xml_parts(sources)
    networks, _, _ = parse_flgnets(sources, by_rid)
    seqs = extract_graph_sequences_from_sources(sources, by_rid=by_rid, networks=networks)

    assert len(seqs) == 1
    seq = seqs[0]
    assert [s.name for s in seq.steps] == ["InitStep", "MoveRight", "S3"]
    assert seq.steps[0].init is True
    assert seq.transitions[0].name == "StartCond"
    assert seq.transitions[0].condition == "StartBtn AND NOT EStop"
    assert seq.transitions[0].operands == ["StartBtn", "EStop"]
    assert [b.branch_type for b in seq.branches] == ["AltBegin", "SimBegin"]
    assert any(c.link_type == "Jump" for c in seq.connections)

    d = seq.to_dict()
    assert d["step_count"] == 3
    assert d["transition_count"] == 2
    assert d["branch_count"] == 2
    assert d["jump_count"] == 1
    assert d["linked_conditions"] == 1

    md = seq.to_markdown()
    assert "flowchart TD" in md
    assert "StartBtn AND NOT EStop" in md
    assert "-.->|Jump|" in md

    svg = seq.to_svg()
    assert "<svg " in svg
    assert "InitStep" in svg
    assert "oz-g-step-init" in svg
    assert "oz-g-rail-sim" in svg
    assert "oz-g-jump" in svg


def test_simaticml_graph_xml_and_cli_and_dossier(tmp_path: Path, capsys) -> None:
    xml_text = """<?xml version="1.0" encoding="utf-8"?>
<Document>
  <Engineering version="V18" />
  <SW.Blocks.FB ID="0">
    <AttributeList>
      <Name>Packer_Seq</Name>
      <ProgrammingLanguage>GRAPH</ProgrammingLanguage>
    </AttributeList>
    <ObjectList>
      <SW.Blocks.CompileUnit ID="1" CompositionName="CompileUnits">
        <AttributeList>
          <NetworkSource>
            <Graph>
              <Sequence>
                <Steps>
                  <Step Number="1" Name="Idle" Init="true">
                    <Actions>
                      <Action Qualifier="N" Target="ReadyLamp" />
                    </Actions>
                  </Step>
                  <Step Number="2" Name="Clamp">
                    <Actions>
                      <Action Qualifier="S" Target="ClampValve" />
                    </Actions>
                  </Step>
                </Steps>
                <Transitions>
                  <Transition Number="1" Name="PartPresent">
                    <FlgNet>
                      <Parts>
                        <Access Scope="GlobalVariable" UId="10">
                          <Symbol><Component Name="PhotoEye" /></Symbol>
                        </Access>
                        <Part Name="Contact" UId="11" />
                        <Part Name="TrCoil" UId="12" />
                      </Parts>
                      <Wires>
                        <Wire UId="20"><Powerrail /><NameCon UId="11" Name="in" /></Wire>
                        <Wire UId="21"><IdentCon UId="10" /><NameCon UId="11" Name="operand" /></Wire>
                        <Wire UId="22"><NameCon UId="11" Name="out" /><NameCon UId="12" Name="in" /></Wire>
                      </Wires>
                    </FlgNet>
                  </Transition>
                  <Transition Number="2" Name="Done">
                    <FlgNet>
                      <Parts>
                        <Access Scope="GlobalVariable" UId="30">
                          <Symbol><Component Name="ClampDone" /></Symbol>
                        </Access>
                        <Part Name="Contact" UId="31" />
                        <Part Name="TrCoil" UId="32" />
                      </Parts>
                      <Wires>
                        <Wire UId="40"><Powerrail /><NameCon UId="31" Name="in" /></Wire>
                        <Wire UId="41"><IdentCon UId="30" /><NameCon UId="31" Name="operand" /></Wire>
                        <Wire UId="42"><NameCon UId="31" Name="out" /><NameCon UId="32" Name="in" /></Wire>
                      </Wires>
                    </FlgNet>
                  </Transition>
                </Transitions>
                <Branches />
                <Connections>
                  <Connection><StepRef Number="1" /><TransitionRef Number="1" /></Connection>
                  <Connection><TransitionRef Number="1" /><StepRef Number="2" /></Connection>
                  <Connection><StepRef Number="2" /><TransitionRef Number="2" /></Connection>
                  <Connection><TransitionRef Number="2" /><StepRef Number="1" LinkType="Jump" /></Connection>
                </Connections>
              </Sequence>
            </Graph>
          </NetworkSource>
        </AttributeList>
      </SW.Blocks.CompileUnit>
    </ObjectList>
  </SW.Blocks.FB>
</Document>
"""
    xml_path = tmp_path / "Packer_Seq.xml"
    xml_path.write_text(xml_text, encoding="utf-8")

    proj = load_simaticml_project(xml_path)
    assert len(proj["graph_blocks"]) == 1
    gb = proj["graph_blocks"][0]
    assert gb["name"] == "Packer_Seq"
    assert gb["step_count"] == 2
    assert gb["steps"][0]["actions"][0]["target"] == "ReadyLamp"
    assert gb["transitions"][0]["condition"] == "PhotoEye"

    # CLI graph --format json / svg / md
    assert cli_main(["graph", str(xml_path), "--format", "json"]) == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json[0]["name"] == "Packer_Seq"

    svg_out = tmp_path / "packer.svg"
    assert cli_main(["graph", str(xml_path), "--format", "svg", "-o", str(svg_out)]) == 0
    assert "<svg " in svg_out.read_text(encoding="utf-8")

    # HTML dossier includes GRAPH SFC tab and SVG
    html_str = render_html_dossier(proj, theme="dark", lang="es")
    assert 'data-tab="tab-graph"' in html_str
    assert "Secuencias GRAPH" in html_str
    assert "ReadyLamp" in html_str
    assert "PhotoEye" in html_str


def test_plcopen_sfc_export_for_graph_blocks() -> None:
    import xml.etree.ElementTree as ET

    from open_zap.plcopen import export_plcopen_xml

    project = {
        "project_name": "SfcExportDemo",
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [
            {
                "name": "PackSeq_FB",
                "block_id": "FB1",
                "steps": [
                    {
                        "number": 1,
                        "name": "Idle",
                        "init": True,
                        "actions": [{"qualifier": "N", "target": "ReadyLamp", "event": "", "raw": ""}],
                    },
                    {"number": 2, "name": "RunA", "init": False, "actions": []},
                    {"number": 3, "name": "RunB", "init": False, "actions": []},
                ],
                "transitions": [
                    {"number": 1, "name": "T1", "condition": "Start AND Ok", "operands": ["Start", "Ok"]},
                    {"number": 2, "name": "T2", "condition": "ModeB", "operands": ["ModeB"]},
                    {"number": 3, "name": "T3", "condition": "Done", "operands": ["Done"]},
                ],
                "branches": [
                    {"number": 1, "type": "AltBegin", "cardinality": 2},
                    {"number": 2, "type": "SimBegin", "cardinality": 2},
                ],
                "connections": [
                    {"from_kind": "Step", "from_no": 1, "to_kind": "Branch", "to_no": 1, "link_type": ""},
                    {"from_kind": "Branch", "from_no": 1, "to_kind": "Transition", "to_no": 1, "link_type": ""},
                    {"from_kind": "Branch", "from_no": 1, "to_kind": "Transition", "to_no": 2, "link_type": ""},
                    {"from_kind": "Transition", "from_no": 1, "to_kind": "Step", "to_no": 2, "link_type": ""},
                    {"from_kind": "Transition", "from_no": 2, "to_kind": "Step", "to_no": 3, "link_type": ""},
                    {"from_kind": "Step", "from_no": 2, "to_kind": "Transition", "to_no": 3, "link_type": ""},
                    {"from_kind": "Transition", "from_no": 3, "to_kind": "Step", "to_no": 1, "link_type": "Jump"},
                ],
            }
        ],
    }

    xml_text = export_plcopen_xml(project, product_version="0.5.0")
    root = ET.fromstring(xml_text)

    def local(t: str) -> str:
        return t.split("}")[-1] if "}" in t else t

    tags = [local(el.tag) for el in root.iter()]
    assert "SFC" in tags
    assert "step" in tags
    assert "actionBlock" in tags
    assert "transition" in tags
    assert "selectionDivergence" in tags
    assert "simultaneousDivergence" in tags
    assert "jumpStep" in tags

    sfc_pou = next(
        el for el in root.iter()
        if local(el.tag) == "pou" and el.attrib.get("name") == "PackSeq_FB"
    )
    assert sfc_pou.attrib.get("pouType") == "functionBlock"

    jump_el = next(el for el in sfc_pou.iter() if local(el.tag) == "jumpStep")
    assert jump_el.attrib.get("targetName") == "Idle"
    assert "Start AND Ok" in xml_text
    assert "ReadyLamp" in xml_text


def test_graph_item_number_from_uid_offset_and_connected_svg() -> None:
    """TIA GraphStructure Step/Transition without Number derive IDs from UId (100000 / 200000 base)."""
    from open_zap.graph import parse_graph_structure_xml

    raw_xml = """<GraphStructure>
  <Sequence>
    <Steps>
      <Step UId="100036" RefId="1" Init="true" />
      <Step UId="100027" RefId="2" />
    </Steps>
    <Transitions>
      <Transition UId="200039" RefId="3" />
    </Transitions>
    <Branches />
    <Structure>
      <Connection><Step No="36" Out="S" /><Transition No="39" In="T" /></Connection>
      <Connection><Transition No="39" Out="T" /><Step No="27" In="S" /></Connection>
    </Structure>
  </Sequence>
</GraphStructure>"""
    seq = parse_graph_structure_xml(raw_xml, name="UidOffsetSeq")
    assert seq is not None
    assert [s.number for s in seq.steps] == [36, 27]
    assert [t.number for t in seq.transitions] == [39]

    svg = seq.to_svg()
    assert svg.count('class="oz-g-step"') + svg.count('class="oz-g-step-init"') == 2
    assert "S36" in svg
    assert "S27" in svg
    assert "T39" in svg


def test_graph_svg_emits_explicit_numeric_width_and_height() -> None:
    import xml.etree.ElementTree as ET

    raw_xml = """<GraphStructure>
  <Sequence>
    <Steps>
      <Step Number="1" Init="true" />
      <Step Number="2" />
    </Steps>
    <Transitions>
      <Transition Number="1" />
    </Transitions>
    <Branches />
    <Structure>
      <Connection><Step No="1" Out="S" /><Transition No="1" In="T" /></Connection>
      <Connection><Transition No="1" Out="T" /><Step No="2" In="S" /></Connection>
    </Structure>
  </Sequence>
</GraphStructure>"""
    seq = parse_graph_structure_xml(raw_xml, name="NumericSizeSeq")
    assert seq is not None
    svg = seq.to_svg()
    assert 'width="100%"' not in svg
    root = ET.fromstring(svg)
    vb_parts = root.attrib["viewBox"].split()
    assert len(vb_parts) == 4
    assert root.attrib["width"].isdigit()
    assert root.attrib["height"].isdigit()
    assert root.attrib["width"] == vb_parts[2]
    assert root.attrib["height"] == vb_parts[3]


def test_unconditional_powerrail_trcoil_resolves_to_true() -> None:
    from open_zap.graph import synthesize_flgnet_condition

    nw = {
        "index": 1,
        "language": "LAD",
        "elements": [{"uid": "10", "kind": "Part", "name": "TrCoil", "pins": {"operand": "Trans1"}}],
        "wires": [{"powerrail": True, "pcon_links": []}],
    }
    expr, _ops = synthesize_flgnet_condition(nw)
    assert expr == "TRUE"


def test_graph_svg_css_variables_match_dossier_tokens() -> None:
    raw_xml = """<GraphStructure>
  <Sequence>
    <Steps><Step Number="1" Init="true" /></Steps>
    <Transitions><Transition Number="1" /></Transitions>
    <Branches />
    <Structure>
      <Connection><Step No="1" Out="S" /><Transition No="1" In="T" /></Connection>
    </Structure>
  </Sequence>
</GraphStructure>"""
    seq = parse_graph_structure_xml(raw_xml, name="ThemeTokenSeq")
    assert seq is not None
    svg = seq.to_svg()

    for token in ("--svg-bg", "--svg-box", "--svg-box-stroke", "--svg-wire", "--svg-pin-lbl"):
        assert token in svg
    assert "#2563EB" in svg
    for stale in ("--bg-panel", "--bg-card", "--border-strong", "--border-subtle", "#d97706"):
        assert stale not in svg


def test_graph_jump_edge_routes_below_transition_label() -> None:
    import re
    import xml.etree.ElementTree as ET

    raw_xml = """<GraphStructure>
  <Sequence>
    <Steps>
      <Step Number="1" Name="Idle" Init="true" />
      <Step Number="2" Name="Run" />
    </Steps>
    <Transitions>
      <Transition Number="1" Name="Start" />
      <Transition Number="6" Name="CycleClear" />
    </Transitions>
    <Branches />
    <Structure>
      <Connection><Step No="1" Out="S" /><Transition No="1" In="T" /></Connection>
      <Connection><Transition No="1" Out="T" /><Step No="2" In="S" /></Connection>
      <Connection><Step No="2" Out="S" /><Transition No="6" In="T" /></Connection>
      <Connection><Transition No="6" Out="T" /><Step No="1" In="S" LinkType="Jump" /></Connection>
    </Structure>
  </Sequence>
</GraphStructure>"""
    seq = parse_graph_structure_xml(raw_xml, name="JumpRouteSeq")
    assert seq is not None
    svg = seq.to_svg()
    root = ET.fromstring(svg)
    svg_h = float(root.attrib["height"])

    # Locate T6 transition label y and jump path d
    t6_lbl = next(
        el for el in root.iter()
        if el.tag.endswith("}text") and el.attrib.get("class") == "oz-g-trans-lbl" and "T6" in (el.text or "")
    )
    lbl_y = float(t6_lbl.attrib["y"])  # y1 + 4

    jump_path = next(
        el for el in root.iter()
        if el.tag.endswith("}path") and el.attrib.get("class") == "oz-g-jump"
    )
    coords = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", jump_path.attrib["d"])]
    # M x1, (y1+4) L x1, (y1+20) L rail_x, (y1+20) L rail_x, y2 L (x2+80), y2
    assert len(coords) == 10
    start_x, start_y, drop_x, drop_y, _rail_x, horiz_y = coords[:6]
    assert abs(start_x - drop_x) < 1e-6
    assert abs(start_y - lbl_y) < 1e-6
    assert abs(drop_y - horiz_y) < 1e-6
    assert drop_y >= lbl_y + 15.0
    assert drop_y < svg_h


def test_graph_structure_metadata_and_add_infos_roundtrip() -> None:
    from open_zap.graph import graph_sequence_from_dict, parse_graph_add_infos_xml

    gs_xml = (
        '\ufeff<GraphStructure Version="11.0.0.0" AddInfoNetId="7">'
        "<Sequence>"
        "<Steps>"
        '<Step UId="100001" RefId="1" Init="true" />'
        "</Steps>"
        "<Transitions>"
        '<Transition UId="200001" RefId="2" />'
        "</Transitions>"
        "<Branches />"
        "<Structure />"
        "</Sequence>"
        "</GraphStructure>"
    ).encode("utf-8") + b"\x00" * 16

    add_infos_xml = (
        '\ufeff<AddInfos Version="11.0.0.0">'
        "<ExternalJumps />"
        "<AdditionalTexts />"
        '<ExtensionBlock RefId="55" UId="9001" />'
        "<Alarming>"
        "<CategoryProperties>"
        '<Category Index="0">'
        '<EnablerOperand RefId="77" UId="9002" />'
        "<DisplayClass>1</DisplayClass>"
        "</Category>"
        "</CategoryProperties>"
        "<InterlockCategory>2</InterlockCategory>"
        "<InterlockSubcategory1>3</InterlockSubcategory1>"
        "<SupervisionCategory>4</SupervisionCategory>"
        "<SupervisionSubcategory2>5</SupervisionSubcategory2>"
        "<WarningCategory>6</WarningCategory>"
        "</Alarming>"
        "</AddInfos>"
    ).encode("utf-8") + b"\x00" * 16

    parsed_ai = parse_graph_add_infos_xml(add_infos_xml)
    assert parsed_ai["version"] == "11.0.0.0"
    assert parsed_ai["extension_block_ref"] == "55"
    assert parsed_ai["extension_block_uid"] == "9001"
    assert parsed_ai["has_external_jumps"] is False
    assert parsed_ai["has_additional_texts"] is False
    assert parsed_ai["alarming"]["categories"] == [
        {
            "index": "0",
            "enabler_ref_id": "77",
            "enabler_uid": "9002",
            "display_class": "1",
        }
    ]
    assert parsed_ai["alarming"]["interlock"] == {"category": "2", "subcategory1": "3"}
    assert parsed_ai["alarming"]["supervision"] == {"category": "4", "subcategory2": "5"}
    assert parsed_ai["alarming"]["warning"] == {"category": "6"}

    seqs = extract_graph_sequences_from_sources(
        [("BLOB@0x1000", gs_xml), ("BLOB@0x1100", add_infos_xml)]
    )
    assert len(seqs) == 1
    seq = seqs[0]
    assert seq.version == "11.0.0.0"
    assert seq.add_info_net_id == "7"
    assert seq.add_infos == parsed_ai

    d = seq.to_dict()
    assert d["version"] == "11.0.0.0"
    assert d["add_info_net_id"] == "7"
    assert d["add_infos"] == parsed_ai
    assert "ident_source" not in d

    restored = graph_sequence_from_dict(d)
    assert restored.version == "11.0.0.0"
    assert restored.add_info_net_id == "7"
    assert restored.add_infos == parsed_ai
    assert restored.ident_source == ""


def test_graph_structure_omitted_metadata_backwards_compatible() -> None:
    from open_zap.graph import graph_sequence_from_dict, parse_graph_add_infos_xml

    gs_xml = (
        "<GraphStructure>"
        "<Sequence>"
        '<Steps><Step Number="1" Name="Idle" Init="true" /></Steps>'
        "<Transitions /><Branches /><Structure />"
        "</Sequence>"
        "</GraphStructure>"
    )
    seq = parse_graph_structure_xml(gs_xml, name="MinimalSeq")
    assert seq is not None
    assert seq.version == ""
    assert seq.add_info_net_id == ""
    assert seq.ident_source == ""
    assert seq.add_infos is None

    d = seq.to_dict()
    for key in ("version", "add_info_net_id", "ident_source", "add_infos"):
        assert key not in d

    restored = graph_sequence_from_dict(d)
    assert restored.version == ""
    assert restored.add_info_net_id == ""
    assert restored.ident_source == ""
    assert restored.add_infos is None

    assert parse_graph_add_infos_xml("<NotAddInfos />") == {}
    assert parse_graph_add_infos_xml("<AddInfos><Broken") == {}

