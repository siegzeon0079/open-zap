"""Synthetic tests for ISA-101 interactive HTML dossier (--html) and local UI (open-zap ui)."""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from open_zap import render_html_dossier
from open_zap.cli import main as cli_main
from open_zap.web_ui import create_ui_server


def _synthetic_plf() -> bytes:
    return b"""
<IdentXmlPart>
  <GlobalAccess><ID RID="1" N="BtnStart" S="Global"><CS><C NID="1" UID="1"/></CS></ID></GlobalAccess>
  <GlobalAccess><ID RID="2" N="MotorRun" S="Global"><CS><C NID="1" UID="2"/></CS></ID></GlobalAccess>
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


def _write_synthetic_zap(path: Path, plf_xml: bytes, ap_name: str = "Synth.ap18") -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(ap_name, b"<Document><ProductName>TIA Portal</ProductName></Document>")
        zf.writestr("System/PEData.plf", plf_xml)


def test_render_html_dossier_isa101_self_contained() -> None:
    project = {
        "project_name": "DossierCell",
        "metadata": {"tia_version": "V18"},
        "hardware_mlfbs": ["6ES7 511-1TK01-0AB0"],
        "technology_objects": {"types": ["TO_PositioningAxis"], "instances": ["Axis_1"]},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": ["MainScreen"], "widgets": []},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}},
                ],
                "wires": [],
                "operands": ["StartBtn", "MotorOut"],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "LAD",
                "elements": [
                    {"uid": "3", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}},
                    {"uid": "4", "kind": "Part", "name": "SCoil", "pins": {"operand": "OrphanLatch"}},
                ],
                "wires": [],
                "operands": ["MotorOut", "OrphanLatch"],
            },
        ],
    }

    doc = render_html_dossier(project)
    # ISA-101 color tokens
    for token in ("#ECEEF2", "#1C2026", "#DC2626", "#D97706"):
        assert token in doc

    # Inline SVG, xref symbols, lint findings, Sysmac ST
    assert "<svg" in doc
    assert "StartBtn" in doc
    assert "MotorOut" in doc
    assert "OZ001" in doc
    assert "OZ002" in doc
    assert "sysmac_program.st" in doc
    assert "plcopen.xml" in doc

    # Zero external http(s) script/stylesheet links
    assert not re.search(r'<script[^>]+src=["\']https?://', doc, re.IGNORECASE)
    assert not re.search(r'<link[^>]+href=["\']https?://', doc, re.IGNORECASE)


def test_inline_svg_styles_are_scoped_per_theme() -> None:
    project = {
        "project_name": "ScopedSvgCell",
        "metadata": {"tia_version": "V18"},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}},
                ],
                "wires": [],
                "operands": ["StartBtn", "MotorOut"],
            }
        ],
    }

    doc = render_html_dossier(project, theme="light")
    doc_rendered = re.sub(r'<script type="text/plain"[^>]*>.*?</script>', "", doc, flags=re.DOTALL)
    assert ".svg-light .bg {" in doc_rendered
    assert ".svg-dark .bg {" in doc_rendered
    assert "\n  .bg {" not in doc_rendered
    assert "\n.bg {" not in doc_rendered
    assert "<![CDATA[" not in doc_rendered


def test_html_dossier_bilingual_en_es_support() -> None:
    project = {
        "project_name": "BilingualCell",
        "metadata": {"tia_version": "V18"},
        "networks": [],
        "scl_blocks": [],
    }
    doc_es = render_html_dossier(project, lang="es")
    assert '<html lang="es"' in doc_es
    assert 'id="lang-toggle"' in doc_es
    assert "const I18N =" in doc_es
    assert "data-i18n=" in doc_es
    assert "open-zap-lang" in doc_es
    assert "open-zap-theme" in doc_es
    assert "open-zap-ready" in doc_es
    assert "html.embedded #lang-toggle" in doc_es
    assert "Escalera" in doc_es
    assert "Referencias Cruzadas" in doc_es


def test_cli_html_flag_writes_dossier(tmp_path: Path) -> None:
    zap = tmp_path / "cell.zap18"
    _write_synthetic_zap(zap, _synthetic_plf())
    out_dir = tmp_path / "exports"
    assert cli_main([str(zap), "--out", str(out_dir), "--html"]) == 0
    dossier_path = out_dir / "cell" / "dossier.html"
    assert dossier_path.is_file()
    content = dossier_path.read_text(encoding="utf-8")
    assert "#ECEEF2" in content
    assert "BtnStart" in content


def test_web_ui_server_inspect_and_download(tmp_path: Path) -> None:
    zap = tmp_path / "ui_cell.zap18"
    _write_synthetic_zap(zap, _synthetic_plf())
    zap_bytes = zap.read_bytes()

    server = create_ui_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"

        # GET /
        with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
            assert resp.status == 200
            html_shell = resp.read().decode("utf-8")
            assert "open-zap Local UI" in html_shell
            assert 'id="btn-lang"' in html_shell
            assert "Interfaz Local open-zap" in html_shell
            assert "open-zap-lang" in html_shell
            assert "open-zap-theme" in html_shell
            assert "open-zap-ready" in html_shell

        # POST /api/inspect with raw archive bytes + X-Filename
        req = urllib.request.Request(
            f"{base}/api/inspect",
            data=zap_bytes,
            headers={"X-Filename": "ui_cell.zap18", "Content-Type": "application/octet-stream"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode("utf-8"))
            assert payload["networks_count"] >= 1
            assert payload["symbols_count"] == 2
            assert "<svg" in payload["dossier_html"]

        # GET /api/download/plcopen.xml
        with urllib.request.urlopen(f"{base}/api/download/plcopen.xml", timeout=5) as resp:
            assert resp.status == 200
            xml_body = resp.read().decode("utf-8")
            assert "http://www.plcopen.org/xml/tc6_0201" in xml_body

        # GET /api/download/lint.sarif
        with urllib.request.urlopen(f"{base}/api/download/lint.sarif", timeout=5) as resp:
            assert resp.status == 200
            sarif = json.loads(resp.read().decode("utf-8"))
            assert sarif["version"] == "2.1.0"

        # GET /api/download/graph_all.svg -> 404 when no GRAPH blocks
        try:
            urllib.request.urlopen(f"{base}/api/download/graph_all.svg", timeout=5)
            raise AssertionError("Expected 404 for graph_all.svg with no GRAPH blocks")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404

        # POST /api/inspect-path
        path_req = urllib.request.Request(
            f"{base}/api/inspect-path",
            data=json.dumps({"path": str(zap)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(path_req, timeout=5) as resp:
            assert resp.status == 200
            p_res = json.loads(resp.read().decode("utf-8"))
            assert p_res["networks_count"] >= 1
            assert p_res["symbols_count"] == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dossier_js_unescapes_svg_script_targets() -> None:
    """Copy SVG and Download handlers must unescape <\\/ back to </ for <script> targets."""
    proj = {
        "project_name": "SvgUnescapeTest",
        "metadata": {"tia_version": "V18"},
        "networks": [],
        "graph_blocks": [],
        "scl_blocks": [],
    }
    doc = render_html_dossier(proj)
    assert "target.tagName === 'SCRIPT'" in doc
    assert r"target.textContent.replace(/<\\\//g, '</')" in doc


def test_dossier_lad_fbd_st_toggle_cards() -> None:
    """LAD and FBD network cards expose LAD | FBD | ST segmented toggles and all 3 pre-rendered views."""
    proj = {
        "project_name": "MultiViewCell",
        "metadata": {"tia_version": "V21"},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
                ],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "FBD_CLASSIC",
                "elements": [
                    {"uid": "10", "kind": "Part", "name": "A", "pins": {"in1": "PermA", "in2": "PermB"}, "negated_pins": []},
                    {"uid": "11", "kind": "Part", "name": "Coil", "pins": {"operand": "ValveOut"}, "negated_pins": []},
                ],
                "wires": [
                    {"powerrail": False, "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in"}]},
                ],
            },
        ],
        "scl_blocks": [],
        "graph_blocks": [],
    }

    doc = render_html_dossier(proj)

    # Tabs preserved
    assert 'data-tab="tab-ladder"' in doc
    assert 'data-tab="tab-fbd"' in doc
    assert "Ladder (1)" in doc
    assert "FBD (1)" in doc

    # LAD card defaults to active-view="lad"; FBD card defaults to active-view="fbd"
    assert 'id="nw-1" data-active-view="lad"' in doc
    assert 'id="fbd-2" data-active-view="fbd"' in doc

    # Toggle controls & dynamic copy/download buttons present
    assert "view-toggle-btn" in doc
    assert "copy-active-btn" in doc
    assert "dl-active-btn" in doc

    # Raw payload scripts for all 3 views on both cards
    for cid in ("nw-1", "fbd-2"):
        assert f'id="{cid}-raw-lad"' in doc
        assert f'id="{cid}-raw-fbd"' in doc
        assert f'id="{cid}-raw-st"' in doc

    # ST views contain translated expressions
    assert "MotorOut := StartBtn;" in doc
    assert "ValveOut := PermA AND PermB;" in doc

    # Bilingual tooltips present
    assert "view_lad_title" in doc
    assert "Diagrama Escalera (LAD)" in doc
    assert "Diagrama de Bloques de Función (FBD)" in doc
    assert "Texto Estructurado (ST)" in doc


def test_dossier_global_bulk_view_switcher_and_empty_omission() -> None:
    proj_with_logic = {
        "project_name": "BulkSwitchCell",
        "metadata": {"tia_version": "V21"},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorOut"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
                ],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "FBD_CLASSIC",
                "elements": [
                    {"uid": "10", "kind": "Part", "name": "A", "pins": {"in1": "PermA", "in2": "PermB"}, "negated_pins": []},
                    {"uid": "11", "kind": "Part", "name": "Coil", "pins": {"operand": "ValveOut"}, "negated_pins": []},
                ],
                "wires": [
                    {"powerrail": False, "pcon_links": [{"from_uid": "10", "from_pin": "out", "to_uid": "11", "to_pin": "in"}]},
                ],
            },
        ],
        "scl_blocks": [],
        "graph_blocks": [],
    }
    doc = render_html_dossier(proj_with_logic)
    assert "bulk-view-toggle" in doc
    for mode in ("default", "lad", "fbd", "st"):
        assert f'data-bulk-view="{mode}"' in doc
    assert 'data-default-view="lad"' in doc
    assert 'data-default-view="fbd"' in doc
    assert "function setCardView(" in doc
    assert "bulk_view_default" in doc
    assert "Todo LAD" in doc
    assert "Todo FBD" in doc
    assert "Todo ST" in doc

    # Omitted on SCL-only / GRAPH-only dossiers with no LAD or FBD networks
    proj_scl_only = {
        "project_name": "SclOnlyCell",
        "metadata": {"tia_version": "V21"},
        "networks": [],
        "scl_blocks": [{"name": "CalcBlock", "code": "x := 1;", "source": "SCL", "line_count": 1}],
        "graph_blocks": [],
    }
    doc_scl = render_html_dossier(proj_scl_only)
    assert "bulk-view-toggle" not in doc_scl


def test_dossier_persists_theme_in_localstorage() -> None:
    proj = {
        "project_name": "ThemePersistCell",
        "metadata": {"tia_version": "V21"},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
    }
    doc = render_html_dossier(proj)
    assert "localStorage.getItem('open_zap_theme')" in doc
    assert "localStorage.setItem('open_zap_theme', nextTheme)" in doc


def test_disclaimer_footer_and_iframe_dedup(tmp_path: Path) -> None:
    import sys

    proj = {
        "project_name": "FooterTestCell",
        "metadata": {"tia_version": "V21"},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
    }
    doc = render_html_dossier(proj)
    assert ".in-iframe footer" in doc
    assert "window.self !== window.top" in doc
    assert "Generated locally by open-zap. Not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen." in doc
    assert "Generado localmente por open-zap. No afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen." in doc

    scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from build_pages import build_pages

    site_dir = tmp_path / "_site"
    build_pages(site_dir)
    index_txt = (site_dir / "index.html").read_text(encoding="utf-8")
    assert '<footer data-i18n="footer"></footer>' in index_txt
    assert "open-zap is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners." in index_txt
    assert "open-zap es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios." in index_txt


def test_dossier_renders_enriched_hmi_inventory() -> None:
    proj = {
        "project_name": "HmiDossierCell",
        "metadata": {"tia_version": "V18"},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
        "hmi_inventory": {
            "has_hmi_runtime_file": True,
            "screens": ["Alarm_Screen", "Menú_Principal"],
            "widgets": ["Button_9", "Start_PB"],
            "widget_details": [
                {"name": "Start_PB", "class": "Button", "left": 214, "top": 57, "width": 130, "height": 54}
            ],
            "captions": ["Alarm Active", "Cycle Start", "POWER"],
            "button_captions": ["POWER"],
            "hmi_tags": ["ConveyorSpeed", "SystemStartPB"],
            "plc_tag_links": [{"tag": "SystemStartPB", "networks": [1, 4]}],
            "popup_screens": 2,
        },
    }
    doc = render_html_dossier(proj, lang="en")
    assert "Menú_Principal" in doc
    assert "hw_popup_screens" in doc
    assert "<strong>2</strong>" in doc
    assert "<td><code>Start_PB</code></td><td><code>Button</code></td><td><code>214, 57, 130×54</code></td>" in doc
    assert "Bounds (L, T, W×H)" in doc
    assert "Button Captions" in doc
    assert "POWER" in doc
    assert "Cycle Start" in doc
    assert "SystemStartPB" in doc
    assert "NW01, NW04" in doc
    assert "HMI ↔ PLC Tag Cross-Reference" in doc
    assert "Referencia Cruzada HMI ↔ PLC" in doc
    assert "Textos de Botones" in doc
    assert "Textos de Pantalla" in doc
    assert "Etiquetas HMI" in doc
    assert "Pantallas emergentes" in doc


def test_hmi_wireframe_svg_and_dossier_preview_card() -> None:
    import xml.etree.ElementTree as ET

    from open_zap import render_hmi_wireframe_svg

    # No positioned widgets -> None
    assert render_hmi_wireframe_svg({}) is None
    assert render_hmi_wireframe_svg({"widget_details": [{"name": "Btn", "class": "Button"}]}) is None

    inv = {
        "screens": ["Main <Screen> & Ops"],
        "widget_details": [
            {"name": "Btn_Start", "class": "Button", "left": 20, "top": 40, "width": 120, "height": 50},
            {"name": "Lamp_1", "class": "Circle", "left": 200, "top": 40, "width": 40, "height": 40},
            {"name": "Speed_IO", "class": "IOField", "left": 20, "top": 120, "width": 140, "height": 32},
            {"name": "Note <1>", "class": "TextField", "left": 200, "top": 120, "width": 120, "height": 28},
        ],
    }
    svg = render_hmi_wireframe_svg(inv)
    assert svg is not None
    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["width"].isdigit()
    assert root.attrib["height"].isdigit()
    assert f"0 0 {root.attrib['width']} {root.attrib['height']}" == root.attrib["viewBox"]
    assert "max-width:100%;height:auto" in root.attrib["style"]
    assert "--bg-canvas" in svg
    assert "<ellipse" in svg
    assert "Btn_Start (Button) — 20,40 120×50" in svg
    assert "Note &lt;1&gt; (TextField) — 200,120 120×28" in svg
    assert "Main &lt;Screen&gt; &amp; Ops" in svg

    proj = {
        "project_name": "WireframeCell",
        "metadata": {"tia_version": "V18"},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
        "hmi_inventory": inv,
    }
    doc = render_html_dossier(proj, lang="en")
    assert "HMI Screen Wireframe Preview" in doc
    assert "Vista Previa Wireframe de Pantalla HMI" in doc
    assert 'data-copy-png="hmi-wireframe-raw-svg"' in doc
    assert 'data-png-name="hmi_wireframe.png"' in doc
    assert 'id="hmi-wireframe-raw-svg"' in doc


def test_multi_screen_hmi_wireframes_and_selector_pills() -> None:
    import xml.etree.ElementTree as ET

    from open_zap import render_hmi_screen_wireframes, render_hmi_wireframe_svg

    inv = {
        "screens": ["Main", "Alarms"],
        "screen_layouts": [
            {
                "name": "Main",
                "width": 800,
                "height": 480,
                "widgets": [
                    {"name": "Button_1", "class": "Button", "left": 20, "top": 30, "width": 120, "height": 50},
                    {"name": "Lamp_1", "class": "Circle", "left": 200, "top": 30, "width": 40, "height": 40},
                ],
            },
            {
                "name": "Alarms",
                "width": 1024,
                "height": 768,
                "widgets": [
                    {"name": "Button_1", "class": "Button", "left": 40, "top": 60, "width": 140, "height": 60},
                ],
            },
        ],
        "widget_details": [
            {"name": "Button_1", "class": "Button", "left": 20, "top": 30, "width": 120, "height": 50},
        ],
    }

    wfs = render_hmi_screen_wireframes(inv)
    assert len(wfs) == 2
    assert wfs[0]["name"] == "Main"
    assert wfs[0]["widget_count"] == 2
    assert wfs[1]["name"] == "Alarms"
    assert wfs[1]["widget_count"] == 1

    root0 = ET.fromstring(wfs[0]["svg"])
    root1 = ET.fromstring(wfs[1]["svg"])
    # Panel dimensions + 24px pad on both sides, 34px header + 24px pad top/bottom
    assert root0.attrib["viewBox"] == "0 0 848 562"
    assert root1.attrib["viewBox"] == "0 0 1072 850"
    assert "Main (800×480)" in wfs[0]["svg"]
    assert "Alarms (1024×768)" in wfs[1]["svg"]

    # Single-screen layout keeps render_hmi_wireframe_svg() using real panel bounds
    single_svg = render_hmi_wireframe_svg({"screen_layouts": [inv["screen_layouts"][0]]})
    assert single_svg is not None
    assert ET.fromstring(single_svg).attrib["viewBox"] == "0 0 848 562"

    proj = {
        "project_name": "MultiScreenCell",
        "metadata": {"tia_version": "V18"},
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
        "hmi_inventory": inv,
    }
    doc = render_html_dossier(proj, lang="en")
    assert "hmi-screen-tabs" in doc
    assert 'role="tab"' in doc
    assert 'aria-selected="true"' in doc
    assert 'aria-selected="false"' in doc
    assert "Main (2)" in doc
    assert "Alarms (1)" in doc
    assert 'id="hmi-wireframe-copy-btn"' in doc
    assert 'data-copy-png="hmi-wireframe-raw-svg-0"' in doc
    assert 'data-hmi-dl-name="Main_wireframe.svg"' in doc
    assert 'data-hmi-dl-name="Alarms_wireframe.svg"' in doc
    assert 'id="hmi-wireframe-raw-svg-0"' in doc
    assert 'id="hmi-wireframe-raw-svg-1"' in doc


def test_wide_monitor_lad_svg_classes_and_css() -> None:
    """LAD SVGs <= 1600px fill 100%, > 1600px get wide-svg horizontal scroll, FBD stays compact."""
    import xml.etree.ElementTree as ET

    from open_zap.svg_renderer import render_network_svg

    normal_nw = {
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

    wide_elements = [
        {"uid": str(i), "kind": "Part", "name": "Contact", "pins": {"operand": f"Wide_Cond_{i}"}}
        for i in range(1, 16)
    ] + [{"uid": "16", "kind": "Part", "name": "Coil", "pins": {"operand": "Wide_Out"}}]
    wide_wires = [
        {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
    ] + [
        {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": str(i), "from_pin": "out", "to_uid": str(i + 1), "to_pin": "in"}]}
        for i in range(1, 16)
    ]
    wide_nw = {"index": 2, "language": "LAD", "elements": wide_elements, "wires": wide_wires}

    normal_svg = render_network_svg(normal_nw, force_mode="lad")
    wide_svg = render_network_svg(wide_nw, force_mode="lad")
    fbd_svg = render_network_svg(normal_nw, force_mode="fbd")

    assert 'class="logic-svg lad-svg"' in normal_svg
    assert "wide-svg" not in normal_svg
    assert int(ET.fromstring(normal_svg).attrib["width"]) <= 1600

    assert 'class="logic-svg lad-svg wide-svg"' in wide_svg
    assert int(ET.fromstring(wide_svg).attrib["width"]) > 1600

    assert 'class="logic-svg fbd-svg"' in fbd_svg

    proj = {
        "project_name": "WideMonitorDemo",
        "metadata": {"tia_version": "V18"},
        "networks": [normal_nw, wide_nw],
        "scl_blocks": [],
        "graph_blocks": [],
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
    }
    doc = render_html_dossier(proj, lang="en")
    assert ".svg-slot svg.lad-svg { display: block; width: 100%; height: auto; }" in doc
    assert ".svg-slot svg.lad-svg.wide-svg { display: block; width: auto; min-width: 100%; max-width: none; height: auto; }" in doc
    assert ".svg-slot svg.fbd-svg { display: block; max-width: 100%; height: auto; }" in doc


def test_block_explorer_master_detail_and_locked_pages_shell(tmp_path: Path) -> None:
    """Ladder and SCL tabs use the 2-column Block Explorer layout and Pages shell is locked to 100vh."""
    import subprocess
    import sys

    proj = {
        "project_name": "BlockExplorerDemo",
        "metadata": {"tia_version": "V18"},
        "networks": [
            {
                "index": 1,
                "nid": "10",
                "language": "LAD",
                "elements": [
                    {"uid": "1", "kind": "Part", "name": "Contact", "pins": {"operand": "StartBtn"}},
                    {"uid": "2", "kind": "Part", "name": "Coil", "pins": {"operand": "MotorRun"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "1", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "1", "from_pin": "out", "to_uid": "2", "to_pin": "in"}]},
                ],
            },
            {
                "index": 2,
                "nid": "20",
                "language": "LAD",
                "elements": [
                    {"uid": "3", "kind": "Part", "name": "Contact", "pins": {"operand": "StopBtn"}},
                    {"uid": "4", "kind": "Part", "name": "Coil", "pins": {"operand": "AlarmOut"}},
                ],
                "wires": [
                    {"powerrail": True, "powerrail_links": [{"to_uid": "3", "to_pin": "in"}], "pcon_links": []},
                    {"powerrail": False, "powerrail_links": [], "pcon_links": [{"from_uid": "3", "from_pin": "out", "to_uid": "4", "to_pin": "in"}]},
                ],
            },
        ],
        "scl_blocks": [
            {"name": "MainSeq", "source": "DEMO", "line_count": 1, "code": "Run := TRUE;"},
            {"name": "AuxSeq", "source": "DEMO", "line_count": 1, "code": "Aux := FALSE;"},
        ],
        "graph_blocks": [],
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
    }
    doc = render_html_dossier(proj, lang="en")
    assert "grid-template-columns: 260px minmax(0, 1fr);" in doc
    assert 'class="explorer-layout" data-explorer="ladder"' in doc
    assert 'class="explorer-layout" data-explorer="scl"' in doc
    assert 'data-explorer-group="ladder" data-target-card="nw-1"' in doc
    assert 'data-explorer-group="ladder" data-target-card="nw-2"' in doc
    assert 'data-explorer-group="scl" data-target-card="scl-block-1"' in doc
    assert 'data-explorer-group="scl" data-target-card="scl-block-2"' in doc
    assert 'class="tabs-right"' in doc
    assert "function selectExplorerItem(" in doc
    assert "btn-primary dl-active-btn" in doc
    assert ".in-iframe footer { display: none; }" in doc

    script = Path(__file__).resolve().parent.parent / "scripts" / "build_pages.py"
    subprocess.run([sys.executable, str(script), "--out", str(tmp_path)], capture_output=True, text=True, check=True)
    index_txt = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "height: 100vh;" in index_txt
    assert "overflow: hidden;" in index_txt
    assert "min-height: 0;" in index_txt
    assert "flex-wrap: nowrap;" in index_txt
    assert "white-space: nowrap;" in index_txt
    assert "Servo (LAD)" in index_txt
    assert "Conveyor (SCL/LAD)" in index_txt
    assert "GRAPH (SFC)" in index_txt
    assert "Packaging Cell (HMI + HW)" in index_txt
    assert "Celda Empaque (HMI + HW)" in index_txt
    assert "Process PID (SCL + FB)" in index_txt
    assert "PID Proceso (SCL + FB)" in index_txt
    assert 'id="demo-packaging"' in index_txt
    assert 'id="demo-pid"' in index_txt
    assert "align-items: stretch;" in doc
    assert "min-height: 520px;" in doc


def test_build_pages_generates_all_five_demos(tmp_path: Path) -> None:
    import sys

    scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from build_pages import build_pages

    written = build_pages(tmp_path / "_site")
    for key in ("servo_demo", "conveyor_demo", "graph_demo", "packaging_demo", "pid_demo"):
        assert key in written
        assert written[key].is_file()

    index_txt = written["index"].read_text(encoding="utf-8")
    for opt_id in ("demo-servo", "demo-conveyor", "demo-graph", "demo-packaging", "demo-pid"):
        assert f'id="{opt_id}"' in index_txt

    pkg_html = written["packaging_demo"].read_text(encoding="utf-8")
    assert "6ES7 515-2AM02-0AB0" in pkg_html
    assert "6ES7 155-6AU01-0BN0" in pkg_html
    assert "6SL3 210-5HB10-4UF0" in pkg_html
    assert "6AV2 123-2GB03-0AX0" in pkg_html
    assert "PackagingOverview" in pkg_html
    assert "RecipeControl" in pkg_html
    assert "HMI Screen Wireframe Preview" in pkg_html
    assert "OZ001" in pkg_html
    assert "OZ002" in pkg_html
    assert "OZ003" in pkg_html

    pid_html = written["pid_demo"].read_text(encoding="utf-8")
    assert "FB_TempPID_Controller" in pid_html
    assert "PID_Compact" in pid_html
    assert "FB_AnalogScale" in pid_html
    assert "plcopen.xml" in pid_html
    assert "sysmac_program.st" in pid_html


def test_isa101_44px_svg_header_strip_no_dark_navy() -> None:
    """LAD and FBD SVGs use the single canonical 44px ISA-101 header strip with LAD/FBD pill."""
    import xml.etree.ElementTree as ET

    from open_zap.svg_renderer import render_network_svg

    nw = {
        "index": 1,
        "nid": "10",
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

    lad_light = render_network_svg(nw, theme="light", force_mode="lad")
    lad_dark = render_network_svg(nw, theme="dark", force_mode="lad")
    fbd_light = render_network_svg(nw, theme="light", force_mode="fbd")

    for svg_txt in (lad_light, lad_dark, fbd_light):
        ET.fromstring(svg_txt)
        assert 'class="hdr-bg" x="0" y="0"' in svg_txt
        assert 'height="44"' in svg_txt
        assert 'class="hdr-line"' in svg_txt
        assert "#2563EB" in svg_txt
        assert 'class="rung-hdr"' not in svg_txt
        assert "hdr-meta" not in svg_txt

    assert "#E8EEF5" in lad_light
    assert "#2D3540" in lad_dark
    assert ">LAD</text>" in lad_light
    assert ">FBD</text>" in fbd_light


def test_compact_sidebar_and_canonical_design_guidelines_parity(tmp_path: Path) -> None:
    """Verify Z6.18 Compact sidebar layout, segmented toggles, canonical pills, KPIs, and dark SVG fill."""
    import subprocess
    import sys

    from open_zap.svg_renderer import render_network_svg

    script = Path(__file__).resolve().parent.parent / "scripts" / "build_pages.py"
    subprocess.run([sys.executable, str(script), "--out", str(tmp_path)], capture_output=True, text=True, check=True)
    index_txt = (tmp_path / "index.html").read_text(encoding="utf-8")

    # Outer shell segmented toggles & persistence/sync
    assert 'data-layout="classic"' in index_txt
    assert 'id="btn-layout-classic"' in index_txt
    assert 'id="btn-layout-compact"' in index_txt
    assert 'id="btn-lang-en"' in index_txt
    assert 'id="btn-lang-es"' in index_txt
    assert "open_zap_layout" in index_txt
    assert "open-zap-layout" in index_txt
    assert ".seg-toggle .seg-btn.active" in index_txt
    assert "#2563EB" in index_txt
    assert "#FFFFFF" in index_txt

    # Canonical .privacy-pill dark colors & unified shell dropdowns
    assert "#172554" in index_txt
    assert "#93C5FD" in index_txt
    assert 'id="demo-select"' in index_txt
    assert 'id="export-select"' in index_txt
    assert ".shell-select" in index_txt
    assert ".shell-select-export" in index_txt

    # Inner dossier compact sidebar & canonical 26px KPI severity indicators
    nw = {
        "index": 1,
        "nid": "10",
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
    proj = {
        "project_name": "CompactParityDemo",
        "metadata": {"tia_version": "V18"},
        "networks": [nw],
        "scl_blocks": [{"name": "MainSCL", "source": "DEMO", "line_count": 1, "code": "IF A THEN X := TRUE; END_IF;"}],
        "graph_blocks": [],
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
    }
    doc = render_html_dossier(proj, lang="en")
    assert 'data-layout="classic"' in doc
    assert ".compact-shell" in doc
    assert ".compact-sidebar" in doc
    assert ".kpi-grid" in doc
    assert '[data-layout="compact"] body > main' in doc
    assert "open-zap-layout" in doc
    assert "height: 26px;" in doc
    assert "#FCA5A5" in doc
    assert "#FCD34D" in doc
    assert "#93C5FD" in doc

    # Dark SVG canvas fill & FBD neutral slate + dark Block Explorer active contrast + header padding (Z6.19)
    assert '[data-theme="dark"] .explorer-item.active' in doc
    assert "color: #E2E6EC;" in doc
    assert "padding: 8px 18px;" in doc
    assert "letter-spacing: 0.05em;" in doc
    assert "font-size: 13px;" in doc
    assert ".explorer-item:last-child" not in doc
    _ei_start = doc.index(".explorer-item {")
    _ei_block = doc[_ei_start:doc.index("}", _ei_start)]
    assert "border-bottom" not in _ei_block
    assert '[data-theme="dark"] .explorer-item:hover { background: #333C48; }' in doc
    assert "color: #1D4ED8;" in doc
    assert ".explorer-item .badge {" in doc
    assert "color: #CBD5E1;" in doc
    assert "explorer-name mono" not in doc
    assert "padding: 8px 12px;" in doc
    assert "color: #93C5FD;" in doc
    assert '[data-theme="dark"] .hl-kw { color: #79C0FF; font-weight: 600; }' in doc
    assert "line-height: 1.5;" in doc
    assert "padding: 12px 14px;" in doc
    assert "padding: 5px 10px;" in doc
    assert '<span class="hl-kw">' in doc
    assert '<span class="hl-num">TRUE</span>' in doc
    assert "min-height: 44px;" in doc
    assert '[data-theme="dark"] .code-toolbar .btn-primary' in doc
    assert "Copy PNG" in doc
    assert "Copiar PNG" in doc
    assert "function copySvgAsPng(" in doc
    assert 'id="dl-export-zip"' in index_txt
    assert "svg/lad/nw_" in index_txt or "svg/lad/nw_" in (Path(__file__).resolve().parent.parent / "scripts" / "build_pages.py").read_text(encoding="utf-8")
    lad_dark = render_network_svg(nw, theme="dark", force_mode="lad")
    assert ".bg { fill: #2D3540; }" in lad_dark
    assert ".hdr-bg { fill: #252B33; }" in lad_dark
    assert "#0b1120" not in lad_dark
    fbd_dark = render_network_svg(nw, theme="dark", force_mode="fbd")
    assert "#333C48" in fbd_dark
    assert "#98A2B3" in fbd_dark
    assert ".fn-def, .fn-title" in fbd_dark
    assert "fill: #E2E6EC;" in fbd_dark
    assert "#14b8a6" not in fbd_dark.lower()
    assert "#0d9488" not in fbd_dark.lower()
    assert "#2dd4bf" not in fbd_dark.lower()
    assert "#0f766e" not in fbd_dark.lower()


