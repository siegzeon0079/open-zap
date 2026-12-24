"""Synthetic unit tests for native IEC 61131-3 FBD / FBD_CLASSIC support (Z6.1)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_zap.html_dossier import render_html_dossier
from open_zap.plcopen import export_plcopen_xml
from open_zap.svg_renderer import is_fbd_network, render_fbd_network_svg, render_network_svg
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
