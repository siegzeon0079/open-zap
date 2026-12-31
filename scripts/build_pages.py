"""
build_pages.py — Pure-stdlib static site generator for the open-zap GitHub Pages
ISA-101 web app and 100% client-side Pyodide WebAssembly inspector.

Usage:
    python scripts/build_pages.py --out _site
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
PKG_DIR = SRC_DIR / "open_zap"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from open_zap import render_html_dossier


def _demo_servo_station() -> dict[str, Any]:
    return {
        "project_name": "ServoStation_Demo",
        "source": "demo/servo_station",
        "out_slug": "servo_station",
        "metadata": {"ap_file": "ServoStation.ap18", "tia_version": "V18", "products": ["TIA Portal V18"]},
        "plf_stats": {
            "plf_bytes": 0,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 0,
            "unique_rids": 0,
            "resolved_refs": 14,
            "total_refs": 14,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [
            "6ES7 511-1TK01-0AB0",
            "6SL3 210-5FE10-4UF0",
            "6ES7 131-6BF01-0BA0",
        ],
        "technology_objects": {
            "types": ["FBT.TO.SMC.TO_PositioningAxis.V6.0"],
            "instances": ["PositioningAxis_1"],
        },
        "hmi_inventory": {
            "has_hmi_runtime_file": False,
            "screens": ["MainOverview", "AxisManual"],
            "widgets": [],
        },
        "tag_addresses": [],
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "StartBtn"}, "negated": False, "negated_pins": []},
                    {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "RunSeal"}, "negated": False, "negated_pins": []},
                    {"uid": "3", "kind": "Part", "name": "O", "instance": None, "pins": {}, "negated": False, "negated_pins": []},
                    {"uid": "4", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "EStopOk"}, "negated": True, "negated_pins": ["operand"]},
                    {"uid": "5", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "RunSeal"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w1", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "1", "to_pin": "in", "negated": False}, {"to_uid": "2", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w2", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "3", "to_pin": "in1", "negated": False}, {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in2", "negated": False}, {"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in", "negated": False}, {"from_uid": "4", "from_pin": "out", "to_uid": "5", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["StartBtn", "RunSeal", "EStopOk"],
                "operand_details": [],
            },
            {
                "index": 2,
                "nid": "20",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "10", "kind": "Call", "name": "MC_POWER", "instance": "MC_POWER_DB", "pins": {"Axis": "PositioningAxis_1", "Enable": "RunSeal", "StopMode": "0", "Status": "DriveReady"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w10", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "10", "to_pin": "en", "negated": False}], "pcon_links": [], "ocon_links": []},
                ],
                "operands": ["PositioningAxis_1", "RunSeal", "0", "DriveReady"],
                "operand_details": [],
            },
            {
                "index": 3,
                "nid": "30",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "20", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "HomeCmd"}, "negated": False, "negated_pins": []},
                    {"uid": "21", "kind": "Call", "name": "MC_HOME", "instance": "MC_HOME_DB", "pins": {"Axis": "PositioningAxis_1", "Execute": "HomeCmd", "Position": "0.0", "Done": "AxisHomed"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w20", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "20", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w21", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "20", "from_pin": "out", "to_uid": "21", "to_pin": "en", "negated": False}], "ocon_links": []},
                ],
                "operands": ["HomeCmd", "PositioningAxis_1", "0.0", "AxisHomed"],
                "operand_details": [],
            },
            {
                "index": 4,
                "nid": "40",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "30", "kind": "Part", "name": "SEL", "instance": None, "pins": {"G": "HighSpeedMode", "IN0": "SlowSpeed", "IN1": "FastSpeed", "OUT": "TargetVel"}, "negated": False, "negated_pins": []},
                    {"uid": "31", "kind": "Part", "name": "Move", "instance": None, "pins": {"in": "TargetVel", "out1": "ActiveVel"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w30", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "30", "to_pin": "en", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w31", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "30", "from_pin": "eno", "to_uid": "31", "to_pin": "en", "negated": False}], "ocon_links": []},
                ],
                "operands": ["HighSpeedMode", "SlowSpeed", "FastSpeed", "TargetVel", "ActiveVel"],
                "operand_details": [],
            },
            {
                "index": 5,
                "nid": "50",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    # Intentional OZ003 warning: Execute is constant TRUE
                    {"uid": "40", "kind": "Call", "name": "MC_MOVEVELOCITY", "instance": "MC_MOVEVEL_DB", "pins": {"Axis": "PositioningAxis_1", "Execute": "TRUE", "Velocity": "ActiveVel", "InVelocity": "AtSpeed"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w40", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "40", "to_pin": "en", "negated": False}], "pcon_links": [], "ocon_links": []},
                ],
                "operands": ["PositioningAxis_1", "TRUE", "ActiveVel", "AtSpeed"],
                "operand_details": [],
            },
        ],
        "scl_blocks": [],
    }


def _demo_conveyor_scl_lad() -> dict[str, Any]:
    state_machine_scl = (
        "// Conveyor cycle state machine\n"
        "IF NOT SafetyOK THEN\n"
        "    State := 0;\n"
        "    ConveyorEnable := FALSE;\n"
        "END_IF;\n"
        "\n"
        "CASE State OF\n"
        "    0: // Idle\n"
        "        IF StartCycle AND SafetyOK THEN\n"
        "            State := 10;\n"
        "        END_IF;\n"
        "    10: // Feed\n"
        "        ConveyorEnable := TRUE;\n"
        "        IF PartAtSensor THEN\n"
        "            State := 20;\n"
        "        END_IF;\n"
        "    20: // Transfer complete\n"
        "        ConveyorEnable := FALSE;\n"
        "        CycleDone := TRUE;\n"
        "        State := 0;\n"
        "END_CASE;"
    )
    interlock_scl = (
        "// Safety interlock evaluation\n"
        "IF GuardClosed AND NOT EStopTrip THEN\n"
        "    InterlockReady := TRUE;\n"
        "ELSE\n"
        "    InterlockReady := FALSE;\n"
        "END_IF;"
    )
    return {
        "project_name": "Conveyor_SCL_LAD_Demo",
        "source": "demo/conveyor_scl_lad",
        "out_slug": "conveyor_scl_lad",
        "metadata": {"ap_file": "ConveyorCell.ap20", "tia_version": "V20", "products": ["TIA Portal V20"]},
        "plf_stats": {
            "plf_bytes": 0,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 0,
            "unique_rids": 0,
            "resolved_refs": 5,
            "total_refs": 5,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": ["6ES7 513-1AL02-0AB0", "6ES7 132-6BF01-0BA0"],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["ConveyorOverview"], "widgets": []},
        "tag_addresses": [],
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "GuardClosed"}, "negated": False, "negated_pins": []},
                    {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "EStopTrip"}, "negated": True, "negated_pins": ["operand"]},
                    {"uid": "3", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "SafetyOK"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w1", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "1", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w2", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in", "negated": False}, {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["GuardClosed", "EStopTrip", "SafetyOK"],
                "operand_details": [],
            },
            {
                "index": 2,
                "nid": "20",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "4", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "SafetyOK"}, "negated": False, "negated_pins": []},
                    {"uid": "5", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "ConveyorEnable"}, "negated": False, "negated_pins": []},
                    {"uid": "6", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "MotorRunCmd"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w3", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "4", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w4", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "4", "from_pin": "out", "to_uid": "5", "to_pin": "in", "negated": False}, {"from_uid": "5", "from_pin": "out", "to_uid": "6", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["SafetyOK", "ConveyorEnable", "MotorRunCmd"],
                "operand_details": [],
            },
        ],
        "scl_blocks": [
            {
                "index": 1,
                "name": "Conveyor_StateMachine",
                "inferred_name": "Conveyor_StateMachine",
                "source": "DEMO",
                "version": "2.0",
                "line_count": len(state_machine_scl.splitlines()),
                "code": state_machine_scl,
                "symbols": ["SafetyOK", "State", "ConveyorEnable", "StartCycle", "PartAtSensor", "CycleDone"],
                "calls": [],
            },
            {
                "index": 2,
                "name": "Safety_Interlock",
                "inferred_name": "Safety_Interlock",
                "source": "DEMO",
                "version": "2.0",
                "line_count": len(interlock_scl.splitlines()),
                "code": interlock_scl,
                "symbols": ["GuardClosed", "EStopTrip", "InterlockReady"],
                "calls": [],
            },
        ],
    }


def _demo_graph_sfc() -> dict[str, Any]:
    """Synthetic clean-room TIA Portal GRAPH SFC sequencer demo (zero real archives)."""
    graph_block = {
        "name": "Packaging_Sequencer",
        "block_id": "FB_PackSeq",
        "source": "demo/graph_sfc",
        "step_count": 5,
        "transition_count": 6,
        "branch_count": 2,
        "jump_count": 1,
        "linked_conditions": 6,
        "steps": [
            {
                "number": 1,
                "uid": "100001",
                "ref_id": "1",
                "name": "Idle_Home",
                "init": True,
                "actions": [{"qualifier": "N", "target": "ReadyLamp", "event": "", "raw": ""}],
            },
            {
                "number": 2,
                "uid": "100002",
                "ref_id": "11",
                "name": "Clamp_Part",
                "init": False,
                "actions": [{"qualifier": "S", "target": "ClampValve", "event": "", "raw": ""}],
            },
            {
                "number": 3,
                "uid": "100003",
                "ref_id": "13",
                "name": "Seal_Standard",
                "init": False,
                "actions": [{"qualifier": "N", "target": "HeaterStd", "event": "", "raw": ""}],
            },
            {
                "number": 4,
                "uid": "100004",
                "ref_id": "15",
                "name": "Seal_Heavy",
                "init": False,
                "actions": [{"qualifier": "N", "target": "HeaterHigh", "event": "", "raw": ""}],
            },
            {
                "number": 5,
                "uid": "100005",
                "ref_id": "17",
                "name": "Eject_Release",
                "init": False,
                "actions": [
                    {"qualifier": "R", "target": "ClampValve", "event": "", "raw": ""},
                    {"qualifier": "N", "target": "EjectPusher", "event": "", "raw": ""},
                ],
            },
        ],
        "transitions": [
            {
                "number": 1,
                "uid": "200001",
                "ref_id": "2",
                "name": "StartCond",
                "condition": "AutoMode AND PartPresent AND NOT EStop",
                "operands": ["AutoMode", "PartPresent", "EStop"],
                "network_index": 1,
            },
            {
                "number": 2,
                "uid": "200002",
                "ref_id": "12",
                "name": "StdSelected",
                "condition": "ClampClosed AND NOT HeavyMode",
                "operands": ["ClampClosed", "HeavyMode"],
                "network_index": 2,
            },
            {
                "number": 3,
                "uid": "200003",
                "ref_id": "14",
                "name": "HeavySelected",
                "condition": "ClampClosed AND HeavyMode",
                "operands": ["ClampClosed", "HeavyMode"],
                "network_index": 3,
            },
            {
                "number": 4,
                "uid": "200004",
                "ref_id": "16",
                "name": "StdDone",
                "condition": "SealTimerStd.Q",
                "operands": ["SealTimerStd.Q"],
                "network_index": 4,
            },
            {
                "number": 5,
                "uid": "200005",
                "ref_id": "18",
                "name": "HeavyDone",
                "condition": "SealTimerHeavy.Q",
                "operands": ["SealTimerHeavy.Q"],
                "network_index": 5,
            },
            {
                "number": 6,
                "uid": "200006",
                "ref_id": "20",
                "name": "CycleClear",
                "condition": "EjectRetracted AND NOT PartPresent",
                "operands": ["EjectRetracted", "PartPresent"],
                "network_index": 6,
            },
        ],
        "branches": [
            {"number": 1, "type": "AltBegin", "cardinality": 2},
            {"number": 2, "type": "AltEnd", "cardinality": 2},
        ],
        "connections": [
            {"from_kind": "Step", "from_no": 1, "from_port": "", "to_kind": "Transition", "to_no": 1, "to_port": "", "link_type": ""},
            {"from_kind": "Transition", "from_no": 1, "from_port": "", "to_kind": "Step", "to_no": 2, "to_port": "", "link_type": ""},
            {"from_kind": "Step", "from_no": 2, "from_port": "", "to_kind": "Branch", "to_no": 1, "to_port": "", "link_type": ""},
            {"from_kind": "Branch", "from_no": 1, "from_port": "1", "to_kind": "Transition", "to_no": 2, "to_port": "", "link_type": ""},
            {"from_kind": "Branch", "from_no": 1, "from_port": "2", "to_kind": "Transition", "to_no": 3, "to_port": "", "link_type": ""},
            {"from_kind": "Transition", "from_no": 2, "from_port": "", "to_kind": "Step", "to_no": 3, "to_port": "", "link_type": ""},
            {"from_kind": "Transition", "from_no": 3, "from_port": "", "to_kind": "Step", "to_no": 4, "to_port": "", "link_type": ""},
            {"from_kind": "Step", "from_no": 3, "from_port": "", "to_kind": "Transition", "to_no": 4, "to_port": "", "link_type": ""},
            {"from_kind": "Step", "from_no": 4, "from_port": "", "to_kind": "Transition", "to_no": 5, "to_port": "", "link_type": ""},
            {"from_kind": "Transition", "from_no": 4, "from_port": "", "to_kind": "Branch", "to_no": 2, "to_port": "1", "link_type": ""},
            {"from_kind": "Transition", "from_no": 5, "from_port": "", "to_kind": "Branch", "to_no": 2, "to_port": "2", "link_type": ""},
            {"from_kind": "Branch", "from_no": 2, "from_port": "", "to_kind": "Step", "to_no": 5, "to_port": "", "link_type": ""},
            {"from_kind": "Step", "from_no": 5, "from_port": "", "to_kind": "Transition", "to_no": 6, "to_port": "", "link_type": ""},
            {"from_kind": "Transition", "from_no": 6, "from_port": "", "to_kind": "Step", "to_no": 1, "to_port": "", "link_type": "Jump"},
        ],
        "chains": [
            {"chain_index": 1, "initial_step": 1, "steps": [1, 2, 3, 4, 5], "transitions": [1, 2, 3, 4, 5, 6]},
        ],
    }
    return {
        "project_name": "Packaging_GRAPH_SFC_Demo",
        "source": "demo/graph_sfc",
        "out_slug": "graph_sfc_demo",
        "metadata": {"ap_file": "PackagingCell.ap18", "tia_version": "V18", "products": ["TIA Portal V18"]},
        "plf_stats": {
            "plf_bytes": 0,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 1,
            "unique_rids": 11,
            "resolved_refs": 11,
            "total_refs": 11,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": ["6ES7 515-2AM02-0AB0", "6ES7 131-6BF01-0BA0", "6ES7 132-6BF01-0BA0"],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["SequencerOverview"], "widgets": []},
        "tag_addresses": [],
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [graph_block],
    }


def _demo_packaging_cell_hmi() -> dict[str, Any]:
    """Synthetic clean-room TIA Portal Packaging Cell (HMI + HW + Lint) demo."""
    overview_widgets = [
        {"name": "Header_Title", "class": "TextField", "caption": "PACKAGING CELL — OVERVIEW", "left": 16, "top": 12, "width": 768, "height": 44},
        {"name": "Btn_AutoStart", "class": "Button", "caption": "AUTO START", "left": 24, "top": 80, "width": 160, "height": 64},
        {"name": "Btn_StopCycle", "class": "Button", "caption": "CYCLE STOP", "left": 204, "top": 80, "width": 160, "height": 64},
        {"name": "Btn_HomeAxis", "class": "Button", "caption": "HOME SEAL AXIS", "left": 384, "top": 80, "width": 170, "height": 64},
        {"name": "Lamp_Run", "class": "Circle", "caption": "RUN", "left": 600, "top": 86, "width": 52, "height": 52},
        {"name": "Lamp_Fault", "class": "Circle", "caption": "FLT", "left": 680, "top": 86, "width": 52, "height": 52},
        {"name": "IO_SealTemp", "class": "IOField", "caption": "185.0 °C", "left": 24, "top": 180, "width": 220, "height": 48},
        {"name": "IO_PackCount", "class": "IOField", "caption": "1420 pcs", "left": 268, "top": 180, "width": 220, "height": 48},
        {"name": "IO_LineSpeed", "class": "IOField", "caption": "45.0 ppm", "left": 512, "top": 180, "width": 220, "height": 48},
        {"name": "Txt_Status", "class": "TextField", "caption": "S210 SealAxis Ready — KTP700 Basic", "left": 24, "top": 264, "width": 708, "height": 52},
    ]
    recipe_widgets = [
        {"name": "Recipe_Header", "class": "TextField", "caption": "RECIPE & SEAL PARAMETERS", "left": 16, "top": 12, "width": 768, "height": 44},
        {"name": "IO_TempSP", "class": "IOField", "caption": "Temp SP: 185 °C", "left": 24, "top": 88, "width": 240, "height": 48},
        {"name": "IO_DwellMs", "class": "IOField", "caption": "Dwell: 350 ms", "left": 288, "top": 88, "width": 240, "height": 48},
        {"name": "Btn_LoadRecipe", "class": "Button", "caption": "LOAD RECIPE", "left": 24, "top": 172, "width": 180, "height": 60},
        {"name": "Btn_SaveRecipe", "class": "Button", "caption": "SAVE RECIPE", "left": 228, "top": 172, "width": 180, "height": 60},
        {"name": "Btn_BackMain", "class": "Button", "caption": "OVERVIEW", "left": 584, "top": 388, "width": 180, "height": 60},
    ]
    return {
        "project_name": "PackagingCell_HMI_HW_Demo",
        "source": "demo/packaging_cell_hmi",
        "out_slug": "packaging_cell_hmi",
        "metadata": {"ap_file": "PackagingCell.ap19", "tia_version": "V19", "products": ["TIA Portal V19", "WinCC Basic V19"]},
        "plf_stats": {
            "plf_bytes": 0,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 1,
            "unique_rids": 12,
            "resolved_refs": 12,
            "total_refs": 12,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [
            "6ES7 515-2AM02-0AB0",
            "6ES7 155-6AU01-0BN0",
            "6SL3 210-5HB10-4UF0",
            "6AV2 123-2GB03-0AX0",
        ],
        "technology_objects": {
            "types": ["FBT.TO.SMC.TO_PositioningAxis.V6.0"],
            "instances": ["SealAxis_1", "FeedAxis_2"],
        },
        "hmi_inventory": {
            "has_hmi_runtime_file": True,
            "screens": ["PackagingOverview", "RecipeControl"],
            "widgets": [w["name"] for w in overview_widgets + recipe_widgets],
            "widget_details": overview_widgets + recipe_widgets,
            "screen_layouts": [
                {"name": "PackagingOverview", "width": 800, "height": 480, "widgets": overview_widgets},
                {"name": "RecipeControl", "width": 800, "height": 480, "widgets": recipe_widgets},
            ],
            "captions": [
                "PACKAGING CELL — OVERVIEW",
                "AUTO START",
                "CYCLE STOP",
                "HOME SEAL AXIS",
                "RECIPE & SEAL PARAMETERS",
                "LOAD RECIPE",
                "SAVE RECIPE",
            ],
            "button_captions": ["AUTO START", "CYCLE STOP", "HOME SEAL AXIS", "LOAD RECIPE", "SAVE RECIPE", "OVERVIEW"],
            "hmi_tags": ["HMI_AutoStart", "HMI_CycleStop", "HMI_SealTempSP", "HMI_PackCount", "SealHeaterCmd"],
            "plc_tag_links": [
                {"tag": "HMI_AutoStart", "networks": [1]},
                {"tag": "SealHeaterCmd", "networks": [1, 2]},
                {"tag": "FaultLatch", "networks": [2]},
            ],
            "popup_screens": 1,
        },
        "tag_addresses": [
            {"name": "HMI_AutoStart", "address": "%I0.0"},
            {"name": "SafetyGateOK", "address": "%I0.1"},
            {"name": "HeaterTempOK", "address": "%I0.2"},
            {"name": "SealHeaterCmd", "address": "%Q0.0"},
            {"name": "ConveyorRunOut", "address": "%Q0.1"},
            {"name": "FaultLatch", "address": "%M10.0"},
        ],
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "HMI_AutoStart"}, "negated": False, "negated_pins": []},
                    {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "SafetyGateOK"}, "negated": False, "negated_pins": []},
                    {"uid": "3", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "SealHeaterCmd"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w1", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "1", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w2", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in", "negated": False}, {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["HMI_AutoStart", "SafetyGateOK", "SealHeaterCmd"],
                "operand_details": [],
            },
            {
                "index": 2,
                "nid": "20",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    # Intentional OZ001 (duplicate Coil on SealHeaterCmd) + OZ002 (unpaired SCoil on FaultLatch)
                    {"uid": "10", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "HeaterTempOK"}, "negated": True, "negated_pins": ["operand"]},
                    {"uid": "11", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "SealHeaterCmd"}, "negated": False, "negated_pins": []},
                    {"uid": "12", "kind": "Part", "name": "SCoil", "instance": None, "pins": {"operand": "FaultLatch"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w10", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "10", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w11", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in", "negated": False}, {"from_uid": "11", "from_pin": "out", "to_uid": "12", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["HeaterTempOK", "SealHeaterCmd", "FaultLatch"],
                "operand_details": [],
            },
            {
                "index": 3,
                "nid": "30",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    # Intentional OZ003 warning: unguarded Execute := TRUE on MC_MOVEABSOLUTE
                    {"uid": "20", "kind": "Call", "name": "MC_MOVEABSOLUTE", "instance": "MC_SealMove_DB", "pins": {"Axis": "SealAxis_1", "Execute": "TRUE", "Position": "120.0", "Velocity": "400.0", "Done": "SealPosDone"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w20", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "20", "to_pin": "en", "negated": False}], "pcon_links": [], "ocon_links": []},
                ],
                "operands": ["SealAxis_1", "TRUE", "120.0", "400.0", "SealPosDone"],
                "operand_details": [],
            },
        ],
        "scl_blocks": [],
        "graph_blocks": [],
    }


def _demo_process_pid_scl() -> dict[str, Any]:
    """Synthetic clean-room TIA Portal Process PID (SCL + FB + LAD) demo."""
    pid_loop_scl = (
        "// Process temperature PID supervisory block\n"
        "IF NOT LoopSafetyOK THEN\n"
        "    LoopMode := 0;\n"
        "    ValveOutput := 0.0;\n"
        "END_IF;\n"
        "\n"
        "CASE LoopMode OF\n"
        "    0: // Safe standby\n"
        "        HeaterEnable := FALSE;\n"
        "        IF AutoStartCmd AND LoopSafetyOK THEN\n"
        "            LoopMode := 10;\n"
        "        END_IF;\n"
        "    10: // Pre-heat & sensor filter\n"
        "        HeaterEnable := TRUE;\n"
        "        TempSum := 0.0;\n"
        "        FOR SampleIdx := 0 TO 3 DO\n"
        "            TempSum := TempSum + TempSamples[SampleIdx];\n"
        "        END_FOR;\n"
        "        FilteredTemp := TempSum / 4.0;\n"
        "        IF FilteredTemp >= PreheatMin THEN\n"
        "            LoopMode := 20;\n"
        "        END_IF;\n"
        "    20: // Closed-loop PID_Compact regulation\n"
        "        PID_Compact_DB(\n"
        "            Setpoint := TempSetpoint,\n"
        "            Input := FilteredTemp,\n"
        "            Mode := 3,\n"
        "            Output => ValveOutput\n"
        "        );\n"
        "        IF FilteredTemp > HighTempLimit THEN\n"
        "            HighTempAlarm := TRUE;\n"
        "            LoopMode := 0;\n"
        "        END_IF;\n"
        "ELSE\n"
        "    LoopMode := 0;\n"
        "    HeaterEnable := FALSE;\n"
        "END_CASE;"
    )
    scaling_fb_scl = (
        "// Linear engineering-unit scaling helper FB\n"
        "IF RawCounts <= 0 THEN\n"
        "    EngValue := EngMin;\n"
        "ELSIF RawCounts >= 27648 THEN\n"
        "    EngValue := EngMax;\n"
        "ELSE\n"
        "    EngValue := EngMin + (INT_TO_REAL(RawCounts) / 27648.0) * (EngMax - EngMin);\n"
        "END_IF;"
    )
    return {
        "project_name": "ProcessPID_SCL_Demo",
        "source": "demo/process_pid_scl",
        "out_slug": "process_pid_scl",
        "metadata": {"ap_file": "ProcessPID.ap20", "tia_version": "V20", "products": ["TIA Portal V20"]},
        "plf_stats": {
            "plf_bytes": 0,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 1,
            "unique_rids": 10,
            "resolved_refs": 10,
            "total_refs": 10,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [
            "6ES7 516-3AN02-0AB0",
            "6ES7 531-7KF00-0AB0",
            "6ES7 532-5HF00-0AB0",
        ],
        "technology_objects": {
            "types": ["FBT.TO.PID.PID_Compact.V2.4"],
            "instances": ["PID_Compact_DB"],
        },
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["PID_Faceplate"], "widgets": []},
        "tag_addresses": [
            {"name": "AutoStartCmd", "address": "%I0.0"},
            {"name": "LoopSafetyOK", "address": "%I0.1"},
            {"name": "HeaterEnable", "address": "%Q0.0"},
            {"name": "HighTempAlarm", "address": "%Q0.1"},
            {"name": "TempSetpoint", "address": "%MD20"},
            {"name": "FilteredTemp", "address": "%MD24"},
            {"name": "ValveOutput", "address": "%MD28"},
        ],
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "source": "DEMO",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "LoopSafetyOK"}, "negated": False, "negated_pins": []},
                    {"uid": "2", "kind": "Part", "name": "Contact", "instance": None, "pins": {"operand": "HeaterEnable"}, "negated": False, "negated_pins": []},
                    {"uid": "3", "kind": "Part", "name": "Coil", "instance": None, "pins": {"operand": "SSR_Output"}, "negated": False, "negated_pins": []},
                ],
                "wires": [
                    {"uid": "w1", "powerrail": True, "negated": False, "powerrail_links": [{"to_uid": "1", "to_pin": "in", "negated": False}], "pcon_links": [], "ocon_links": []},
                    {"uid": "w2", "powerrail": False, "negated": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in", "negated": False}, {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in", "negated": False}], "ocon_links": []},
                ],
                "operands": ["LoopSafetyOK", "HeaterEnable", "SSR_Output"],
                "operand_details": [],
            },
        ],
        "scl_blocks": [
            {
                "index": 1,
                "name": "FB_TempPID_Controller",
                "inferred_name": "FB_TempPID_Controller",
                "source": "DEMO",
                "version": "2.4",
                "line_count": len(pid_loop_scl.splitlines()),
                "code": pid_loop_scl,
                "symbols": [
                    "LoopSafetyOK",
                    "LoopMode",
                    "ValveOutput",
                    "HeaterEnable",
                    "AutoStartCmd",
                    "TempSum",
                    "SampleIdx",
                    "TempSamples",
                    "FilteredTemp",
                    "PreheatMin",
                    "TempSetpoint",
                    "HighTempLimit",
                    "HighTempAlarm",
                ],
                "calls": ["PID_Compact"],
            },
            {
                "index": 2,
                "name": "FB_AnalogScale",
                "inferred_name": "FB_AnalogScale",
                "source": "DEMO",
                "version": "1.0",
                "line_count": len(scaling_fb_scl.splitlines()),
                "code": scaling_fb_scl,
                "symbols": ["RawCounts", "EngValue", "EngMin", "EngMax"],
                "calls": ["INT_TO_REAL"],
            },
        ],
        "graph_blocks": [],
    }


def _index_html() -> str:
    return """<!DOCTYPE html>
<html lang="en" data-theme="light" data-layout="classic">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-zap — Browser WASM PLC Inspector</title>
<style>
  :root, [data-theme="light"] {
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --accent-error: #DC2626;
    --accent-error-bg: #FEE2E2;
    --accent-warn: #D97706;
    --accent-info: #0369A1;
    --accent-info-bg: #E0F2FE;
  }
  [data-theme="dark"] {
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --accent-error: #DC2626;
    --accent-error-bg: rgba(220, 38, 38, 0.22);
    --accent-warn: #D97706;
    --accent-info: #0369A1;
    --accent-info-bg: rgba(3, 105, 161, 0.24);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }
  header {
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 0 12px;
    height: 49px;
    flex-shrink: 0;
    display: flex;
    flex-wrap: nowrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }
  .brand { display: flex; flex-wrap: nowrap; gap: 8px; align-items: center; min-width: 0; }
  .brand h1 { margin: 0; font-size: 16px; font-weight: 700; white-space: nowrap; }
  .brand a { color: var(--accent-active); font-size: 12px; font-weight: 600; text-decoration: none; white-space: nowrap; }
  .brand a:hover { text-decoration: underline; }
  .privacy-pill {
    font-size: 12px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 4px;
    box-shadow: none;
    background: #E0F2FE;
    color: #0369A1;
    border: 1px solid #7DD3FC;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  [data-theme="dark"] .privacy-pill {
    background: #172554;
    color: #93C5FD;
    border-color: #1D4ED8;
  }
  .toolbar { display: flex; flex-wrap: nowrap; gap: 5px; align-items: center; flex-shrink: 0; }
  .btn {
    padding: 4px 9px;
    font-size: 12px;
    font-weight: 600;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
    text-decoration: none;
    white-space: nowrap;
  }
  .btn:hover:not(:disabled) { border-color: var(--accent-active); }
  .btn.active { border-color: var(--accent-active); background: var(--accent-active-bg); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .seg-toggle {
    display: inline-flex;
    border: 1px solid var(--border);
    border-radius: 4px;
    overflow: hidden;
    flex-shrink: 0;
  }
  .seg-toggle .seg-btn {
    background: var(--bg-elevated);
    color: var(--ink-primary);
    font-size: 12px;
    font-weight: 600;
    padding: 4px 9px;
    border: 0;
    border-radius: 0;
    cursor: pointer;
    white-space: nowrap;
  }
  .seg-toggle .seg-btn + .seg-btn {
    border-left: 1px solid var(--border);
  }
  .seg-toggle .seg-btn.active {
    background: #2563EB;
    color: #FFFFFF;
  }
  .shell-label {
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-secondary);
    white-space: nowrap;
  }
  .shell-select {
    height: 28px;
    padding: 0 26px 0 10px;
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    border-radius: 4px;
    border: 1px solid var(--border);
    background-color: var(--bg-elevated);
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23525D6B' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
    background-repeat: no-repeat;
    background-position: right 9px center;
    color: var(--ink-primary);
    cursor: pointer;
    appearance: none;
    -webkit-appearance: none;
    white-space: nowrap;
  }
  [data-theme="dark"] .shell-select {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%2398A2B3' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  }
  .shell-select:hover:not(:disabled) { border-color: #2563EB; }
  .shell-select:focus-visible { outline: 2px solid #2563EB; outline-offset: 1px; border-color: #2563EB; }
  .shell-select:disabled { opacity: 0.45; cursor: not-allowed; }
  .shell-select-export:not(:disabled) {
    border-color: #2563EB;
    background-color: #2563EB;
    color: #FFFFFF;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23FFFFFF' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  }
  .shell-select-export option {
    background-color: var(--bg-elevated);
    color: var(--ink-primary);
  }
  .subbar {
    padding: 6px 14px;
    min-height: 44px;
    flex-shrink: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: nowrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }
  .subbar-status {
    display: none;
  }
  [data-layout="compact"] .subbar {
    flex-wrap: nowrap;
    min-height: 44px;
    padding: 6px 14px;
    gap: 12px;
  }
  [data-layout="compact"] .demo-group {
    flex-wrap: nowrap;
    gap: 6px;
    flex-shrink: 0;
  }
  [data-layout="compact"] .drop-zone {
    flex: 1;
    min-width: 240px;
    padding: 5px 12px;
    font-size: 12px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  [data-layout="compact"] .subbar .toolbar {
    flex-wrap: nowrap;
    gap: 6px;
    flex-shrink: 0;
  }
  .demo-group { display: flex; flex-wrap: nowrap; gap: 6px; align-items: center; flex-shrink: 0; }
  .drop-zone {
    flex: 1;
    min-width: 240px;
    padding: 5px 12px;
    border: 1px dashed var(--border);
    border-radius: 4px;
    font-size: 12px;
    color: var(--ink-secondary);
    text-align: center;
    background: var(--bg-elevated);
    cursor: pointer;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .drop-zone.dragover { border-color: var(--accent-active); color: var(--ink-primary); }
  .status-line { font-size: 12px; color: var(--ink-secondary); font-weight: 600; }
  .error-banner {
    display: none;
    padding: 8px 16px;
    background: var(--accent-error-bg);
    color: var(--accent-error);
    border-bottom: 1px solid var(--accent-error);
    font-size: 12.5px;
    font-weight: 600;
  }
  .error-banner.visible { display: block; }
  .diff-panel {
    display: none;
    padding: 12px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }
  .diff-panel.visible { display: block; }
  .diff-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12.5px; }
  pre.diff-out {
    margin: 0;
    padding: 10px;
    max-height: 280px;
    overflow: auto;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 4px;
    font-family: Consolas, monospace;
    font-size: 12px;
  }
  iframe#dossier-frame {
    flex: 1;
    min-height: 0;
    width: 100%;
    border: none;
    background: var(--bg-canvas);
  }
  footer {
    flex-shrink: 0;
    padding: 6px 14px;
    font-size: 10.5px;
    line-height: 1.3;
    white-space: nowrap;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--ink-secondary);
    background: var(--bg-surface);
    border-top: 1px solid var(--border);
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>open-zap</h1>
    <a href="https://github.com/siegzeon0079/open-zap" target="_blank" rel="noopener noreferrer">GitHub</a>
    <span class="privacy-pill" data-i18n="privacy_pill">100% Local in Your Browser (WebAssembly) — Files Never Leave Your Device</span>
  </div>
  <div class="toolbar">
    <button type="button" class="btn" id="btn-load-wasm" data-i18n="load_wasm">Load WASM Engine</button>
    <button type="button" class="btn" id="btn-toggle-diff" data-i18n="toggle_diff">Semantic Diff (2 Files)</button>
    <div class="seg-toggle" id="layout-toggle" role="group" aria-label="Layout mode">
      <button type="button" class="seg-btn active" id="btn-layout-classic" data-layout-btn="classic" data-i18n="layout_classic">Classic</button>
      <button type="button" class="seg-btn" id="btn-layout-compact" data-layout-btn="compact" data-i18n="layout_compact">Compact</button>
    </div>
    <div class="seg-toggle" id="btn-lang" role="group" aria-label="Language">
      <button type="button" class="seg-btn active" id="btn-lang-en" data-lang-btn="en">EN</button>
      <button type="button" class="seg-btn" id="btn-lang-es" data-lang-btn="es">ES</button>
    </div>
    <button type="button" class="btn" id="btn-theme" data-i18n="toggle_theme">Toggle Theme</button>
  </div>
</header>

<div class="subbar">
  <div class="demo-group">
    <label for="demo-select" class="shell-label" data-i18n="instant_demos">Demos</label>
    <select id="demo-select" class="shell-select" aria-label="Instant Demos">
      <option value="" disabled data-i18n="demo_placeholder">Instant Demos…</option>
      <option id="demo-servo" value="./demos/servo_station.html?v=__OPEN_AWL_ZAP_HASH__" data-i18n="demo_servo" selected>Servo (LAD)</option>
      <option id="demo-conveyor" value="./demos/conveyor_scl_lad.html?v=__OPEN_AWL_ZAP_HASH__" data-i18n="demo_conveyor">Conveyor (SCL/LAD)</option>
      <option id="demo-graph" value="./demos/graph_sfc_demo.html?v=__OPEN_AWL_ZAP_HASH__" data-i18n="demo_graph">GRAPH (SFC)</option>
      <option id="demo-packaging" value="./demos/packaging_cell_hmi.html?v=__OPEN_AWL_ZAP_HASH__" data-i18n="demo_packaging">Packaging Cell (HMI + HW)</option>
      <option id="demo-pid" value="./demos/process_pid_scl.html?v=__OPEN_AWL_ZAP_HASH__" data-i18n="demo_pid">Process PID (SCL + FB)</option>
    </select>
  </div>
  <div class="drop-zone" id="drop-zone" role="button" tabindex="0">
    <input type="file" id="file-input" accept=".zap15,.zap16,.zap17,.zap18,.zap19,.zap20,.zap21,.zip,.xml,.plf" hidden>
    <span data-i18n="drop_prompt">Drop a .zap*, .zip, or SimaticML .xml archive here, or click to select</span>
  </div>
  <div class="toolbar">
    <select id="export-select" class="shell-select shell-select-export" aria-label="Export" disabled>
      <option value="" data-i18n="export_placeholder">Export…</option>
      <option id="dl-dossier" value="dossier">dossier.html</option>
      <option id="dl-plcopen" value="plcopen">plcopen.xml</option>
      <option id="dl-svg" value="svg">ladder_all.svg</option>
      <option id="dl-graph-svg" value="graph_svg">graph_all.svg</option>
      <option id="dl-sarif" value="sarif">lint.sarif</option>
      <option id="dl-sysmac" value="sysmac">sysmac_migration.zip</option>
      <option id="dl-export-zip" value="export_zip">export.zip</option>
    </select>
  </div>
</div>

<div class="subbar subbar-status">
  <span class="status-line" id="status">Showing instant demo: Servo Station (LAD)</span>
</div>

<div class="error-banner" id="error-banner"></div>

<section class="diff-panel" id="diff-panel">
  <div class="diff-controls">
    <label><span data-i18n="diff_old">Old:</span> <input type="file" id="diff-old" accept=".zap15,.zap16,.zap17,.zap18,.zap19,.zap20,.zap21,.zip,.xml"></label>
    <label><span data-i18n="diff_new">New:</span> <input type="file" id="diff-new" accept=".zap15,.zap16,.zap17,.zap18,.zap19,.zap20,.zap21,.zip,.xml"></label>
    <button type="button" class="btn" id="btn-run-diff" data-i18n="run_diff">Run Diff</button>
    <button type="button" class="btn" id="btn-copy-diff" data-i18n="copy_md">Copy Markdown</button>
  </div>
  <pre class="diff-out" id="diff-output" data-i18n="diff_placeholder">Select two archives or SimaticML XML files and click Run Diff.</pre>
</section>

<iframe id="dossier-frame" src="./demos/servo_station.html?v=__OPEN_AWL_ZAP_HASH__" title="open-zap ISA-101 Dossier"></iframe>

<footer data-i18n="footer"></footer>

<script>
(function() {
  const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/pyodide.js";
  const statusEl = document.getElementById("status");
  const errEl = document.getElementById("error-banner");
  const frame = document.getElementById("dossier-frame");
  let pyodide = null;
  let pyodidePromise = null;
  let exportsBlobMap = {};
  let wasmReady = false;
  let loadSeq = 0;

  const I18N = {
    en: {
      privacy_pill: "100% Local in Your Browser (WebAssembly) — Files Never Leave Your Device",
      load_wasm: "Load WASM Engine",
      wasm_ready: "WASM Ready",
      toggle_diff: "Semantic Diff (2 Files)",
      layout_classic: "Classic",
      layout_compact: "Compact",
      toggle_theme: "Toggle Theme",
      instant_demos: "Demos",
      demo_placeholder: "Instant Demos…",
      export_placeholder: "Export…",
      demo_servo: "Servo (LAD)",
      demo_conveyor: "Conveyor (SCL/LAD)",
      demo_graph: "GRAPH (SFC)",
      demo_packaging: "Packaging Cell (HMI + HW)",
      demo_pid: "Process PID (SCL + FB)",
      drop_prompt: "Drop a .zap*, .zip, or SimaticML .xml archive here, or click to select",
      diff_old: "Old:",
      diff_new: "New:",
      run_diff: "Run Diff",
      copy_md: "Copy Markdown",
      diff_placeholder: "Select two archives or SimaticML XML files and click Run Diff.",
      showing_demo: "Showing instant demo: ",
      loading_py: "Loading Python WebAssembly runtime...",
      unpacking: "Unpacking open-zap...",
      wasm_engine_ready: "WASM engine ready.",
      wasm_failed: "WASM engine failed to load.",
      inspecting: "Inspecting ",
      inspected_local: "Inspected ",
      locally_suffix: " locally in browser.",
      inspect_error: "Inspection error.",
      diff_need_two: "Please select both Old and New files for semantic diff.",
      diffing: "Diffing ",
      diff_complete: "Diff complete.",
      diff_error: "Diff error.",
      footer: "open-zap is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners."
    },
    es: {
      privacy_pill: "100% Local en Navegador (WebAssembly) — Sin subir archivos",
      load_wasm: "Motor WASM",
      wasm_ready: "WASM Listo",
      toggle_diff: "Diff (2)",
      layout_classic: "Clásico",
      layout_compact: "Compacto",
      toggle_theme: "Tema",
      instant_demos: "Demos",
      demo_placeholder: "Demos rápidos…",
      export_placeholder: "Exportar…",
      demo_servo: "Servo (LAD)",
      demo_conveyor: "Conveyor (SCL/LAD)",
      demo_graph: "GRAPH (SFC)",
      demo_packaging: "Celda Empaque (HMI + HW)",
      demo_pid: "PID Proceso (SCL + FB)",
      drop_prompt: "Arrastra un archivo .zap*, .zip o SimaticML .xml aquí, o haz clic para seleccionar",
      diff_old: "Anterior:",
      diff_new: "Nuevo:",
      run_diff: "Ejecutar Diff",
      copy_md: "Copiar Markdown",
      diff_placeholder: "Selecciona dos archivos o XML SimaticML y haz clic en Ejecutar Diff.",
      showing_demo: "Mostrando demo instantáneo: ",
      loading_py: "Cargando entorno Python WebAssembly...",
      unpacking: "Desempaquetando open-zap...",
      wasm_engine_ready: "Motor WASM listo.",
      wasm_failed: "Error al cargar el motor WASM.",
      inspecting: "Inspeccionando ",
      inspected_local: "Inspeccionado ",
      locally_suffix: " localmente en el navegador.",
      inspect_error: "Error de inspección.",
      diff_need_two: "Selecciona los archivos Anterior y Nuevo para comparar.",
      diffing: "Comparando ",
      diff_complete: "Comparación completada.",
      diff_error: "Error al comparar.",
      footer: "open-zap es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios."
    }
  };

  let currentLang = (() => { try { return localStorage.getItem("open_zap_lang"); } catch (e) { return null; } })() || "en";
  if (currentLang !== "es") currentLang = "en";

  let currentTheme = (() => { try { return localStorage.getItem("open_zap_theme"); } catch (e) { return null; } })() || "light";
  if (currentTheme !== "dark") currentTheme = "light";
  document.documentElement.dataset.theme = currentTheme;

  let currentLayout = (() => { try { return localStorage.getItem("open_zap_layout"); } catch (e) { return null; } })() === "compact" ? "compact" : "classic";
  document.documentElement.dataset.layout = currentLayout;

  function t(key) { return (I18N[currentLang] && I18N[currentLang][key]) || I18N.en[key] || key; }

  function syncIframeState() {
    const theme = document.documentElement.dataset.theme || "light";
    const layout = document.documentElement.dataset.layout || "classic";
    try {
      if (frame.contentWindow) {
        frame.contentWindow.postMessage({ type: "open-zap-lang", lang: currentLang }, "*");
        frame.contentWindow.postMessage({ type: "open-zap-theme", theme }, "*");
        frame.contentWindow.postMessage({ type: "open-zap-layout", layout }, "*");
      }
    } catch (e) {}
  }

  function applyLayout(layout, persist) {
    currentLayout = (layout === "compact") ? "compact" : "classic";
    document.documentElement.dataset.layout = currentLayout;
    document.querySelectorAll("[data-layout-btn]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.layoutBtn === currentLayout);
    });
    if (persist) {
      try { localStorage.setItem("open_zap_layout", currentLayout); } catch (e) {}
    }
    syncIframeState();
  }

  function applyLang(lang, persist) {
    currentLang = (lang === "es") ? "es" : "en";
    document.documentElement.lang = currentLang;
    document.querySelectorAll("[data-i18n]").forEach(el => {
      const k = el.dataset.i18n;
      if (k === "load_wasm" && wasmReady) {
        el.textContent = t("wasm_ready");
      } else {
        el.textContent = t(k);
      }
    });
    document.querySelectorAll("[data-lang-btn]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.langBtn === currentLang);
    });
    const demoSel = document.getElementById("demo-select");
    const activeOpt = demoSel && demoSel.selectedOptions && demoSel.selectedOptions[0];
    if (activeOpt && activeOpt.value && !statusEl.dataset.custom) {
      setStatus(t("showing_demo") + activeOpt.textContent);
    }
    if (persist) {
      try { localStorage.setItem("open_zap_lang", currentLang); } catch (e) {}
    }
    syncIframeState();
  }

  document.querySelectorAll("[data-lang-btn]").forEach(btn => {
    btn.addEventListener("click", () => applyLang(btn.dataset.langBtn, true));
  });
  document.querySelectorAll("[data-layout-btn]").forEach(btn => {
    btn.addEventListener("click", () => applyLayout(btn.dataset.layoutBtn, true));
  });
  window.addEventListener("message", (ev) => {
    if (ev && ev.data && ev.data.type === "open-zap-ready") {
      syncIframeState();
    }
  });
  frame.addEventListener("load", syncIframeState);
  applyLayout(currentLayout, false);
  applyLang(currentLang, false);

  function setStatus(msg) { statusEl.textContent = msg; }
  function showError(msg) { errEl.textContent = msg; errEl.classList.add("visible"); }
  function clearError() { errEl.textContent = ""; errEl.classList.remove("visible"); }

  function sanitizeName(name) {
    return (name || "upload.zap18").replace(/[^A-Za-z0-9._-]+/g, "_");
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error("Failed to load script: " + src));
      document.head.appendChild(s);
    });
  }

  async function ensurePyodide(isCurrent = () => true) {
    if (pyodide) return pyodide;
    if (pyodidePromise) return pyodidePromise;
    pyodidePromise = (async () => {
      if (isCurrent()) {
        clearError();
        statusEl.dataset.custom = "1";
        setStatus(t("loading_py"));
      }
      await loadScript(PYODIDE_URL);
      const py = await loadPyodide();
      if (isCurrent()) setStatus(t("unpacking"));
      const resp = await fetch("./open_zap.zip?v=__OPEN_AWL_ZAP_HASH__", { cache: "no-store" });
      if (!resp.ok) throw new Error("Failed to fetch ./open_zap.zip (HTTP " + resp.status + ")");
      const zipBuf = await resp.arrayBuffer();
      py.unpackArchive(zipBuf, "zip");
      pyodide = py;
      wasmReady = true;
      document.getElementById("btn-load-wasm").disabled = true;
      document.getElementById("btn-load-wasm").textContent = t("wasm_ready");
      if (isCurrent()) setStatus(t("wasm_engine_ready"));
      return py;
    })().catch(err => {
      pyodidePromise = null;
      if (isCurrent()) {
        showError("Pyodide load error: " + err.message);
        setStatus(t("wasm_failed"));
      }
      throw err;
    });
    return pyodidePromise;
  }

  function setDownloadButtons(enabled, hasLad, hasGraph) {
    const exportSel = document.getElementById("export-select");
    exportSel.disabled = !enabled;
    exportSel.value = "";
    document.getElementById("dl-svg").disabled = !(enabled && (hasLad !== false));
    document.getElementById("dl-graph-svg").disabled = !(enabled && Boolean(hasGraph));
  }

  function triggerDownload(name, data, mime) {
    const blob = new Blob([data], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function inspectFile(file, seq) {
    const isCurrent = () => seq === loadSeq;
    if (!file || !isCurrent()) return;
    clearError();
    try {
      const py = await ensurePyodide(isCurrent);
      if (!isCurrent()) return;
      statusEl.dataset.custom = "1";
      setStatus(t("inspecting") + file.name + "...");
      const fileBuf = await file.arrayBuffer();
      if (!isCurrent()) return;
      const buf = new Uint8Array(fileBuf);
      const memPath = "/tmp/" + seq + "_" + sanitizeName(file.name);
      py.FS.writeFile(memPath, buf);
      const theme = document.documentElement.dataset.theme || "light";
      py.globals.set("_oz_path", memPath);
      py.globals.set("_oz_theme", theme);
      py.globals.set("_oz_lang", currentLang);
      const resProxy = await py.runPythonAsync(`
import io, json, zipfile
from pathlib import Path
from open_zap.extractor import process_project
from open_zap.html_dossier import render_html_dossier
from open_zap.plcopen import export_plcopen_xml
from open_zap.svg_renderer import is_graph_transition_network, render_graph_sheet_svg, render_network_svg, render_project_svg
from open_zap.graph import graph_sequence_from_dict
from open_zap.hmi_svg import render_hmi_screen_wireframes
from open_zap.linter import lint_project, format_lint_sarif
from open_zap.sysmac_migration import generate_sysmac_migration

try:
    _items = process_project(Path(_oz_path), None)
finally:
    Path(_oz_path).unlink(missing_ok=True)
_proj = _items[0]
_dossier = render_html_dossier(_proj, theme=_oz_theme, lang=_oz_lang)
_plcopen = export_plcopen_xml(_proj)
_has_lad = any(not is_graph_transition_network(nw) for nw in (_proj.get("networks") or []))
_has_graph = bool(_proj.get("graph_blocks") or [])
_svg = render_project_svg(_proj, theme=_oz_theme, include_graph_transitions=False)
_graph_svg = render_graph_sheet_svg(_proj, theme=_oz_theme) if _has_graph else ""
_sarif = json.dumps(format_lint_sarif(lint_project(_proj), source_uri=Path(_oz_path).name), indent=2)
_sysmac_files = generate_sysmac_migration(_proj)
_buf = io.BytesIO()
with zipfile.ZipFile(_buf, "w", compression=zipfile.ZIP_DEFLATED) as _zf:
    for _fn, _txt in _sysmac_files.items():
        _zf.writestr(_fn, _txt)
_exp_buf = io.BytesIO()
with zipfile.ZipFile(_exp_buf, "w", compression=zipfile.ZIP_DEFLATED) as _ezf:
    _ezf.writestr("dossier.html", _dossier)
    _ezf.writestr("plcopen.xml", _plcopen)
    _ezf.writestr("lint.sarif", _sarif)
    _ezf.writestr("ladder_all.svg", _svg)
    if _graph_svg:
        _ezf.writestr("graph_all.svg", _graph_svg)
    for _fn, _txt in _sysmac_files.items():
        _ezf.writestr("sysmac_migration/" + _fn, _txt)
    for _nw in (_proj.get("networks") or []):
        if is_graph_transition_network(_nw) or not (_nw.get("elements") or []):
            continue
        _nidx = int(_nw.get("index") or 0)
        _ezf.writestr(f"svg/lad/nw_{_nidx:02d}.svg", render_network_svg(_nw, theme="light", force_mode="lad"))
        _ezf.writestr(f"svg/fbd/nw_{_nidx:02d}.svg", render_network_svg(_nw, theme="light", force_mode="fbd"))
    for _gi, _gdict in enumerate((_proj.get("graph_blocks") or []), 1):
        _seq = graph_sequence_from_dict(_gdict)
        _gname = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(_seq.name or f"graph_{_gi:02d}")).strip("_") or f"graph_{_gi:02d}"
        _ezf.writestr(f"svg/graph/{_gname}.svg", _seq.to_svg())
    for _hi, _wf in enumerate(render_hmi_screen_wireframes(_proj.get("hmi_inventory") or {}), 1):
        _sname = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(_wf.get("name") or f"screen_{_hi:02d}")).strip("_") or f"screen_{_hi:02d}"
        if _wf.get("svg"):
            _ezf.writestr(f"svg/hmi/{_sname}.svg", _wf["svg"])
{
    "project_name": _proj.get("project_name", "project"),
    "dossier": _dossier,
    "plcopen": _plcopen,
    "has_lad": _has_lad,
    "has_graph": _has_graph,
    "svg": _svg,
    "graph_svg": _graph_svg,
    "sarif": _sarif,
    "sysmac_zip": _buf.getvalue(),
    "export_zip": _exp_buf.getvalue(),
}
`);
      if (!isCurrent()) {
        resProxy.destroy();
        return;
      }
      const res = resProxy.toJs({ dict_converter: Object.fromEntries });
      resProxy.destroy();
      exportsBlobMap = res;
      frame.removeAttribute("src");
      frame.srcdoc = res.dossier;
      setDownloadButtons(true, Boolean(res.has_lad), Boolean(res.has_graph));
      document.getElementById("demo-select").value = "";
      setStatus(t("inspected_local") + res.project_name + t("locally_suffix"));
    } catch (err) {
      if (!isCurrent()) return;
      showError("Inspect failed: " + err.message);
      setStatus(t("inspect_error"));
    }
  }

  document.getElementById("btn-load-wasm").addEventListener("click", () => { ensurePyodide(); });

  document.getElementById("btn-theme").addEventListener("click", () => {
    const root = document.documentElement;
    const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = nextTheme;
    try { localStorage.setItem("open_zap_theme", nextTheme); } catch (e) {}
    syncIframeState();
  });

  document.getElementById("demo-select").addEventListener("change", (ev) => {
    loadSeq += 1;
    const sel = ev.target;
    if (!sel.value) return;
    clearError();
    frame.removeAttribute("srcdoc");
    frame.src = sel.value;
    setDownloadButtons(false);
    delete statusEl.dataset.custom;
    const opt = sel.selectedOptions && sel.selectedOptions[0];
    setStatus(t("showing_demo") + (opt ? opt.textContent : ""));
  });

  const dz = document.getElementById("drop-zone");
  const fi = document.getElementById("file-input");
  dz.addEventListener("click", () => fi.click());
  dz.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fi.click(); } });
  fi.addEventListener("change", () => { inspectFile(fi.files[0], ++loadSeq); fi.value = ""; });
  ["dragenter", "dragover"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add("dragover"); }));
  ["dragleave", "drop"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove("dragover"); }));
  dz.addEventListener("drop", e => {
    if (e.dataTransfer.files && e.dataTransfer.files.length) inspectFile(e.dataTransfer.files[0], ++loadSeq);
  });

  document.getElementById("export-select").addEventListener("change", (ev) => {
    const sel = ev.target;
    const kind = sel.value;
    sel.value = "";
    if (!kind) return;
    if (kind === "dossier" && exportsBlobMap.dossier) triggerDownload("dossier.html", exportsBlobMap.dossier, "text/html");
    else if (kind === "plcopen" && exportsBlobMap.plcopen) triggerDownload("plcopen.xml", exportsBlobMap.plcopen, "application/xml");
    else if (kind === "svg" && exportsBlobMap.svg) triggerDownload("ladder_all.svg", exportsBlobMap.svg, "image/svg+xml");
    else if (kind === "graph_svg" && exportsBlobMap.graph_svg) triggerDownload("graph_all.svg", exportsBlobMap.graph_svg, "image/svg+xml");
    else if (kind === "sarif" && exportsBlobMap.sarif) triggerDownload("lint.sarif", exportsBlobMap.sarif, "application/json");
    else if (kind === "sysmac" && exportsBlobMap.sysmac_zip) triggerDownload("sysmac_migration.zip", exportsBlobMap.sysmac_zip, "application/zip");
    else if (kind === "export_zip" && exportsBlobMap.export_zip) triggerDownload("export.zip", exportsBlobMap.export_zip, "application/zip");
  });

  const diffPanel = document.getElementById("diff-panel");
  document.getElementById("btn-toggle-diff").addEventListener("click", () => diffPanel.classList.toggle("visible"));

  document.getElementById("btn-run-diff").addEventListener("click", async () => {
    const fOld = document.getElementById("diff-old").files[0];
    const fNew = document.getElementById("diff-new").files[0];
    if (!fOld || !fNew) {
      showError(t("diff_need_two"));
      return;
    }
    clearError();
    try {
      const py = await ensurePyodide();
      statusEl.dataset.custom = "1";
      setStatus(t("diffing") + fOld.name + " vs " + fNew.name + "...");
      const pOld = "/tmp/old_" + sanitizeName(fOld.name);
      const pNew = "/tmp/new_" + sanitizeName(fNew.name);
      py.FS.writeFile(pOld, new Uint8Array(await fOld.arrayBuffer()));
      py.FS.writeFile(pNew, new Uint8Array(await fNew.arrayBuffer()));
      py.globals.set("_oz_old", pOld);
      py.globals.set("_oz_new", pNew);
      const md = await py.runPythonAsync(`
from pathlib import Path
from open_zap.extractor import process_project
from open_zap.diff import diff_projects, format_diff_markdown

_a = process_project(Path(_oz_old), None)[0]
_b = process_project(Path(_oz_new), None)[0]
format_diff_markdown(diff_projects(_a, _b))
`);
      document.getElementById("diff-output").textContent = md;
      setStatus(t("diff_complete"));
    } catch (err) {
      showError("Diff failed: " + err.message);
      setStatus(t("diff_error"));
    }
  });

  document.getElementById("btn-copy-diff").addEventListener("click", async () => {
    const txt = document.getElementById("diff-output").textContent;
    try { await navigator.clipboard.writeText(txt); } catch (e) {}
  });
})();
</script>
</body>
</html>
"""


def build_pages(out_dir: Path) -> dict[str, Path]:
    """Build the complete static GitHub Pages bundle inside `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    demos_dir = out_dir / "demos"
    demos_dir.mkdir(parents=True, exist_ok=True)

    # Disable Jekyll processing
    nojekyll = out_dir / ".nojekyll"
    nojekyll.write_text("", encoding="utf-8")

    # Package src/open_zap/*.py into open_zap.zip for Pyodide unpackArchive()
    zip_path = out_dir / "open_zap.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for py_file in sorted(PKG_DIR.glob("*.py")):
            zf.write(py_file, arcname=f"open_zap/{py_file.name}")
    zip_hash = hashlib.sha256(zip_path.read_bytes()).hexdigest()[:8]

    # Generate instant synthetic demos
    servo_path = demos_dir / "servo_station.html"
    servo_path.write_text(render_html_dossier(_demo_servo_station(), theme="light"), encoding="utf-8")

    conveyor_path = demos_dir / "conveyor_scl_lad.html"
    conveyor_path.write_text(render_html_dossier(_demo_conveyor_scl_lad(), theme="light"), encoding="utf-8")

    graph_path = demos_dir / "graph_sfc_demo.html"
    graph_path.write_text(render_html_dossier(_demo_graph_sfc(), theme="light"), encoding="utf-8")

    packaging_path = demos_dir / "packaging_cell_hmi.html"
    packaging_path.write_text(render_html_dossier(_demo_packaging_cell_hmi(), theme="light"), encoding="utf-8")

    pid_path = demos_dir / "process_pid_scl.html"
    pid_path.write_text(render_html_dossier(_demo_process_pid_scl(), theme="light"), encoding="utf-8")

    # Main ISA-101 app shell
    index_path = out_dir / "index.html"
    index_path.write_text(
        _index_html().replace("__OPEN_AWL_ZAP_HASH__", zip_hash),
        encoding="utf-8",
    )

    return {
        "nojekyll": nojekyll,
        "zip": zip_path,
        "servo_demo": servo_path,
        "conveyor_demo": conveyor_path,
        "graph_demo": graph_path,
        "packaging_demo": packaging_path,
        "pid_demo": pid_path,
        "index": index_path,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the open-zap GitHub Pages static site.")
    parser.add_argument("--out", default="_site", help="Output directory (default: _site).")
    args = parser.parse_args(argv)
    written = build_pages(Path(args.out))
    for k, p in written.items():
        print(f"  {k}: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
