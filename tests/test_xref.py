"""Synthetic tests for offline tag cross-reference (open-zap xref / --xref)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from open_zap import build_xref, format_xref_markdown
from open_zap.cli import main as cli_main


def _write_synthetic_zap(path: Path, plf_xml: bytes, ap_name: str = "Synth.ap18") -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(ap_name, b"<Document><ProductName>TIA Portal</ProductName></Document>")
        zf.writestr("System/PEData.plf", plf_xml)


def test_build_xref_read_write_and_classifications() -> None:
    project = {
        "project_name": "XRefCell",
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "PContact", "pins": {"operand": "CycleEdge"}},
                    {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "RunFlag"}},
                    {"uid": "4", "kind": "Part", "name": "SCoil", "pins": {"operand": "LatchBit"}},
                    {"uid": "5", "kind": "Part", "name": "RCoil", "pins": {"operand": "DeadCoil"}},
                ],
                "wires": [],
                "operand_details": [],
            },
            {
                "index": 2,
                "nid": "20",
                "elements": [
                    {"uid": "6", "kind": "Part", "name": "Contact", "pins": {"operand": "RunFlag"}},
                    {"uid": "7", "kind": "Part", "name": "Move", "pins": {"in": "5000.0", "out1": "TargetPos"}},
                    {
                        "uid": "8",
                        "kind": "Part",
                        "name": "SEL",
                        "pins": {"G": "LatchBit", "IN0": "SlowSpeed", "IN1": "FastSpeed", "OUT": "CmdSpeed"},
                    },
                ],
                "wires": [],
                "operand_details": [{"symbol": "5000.0", "is_literal": True}],
            },
            {
                "index": 3,
                "nid": "30",
                "elements": [
                    {
                        "uid": "9",
                        "kind": "Call",
                        "name": "MC_MOVEABSOLUTE",
                        "instance": "InstMoveAbs_DB",
                        "pins": {
                            "Axis": "Axis_1",
                            "Execute": "RunFlag",
                            "Position": "TargetPos",
                            "Velocity": "CmdSpeed",
                            "Acceleration": "1000.0",
                            "Done": "MoveDone",
                            "Error": "Ref#404",
                        },
                    }
                ],
                "wires": [],
                "operand_details": [],
            },
        ],
    }

    xref = build_xref(project)
    syms = xref["symbols"]

    # Literals and unresolved Ref# placeholders must be excluded.
    assert "5000.0" not in syms
    assert "1000.0" not in syms
    assert "Ref#404" not in syms

    # Internal (read + write)
    assert syms["RunFlag"]["classification"] == "internal"
    assert len(syms["RunFlag"]["writes"]) == 1
    assert len(syms["RunFlag"]["reads"]) == 2

    assert syms["LatchBit"]["classification"] == "internal"
    assert len(syms["LatchBit"]["writes"]) == 1
    assert len(syms["LatchBit"]["reads"]) == 1

    assert syms["TargetPos"]["classification"] == "internal"
    assert syms["TargetPos"]["writes"][0]["element"] == "Move"
    assert syms["TargetPos"]["reads"][0]["pin"] == "Position"

    assert syms["CmdSpeed"]["classification"] == "internal"
    assert syms["CmdSpeed"]["writes"][0]["element"] == "SEL"
    assert syms["CmdSpeed"]["reads"][0]["pin"] == "Velocity"

    # Write-only (outputs / dead coils)
    assert syms["DeadCoil"]["classification"] == "write_only"
    assert syms["MoveDone"]["classification"] == "write_only"
    assert "DeadCoil" in xref["write_only_symbols"]
    assert "MoveDone" in xref["write_only_symbols"]

    # Read-only (inputs / HMI / DB)
    for ro in ("StartBtn", "CycleEdge", "SlowSpeed", "FastSpeed", "Axis_1"):
        assert syms[ro]["classification"] == "read_only"
        assert ro in xref["read_only_symbols"]

    # FB instance call site recorded
    assert len(xref["call_sites"]) == 1
    assert xref["call_sites"][0]["instance"] == "InstMoveAbs_DB"
    assert xref["call_sites"][0]["network_index"] == 3
    assert syms["InstMoveAbs_DB"]["classification"] == "internal"

    # Summary stats consistency
    assert xref["total_symbols"] == len(syms)
    assert xref["internal_count"] + xref["write_only_count"] + xref["read_only_count"] == xref["total_symbols"]


def test_format_xref_markdown_and_filter() -> None:
    project = {
        "project_name": "FilterCell",
        "networks": [
            {
                "index": 1,
                "nid": "1",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "Axis1_Start"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "Axis1_Run"}},
                    {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "Lamp_OK"}},
                ],
                "wires": [],
            }
        ],
    }
    xref = build_xref(project)
    md_all = format_xref_markdown(xref)
    assert "| Symbol | Class | Reads | Writes | Locations |" in md_all
    assert "`Axis1_Start`" in md_all
    assert "`Lamp_OK`" in md_all

    md_filtered = format_xref_markdown(xref, symbol_filter="axis1")
    assert "`Axis1_Start`" in md_filtered
    assert "`Axis1_Run`" in md_filtered
    assert "`Lamp_OK`" not in md_filtered


def test_cli_xref_subcommand_and_extract_flag(tmp_path: Path, capsys) -> None:
    raw = b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="BtnStart" S="Global"><CS><C NID="1" UID="1"/></CS></ID></GlobalAccess>
  <GlobalAccess><ID RID="2" N="MotorOut" S="Global"><CS><C NID="1" UID="2"/></CS></ID></GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/><ORef UId="2" RefId="2"/>
    <Part UId="10" Name="Contact"/>
    <Part UId="11" Name="Coil"/>
  </Parts>
  <Wires>
    <Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="22"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="23"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    zap = tmp_path / "cell.zap18"
    _write_synthetic_zap(zap, raw)

    # 1. open-zap xref <archive>
    assert cli_main(["xref", str(zap)]) == 0
    out_md = capsys.readouterr().out
    assert "`BtnStart`" in out_md
    assert "`MotorOut`" in out_md
    assert "`read_only`" in out_md
    assert "`write_only`" in out_md

    # 2. open-zap xref <archive> --symbol motor --json
    assert cli_main(["xref", str(zap), "--symbol", "motor", "--json"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert list(parsed["symbols"].keys()) == ["MotorOut"]
    assert parsed["symbols"]["MotorOut"]["classification"] == "write_only"

    # 3. open-zap xref <archive> --output
    xref_file = tmp_path / "out_xref.md"
    assert cli_main(["xref", str(zap), "--output", str(xref_file)]) == 0
    assert xref_file.is_file()
    assert "`BtnStart`" in xref_file.read_text(encoding="utf-8")

    # 4. Backward-compatible extract with --xref
    export_dir = tmp_path / "exports"
    assert cli_main([str(zap), "--out", str(export_dir), "--xref"]) == 0
    assert (export_dir / "cell" / "xref.md").is_file()
    assert (export_dir / "cell" / "xref.json").is_file()
    exported_json = json.loads((export_dir / "cell" / "xref.json").read_text(encoding="utf-8"))
    assert exported_json["total_symbols"] == 2


def test_scl_xref_assignments_calls_comments_and_mixed_lad_unification() -> None:
    project = {
        "project_name": "MixedCell",
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Coil", "pins": {"operand": "StartCmd"}},
                    {"uid": "2", "kind": "Part", "name": "Contact", "pins": {"operand": "DB_Conv.Speed"}},
                ],
                "wires": [],
                "operand_details": [],
            }
        ],
        "scl_blocks": [
            {
                "index": 1,
                "name": "ConveyorSeq",
                "code": (
                    "// FakeWrite := FakeRead;\n"
                    "(* AnotherFake := 'NotATag'; *)\n"
                    "IF \"StartCmd\" AND NOT StopBtn THEN\n"
                    "    \"DB_Conv\".Speed := 120.5;\n"
                    "    StatusMsg := 'Running';\n"
                    "END_IF;\n"
                    "FOR i := 1 TO 4 DO\n"
                    "    Total := Total + i;\n"
                    "END_FOR;\n"
                    "InstMove_DB(Axis := Axis_1, Execute := StartCmd, Done => MoveDone);\n"
                ),
            }
        ],
    }

    xref = build_xref(project)
    syms = xref["symbols"]

    # Comments and string literals must not appear as symbols
    assert "FakeWrite" not in syms
    assert "FakeRead" not in syms
    assert "AnotherFake" not in syms
    assert "NotATag" not in syms
    assert "Running" not in syms

    # Formal parameter names must not be misclassified as tags
    assert "Axis" not in syms
    assert "Execute" not in syms
    assert "Done" not in syms

    # Quoted tags unify with LAD tags -> internal (R+W)
    assert syms["StartCmd"]["classification"] == "internal"
    assert any(w.get("network_index") == 1 for w in syms["StartCmd"]["writes"])
    assert any(r.get("source") == "scl" and r.get("line") == 3 for r in syms["StartCmd"]["reads"])
    assert any(r.get("source") == "scl" and r.get("line") == 10 for r in syms["StartCmd"]["reads"])

    assert syms["DB_Conv.Speed"]["classification"] == "internal"
    assert any(r.get("network_index") == 1 for r in syms["DB_Conv.Speed"]["reads"])
    assert any(w.get("source") == "scl" and w.get("line") == 4 and w.get("pin") == "assign" for w in syms["DB_Conv.Speed"]["writes"])

    # OutParam => WriteTag
    assert syms["MoveDone"]["classification"] == "write_only"
    assert syms["MoveDone"]["writes"][0]["pin"] == "out_param"
    assert syms["MoveDone"]["writes"][0]["line"] == 10

    # FOR loop variable written
    assert syms["i"]["classification"] == "internal"
    assert any(w.get("pin") == "for_var" and w.get("line") == 7 for w in syms["i"]["writes"])

    # Call site recorded
    assert any(cs.get("source") == "scl" and cs.get("instance") == "InstMove_DB" and cs.get("line") == 10 for cs in xref["call_sites"])

    # Markdown formatting includes SCL:<title>:L<line>
    md = format_xref_markdown(xref)
    assert "SCL:ConveyorSeq:L4" in md
    assert "NW01" in md
