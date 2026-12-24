"""Synthetic tests for semantic project diff and static PLC linter (OZ001-OZ005)."""

from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

from open_zap import (
    LINT_RULES,
    diff_projects,
    format_diff_markdown,
    format_lint_report,
    format_lint_sarif,
    lint_project,
    write_lint_sarif,
)
from open_zap.cli import main as cli_main


def _sample_project() -> dict:
    return {
        "project_name": "ServoCell",
        "hardware_mlfbs": ["6ES7 511-1TK01-0AB0", "6SL3 210-5FE10-4UF0"],
        "technology_objects": {"types": ["FBT.TO.PositioningAxis"], "instances": ["PositioningAxis_1"]},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["Screen_1"], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {
                        "uid": "1",
                        "kind": "Part",
                        "name": "Contact",
                        "instance": None,
                        "pins": {"operand": "StartBtn"},
                        "negated": False,
                        "negated_pins": [],
                    },
                    {
                        "uid": "2",
                        "kind": "Part",
                        "name": "Coil",
                        "instance": None,
                        "pins": {"operand": "RunFlag"},
                        "negated": False,
                        "negated_pins": [],
                    },
                ],
                "wires": [],
                "operands": ["StartBtn", "RunFlag"],
            },
            {
                "index": 2,
                "nid": "20",
                "elements": [
                    {
                        "uid": "10",
                        "kind": "Call",
                        "name": "MC_MOVEABSOLUTE",
                        "instance": "InstMoveAbs_DB",
                        "pins": {"Execute": "StartMove", "Position": "5000.0"},
                        "negated": False,
                        "negated_pins": [],
                    }
                ],
                "wires": [],
                "operands": ["StartMove", "5000.0"],
            },
        ],
    }


def _write_synthetic_zap(path: Path, plf_xml: bytes, ap_name: str = "Synth.ap18") -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(ap_name, b"<Document><ProductName>TIA Portal</ProductName></Document>")
        zf.writestr("System/PEData.plf", plf_xml)


def test_diff_identical_projects() -> None:
    proj = _sample_project()
    diff = diff_projects(proj, copy.deepcopy(proj))
    assert diff["has_changes"] is False
    md = format_diff_markdown(diff)
    assert "No semantic changes detected" in md


def test_diff_hardware_networks_negation_and_operand_changes() -> None:
    old_proj = _sample_project()
    new_proj = copy.deepcopy(old_proj)

    # Hardware MLFB added/removed
    new_proj["hardware_mlfbs"] = ["6ES7 511-1TK01-0AB0", "6AV2 124-0GC01-0AX0"]
    # NO -> NC negation flip in NID 10
    new_proj["networks"][0]["elements"][0]["negated"] = True
    new_proj["networks"][0]["elements"][0]["negated_pins"] = ["operand"]
    # Operand value change 5000.0 -> 7500.0 in NID 20
    new_proj["networks"][1]["elements"][0]["pins"]["Position"] = "7500.0"
    new_proj["networks"][1]["operands"] = ["StartMove", "7500.0"]
    # Added network NID 30
    new_proj["networks"].append(
        {
            "index": 3,
            "nid": "30",
            "elements": [{"uid": "99", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "ReadyLed"}}],
            "wires": [],
            "operands": ["ReadyLed"],
        }
    )

    diff = diff_projects(old_proj, new_proj)
    assert diff["has_changes"] is True
    assert diff["hardware_mlfbs"]["added"] == ["6AV2 124-0GC01-0AX0"]
    assert diff["hardware_mlfbs"]["removed"] == ["6SL3 210-5FE10-4UF0"]
    assert len(diff["networks"]["added"]) == 1
    assert diff["networks"]["added"][0]["key"] == "NID:30"

    mod_by_key = {m["key"]: m for m in diff["networks"]["modified"]}
    assert len(mod_by_key["NID:10"]["negation_flips"]) == 1
    assert mod_by_key["NID:10"]["negation_flips"][0]["old_negated"] is False
    assert mod_by_key["NID:10"]["negation_flips"][0]["new_negated"] is True

    pin_chg = mod_by_key["NID:20"]["pin_changes"][0]
    assert pin_chg["pin"] == "Position"
    assert pin_chg["old_value"] == "5000.0"
    assert pin_chg["new_value"] == "7500.0"

    md = format_diff_markdown(diff)
    assert "`NO` -> `NC`" in md
    assert "`5000.0` -> `7500.0`" in md


def test_lint_oz001_duplicate_coil_vs_set_reset_pair() -> None:
    proj = {
        "networks": [
            {
                "index": 1,
                "nid": "1",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "Q_Valve"}},
                    {"uid": "2", "kind": "Part", "name": "SCoil", "instance": None, "pins": {"operand": "M_Latch"}},
                ],
                "wires": [],
            },
            {
                "index": 2,
                "nid": "2",
                "elements": [
                    {"uid": "3", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "Q_Valve"}},
                    {"uid": "4", "kind": "Part", "name": "RCoil", "instance": None, "pins": {"operand": "M_Latch"}},
                ],
                "wires": [],
            },
        ]
    }
    findings = lint_project(proj)
    rules = [f["rule_id"] for f in findings]
    assert "OZ001" in rules
    assert "OZ002" not in rules
    oz1 = next(f for f in findings if f["rule_id"] == "OZ001")
    assert oz1["severity"] == "ERROR"
    assert oz1["symbol"] == "Q_Valve"


def test_lint_oz002_oz003_oz004_oz005() -> None:
    proj = {
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "SCoil", "instance": None, "pins": {"operand": "OrphanSet"}},
                    {"uid": "2", "kind": "Call", "name": "MC_MOVEABSOLUTE", "instance": "Shared_DB", "pins": {"Execute": "TRUE"}},
                ],
                "wires": [],
            },
            {
                "index": 2,
                "nid": "20",
                "elements": [
                    {"uid": "3", "kind": "Call", "name": "MC_POWER", "instance": "Shared_DB", "pins": {"Enable": "Ref#999"}},
                ],
                "wires": [],
            },
        ]
    }
    findings = lint_project(proj)
    by_rule = {f["rule_id"]: f for f in findings}
    assert by_rule["OZ002"]["severity"] == "WARNING"
    assert by_rule["OZ002"]["symbol"] == "OrphanSet"
    assert by_rule["OZ003"]["severity"] == "WARNING"
    assert by_rule["OZ004"]["severity"] == "WARNING"
    assert by_rule["OZ004"]["symbol"] == "Shared_DB"
    assert by_rule["OZ005"]["severity"] == "INFO"
    assert by_rule["OZ005"]["symbol"] == "Ref#999"

    report = format_lint_report(findings)
    assert "OZ002" in report and "OZ003" in report and "OZ004" in report and "OZ005" in report


def test_cli_diff_lint_and_extract_lint_flag(tmp_path: Path, capsys) -> None:
    raw_v1 = b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="BtnStart" S="Global"><CS><C NID="1" UID="1"/></CS></ID></GlobalAccess>
  <GlobalAccess><ID RID="2" N="MotorRun" S="Global"><CS><C NID="1" UID="2"/></CS></ID></GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/><ORef UId="2" RefId="2"/>
    <Part UId="10" Name="Contact"/>
    <Part UId="11" Name="SCoil"/>
  </Parts>
  <Wires>
    <Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="22"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="23"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    raw_v2 = raw_v1.replace(b'<Part UId="10" Name="Contact"/>', b'<Part UId="10" Name="Contact"><Negated Name="operand"/></Part>')

    zap1 = tmp_path / "v1.zap18"
    zap2 = tmp_path / "v2.zap18"
    _write_synthetic_zap(zap1, raw_v1)
    _write_synthetic_zap(zap2, raw_v2)

    # 1. open-zap diff --exit-code --json --output
    diff_out = tmp_path / "diff.json"
    rc_diff = cli_main(["diff", str(zap1), str(zap2), "--json", "--output", str(diff_out), "--exit-code"])
    assert rc_diff == 1
    parsed_diff = json.loads(diff_out.read_text(encoding="utf-8"))
    assert parsed_diff["has_changes"] is True

    # 2. open-zap lint (WARNING only -> 0 normally, 1 with --strict)
    assert cli_main(["lint", str(zap1)]) == 0
    assert cli_main(["lint", str(zap1), "--strict"]) == 1

    # 3. Backward-compatible extract with --lint
    out_dir = tmp_path / "exports"
    rc_ext = cli_main([str(zap1), "--out", str(out_dir), "--lint"])
    assert rc_ext == 0
    assert (out_dir / "v1" / "lint_report.txt").is_file()
    _ = capsys.readouterr()


def test_format_lint_sarif_schema_rules_and_sanitization(tmp_path: Path) -> None:
    findings = [
        {
            "rule_id": "OZ001",
            "severity": "ERROR",
            "nid": "10",
            "network_index": 3,
            "symbol": "Q_Valve",
            "message": "Duplicate coil",
        },
        {
            "rule_id": "OZ002",
            "severity": "WARNING",
            "nid": "20",
            "network_index": 4,
            "symbol": "M_Latch",
            "message": "Set/Reset imbalance",
        },
        {
            "rule_id": "OZ005",
            "severity": "INFO",
            "nid": None,
            "network_index": None,
            "symbol": "Ref#99",
            "message": "Unresolved ref",
        },
    ]

    sarif = format_lint_sarif(findings, source_uri=r"C:\Users\Engineer\Projects\Cell1.zap18")
    assert sarif["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    rules = run["tool"]["driver"]["rules"]
    assert len(rules) == len(LINT_RULES) == 8
    assert [r["id"] for r in rules] == ["OZ001", "OZ002", "OZ003", "OZ004", "OZ005", "OZ006", "OZ007", "OZ008"]

    res = run["results"]
    assert [r["level"] for r in res] == ["error", "warning", "note"]
    loc0 = res[0]["locations"][0]
    assert loc0["physicalLocation"]["artifactLocation"]["uri"] == "Cell1.zap18"
    assert loc0["physicalLocation"]["region"]["startLine"] == 3
    assert loc0["logicalLocations"][0]["name"] == "NW03 (NID:10)"
    assert loc0["logicalLocations"][1]["name"] == "Q_Valve"

    # Deterministic partialFingerprints
    sarif_again = format_lint_sarif(findings, source_uri="/abs/posix/Cell1.zap18")
    assert res[0]["partialFingerprints"]["openZapFindingId/v1"] == sarif_again["runs"][0]["results"][0]["partialFingerprints"]["openZapFindingId/v1"]
    assert len(res[0]["partialFingerprints"]["openZapFindingId/v1"]) == 16

    # Empty findings -> valid SARIF with results: []
    empty_sarif = format_lint_sarif([])
    assert empty_sarif["version"] == "2.1.0"
    assert empty_sarif["runs"][0]["results"] == []

    # write_lint_sarif writes UTF-8 JSON
    out_file = write_lint_sarif(findings, tmp_path / "out.sarif", source_uri="Cell1.zap18")
    assert out_file.is_file()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(loaded["runs"][0]["results"]) == 3


def test_cli_lint_sarif_and_json_compat(tmp_path: Path, capsys) -> None:
    err_plf = b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="Q_Out" S="Global"><CS><C NID="1" UID="1"/><C NID="2" UID="2"/></CS></ID></GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts><ORef UId="1" RefId="1"/><Part UId="10" Name="Coil"/></Parts>
  <Wires><Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire><Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire></Wires>
</FlgNet>
<FlgNet Lang="LAD">
  <Parts><ORef UId="2" RefId="1"/><Part UId="11" Name="Coil"/></Parts>
  <Wires><Wire UId="22"><Powerrail/><PCon UId="11" PinName="in"/></Wire><Wire UId="23"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire></Wires>
</FlgNet>
"""
    clean_plf = b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="Q_Clean" S="Global"><CS><C NID="1" UID="1"/></CS></ID></GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts><ORef UId="1" RefId="1"/><Part UId="10" Name="Coil"/></Parts>
  <Wires><Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire><Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire></Wires>
</FlgNet>
"""
    err_zap = tmp_path / "err.zap18"
    clean_zap = tmp_path / "clean.zap18"
    _write_synthetic_zap(err_zap, err_plf)
    _write_synthetic_zap(clean_zap, clean_plf)

    sarif_out = tmp_path / "open-zap.sarif"
    assert cli_main(["lint", str(err_zap), "--format", "sarif", "-o", str(sarif_out)]) == 1
    parsed = json.loads(sarif_out.read_text(encoding="utf-8"))
    assert parsed["version"] == "2.1.0"
    assert parsed["runs"][0]["results"][0]["ruleId"] == "OZ001"
    assert parsed["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "err.zap18"

    clean_sarif = tmp_path / "clean.sarif"
    assert cli_main(["lint", str(clean_zap), "--format", "sarif", "-o", str(clean_sarif)]) == 0
    assert json.loads(clean_sarif.read_text(encoding="utf-8"))["runs"][0]["results"] == []

    # Backwards-compatible --json flag
    assert cli_main(["lint", str(err_zap), "--json"]) == 1
    json_stdout = json.loads(capsys.readouterr().out)
    assert isinstance(json_stdout, list) and json_stdout[0]["rule_id"] == "OZ001"


def test_scl_lint_oz006_oz007_oz008_comments_and_sarif() -> None:
    bad_proj = {
        "project_name": "SclLintCell",
        "networks": [],
        "scl_blocks": [
            {
                "index": 1,
                "name": "StateMachine",
                "code": (
                    "// CASE CommentedState OF 1: x := 1; END_CASE;\n"
                    "(* WHILE TRUE DO x := x + 1; END_WHILE; *)\n"
                    "CASE State OF\n"
                    "  1: Out := 1;\n"
                    "END_CASE;\n"
                    "WHILE TRUE DO\n"
                    "  Cnt := Cnt + 1;\n"
                    "END_WHILE;\n"
                    "IF Ready THEN\n"
                    "  (* todo *)\n"
                    "END_IF;\n"
                ),
            }
        ],
    }

    findings = lint_project(bad_proj)
    by_rule = {f["rule_id"]: f for f in findings}
    assert set(by_rule.keys()) == {"OZ006", "OZ007", "OZ008"}
    assert by_rule["OZ006"]["severity"] == "WARNING"
    assert by_rule["OZ006"]["line"] == 3
    assert by_rule["OZ007"]["severity"] == "WARNING"
    assert by_rule["OZ007"]["line"] == 6
    assert by_rule["OZ008"]["severity"] == "INFO"
    assert by_rule["OZ008"]["line"] == 9

    report = format_lint_report(findings)
    assert "SCL:StateMachine:L3" in report
    assert "SCL:StateMachine:L6" in report
    assert "NW?" not in report

    sarif = format_lint_sarif(findings, source_uri="StateMachine.xml")
    results = {r["ruleId"]: r for r in sarif["runs"][0]["results"]}
    assert results["OZ006"]["locations"][0]["physicalLocation"]["region"]["startLine"] == 3
    assert results["OZ007"]["locations"][0]["physicalLocation"]["region"]["startLine"] == 6
    assert results["OZ008"]["locations"][0]["physicalLocation"]["region"]["startLine"] == 9

    clean_proj = {
        "project_name": "CleanSclCell",
        "networks": [],
        "scl_blocks": [
            {
                "index": 1,
                "name": "CleanSeq",
                "code": (
                    "CASE State OF\n"
                    "  1: Out := 1;\n"
                    "ELSE\n"
                    "  Out := 0;\n"
                    "END_CASE;\n"
                    "WHILE TRUE DO\n"
                    "  IF Done THEN EXIT; END_IF;\n"
                    "END_WHILE;\n"
                ),
            }
        ],
    }
    assert lint_project(clean_proj) == []
