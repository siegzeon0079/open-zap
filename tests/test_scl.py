"""Synthetic tests for offline <SCLSource> XML token decoder and integrations."""

from __future__ import annotations

import copy
import zipfile
from pathlib import Path

from open_zap import (
    decode_scl_source,
    diff_projects,
    export_plcopen_xml,
    format_diff_markdown,
    process_project,
    render_html_dossier,
)


def _synthetic_scl_xml() -> str:
    return """<SCLSource Version="2.0">
  <RootStatements>
    <LC TE=" Control loop"/><NL/>
    <Statement TE="IF">
      <BL NumBLs="1"/><SymVa ODN="Speed"/><BL NumBLs="1"/><OpG/><BL NumBLs="1"/><Const TE="10"/>
      <BL NumBLs="1"/><OpAND/><BL NumBLs="1"/><OpNOT/><BL NumBLs="1"/><SymVa ODN="Fault"/>
      <BL NumBLs="1"/><KwTHEN/><NL/>
      <BL NumBLs="4"/><SymVa ODN="OutCmd"/><BL NumBLs="1"/><OpAs/><BL NumBLs="1"/>
      <SymVa ODN="BaseCmd"/><BL NumBLs="1"/><OpPl/><BL NumBLs="1"/><Const TE="1"/><FiSt/><NL/>
      <KwELSIF/><BL NumBLs="1"/><SymVa ODN="Speed"/><BL NumBLs="1"/><OpL/><BL NumBLs="1"/><Const TE="0"/>
      <BL NumBLs="1"/><KwTHEN/><NL/>
      <BL NumBLs="4"/><SymVa ODN="OutCmd"/><BL NumBLs="1"/><OpAs/><BL NumBLs="1"/>
      <SymVa ODN="BaseCmd"/><BL NumBLs="1"/><OpMi/><BL NumBLs="1"/><Const TE="1"/><FiSt/><NL/>
      <KwELSE/><NL/>
      <BL NumBLs="4"/><Sub ODN="FB_Drive">
        <BracO/>
        <Param><SymPa ODN="Enable"/><BL NumBLs="1"/><OpAs/><BL NumBLs="1"/><Const TE="TRUE"/></Param>
        <Comma/><BL NumBLs="1"/>
        <Param><SymPa ODN="Mode"/><BL NumBLs="1"/><OpU/><BL NumBLs="1"/><Const TE="0"/></Param>
        <Comma/><BL NumBLs="1"/>
        <Param><SymPa ODN="Status"/><BL NumBLs="1"/><OpPa/><BL NumBLs="1"/><SymVa ODN="DrvStat"/></Param>
        <BracC/>
      </Sub><FiSt/><NL/>
      <KwENDIF/><FiSt/>
    </Statement>
  </RootStatements>
</SCLSource>"""


def _write_synthetic_zap20(path: Path, plf_bytes: bytes) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("SynthV20.ap20", b"<Document><ProductName>TIA Portal V20</ProductName></Document>")
        zf.writestr("System/PEData.plf", plf_bytes)


def test_decode_scl_source_exact_text_and_symbols() -> None:
    decoded = decode_scl_source(_synthetic_scl_xml())
    expected = "\n".join(
        [
            "// Control loop",
            "IF Speed > 10 AND NOT Fault THEN",
            "    OutCmd := BaseCmd + 1;",
            "ELSIF Speed < 0 THEN",
            "    OutCmd := BaseCmd - 1;",
            "ELSE",
            "    FB_Drive(Enable := TRUE, Mode <> 0, Status => DrvStat);",
            "END_IF;",
        ]
    )
    assert decoded["version"] == "2.0"
    assert decoded["code"] == expected
    assert decoded["line_count"] == 8
    assert "FB_Drive" in decoded["calls"]
    for sym in ("Speed", "Fault", "OutCmd", "BaseCmd", "Enable", "Mode", "Status", "DrvStat"):
        assert sym in decoded["symbols"]


def test_scl_extraction_from_synthetic_zap20(tmp_path: Path) -> None:
    zap = tmp_path / "scl_v20.zap20"
    _write_synthetic_zap20(zap, _synthetic_scl_xml().encode("utf-8"))
    out_dir = tmp_path / "exports"

    results = process_project(zap, out_dir)
    assert len(results) == 1
    proj = results[0]
    assert len(proj["scl_blocks"]) == 1
    blk = proj["scl_blocks"][0]
    assert blk["index"] == 1
    assert blk["line_count"] == 8
    assert "FB_Drive(" in blk["code"]

    scl_file = out_dir / "scl_v20" / "scl" / "block_01.scl"
    assert scl_file.is_file()
    assert "END_IF;" in scl_file.read_text(encoding="utf-8")

    report = (out_dir / "scl_v20" / "report.md").read_text(encoding="utf-8")
    assert "## SCL Blocks" in report
    assert "FB_Drive(" in report


def test_scl_in_plcopen_html_dossier_and_diff() -> None:
    decoded = decode_scl_source(_synthetic_scl_xml())
    proj_old = {
        "project_name": "SCLCell",
        "metadata": {"tia_version": "V20"},
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "networks": [],
        "scl_blocks": [
            {
                "index": 1,
                "name": "Control_loop",
                "inferred_name": "Control_loop",
                "source": "RAW",
                "version": decoded["version"],
                "line_count": decoded["line_count"],
                "code": decoded["code"],
                "symbols": decoded["symbols"],
                "calls": decoded["calls"],
            }
        ],
    }

    # PLCopen ST POU
    xml_out = export_plcopen_xml(proj_old)
    assert "<ST>" in xml_out
    assert "<xhtml:p>" in xml_out
    assert "Control_loop" in xml_out
    assert "END_IF;" in xml_out

    # HTML Dossier SCL Blocks tab & KPI
    html_out = render_html_dossier(proj_old)
    assert "1 SCL Blocks" in html_out
    assert "tab-scl" in html_out
    assert "FB_Drive(" in html_out

    # Semantic Diff detects SCL line change
    proj_new = copy.deepcopy(proj_old)
    proj_new["scl_blocks"][0]["code"] = proj_old["scl_blocks"][0]["code"].replace("Speed > 10", "Speed > 25")
    diff = diff_projects(proj_old, proj_new)
    assert diff["has_changes"] is True
    assert diff["summary"]["scl_modified"] == 1
    assert len(diff["scl_blocks"]["modified"]) == 1
    md = format_diff_markdown(diff)
    assert "## SCL Blocks" in md
    assert "-IF Speed > 10" in md
    assert "+IF Speed > 25" in md
