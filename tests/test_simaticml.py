"""Synthetic tests for SimaticML / TIA Openness / VCI .xml input support."""

from __future__ import annotations

import copy
from pathlib import Path

from open_zap import (
    build_xref,
    diff_projects,
    generate_sysmac_migration,
    is_simaticml_xml,
    lint_project,
    load_simaticml_project,
    render_project_svg,
)
from open_zap.cli import main as cli_main


_LAD_XML = """<?xml version="1.0" encoding="utf-8"?>
<Document>
  <Engineering version="V18" />
  <SW.Blocks.OB ID="0">
    <AttributeList>
      <Name>Main</Name>
    </AttributeList>
    <ObjectList>
      <SW.Blocks.CompileUnit ID="1" CompositionName="CompileUnits">
        <AttributeList>
          <NetworkSource>
            <FlgNet xmlns="http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4">
              <Parts>
                <Access Scope="GlobalVariable" UId="21"><Symbol><Component Name="StartBtn" /></Symbol></Access>
                <Access Scope="GlobalVariable" UId="22"><Symbol><Component Name="RunSeal" /></Symbol></Access>
                <Access Scope="GlobalVariable" UId="23"><Symbol><Component Name="StopBtn" /></Symbol></Access>
                <Access Scope="GlobalVariable" UId="24"><Symbol><Component Name="RunSeal" /></Symbol></Access>
                <Part Name="Contact" UId="25" />
                <Part Name="Contact" UId="26" />
                <Part Name="O" UId="27"><TemplateValue Name="Card" Type="Cardinality">2</TemplateValue></Part>
                <Part Name="Contact" UId="28"><Neg Name="operand" /></Part>
                <Part Name="Coil" UId="29" />
              </Parts>
              <Wires>
                <Wire UId="30"><Powerrail /><NameCon UId="25" Name="in" /><NameCon UId="26" Name="in" /></Wire>
                <Wire UId="31"><IdentCon UId="21" /><NameCon UId="25" Name="operand" /></Wire>
                <Wire UId="32"><IdentCon UId="22" /><NameCon UId="26" Name="operand" /></Wire>
                <Wire UId="33"><NameCon UId="25" Name="out" /><NameCon UId="27" Name="in1" /></Wire>
                <Wire UId="34"><NameCon UId="26" Name="out" /><NameCon UId="27" Name="in2" /></Wire>
                <Wire UId="35"><NameCon UId="27" Name="out" /><NameCon UId="28" Name="in" /></Wire>
                <Wire UId="36"><IdentCon UId="23" /><NameCon UId="28" Name="operand" /></Wire>
                <Wire UId="37"><NameCon UId="28" Name="out" /><NameCon UId="29" Name="in" /></Wire>
                <Wire UId="38"><IdentCon UId="24" /><NameCon UId="29" Name="operand" /></Wire>
              </Wires>
            </FlgNet>
          </NetworkSource>
        </AttributeList>
      </SW.Blocks.CompileUnit>
      <SW.Blocks.CompileUnit ID="2" CompositionName="CompileUnits">
        <AttributeList>
          <NetworkSource>
            <FlgNet xmlns="http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4">
              <Parts>
                <Access Scope="GlobalVariable" UId="41"><Symbol><Component Name="Axis_1" /></Symbol></Access>
                <Access Scope="GlobalVariable" UId="42"><Symbol><Component Name="RunSeal" /></Symbol></Access>
                <Access Scope="LiteralConstant" UId="43"><Constant><ConstantType>Bool</ConstantType><ConstantValue>TRUE</ConstantValue></Constant></Access>
                <Call UId="44">
                  <CallInfo Name="MC_POWER" BlockType="FB">
                    <Instance Scope="GlobalVariable" UId="45"><Component Name="MC_POWER_DB" /></Instance>
                  </CallInfo>
                </Call>
              </Parts>
              <Wires>
                <Wire UId="50"><Powerrail /><NameCon UId="44" Name="en" /></Wire>
                <Wire UId="51"><IdentCon UId="41" /><NameCon UId="44" Name="Axis" /></Wire>
                <Wire UId="52"><IdentCon UId="42" /><NameCon UId="44" Name="Enable" /></Wire>
                <Wire UId="53"><IdentCon UId="43" /><NameCon UId="44" Name="StopMode" /></Wire>
              </Wires>
            </FlgNet>
          </NetworkSource>
        </AttributeList>
      </SW.Blocks.CompileUnit>
    </ObjectList>
  </SW.Blocks.OB>
</Document>
"""

_SCL_XML = """<?xml version="1.0" encoding="utf-8"?>
<Document>
  <Engineering version="V18" />
  <SW.Blocks.FC ID="10">
    <AttributeList>
      <Name>CalcSpeed</Name>
    </AttributeList>
    <ObjectList>
      <SW.Blocks.CompileUnit ID="1" CompositionName="CompileUnits">
        <AttributeList>
          <NetworkSource>
            <StructuredText xmlns="http://www.siemens.com/automation/Openness/SW/NetworkSource/StructuredText/v3">
              <LineComment><Text> Speed guard</Text></LineComment>
              <NewLine Num="1" />
              <Token Text="IF" /><Blank Num="1" />
              <Access Scope="GlobalVariable"><Symbol><Component Name="SpeedCmd" /></Symbol></Access>
              <Blank Num="1" /><Token Text="&gt;" /><Blank Num="1" />
              <Access Scope="LiteralConstant"><Constant><ConstantValue>0</ConstantValue></Constant></Access>
              <Blank Num="1" /><Token Text="THEN" /><NewLine Num="1" />
              <Blank Num="4" />
              <Access Scope="GlobalVariable"><Symbol><Component Name="EnableDrive" /></Symbol></Access>
              <Blank Num="1" /><Token Text=":=" /><Blank Num="1" />
              <Access Scope="LiteralConstant"><Constant><ConstantValue>TRUE</ConstantValue></Constant></Access>
              <Token Text=";" /><NewLine Num="1" />
              <Token Text="END_IF" /><Token Text=";" />
            </StructuredText>
          </NetworkSource>
        </AttributeList>
      </SW.Blocks.CompileUnit>
    </ObjectList>
  </SW.Blocks.FC>
</Document>
"""


def test_simaticml_single_lad_and_scl_files(tmp_path: Path) -> None:
    lad_file = tmp_path / "OB1_Main.xml"
    scl_file = tmp_path / "FC_CalcSpeed.xml"
    noise_file = tmp_path / "other.xml"
    lad_file.write_text(_LAD_XML, encoding="utf-8")
    scl_file.write_text(_SCL_XML, encoding="utf-8")
    noise_file.write_text("<Settings><Foo>Bar</Foo></Settings>", encoding="utf-8")

    assert is_simaticml_xml(lad_file) is True
    assert is_simaticml_xml(scl_file) is True
    assert is_simaticml_xml(noise_file) is False

    lad_proj = load_simaticml_project(lad_file)
    assert lad_proj["metadata"]["tia_version"] == "V18"
    assert len(lad_proj["networks"]) == 2
    nw1 = lad_proj["networks"][0]
    assert nw1["block_name"] == "Main"
    nc_el = next(el for el in nw1["elements"] if el["uid"] == "28")
    assert nc_el["negated"] is True
    assert nc_el["pins"]["operand"] == "StopBtn"

    nw2 = lad_proj["networks"][1]
    call_el = next(el for el in nw2["elements"] if el["kind"] == "Call")
    assert call_el["name"] == "MC_POWER"
    assert call_el["instance"] == "MC_POWER_DB"
    assert call_el["pins"]["Axis"] == "Axis_1"
    assert call_el["pins"]["Enable"] == "RunSeal"

    scl_proj = load_simaticml_project(scl_file)
    assert len(scl_proj["scl_blocks"]) == 1
    blk = scl_proj["scl_blocks"][0]
    assert blk["name"] == "CalcSpeed"
    assert "// Speed guard" in blk["code"]
    assert "IF SpeedCmd > 0 THEN" in blk["code"]
    assert "    EnableDrive := TRUE;" in blk["code"]
    assert "END_IF;" in blk["code"]
    assert "SpeedCmd" in blk["symbols"]
    assert "EnableDrive" in blk["symbols"]


def test_simaticml_directory_end_to_end_and_cli(tmp_path: Path) -> None:
    src_dir = tmp_path / "SimaticExport"
    src_dir.mkdir()
    (src_dir / "OB1_Main.xml").write_text(_LAD_XML, encoding="utf-8")
    (src_dir / "FC_CalcSpeed.xml").write_text(_SCL_XML, encoding="utf-8")
    (src_dir / "ignore.xml").write_text("<Config/>", encoding="utf-8")

    proj = load_simaticml_project(src_dir)
    assert len(proj["networks"]) == 2
    assert len(proj["scl_blocks"]) == 1

    # Downstream engines all work identically
    svg = render_project_svg(proj, theme="light")
    assert "<svg" in svg
    assert "MC_POWER" in svg

    findings = lint_project(proj)
    assert isinstance(findings, list)

    xref = build_xref(proj)
    assert xref["symbols"]["RunSeal"]["classification"] == "internal"
    assert "MC_POWER_DB" in xref["symbols"]

    sysmac = generate_sysmac_migration(proj)
    assert "sysmac_program.st" in sysmac

    proj_mod = copy.deepcopy(proj)
    proj_mod["scl_blocks"][0]["code"] = proj["scl_blocks"][0]["code"].replace("> 0", "> 50")
    diff = diff_projects(proj, proj_mod)
    assert diff["has_changes"] is True
    assert diff["summary"]["scl_modified"] == 1

    # End-to-end CLI on directory
    out_dir = tmp_path / "out"
    rc = cli_main([str(src_dir), "--out", str(out_dir), "--plcopen", "--svg", "--html", "--xref", "--lint", "--sysmac"])
    assert rc == 0
    proj_out = out_dir / "SimaticExport"
    assert (proj_out / "report.md").is_file()
    assert (proj_out / "plcopen.xml").is_file()
    assert (proj_out / "svg" / "ladder_all.svg").is_file()
    assert (proj_out / "dossier.html").is_file()
    assert (proj_out / "xref.md").is_file()
    assert (proj_out / "lint_report.txt").is_file()
    assert (proj_out / "sysmac" / "sysmac_program.st").is_file()
    assert (proj_out / "scl" / "block_01.scl").is_file()
