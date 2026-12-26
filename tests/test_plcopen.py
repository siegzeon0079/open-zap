"""Synthetic tests for wire topology extraction and PLCopen TC6 XML 2.01 export."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from open_zap.cli import main as cli_main
from open_zap.extractor import parse_flgnets, parse_ident_xml_parts
from open_zap.plcopen import TC6_NS, export_plcopen_xml

NS = {"tc6": TC6_NS}


def _build_synthetic_plf_bytes() -> bytes:
    """Create synthetic <IdentXmlPart> + <FlgNet> XML covering contacts, coils, negation, and an FB call."""
    ident_xml = b"""
<IdentXmlPart>
  <GlobalAccess>
    <ID RID="101" N="StartBtn" S="Global"><CS><C NID="1" UID="10"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <GlobalAccess>
    <ID RID="102" N="StopBtn" S="Global"><CS><C NID="1" UID="11"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <SimpleAccess>
    <ID RID="103" N="EdgeTrig" S="Local"><CS><C NID="1" UID="12"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <SimpleAccess>
    <ID RID="104" N="MotorRun" S="Local"><CS><C NID="1" UID="13"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <SimpleAccess>
    <ID RID="105" N="LatchSet" S="Local"><CS><C NID="1" UID="14"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <SimpleAccess>
    <ID RID="106" N="LatchRst" S="Local"><CS><C NID="1" UID="15"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </SimpleAccess>
  <FBBlock>
    <ID RID="200" N="MC_POWER" S="Global"><CS><C NID="2" UID="30"/></CS></ID>
  </FBBlock>
  <GlobalAccess>
    <ID RID="201" N="InstPower_DB" S="Global"><CS><C NID="2" UID="31"/></CS></ID>
    <TD T="FB:MC_POWER"/>
  </GlobalAccess>
  <StructuredTagAccess>
    <ID RID="202" S="Global"><CS><C NID="2" UID="32"/></CS></ID>
    <AO N="DB_Axis"/><AO N="Enable"/>
    <TD T="Elementary:BOOL"/>
  </StructuredTagAccess>
  <GlobalAccess>
    <ID RID="203" N="AxisReady" S="Global"><CS><C NID="2" UID="33"/></CS></ID>
    <TD T="Elementary:BOOL"/>
  </GlobalAccess>
  <LiteralConstant>
    <ID RID="204" N="" S="Local"><CS><C NID="2" UID="34"/></CS></ID>
    <CB SV="1"/>
    <TD T="Elementary:INT"/>
  </LiteralConstant>
</IdentXmlPart>
"""

    flgnet_contacts_coils = b"""
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="10" RefId="101"/>
    <ORef UId="11" RefId="102"/>
    <ORef UId="12" RefId="103"/>
    <ORef UId="13" RefId="104"/>
    <ORef UId="14" RefId="105"/>
    <ORef UId="15" RefId="106"/>
    <Part UId="20" Gate="Contact"/>
    <Part UId="21" Gate="Contact"><Neg/></Part>
    <Part UId="22" Gate="PContact"/>
    <Part UId="23" Gate="Coil"/>
    <Part UId="24" Gate="SCoil"/>
    <Part UId="25" Gate="RCoil"/>
  </Parts>
  <Wires>
    <Wire UId="1"><Powerrail/><PCon UId="20" PinName="in"/></Wire>
    <Wire UId="2"><OCon UId="10"/><PCon UId="20" PinName="operand"/></Wire>
    <Wire UId="3"><PCon UId="20" PinName="out"/><PCon UId="21" PinName="in"/></Wire>
    <Wire UId="4"><OCon UId="11"/><PCon UId="21" PinName="operand"/></Wire>
    <Wire UId="5"><PCon UId="21" PinName="out"/><PCon UId="22" PinName="in"/></Wire>
    <Wire UId="6"><OCon UId="12"/><PCon UId="22" PinName="operand"/></Wire>
    <Wire UId="7"><PCon UId="22" PinName="out"/><PCon UId="23" PinName="in"/><PCon UId="24" PinName="in"/><PCon UId="25" PinName="in"/></Wire>
    <Wire UId="8"><OCon UId="13"/><PCon UId="23" PinName="operand"/></Wire>
    <Wire UId="9"><OCon UId="14"/><PCon UId="24" PinName="operand"/></Wire>
    <Wire UId="10"><OCon UId="15"/><PCon UId="25" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""

    flgnet_fb_call = b"""
<FlgNet Lang="LAD">
  <Parts>
    <LRef UId="30" RefId="200">
      <Instance UId="31" RefId="201"/>
    </LRef>
    <ORef UId="32" RefId="202"/>
    <ORef UId="33" RefId="203"/>
    <ORef UId="34" RefId="204"/>
  </Parts>
  <Wires>
    <Wire UId="40"><Powerrail/><PCon UId="30" PinName="EN"/></Wire>
    <Wire UId="41"><OCon UId="32"/><PCon UId="30" PinName="Enable"/></Wire>
    <Wire UId="42"><OCon UId="34"/><PCon UId="30" PinName="StopMode"/></Wire>
    <Wire UId="43"><PCon UId="30" PinName="Status"/><OCon UId="33"/></Wire>
  </Wires>
</FlgNet>
"""
    return ident_xml + flgnet_contacts_coils + flgnet_fb_call


def _extract_synthetic_project() -> dict:
    raw = _build_synthetic_plf_bytes()
    by_rid, _ = parse_ident_xml_parts([("SYNTH", raw)])
    networks, resolved_refs, total_refs = parse_flgnets([("SYNTH", raw)], by_rid)
    assert resolved_refs == total_refs
    return {
        "project_name": "SyntheticDemo",
        "source": "synthetic",
        "out_slug": "SyntheticDemo",
        "metadata": {"ap_file": "SyntheticDemo.ap18", "tia_version": "V18", "products": []},
        "plf_stats": {
            "plf_bytes": len(raw),
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 1,
            "unique_rids": len(by_rid),
            "resolved_refs": resolved_refs,
            "total_refs": total_refs,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "tag_addresses": [],
        "networks": [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in networks],
    }


def test_extractor_preserves_wire_topology() -> None:
    data = _extract_synthetic_project()
    assert len(data["networks"]) == 2

    nw1 = data["networks"][0]
    assert nw1["wires"], "Expected extracted wires to be preserved"
    assert any(w["powerrail"] and w["powerrail_links"] for w in nw1["wires"])

    pcon_links = [lnk for w in nw1["wires"] for lnk in w["pcon_links"]]
    assert any(lnk["from_uid"] == "20" and lnk["to_uid"] == "21" for lnk in pcon_links)
    assert any(lnk["from_uid"] == "22" and lnk["to_uid"] == "23" for lnk in pcon_links)
    assert any(lnk["from_uid"] == "22" and lnk["to_uid"] == "24" for lnk in pcon_links)
    assert any(lnk["from_uid"] == "22" and lnk["to_uid"] == "25" for lnk in pcon_links)

    by_uid = {el["uid"]: el for el in nw1["elements"]}
    assert by_uid["20"]["negated"] is False
    assert by_uid["21"]["negated"] is True
    assert by_uid["20"]["pins"]["operand"] == "StartBtn"
    assert by_uid["21"]["pins"]["operand"] == "StopBtn"

    nw2 = data["networks"][1]
    fb_el = next(el for el in nw2["elements"] if el["kind"] == "Call")
    assert fb_el["name"] == "MC_POWER"
    assert fb_el["instance"] == "InstPower_DB"
    assert fb_el["pins"]["Enable"] == "DB_Axis.Enable"
    assert fb_el["pins"]["StopMode"] == "1"


def test_plcopen_xml_structure_and_elements() -> None:
    data = _extract_synthetic_project()
    xml_text = export_plcopen_xml(data, creation_datetime="2026-12-23T00:00:00+00:00")
    root = ET.fromstring(xml_text)

    assert root.tag == f"{{{TC6_NS}}}project"

    file_hdr = root.find("tc6:fileHeader", NS)
    assert file_hdr is not None
    assert file_hdr.attrib["companyName"] == "open-zap"
    assert file_hdr.attrib["productName"] == "open-zap"

    content_hdr = root.find("tc6:contentHeader", NS)
    assert content_hdr is not None
    assert content_hdr.attrib["name"] == "SyntheticDemo"

    pou = root.find(".//tc6:pou", NS)
    assert pou is not None
    assert pou.attrib["name"] == "Extracted_LAD"
    assert pou.attrib["pouType"] == "program"

    # Interface vars populated
    local_names = {v.attrib["name"] for v in pou.findall("./tc6:interface/tc6:localVars/tc6:variable", NS)}
    ext_names = {v.attrib["name"] for v in pou.findall("./tc6:interface/tc6:externalVars/tc6:variable", NS)}
    assert "InstPower_DB" in local_names
    assert "EdgeTrig" in local_names
    assert "StartBtn" in ext_names
    assert "DB_Axis.Enable" in ext_names

    ld = pou.find("./tc6:body/tc6:LD", NS)
    assert ld is not None

    # Power rails
    assert len(ld.findall("tc6:leftPowerRail", NS)) == 2
    assert len(ld.findall("tc6:rightPowerRail", NS)) == 2

    # Contacts: NO, NC, rising edge
    contacts = ld.findall("tc6:contact", NS)
    assert len(contacts) == 3
    by_var = {c.findtext("tc6:variable", namespaces=NS): c for c in contacts}
    assert by_var["StartBtn"].attrib["negated"] == "false"
    assert "edge" not in by_var["StartBtn"].attrib
    assert by_var["StopBtn"].attrib["negated"] == "true"
    assert by_var["EdgeTrig"].attrib["edge"] == "rising"

    # Coils: normal, set, reset
    coils = ld.findall("tc6:coil", NS)
    assert len(coils) == 3
    coil_by_var = {c.findtext("tc6:variable", namespaces=NS): c for c in coils}
    assert "storage" not in coil_by_var["MotorRun"].attrib
    assert coil_by_var["LatchSet"].attrib["storage"] == "set"
    assert coil_by_var["LatchRst"].attrib["storage"] == "reset"

    # FB block with instanceName + inVariable connections
    block = ld.find("tc6:block", NS)
    assert block is not None
    assert block.attrib["typeName"] == "MC_POWER"
    assert block.attrib["instanceName"] == "InstPower_DB"

    in_vars = ld.findall("tc6:inVariable", NS)
    in_var_ids = {iv.attrib["localId"]: iv.findtext("tc6:expression", namespaces=NS) for iv in in_vars}
    assert "DB_Axis.Enable" in in_var_ids.values()
    assert "1" in in_var_ids.values()

    enable_conn = block.find("./tc6:inputVariables/tc6:variable[@formalParameter='Enable']/tc6:connectionPointIn/tc6:connection", NS)
    assert enable_conn is not None
    assert in_var_ids[enable_conn.attrib["refLocalId"]] == "DB_Axis.Enable"

    # All refLocalId attributes point to existing localIds
    all_local_ids = {el.attrib["localId"] for el in ld if "localId" in el.attrib}
    for conn in ld.findall(".//tc6:connection", NS):
        assert conn.attrib["refLocalId"] in all_local_ids

    # Deterministic positions present
    for el in ld:
        pos = el.find("tc6:position", NS)
        assert pos is not None
        assert pos.attrib["x"].lstrip("-").isdigit()
        assert pos.attrib["y"].lstrip("-").isdigit()


def test_cli_plcopen_flag_writes_file(tmp_path: Path) -> None:
    proj_dir = tmp_path / "SynthProj"
    sys_dir = proj_dir / "System"
    sys_dir.mkdir(parents=True)
    plf_path = sys_dir / "PEData.plf"
    plf_path.write_bytes(_build_synthetic_plf_bytes())

    out_dir = tmp_path / "exports"
    rc = cli_main([str(proj_dir), "--out", str(out_dir), "--plcopen"])
    assert rc == 0

    plcopen_path = out_dir / "SynthProj" / "plcopen.xml"
    assert plcopen_path.is_file()
    tree = ET.parse(plcopen_path)
    assert tree.getroot().tag == f"{{{TC6_NS}}}project"


def test_negated_child_tag_sets_extractor_and_plcopen_negated() -> None:
    """Regression: <Part Name='Contact|Coil'><Negated Name='operand'/></Part> sets negated=True."""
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
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/>
    <ORef UId="2" RefId="2"/>
    <Part UId="10" Name="Contact"><Negated Name="operand"/></Part>
    <Part UId="11" Name="Coil"><Negated Name="operand"/></Part>
  </Parts>
  <Wires>
    <Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="22"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="23"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    by_rid, _ = parse_ident_xml_parts([("SYNTH", raw)])
    networks, _, _ = parse_flgnets([("SYNTH", raw)], by_rid)
    assert len(networks) == 1

    els = {el["uid"]: el for el in networks[0]["elements"]}
    assert els["10"]["negated"] is True
    assert "operand" in els["10"]["negated_pins"]
    assert els["11"]["negated"] is True
    assert "operand" in els["11"]["negated_pins"]

    xml_text = export_plcopen_xml({"project_name": "NegDemo", "networks": networks})
    root = ET.fromstring(xml_text)
    contact = root.find(".//tc6:contact", NS)
    coil = root.find(".//tc6:coil", NS)
    assert contact is not None and contact.attrib["negated"] == "true"
    assert coil is not None and coil.attrib["negated"] == "true"


def test_plcopen_openplc_config_resource_and_sanitization() -> None:
    """OpenPLC/Beremiz compatibility: Config0/Res0/MainTask, IEC sanitization, address normalization, pretty XML."""
    from open_zap import __version__

    data = {
        "project_name": "OpenPlcParity",
        "networks": [
            {
                "index": 1,
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "Start"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "Motor"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
                ],
            }
        ],
        "scl_blocks": [
            {"name": "1st Valve Control", "code": "Out := TRUE;"},
        ],
        "tag_addresses": [
            {"name": "Start Btn", "address": "I 0.0", "data_type": "BOOL", "comment": "Pushbutton"},
            {"name": "Speed Cmd", "address": "QW 10", "data_type": "WORD"},
            {"name": "Periph In", "address": "PIB 4", "data_type": "BYTE"},
            {"name": "123_Tag", "address": "%MX 2.1", "data_type": "BOOL"},
            {"name": "Dup Tag", "address": "M 1.0", "data_type": "BOOL"},
            {"name": "Dup Tag", "address": "M 1.1", "data_type": "BOOL"},
            {"name": "BlockEntry", "address": "DB10", "data_type": "BOOL"},
            {"name": "NonIecTag", "address": "S5#123", "data_type": "BOOL"},
        ],
    }

    xml_text = export_plcopen_xml(data, pou_name="Main Cycle!", creation_datetime="2026-12-25T00:00:00+00:00")
    assert "\n  <fileHeader" in xml_text
    assert "\n      <resource name=\"Res0\">" in xml_text or '<resource name="Res0">' in xml_text

    root = ET.fromstring(xml_text)
    file_hdr = root.find("tc6:fileHeader", NS)
    assert file_hdr is not None
    assert file_hdr.attrib["productVersion"] == __version__

    # POU names sanitized, original kept in documentation
    pous = {p.attrib["name"]: p for p in root.findall(".//tc6:pou", NS)}
    assert "Main_Cycle" in pous
    assert "SCL_Block_01_1st_Valve_Control" in pous
    lad_doc = pous["Main_Cycle"].findtext("./tc6:documentation/{http://www.w3.org/1999/xhtml}p", namespaces=NS)
    assert lad_doc == "Main Cycle!"
    scl_doc = pous["SCL_Block_01_1st_Valve_Control"].findtext(
        "./tc6:documentation/{http://www.w3.org/1999/xhtml}p", namespaces=NS
    )
    assert scl_doc == "1st Valve Control"

    # Config0 -> Res0 -> MainTask -> Inst0
    cfg = root.find("./tc6:instances/tc6:configurations/tc6:configuration[@name='Config0']", NS)
    assert cfg is not None
    res = cfg.find("./tc6:resource[@name='Res0']", NS)
    assert res is not None
    task = res.find("./tc6:task[@name='MainTask']", NS)
    assert task is not None
    assert task.attrib["priority"] == "0"
    assert task.attrib["interval"] == "T#20ms"
    inst = task.find("./tc6:pouInstance[@name='Inst0']", NS)
    assert inst is not None
    assert inst.attrib["typeName"] == "Main_Cycle"

    # Global vars sanitized, deduplicated, block tables skipped, addresses normalized
    gvars = {v.attrib["name"]: v for v in cfg.findall("./tc6:globalVars/tc6:variable", NS)}
    assert "BlockEntry" not in gvars
    assert gvars["Start_Btn"].attrib["address"] == "%IX0.0"
    start_doc = gvars["Start_Btn"].findtext("./tc6:documentation/{http://www.w3.org/1999/xhtml}p", namespaces=NS)
    assert "Start Btn" in (start_doc or "")
    assert "Pushbutton" in (start_doc or "")
    assert gvars["Speed_Cmd"].attrib["address"] == "%QW10"
    assert gvars["Periph_In"].attrib["address"] == "%IB4"
    assert gvars["VAR_123_Tag"].attrib["address"] == "%MX2.1"
    assert "Dup_Tag" in gvars and "Dup_Tag_2" in gvars
    assert gvars["Dup_Tag"].attrib["address"] == "%MX1.0"
    assert gvars["Dup_Tag_2"].attrib["address"] == "%MX1.1"
    assert "address" not in gvars["NonIecTag"].attrib

