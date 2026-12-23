"""Synthetic tests for semantic project diff and static PLC linter (OZ001-OZ005)."""

from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

from open_zap import (
    diff_projects,
    format_diff_markdown,
    format_lint_report,
    lint_project,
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
