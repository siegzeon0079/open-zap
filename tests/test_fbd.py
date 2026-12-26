"""Synthetic unit tests for native IEC 61131-3 FBD / FBD_CLASSIC support (Z6.1)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_zap.html_dossier import render_html_dossier
from open_zap.plcopen import export_plcopen_xml
from open_zap.svg_renderer import (
    is_fbd_network,
    render_fbd_network_svg,
    render_network_svg,
)
from open_zap.sysmac_migration import generate_sysmac_migration


def _sample_fbd_project() -> dict:
    return {
        "project_name": "FbdDemo",
        "metadata": {"tia_version": "V21"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [
            # NW1: Empty FBD_CLASSIC network (must be filtered out everywhere)
            {"index": 1, "nid": "10", "language": "FBD_CLASSIC", "elements": [], "wires": []},
            # NW2: Chained midline Coil.out -> downstream A.in1
            {
                "index": 2,
                "nid": "20",
                "language": "FBD_CLASSIC",
                "elements": [
                    {
                        "uid": "1",
                        "kind": "Part",
                        "name": "A",
                        "pins": {"in1": "StartPB", "in2": "GuardOk"},
                        "negated_pins": [],
                    },
                    {
                        "uid": "2",
                        "kind": "Part",
                        "name": "Coil",
                        "pins": {"operand": "PermitMid"},
                        "negated_pins": [],
                    },
                    {
                        "uid": "3",
                        "kind": "Part",
                        "name": "A",
                        "pins": {"in2": "ModeAuto"},
                        "negated_pins": ["in2"],
                    },
                    {
                        "uid": "4",
                        "kind": "Part",
                        "name": "Coil",
                        "pins": {"operand": "MotorRun"},
                        "negated_pins": [],
                    },
                ],
                "wires": [
                    {
                        "powerrail": False,
                        "pcon_links": [
                            {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"},
                            {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in1"},
                            {"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in"},
                        ],
                    }
                ],
            },
            # NW3: Direct single-Coil with `in` operand and negated_pins=['operand']
            {
                "index": 3,
                "nid": "30",
                "language": "FBD_CLASSIC",
                "elements": [
                    {
                        "uid": "10",
                        "kind": "Part",
                        "name": "Coil",
                        "pins": {"in": "StopBtn", "operand": "Machine_Stop_Active"},
                        "negated_pins": ["operand"],
                    }
                ],
                "wires": [],
            },
            # NW4: Orphan/unterminated 6-input O gate with no downstream Coil
            {
                "index": 4,
                "nid": "40",
                "language": "FBD_CLASSIC",
                "elements": [
                    {
                        "uid": "20",
                        "kind": "Part",
                        "name": "O",
                        "pins": {
                            "in1": "F1",
                            "in2": "F2",
                            "in3": "F3",
                            "in4": "F4",
                            "in5": "F5",
                            "in6": "F6",
                        },
                        "negated_pins": ["in3"],
                    }
                ],
                "wires": [],
            },
        ],
    }


def test_is_fbd_network_and_svg_dispatch() -> None:
    proj = _sample_fbd_project()
    for nw in proj["networks"]:
        assert is_fbd_network(nw)

    # Chained midline Coil SVG is valid XML with &, =, inversion bubble, and no power rails
    svg2 = render_network_svg(proj["networks"][1])
    root2 = ET.fromstring(svg2)
    assert root2.tag.endswith("svg")
    assert "&amp;" in svg2
    assert 'class="neg-dot"' in svg2
    assert 'class="rail"' not in svg2

    # Direct negated single-Coil SVG shows /= and StopBtn -> Machine_Stop_Active
    svg3 = render_fbd_network_svg(proj["networks"][2])
    assert ET.fromstring(svg3).tag.endswith("svg")
    assert "/=" in svg3
    assert "StopBtn" in svg3
    assert "Machine_Stop_Active" in svg3

    # Orphan 6-input O gate scales cleanly and is valid XML
    svg4 = render_fbd_network_svg(proj["networks"][3])
    assert ET.fromstring(svg4).tag.endswith("svg")
    assert "&gt;=1" in svg4
    assert "in6" in svg4
    assert "F6" in svg4


def test_fbd_sysmac_st_plcopen_and_dossier() -> None:
    proj = _sample_fbd_project()

    # Sysmac ST translation
    pack = generate_sysmac_migration(proj)
    st = pack["sysmac_program.st"]
    assert "PermitMid := StartPB AND GuardOk;" in st
    assert "MotorRun := PermitMid AND NOT (ModeAuto);" in st
    assert "Machine_Stop_Active := NOT (StopBtn);" in st
    assert "(* Unterminated FBD expression: F1 OR F2 OR NOT (F3) OR F4 OR F5 OR F6 *)" in st
    # Empty NW1 skipped
    assert "Network 01 (FBD)" not in st

    # PLCopen TC6 XML <FBD> bodies
    xml_text = export_plcopen_xml(proj)
    root = ET.fromstring(xml_text)
    fbd_tags = [el for el in root.iter() if el.tag.endswith("}FBD")]
    assert len(fbd_tags) == 3  # NW2, NW3, NW4 (NW1 empty skipped)
    assert 'typeName="AND"' in xml_text
    assert 'typeName="OR"' in xml_text
    assert 'negated="true"' in xml_text

    # HTML dossier surfaces dedicated FBD tab with 3 non-empty networks and copy/download buttons
    doc = render_html_dossier(proj)
    assert 'data-tab="tab-fbd"' in doc
    assert "FBD (3)" in doc
    assert "Ladder (0)" in doc
    assert "copy-svg-btn" in doc
    assert "dl-btn" in doc


def test_fbd_dynamic_left_margin_and_multibranch_routing() -> None:
    long_tag = "DB_SortationController.BranchAConveyorInterlockCmd"
    assert len(long_tag) > 40

    nw = {
        "index": 5,
        "nid": "50",
        "language": "FBD_CLASSIC",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Gt", "pins": {"in1": long_tag, "in2": "10.0"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "Lt", "pins": {"in1": "SensorB", "in2": "50.0"}, "negated_pins": []},
            {"uid": "3", "kind": "Part", "name": "A", "pins": {}, "negated_pins": []},
            {"uid": "4", "kind": "Part", "name": "SCoil", "pins": {"operand": "BranchA_Latch"}, "negated_pins": []},
            {"uid": "5", "kind": "Part", "name": "Eq", "pins": {"in1": "ResetMode", "in2": "1"}, "negated_pins": []},
            {"uid": "6", "kind": "Part", "name": "O", "pins": {"in2": "EStopActive"}, "negated_pins": ["in2"]},
            {"uid": "7", "kind": "Part", "name": "RCoil", "pins": {"operand": "BranchA_Latch"}, "negated_pins": []},
        ],
        "wires": [
            {
                "powerrail": False,
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "3", "to_pin": "in1"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in2"},
                    {"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in"},
                    {"from_uid": "5", "from_pin": "out", "to_uid": "6", "to_pin": "in1"},
                    {"from_uid": "6", "from_pin": "out", "to_uid": "7", "to_pin": "in"},
                ],
            }
        ],
    }

    svg = render_fbd_network_svg(nw)
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    svg_w = float(root.attrib["width"])
    # Dynamic left margin for 50-char tag pushes canvas width well past the old fixed layout
    assert svg_w > 950.0
    assert long_tag in svg

    # Confirm no negative text x coordinates
    for el in root.iter():
        if el.tag.endswith("}text") and "x" in el.attrib:
            assert float(el.attrib["x"]) >= 0.0

    # Confirm routed 4-point polylines stay cleanly inside the inter-column channel
    # (straight 1-to-1 wires emit 2-point horizontal polylines; symmetric 2-input fan-in shares channel center)
    mid_xs: set[float] = set()
    for el in root.iter():
        if el.tag.endswith("}polyline"):
            pts = [tuple(float(v) for v in p.split(",")) for p in el.attrib["points"].split()]
            assert len(pts) in (2, 4)
            if len(pts) == 4:
                mid_xs.add(round(pts[1][0], 1))
    assert len(mid_xs) >= 1


def test_fbd_connected_component_banding_and_skip_column_routing() -> None:
    nw = {
        "index": 6,
        "nid": "60",
        "language": "FBD_CLASSIC",
        "elements": [
            # Band 1: skip-column wire Eq (Col 0) -> O (Col 2) bypassing A (Col 1)
            {"uid": "1", "kind": "Part", "name": "Eq", "pins": {"in1": "Mode", "in2": "1"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "Eq", "pins": {"in1": "Step", "in2": "2"}, "negated_pins": []},
            {"uid": "3", "kind": "Part", "name": "A", "pins": {"in2": "Enable"}, "negated_pins": []},
            {"uid": "4", "kind": "Part", "name": "O", "pins": {}, "negated_pins": []},
            {"uid": "5", "kind": "Part", "name": "Coil", "pins": {"operand": "Cmd_Out"}, "negated_pins": []},
            # Band 2: independent 2-node chain (must stay inside Band 2 below separator)
            {"uid": "10", "kind": "Part", "name": "A", "pins": {"in1": "In_A", "in2": "In_B"}, "negated_pins": []},
            {"uid": "11", "kind": "Part", "name": "Coil", "pins": {"operand": "Band2_Coil"}, "negated_pins": []},
            # Band 3: Add with both `out` operand AND chained `eno -> Move`
            {"uid": "20", "kind": "Part", "name": "Add", "pins": {"in1": "ValA", "in2": "ValB", "out": "Sum_Val"}, "negated_pins": []},
            {"uid": "21", "kind": "Part", "name": "Move", "pins": {"in": "Sum_Val", "out1": "Dst_Val"}, "negated_pins": []},
        ],
        "wires": [
            {
                "powerrail": False,
                "pcon_links": [
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in1"},
                    {"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in2"},
                    {"from_uid": "1", "from_pin": "out", "to_uid": "4", "to_pin": "in1"},  # skip-column Col 0 -> Col 2
                    {"from_uid": "4", "from_pin": "out", "to_uid": "5", "to_pin": "in"},
                    {"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in"},
                    {"from_uid": "20", "from_pin": "eno", "to_uid": "21", "to_pin": "en"},
                ],
            }
        ],
    }

    svg = render_fbd_network_svg(nw)
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")

    # 3 components -> 2 horizontal dashed band separators
    seps = [
        float(el.attrib["y1"])
        for el in root.iter()
        if el.tag.endswith("}line") and el.attrib.get("stroke-dasharray") == "5,5"
    ]
    assert len(seps) == 2

    # Band 2 coil label stays below separator 1 (not jumped back to Row 0)
    text_y = {
        (el.text or "").strip(): float(el.attrib["y"])
        for el in root.iter()
        if el.tag.endswith("}text") and "y" in el.attrib
    }
    assert text_y["Band2_Coil"] > seps[0]
    assert text_y["Sum_Val"] > seps[1]

    # Skip-column wire has 6 points (bottom detour corridor)
    six_pt_polys = [
        el for el in root.iter()
        if el.tag.endswith("}polyline") and len(el.attrib["points"].split()) == 6
    ]
    assert len(six_pt_polys) == 1

    # Add `eno` wire Y and `Sum_Val` out operand label Y are distinct
    add_eno_wire_ys = [
        float(el.attrib["points"].split()[0].split(",")[1])
        for el in root.iter()
        if el.tag.endswith("}polyline")
        and float(el.attrib["points"].split()[0].split(",")[1]) > seps[1]
    ]
    assert len(add_eno_wire_ys) == 1
    assert abs(add_eno_wire_ys[0] - (text_y["Sum_Val"] - 4.0)) >= 20.0

    # No negative text coordinates
    for el in root.iter():
        if el.tag.endswith("}text") and "x" in el.attrib:
            assert float(el.attrib["x"]) >= 0.0


def test_fbd_concentric_fanin_and_straight_one_to_one_wire() -> None:
    nw = {
        "index": 7,
        "nid": "70",
        "language": "FBD_CLASSIC",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Eq", "pins": {"in1": "A1", "in2": "1"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "Eq", "pins": {"in1": "A2", "in2": "2"}, "negated_pins": []},
            {"uid": "3", "kind": "Part", "name": "Eq", "pins": {"in1": "A3", "in2": "3"}, "negated_pins": []},
            {"uid": "4", "kind": "Part", "name": "Eq", "pins": {"in1": "A4", "in2": "4"}, "negated_pins": []},
            {"uid": "5", "kind": "Part", "name": "Eq", "pins": {"in1": "A5", "in2": "5"}, "negated_pins": []},
            {"uid": "6", "kind": "Part", "name": "A", "pins": {}, "negated_pins": []},
            {"uid": "7", "kind": "Part", "name": "SCoil", "pins": {"operand": "FanIn_Set"}, "negated_pins": []},
        ],
        "wires": [
            {
                "powerrail": False,
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "6", "to_pin": "in1"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "6", "to_pin": "in2"},
                    {"from_uid": "3", "from_pin": "out", "to_uid": "6", "to_pin": "in3"},
                    {"from_uid": "4", "from_pin": "out", "to_uid": "6", "to_pin": "in4"},
                    {"from_uid": "5", "from_pin": "out", "to_uid": "6", "to_pin": "in5"},
                    {"from_uid": "6", "from_pin": "out", "to_uid": "7", "to_pin": "in"},
                ],
            }
        ],
    }

    svg = render_fbd_network_svg(nw)
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")

    # Collect polylines as list of (x, y) tuples
    polys: list[list[tuple[float, float]]] = []
    for el in root.iter():
        if el.tag.endswith("}polyline"):
            pts = [tuple(float(v) for v in p.split(",")) for p in el.attrib["points"].split()]
            polys.append(pts)

    # 5 fan-in edges + 1 gate->coil edge
    assert len(polys) == 6

    # Separate fan-in (left column) vs gate->coil (right column)
    max_start_x = max(p[0][0] for p in polys)
    fanin_polys = [p for p in polys if p[0][0] < max_start_x - 10.0]
    coil_polys = [p for p in polys if p[0][0] >= max_start_x - 10.0]
    assert len(fanin_polys) == 5
    assert len(coil_polys) == 1

    # 1-to-1 gate->coil connection is dead-straight horizontally
    coil_pts = coil_polys[0]
    assert abs(coil_pts[0][1] - coil_pts[-1][1]) < 1e-6

    # Sort fan-in edges by destination pin Y (in1..in5)
    fanin_polys.sort(key=lambda p: p[-1][1])
    in1, in2, in3, in4, in5 = fanin_polys

    # Middle wire (in3) is straight horizontal
    assert abs(in3[0][1] - in3[-1][1]) < 1e-6

    # Concentric nesting: outer sources have strictly larger mid_x than inner sources
    assert len(in1) == 4 and len(in2) == 4 and len(in4) == 4 and len(in5) == 4
    assert in1[1][0] > in2[1][0]
    assert in5[1][0] > in4[1][0]

    # No negative text coordinates
    for el in root.iter():
        if el.tag.endswith("}text") and "x" in el.attrib:
            assert float(el.attrib["x"]) >= 0.0


def _assert_valid_svg_with_numeric_dims(svg_text: str) -> ET.Element:
    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg")
    w = int(float(root.attrib["width"]))
    h = int(float(root.attrib["height"]))
    vb = root.attrib["viewBox"].split()
    assert len(vb) == 4
    assert int(float(vb[2])) == w
    assert int(float(vb[3])) == h
    for el in root.iter():
        if el.tag.endswith("}text") and "x" in el.attrib:
            assert float(el.attrib["x"]) >= 0.0
    return root


def test_render_network_svg_force_mode_cross_rendering_and_themes() -> None:
    lad_nw = {
        "index": 1,
        "nid": "10",
        "language": "LAD",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "Not", "pins": {}, "negated_pins": []},
            {"uid": "3", "kind": "Call", "name": "TON", "instance": "DelayT_DB", "pins": {"PT": "T#2s", "Q": "TimerDone"}},
            {"uid": "4", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorRun"}, "negated_pins": []},
        ],
        "wires": [
            {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
            {
                "powerrail": False,
                "powerrail_links": [],
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "IN"},
                    {"from_uid": "3", "from_pin": "Q", "to_uid": "4", "to_pin": "in"},
                ],
            },
        ],
    }
    fbd_nw = {
        "index": 2,
        "nid": "20",
        "language": "FBD_CLASSIC",
        "elements": [
            {"uid": "1", "kind": "Part", "name": "A", "pins": {"in1": "PermA", "in2": "PermB"}, "negated_pins": []},
            {"uid": "2", "kind": "Part", "name": "O", "pins": {"in2": "ManualReq"}, "negated_pins": []},
            {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "ValveOut"}, "negated_pins": []},
        ],
        "wires": [
            {
                "powerrail": False,
                "pcon_links": [
                    {"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in1"},
                    {"from_uid": "2", "from_pin": "out", "to_uid": "3", "to_pin": "in"},
                ],
            }
        ],
    }

    for theme in ("light", "dark"):
        # Auto-dispatch preserves backward compatibility
        auto_lad = render_network_svg(lad_nw, theme=theme)
        assert 'class="rail"' in auto_lad
        _assert_valid_svg_with_numeric_dims(auto_lad)

        auto_fbd = render_network_svg(fbd_nw, theme=theme)
        assert 'class="rail"' not in auto_fbd
        _assert_valid_svg_with_numeric_dims(auto_fbd)

        # LAD -> FBD forced
        forced_fbd = render_network_svg(lad_nw, theme=theme, force_mode="fbd")
        _assert_valid_svg_with_numeric_dims(forced_fbd)
        assert 'class="rail"' not in forced_fbd
        assert "Contact" in forced_fbd
        assert "DelayT_DB" in forced_fbd
        assert "MotorRun" in forced_fbd

        # FBD -> LAD forced (rail-less FBD with A + O + Coil)
        forced_lad = render_network_svg(fbd_nw, theme=theme, force_mode="lad")
        _assert_valid_svg_with_numeric_dims(forced_lad)
        assert 'class="rail"' in forced_lad
        assert ">LAD</text>" in forced_lad
        assert "#2563EB" in forced_lad
        assert "PermA" in forced_lad
        assert "ManualReq" in forced_lad
        assert "ValveOut" in forced_lad

    # Invalid force_mode raises ValueError
    try:
        render_network_svg(lad_nw, force_mode="invalid")
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for invalid force_mode")
