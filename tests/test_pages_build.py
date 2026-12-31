"""Tests for the GitHub Pages static site builder (scripts/build_pages.py)."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_build_pages_bundle_and_contents(tmp_path: Path) -> None:
    script = REPO_ROOT / "scripts" / "build_pages.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--out", str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0

    # Required outputs exist
    nojekyll = tmp_path / ".nojekyll"
    index_html = tmp_path / "index.html"
    zip_path = tmp_path / "open_zap.zip"
    servo_demo = tmp_path / "demos" / "servo_station.html"
    conveyor_demo = tmp_path / "demos" / "conveyor_scl_lad.html"
    graph_demo = tmp_path / "demos" / "graph_sfc_demo.html"

    assert nojekyll.is_file()
    for f in (index_html, zip_path, servo_demo, conveyor_demo, graph_demo):
        assert f.is_file() and f.stat().st_size > 0

    # Verify open_zap.zip contents
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
    for required in (
        "open_zap/__init__.py",
        "open_zap/extractor.py",
        "open_zap/linter.py",
        "open_zap/html_dossier.py",
        "open_zap/simaticml.py",
        "open_zap/scl.py",
        "open_zap/graph.py",
    ):
        assert required in names

    # Verify index.html references and hygiene
    idx_txt = index_html.read_text(encoding="utf-8")
    assert "./open_zap.zip" in idx_txt
    assert 'cache: "no-store"' in idx_txt
    import re
    assert re.search(r"\./open_zap\.zip\?v=[0-9a-f]{8}", idx_txt)
    assert "./demos/servo_station.html?v=" in idx_txt
    assert "./demos/conveyor_scl_lad.html?v=" in idx_txt
    assert "./demos/graph_sfc_demo.html?v=" in idx_txt
    assert 'id="file-input" accept=".zap15,.zap16,.zap17,.zap18,.zap19,.zap20,.zap21,.zip,.xml,.plf"' in idx_txt
    assert "let loadSeq = 0;" in idx_txt
    assert "inspectFile(fi.files[0], ++loadSeq)" in idx_txt
    assert "loadSeq += 1;" in idx_txt
    assert "if (!isCurrent()) return;" in idx_txt
    assert "finally:\n    Path(_oz_path).unlink(missing_ok=True)" in idx_txt
    assert 'localStorage.getItem("open_zap_theme")' in idx_txt
    assert 'localStorage.setItem("open_zap_theme"' in idx_txt
    assert "pyodide" in idx_txt.lower()
    assert "C:\\" not in idx_txt
    assert "/Users/" not in idx_txt
    assert 'id="btn-lang"' in idx_txt
    assert "Motor WASM" in idx_txt
    assert "Sin subir archivos" in idx_txt
    assert "open-zap-lang" in idx_txt
    assert "open-zap-theme" in idx_txt
    assert "open-zap-ready" in idx_txt

    # Verify demo dossiers contain ISA-101 markers and inline SVGs
    for demo_file in (servo_demo, conveyor_demo):
        content = demo_file.read_text(encoding="utf-8")
        assert "#ECEEF2" in content
        assert "#1C2026" in content
        assert "<svg" in content

    servo_txt = servo_demo.read_text(encoding="utf-8")
    assert "OZ003" in servo_txt

    conveyor_txt = conveyor_demo.read_text(encoding="utf-8")
    assert "Conveyor_StateMachine" in conveyor_txt
    assert "tab-scl" in conveyor_txt

    graph_txt = graph_demo.read_text(encoding="utf-8")
    assert "Packaging_Sequencer" in graph_txt
    assert "tab-graph" in graph_txt
    assert "<svg" in graph_txt
