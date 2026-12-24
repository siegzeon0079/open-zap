"""Synthetic tests for Sysmac Studio (Omron NJ/NX) Migration Pack generator."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

from open_zap import generate_sysmac_migration
from open_zap.cli import main as cli_main


def _build_synthetic_project() -> dict:
    return {
        "project_name": "ServoCell",
        "metadata": {"tia_version": "V18"},
        "hardware_mlfbs": ["6ES7 511-1TK01-0AB0", "6SL3 210-5FE10-4UF0"],
        "technology_objects": {
            "types": ["FBT.TO.PositioningAxis"],
            "instances": ["PositioningAxis_1"],
        },
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["Screen_1"], "widgets": []},
        "networks": [
            # NW1: Parallel latch (StartBtn OR MotorLatched) AND NOT StopBtn -> MotorCoil, plus SCoil/RCoil
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "StartBtn"}, "negated": False, "negated_pins": []},
                    {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "MotorLatched"}, "negated": False, "negated_pins": []},
                    {"uid": "3", "kind": "Part", "name": "O", "instance": None, "pins": {}},
                    {"uid": "4", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "StopBtn"}, "negated": True, "negated_pins": ["operand"]},
                    {"uid": "5", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "MotorLatched"}, "negated": False, "negated_pins": []},
                    {"uid": "6", "kind": "Part", "name": "SCoil", "instance": None, "pins": {"operand": "RunLatch"}},
                    {"uid": "7", "kind": "Part", "name": "RCoil", "instance": None, "pins": {"operand": "FaultLatch"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}, {"to_uid": "2", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [
                        {"from_uid": "1", "from_pin": "out", "to_uid": "3", "to_pin": "in1"},
                        {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in2"},
                        {"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in"},
                        {"from_uid": "4", "from_pin": "out", "to_uid": "5", "to_pin": "in"},
                        {"from_uid": "4", "from_pin": "out", "to_uid": "6", "to_pin": "in"},
                        {"from_uid": "4", "from_pin": "out", "to_uid": "7", "to_pin": "in"},
                    ]},
                ],
            },
            # NW2: Move + SEL with dotted DB operand
            {
                "index": 2,
                "nid": "20",
                "elements": [
                    {"uid": "10", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "DoCopy"}, "negated": False, "negated_pins": []},
                    {"uid": "11", "kind": "Part", "name": "Move", "instance": None, "pins": {"in": "DB_calc.positionSD", "out1": "TargetPos"}, "pin_types": {"in": "REAL", "out1": "REAL"}},
                    {"uid": "12", "kind": "Part", "name": "SEL", "instance": None, "pins": {"G": "UseFast", "IN0": "100.0", "IN1": "500.0", "OUT": "CmdVel"}, "pin_types": {"OUT": "REAL"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "10", "to_pin": "in"}, {"to_uid": "12", "to_pin": "EN"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "en"}]},
                ],
            },
            # NW3: MC_POWER (ladder-wired Q_Power -> Enable) + MC_MOVEABSOLUTE (with Direction TODO)
            {
                "index": 3,
                "nid": "30",
                "elements": [
                    {"uid": "20", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "Q_Power"}, "negated": False, "negated_pins": []},
                    {"uid": "21", "kind": "Call", "name": "MC_POWER", "instance": "InstPower_DB", "pins": {"Axis": "PositioningAxis_1", "Status": "AxisReady"}},
                    {"uid": "22", "kind": "Call", "name": "MC_MOVEABSOLUTE", "instance": "InstMoveAbs_DB", "pins": {"Axis": "PositioningAxis_1", "Execute": "StartMove", "Position": "DB_calc.positionSD", "Velocity": "CmdVel", "Direction": "1", "Done": "MoveDone"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "20", "to_pin": "in"}, {"to_uid": "21", "to_pin": "EN"}, {"to_uid": "22", "to_pin": "EN"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "20", "from_pin": "out", "to_uid": "21", "to_pin": "Enable"}]},
                ],
            },
        ],
    }


def test_sysmac_st_translation_and_sanitization() -> None:
    proj = _build_synthetic_project()
    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]

    # Parallel latch + NC contact
    assert "(* Network 01 — NID: 10 *)" in st
    assert "MotorLatched := (StartBtn OR MotorLatched) AND NOT StopBtn;" in st
    assert "RunLatch := TRUE;" in st
    assert "FaultLatch := FALSE;" in st

    # Move + SEL + sanitized dotted DB identifier
    assert "TargetPos := DB_calc_positionSD;" in st
    assert "DB_calc.positionSD" not in st
    assert "CmdVel := SEL(UseFast, 100.0, 500.0);" in st

    # Omron Motion FBs + wired Enable + Direction enum translation + TODO
    assert "InstPower_DB(Enable := Q_Power, Axis := PositioningAxis_1, Status => AxisReady);" in st
    assert "InstMoveAbs_DB(Axis := PositioningAxis_1, Execute := StartMove, Position := DB_calc_positionSD, Velocity := CmdVel, Direction := _mcPositiveDirection, Done => MoveDone);" in st
    assert "(* TODO:" in st
    assert "Direction" in st


def test_sysmac_global_variables_csv_and_checklist() -> None:
    proj = _build_synthetic_project()
    pack = generate_sysmac_migration(proj)

    rows = list(csv.DictReader(io.StringIO(pack["global_variables.csv"])))
    by_name = {r["Name"]: r for r in rows}

    assert "StartBtn" in by_name
    assert by_name["StartBtn"]["DataType"] == "BOOL"
    assert by_name["PositioningAxis_1"]["DataType"] == "_sAXIS_REF"
    assert by_name["DB_calc_positionSD"]["DataType"] == "LREAL"
    assert "DB_calc.positionSD" in by_name["DB_calc_positionSD"]["Comment"]
    assert "InstPower_DB" not in by_name
    assert "InstMoveAbs_DB" not in by_name
    assert "VAR\n    InstMoveAbs_DB : MC_MoveAbsolute;\n    InstPower_DB : MC_Power;\nEND_VAR" in pack["sysmac_program.st"]

    # local_variables.csv contains FB instances with valid CSV schema
    local_rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(pack["local_variables.csv"]))}
    assert local_rows["InstPower_DB"]["DataType"] == "MC_Power"
    assert local_rows["InstMoveAbs_DB"]["DataType"] == "MC_MoveAbsolute"

    # sysmac_ladder_guide.md contains LD blueprints and FB pin tables
    ld = pack["sysmac_ladder_guide.md"]
    assert "MC_Power" in ld
    assert "[|/| StopBtn]" in ld
    assert "(S) RunLatch" in ld

    chk = pack["migration_checklist.md"]
    assert "6ES7 511-1TK01-0AB0" in chk
    assert "6SL3 210-5FE10-4UF0" in chk
    assert "PositioningAxis_1" in chk
    assert "Screen_1" in chk
    assert "Direction" in chk


def test_cli_sysmac_flag_and_subcommand(tmp_path: Path) -> None:
    plf_xml = b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="BtnRun" S="Global"><CS><C NID="1" UID="1"/></CS></ID></GlobalAccess>
  <GlobalAccess><ID RID="2" N="OutLamp" S="Global"><CS><C NID="1" UID="2"/></CS></ID></GlobalAccess>
</IdentXmlPart>
<FlgNet Lang="LAD">
  <Parts>
    <ORef UId="1" RefId="1"/><ORef UId="2" RefId="2"/>
    <Part UId="10" Name="Contact"/><Part UId="11" Name="Coil"/>
  </Parts>
  <Wires>
    <Wire UId="20"><Powerrail/><PCon UId="10" PinName="in"/></Wire>
    <Wire UId="21"><OCon UId="1"/><PCon UId="10" PinName="operand"/></Wire>
    <Wire UId="22"><PCon UId="10" PinName="out"/><PCon UId="11" PinName="in"/></Wire>
    <Wire UId="23"><OCon UId="2"/><PCon UId="11" PinName="operand"/></Wire>
  </Wires>
</FlgNet>
"""
    zap_path = tmp_path / "Mini.zap18"
    with zipfile.ZipFile(zap_path, "w") as zf:
        zf.writestr("Mini.ap18", b"<Document><ProductName>TIA Portal</ProductName></Document>")
        zf.writestr("System/PEData.plf", plf_xml)

    # 1. Default extract with --sysmac
    ext_out = tmp_path / "ext"
    assert cli_main([str(zap_path), "--out", str(ext_out), "--sysmac"]) == 0
    for fname in ("sysmac_program.st", "local_variables.csv", "global_variables.csv", "sysmac_ladder_guide.md", "migration_checklist.md"):
        assert (ext_out / "Mini" / "sysmac" / fname).is_file()

    # 2. Dedicated open-zap sysmac subcommand
    sub_out = tmp_path / "sysmac_only"
    assert cli_main(["sysmac", str(zap_path), "--output", str(sub_out)]) == 0
    for fname in ("sysmac_program.st", "local_variables.csv", "global_variables.csv", "sysmac_ladder_guide.md", "migration_checklist.md"):
        assert (sub_out / fname).is_file()


def test_sysmac_polish_move_sel_types_conditional_en_and_edge_notes() -> None:
    proj = {
        "project_name": "PolishTest",
        "metadata": {"tia_version": "V18"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "101",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "PContact", "instance": None, "pins": {"operand": "TrigIn"}},
                    {"uid": "2", "kind": "Call", "name": "MC_HOME", "instance": "Home_DB", "pins": {"Axis": "Axis1", "Execute": "DoHome"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "EN"}]},
                ],
            },
            {
                "index": 2,
                "nid": "102",
                "elements": [
                    {"uid": "3", "kind": "Part", "name": "Move", "instance": None, "pins": {"in": "5000.0", "out1": "MoveTargetReal"}},
                    {"uid": "4", "kind": "Part", "name": "SEL", "instance": None, "pins": {"G": "SelMode", "IN0": "1", "IN1": "2", "OUT": "SelTargetInt"}},
                    {"uid": "5", "kind": "Part", "name": "Move", "instance": None, "pins": {"in": "1", "out1": "Home_DB.Mode"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "3", "to_pin": "en"}, {"to_uid": "4", "to_pin": "EN"}, {"to_uid": "5", "to_pin": "en"}], "pcon_links": []},
                ],
            },
        ],
    }
    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]
    chk = pack["migration_checklist.md"]

    # Local VAR block has Home_DB : MC_Home; CSV does not
    assert "Home_DB : MC_Home;" in st
    rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(pack["global_variables.csv"]))}
    assert "Home_DB" not in rows

    # Type propagation on Move (LREAL) and SEL (DINT)
    assert rows["MoveTargetReal"]["DataType"] == "LREAL"
    assert rows["SelTargetInt"]["DataType"] == "DINT"

    # Conditional EN wraps FB call in IF ... THEN ... END_IF; using auto-generated R_TRIG.Q
    assert "R_TRIG_NW01_1(Clk := TrigIn);" in st
    assert "IF R_TRIG_NW01_1.Q THEN\n    Home_DB(Axis := Axis1, Execute := DoHome);\nEND_IF;" in st

    local_rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(pack["local_variables.csv"]))}
    assert local_rows["R_TRIG_NW01_1"]["DataType"] == "R_TRIG"
    assert local_rows["Home_DB"]["DataType"] == "MC_Home"

    # LD guide notes inline edge contact option
    ld = pack["sysmac_ladder_guide.md"]
    assert "[|↑| TrigIn]" in ld

    # Dotted FB input pin assignment TODO
    assert "Sysmac ST disallows external assignment to FB input pins" in st
    assert "Sysmac ST disallows external assignment to FB input pins" in chk


def test_sysmac_forward_fb_output_dot_access_and_negative_kinematics() -> None:
    proj = {
        "project_name": "ThreeAxisDemo",
        "metadata": {"tia_version": "V18"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": ["PositioningAxis_3"]},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            # NW1 references MC_MOVEVELOCITY_DB_3.InVelocity BEFORE NW2 declares MC_MOVEVELOCITY_DB_3
            {
                "index": 1,
                "nid": "10",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "MC_MOVEVELOCITY_DB_3.InVelocity"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "AxisAtSpeed"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
                ],
            },
            # NW2 calls MC_MOVEVELOCITY with Direction := 1 and Deceleration := -1.0
            {
                "index": 2,
                "nid": "20",
                "elements": [
                    {
                        "uid": "10",
                        "kind": "Call",
                        "name": "MC_MOVEVELOCITY",
                        "instance": "MC_MOVEVELOCITY_DB_3",
                        "pins": {
                            "Axis": "PositioningAxis_3",
                            "Execute": "StartVel",
                            "Velocity": "100.0",
                            "Deceleration": "-1.0",
                            "Direction": "1",
                        },
                    }
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "10", "to_pin": "EN"}], "pcon_links": []},
                ],
            },
        ],
    }
    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]
    chk = pack["migration_checklist.md"]
    rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(pack["global_variables.csv"]))}

    # a) Forward-referenced FB output pin preserves dot-access and is excluded from CSV
    assert "AxisAtSpeed := MC_MOVEVELOCITY_DB_3.InVelocity;" in st
    assert "MC_MOVEVELOCITY_DB_3_InVelocity" not in st
    assert "MC_MOVEVELOCITY_DB_3_InVelocity" not in rows

    # b) MC_MoveVelocity Direction enum translation + TODO and negative Deceleration (>= 0.0) TODO
    assert "Direction := _mcPositiveDirection" in st
    assert "Direction enum mapping" in st
    assert "Direction enum mapping" in chk
    assert "Deceleration := -1.0" in st
    assert "Deceleration := -1.0" in chk
    assert ">= 0.0" in st
    assert ">= 0.0" in chk

    # c) Direction := 0 translates to _mcCurrentDirection
    proj["networks"][1]["elements"][0]["pins"]["Direction"] = "0"
    pack0 = generate_sysmac_migration(proj)
    assert "Direction := _mcCurrentDirection" in pack0["sysmac_program.st"]


def test_sysmac_excludes_graph_internals_inlines_comparators_and_emits_case_sfc() -> None:
    proj = {
        "project_name": "GraphAndCmpDemo",
        "metadata": {"tia_version": "V18"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            # Empty network should be skipped
            {"index": 1, "nid": "1", "elements": [], "wires": []},
            # GRAPH internal coils (TrCoil, SvCoil, IlCoil) should be excluded from ST & CSV
            {
                "index": 2,
                "nid": "2",
                "is_graph_transition": True,
                "is_graph_internal": True,
                "elements": [{"uid": "10", "kind": "Part", "name": "TrCoil", "pins": {"operand": "Trans1"}}],
                "wires": [],
            },
            {
                "index": 3,
                "nid": "3",
                "is_graph_internal": True,
                "elements": [{"uid": "11", "kind": "Part", "name": "SvCoil", "pins": {"operand": "Supv1"}}],
                "wires": [],
            },
            {
                "index": 4,
                "nid": "4",
                "is_graph_internal": True,
                "elements": [{"uid": "12", "kind": "Part", "name": "IlCoil", "pins": {"operand": "Ilck1"}}],
                "wires": [],
            },
            # Pure LAD network with inline comparator parts (Gt, Lt, Eq)
            {
                "index": 5,
                "nid": "5",
                "elements": [
                    {"uid": "20", "kind": "Part", "name": "Gt", "pins": {"in1": "TempAct", "in2": "TempMax"}},
                    {"uid": "21", "kind": "Part", "name": "Coil", "pins": {"operand": "OverTemp"}},
                    {"uid": "22", "kind": "Part", "name": "Lt", "pins": {"in1": "Level", "in2": "10"}},
                    {"uid": "23", "kind": "Part", "name": "Eq", "pins": {"in1": "Mode", "in2": "2"}},
                    {"uid": "24", "kind": "Part", "name": "Coil", "pins": {"operand": "RefillReq"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "20", "to_pin": "in"}, {"to_uid": "22", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [
                        {"from_uid": "20", "from_pin": "out", "to_uid": "21", "to_pin": "in"},
                        {"from_uid": "22", "from_pin": "out", "to_uid": "23", "to_pin": "in"},
                        {"from_uid": "23", "from_pin": "out", "to_uid": "24", "to_pin": "in"},
                    ]},
                ],
            },
        ],
        "graph_blocks": [
            {
                "name": "FillSeq",
                "steps": [
                    {"number": 1, "name": "Idle", "init": True, "actions": []},
                    {"number": 2, "name": "Filling", "init": False, "actions": [{"qualifier": "N", "target": "ValveOpen"}]},
                ],
                "transitions": [
                    {"number": 1, "name": "StartFill", "condition": "StartBtn"},
                    {"number": 2, "name": "FillDone", "condition": "TankFull"},
                ],
                "connections": [
                    {"from_kind": "step", "from_no": 1, "to_kind": "transition", "to_no": 1},
                    {"from_kind": "transition", "from_no": 1, "to_kind": "step", "to_no": 2},
                    {"from_kind": "step", "from_no": 2, "to_kind": "transition", "to_no": 2},
                    {"from_kind": "transition", "from_no": 2, "to_kind": "step", "to_no": 1},
                ],
            }
        ],
    }

    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]
    local_csv = pack["local_variables.csv"]
    guide = pack["sysmac_ladder_guide.md"]

    # 1. No GRAPH internal coil instances anywhere
    for forbidden in ("TrCoil_Inst_", "SvCoil_Inst_", "IlCoil_Inst_", "Gt_Inst_", "Lt_Inst_", "Eq_Inst_"):
        assert forbidden not in st
        assert forbidden not in local_csv
        assert forbidden not in guide

    # 2. Inline ST comparators
    assert "OverTemp := (TempAct > TempMax);" in st
    assert "RefillReq := (Level < 10) AND (Mode = 2);" in st

    # 3. GRAPH SFC emitted as CASE state machine + step register in VAR & local_variables.csv
    assert "FillSeq_Step : INT := 1;" in st
    assert "CASE FillSeq_Step OF" in st
    assert "IF StartBtn THEN" in st
    assert "FillSeq_Step := 2;" in st
    assert "ValveOpen := TRUE; (* N *)" in st
    assert "END_CASE;" in st

    local_rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(local_csv))}
    assert local_rows["FillSeq_Step"]["DataType"] == "INT"
    assert local_rows["FillSeq_Step"]["InitialValue"] == "1"
    assert "**Networks:** 1" in guide


def test_render_network_st_lad_fbd_and_empty() -> None:
    from open_zap import render_network_st

    lad_nw = {
        "index": 1,
        "nid": "10",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}, "negated_pins": []},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
        ],
    }
    fbd_nw = {
        "index": 2,
        "nid": "20",
        "language": "FBD_CLASSIC",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "A", "pins": {"in1": "PermA", "in2": "PermB"}, "negated_pins": ["in2"]},
            {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "ValveCmd"}, "negated_pins": []},
        ],
        "wires": [
            {"powerrail": False, "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
        ],
    }
    empty_fbd = {"index": 3, "language": "FBD_CLASSIC", "elements": [], "wires": []}

    lad_st = render_network_st(lad_nw)
    assert "MotorOut := StartBtn;" in lad_st

    fbd_st = render_network_st(fbd_nw)
    assert "ValveCmd := PermA AND NOT (PermB);" in fbd_st

    empty_st = render_network_st(empty_fbd)
    assert "(* Empty network *)" in empty_st


def test_standard_iec_fbs_no_vendor_todo_and_ctu_output_arrows() -> None:
    proj = {
        "project_name": "IecFbDemo",
        "metadata": {"tia_version": "V19"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {
                        "uid": "1",
                        "kind": "Call",
                        "name": "CTU",
                        "instance": "IEC_Counter_0_DB",
                        "pins": {
                            "CU": "PartPulse",
                            "R": "ResetCount",
                            "PV": "10",
                            "Q": "BatchDone",
                            "CV": "PartCount",
                        },
                    }
                ],
                "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "EN"}], "pcon_links": []}],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "LAD",
                "elements": [
                    {
                        "uid": "2",
                        "kind": "Call",
                        "name": "TON",
                        "instance": "IEC_Timer_0_DB",
                        "pins": {
                            "IN": "RunCmd",
                            "PT": "T#5s",
                            "Q": "TimerDone",
                            "ET": "ElapsedTime",
                        },
                    }
                ],
                "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "2", "to_pin": "EN"}], "pcon_links": []}],
            },
            {
                "index": 3,
                "nid": "30",
                "language": "LAD",
                "elements": [
                    {
                        "uid": "3",
                        "kind": "Call",
                        "name": "MB_CLIENT",
                        "instance": "MB_Client_DB",
                        "pins": {"REQ": "SendReq"},
                    }
                ],
                "wires": [{"powerrail": True, "powerrail_links": [{"to_uid": "3", "to_pin": "EN"}], "pcon_links": []}],
            },
        ],
    }

    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]
    chk = pack["migration_checklist.md"]
    global_rows = {r["Name"]: r for r in csv.DictReader(io.StringIO(pack["global_variables.csv"]))}

    # Standard IEC CTU & TON emit cleanly with output arrows (=>) and no vendor TODO
    assert "IEC_Counter_0_DB(CU := PartPulse, R := ResetCount, PV := 10, Q => BatchDone, CV => PartCount);" in st
    assert "IEC_Timer_0_DB(IN := RunCmd, PT := T#5s, Q => TimerDone, ET => ElapsedTime);" in st
    assert "Map vendor FB 'CTU'" not in st
    assert "Map vendor FB 'TON'" not in st
    assert "Map vendor FB 'CTU'" not in chk
    assert "Map vendor FB 'TON'" not in chk

    # Pin type inference
    assert global_rows["PartPulse"]["DataType"] == "BOOL"
    assert global_rows["ResetCount"]["DataType"] == "BOOL"
    assert global_rows["PartCount"]["DataType"] == "DINT"

    # Vendor FB still emits TODO
    assert "Map vendor FB 'MB_CLIENT'" in st
    assert "Map vendor FB 'MB_CLIENT'" in chk


def test_lad_math_convert_pbox_reset_timer_not_and_limit() -> None:
    proj = {
        "project_name": "LadAuditUpgrades",
        "metadata": {"tia_version": "V19"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "CalcEn"}},
                    {"uid": "2", "kind": "Part", "name": "Mul", "pins": {"in1": "SpeedCmd", "in2": "GearRatio", "out": "AxisSpeed"}},
                    {"uid": "3", "kind": "Part", "name": "Add", "pins": {"in1": "AxisSpeed", "in2": "OffsetVal", "out": "FinalSpeed"}},
                    {"uid": "4", "kind": "Part", "name": "Convert", "pins": {"in": "FinalSpeed", "out": "FinalSpeedReal"}, "pin_types": {"out": "REAL"}},
                    {"uid": "5", "kind": "Part", "name": "LIMIT", "pins": {"MN": "0.0", "IN": "FinalSpeedReal", "MX": "100.0", "OUT": "ClampedSpeed"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {
                        "powerrail": False,
                        "powerrail_links": [],
                        "pcon_links": [
                            {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "en"},
                            {"from_uid": "1", "from_pin": "out", "to_uid": "3", "to_pin": "en"},
                            {"from_uid": "1", "from_pin": "out", "to_uid": "4", "to_pin": "en"},
                            {"from_uid": "1", "from_pin": "out", "to_uid": "5", "to_pin": "en"},
                        ],
                    },
                ],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "LAD",
                "elements": [
                    {"uid": "10", "kind": "Part", "name": "Contact", "pins": {"operand": "StartSig"}},
                    {"uid": "11", "kind": "Part", "name": "PBox", "pins": {"operand": "EdgeMem1"}},
                    {"uid": "12", "kind": "Part", "name": "Not", "pins": {}},
                    {"uid": "13", "kind": "Part", "name": "Coil", "pins": {"operand": "NegPulseOut"}},
                    {"uid": "14", "kind": "Part", "name": "ResetIECTimerCoil", "pins": {"operand": "DelayT_DB"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "10", "to_pin": "in"}], "pcon_links": []},
                    {
                        "powerrail": False,
                        "powerrail_links": [],
                        "pcon_links": [
                            {"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in"},
                            {"from_uid": "11", "from_pin": "out", "to_uid": "12", "to_pin": "in"},
                            {"from_uid": "12", "from_pin": "out", "to_uid": "13", "to_pin": "in"},
                            {"from_uid": "11", "from_pin": "out", "to_uid": "14", "to_pin": "in"},
                        ],
                    },
                ],
            },
        ],
    }

    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]

    assert "AxisSpeed := (SpeedCmd * GearRatio);" in st
    assert "FinalSpeed := (AxisSpeed + OffsetVal);" in st
    assert "FinalSpeedReal := FinalSpeed; (* Convert *)" in st
    assert "ClampedSpeed := LIMIT(MN := 0.0, IN := FinalSpeedReal, MX := 100.0);" in st
    assert "EdgeMem1(Clk := StartSig);" in st
    assert "NegPulseOut := NOT (EdgeMem1.Q);" in st
    assert "DelayT_DB(IN := FALSE, PT := T#0s);" in st
    assert "EdgeMem1 : R_TRIG;" in st

    for forbidden in ("Mul_Inst_", "Add_Inst_", "Convert_Inst_", "PBox_Inst_", "Not_Inst_", "ResetIECTimerCoil_Inst_", "Map vendor FB 'LIMIT'"):
        assert forbidden not in st


def test_fbd_ton_math_and_move_translation() -> None:
    proj = {
        "project_name": "FbdAuditUpgrades",
        "metadata": {"tia_version": "V21"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "FBD_CLASSIC",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "TON", "instance": "RunDelay_DB", "pins": {"IN": "MotorCmd", "PT": "T#3s"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "TimerOut1"}, "negated_pins": []},
                    {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "TimerOutInv"}, "negated_pins": ["in"]},
                    {"uid": "4", "kind": "Part", "name": "Add", "pins": {"in1": "RpmBase", "in2": "RpmTrim", "out": "RpmSum"}},
                    {"uid": "5", "kind": "Part", "name": "Sub", "pins": {"in1": "RpmSum", "in2": "100", "out": "RpmNet"}},
                    {"uid": "6", "kind": "Part", "name": "Move", "pins": {"in": "RpmNet", "out1": "RpmTarget"}},
                ],
                "wires": [
                    {
                        "powerrail": False,
                        "pcon_links": [
                            {"from_uid": "1", "from_pin": "Q", "to_uid": "2", "to_pin": "in"},
                            {"from_uid": "1", "from_pin": "Q", "to_uid": "3", "to_pin": "in"},
                        ],
                    }
                ],
            }
        ],
    }

    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]

    assert "RunDelay_DB : TON;" in st
    assert "RunDelay_DB(IN := MotorCmd, PT := T#3s);" in st
    assert "TimerOut1 := RunDelay_DB.Q;" in st
    assert "TimerOutInv := NOT (RunDelay_DB.Q);" in st
    assert "RpmSum := (RpmBase + RpmTrim);" in st
    assert "RpmNet := (RpmSum - 100);" in st
    assert "RpmTarget := RpmNet;" in st
    assert "Unterminated FBD expression" not in st
    assert "TO := TON;" not in st



