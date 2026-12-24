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
    assert not re.search(r'<script[^>]+src=["\']https?://', doc, re.I)
    assert not re.search(r'<link[^>]+href=["\']https?://', doc, re.I)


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
    assert ".svg-light .bg {" in doc
    assert ".svg-dark .bg {" in doc
    assert "\n  .bg {" not in doc
    assert "\n.bg {" not in doc
    assert "<![CDATA[" not in doc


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

