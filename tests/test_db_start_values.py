"""Clean-room unit tests for TIA Portal DB inventory and <Root> start-value extraction (Z6.13.2)."""

from __future__ import annotations

from open_zap.extractor import (
    extract_db_inventory,
    extract_interface_start_values,
    render_markdown_report,
)
from open_zap.html_dossier import render_html_dossier
from open_zap.sysmac_migration import generate_sysmac_migration


def _make_sample_project(db_inv: list[dict], db_vals: list[dict]) -> dict:
    return {
        "project_name": "SyntheticDBDemo",
        "source": "synthetic.zap20",
        "out_slug": "SyntheticDBDemo",
        "metadata": {"tia_version": "V20", "ap_file": "SyntheticDBDemo.ap20", "products": []},
        "plf_stats": {
            "plf_bytes": 1024,
            "zlib_chunks": 2,
            "chained_blobs": 1,
            "ident_xml_parts": 1,
            "unique_rids": 2,
            "resolved_refs": 0,
            "total_refs": 0,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "tag_addresses": [],
        "db_inventory": db_inv,
        "db_start_values": db_vals,
        "networks": [],
        "scl_blocks": [],
        "graph_blocks": [],
    }


def test_extract_db_inventory_shared_and_instance() -> None:
    ident_xml = (
        b'<IdentXmlPart xmlns="http://schemas.siemens.com/Simatic/ES/14/IdentManager/IdentXmlPart.xsd">'
        b'<AufDBBlock>'
        b'<ID N="DB_Tank" S="Global" RID="1" IS="1">'
        b'<CS><C NID="1" UID="10" AK="InstanceDB" /><C NID="1" UID="20" XH="1" /></CS>'
        b'</ID>'
        b'<OD S="16"><TD TDF="OST" T="Block_FB:-100:FB_TankCtrl" /></OD>'
        b'</AufDBBlock>'
        b'<DepDBBlock>'
        b'<ID N="DB_Tank" S="Global" RID="2" IS="1">'
        b'<CS><C NID="1" UID="20" /><C NID="1" UID="30" /></CS>'
        b'</ID>'
        b'<OD S="16"><TD TDF="OST" T="Block_FB:-100:FB_TankCtrl" /></OD>'
        b'</DepDBBlock>'
        b'<AufDBBlock>'
        b'<ID N="DB_Params" S="Global" RID="3" IS="1">'
        b'<CS><C NID="1" UID="40" AK="Monitor" /></CS>'
        b'</ID>'
        b'<OD S="16"><TD TDF="OST" T="Block_DB:-200:DB_Params" /></OD>'
        b'</AufDBBlock>'
        b'</IdentXmlPart>'
    )
    inv = extract_db_inventory([("RAW", ident_xml)])
    assert len(inv) == 2
    by_name = {d["name"]: d for d in inv}

    assert by_name["DB_Params"] == {
        "name": "DB_Params",
        "kind": "shared",
        "parent_type": "",
        "refs": 1,
    }
    assert by_name["DB_Tank"] == {
        "name": "DB_Tank",
        "kind": "instance",
        "parent_type": "FB_TankCtrl",
        "refs": 3,
    }


def test_extract_interface_start_values_nested_and_array() -> None:
    root_xml = (
        b'<Root RIdSlots="0">'
        b'<Member ID="2" Name="Input" SubPartIndex="0" StdO="0">'
        b'<Member ID="51" Name="Enable" RID="0x02000001" StdO="0" LID="9" />'
        b'<Member ID="52" Name="Setpoint" RID="0x02000008" StdO="16" Remanence="Retain" LID="10" />'
        b'</Member>'
        b'<Member ID="5" Name="Static" SubPartIndex="3" StdO="0">'
        b'<Member ID="58" Name="Limits" Type="Struct" StdO="0">'
        b'<Member ID="51" Name="High" RID="0x02000030" StdO="0" />'
        b'</Member>'
        b'<Member ID="59" Name="Zones" Type="Array[1..2] of Struct" StdO="64">'
        b'<Member ID="51" Name="Target" RID="0x02000005" StdO="0" />'
        b'</Member>'
        b'</Member>'
        b'<Values>'
        b'<V p="52" v="42.5" />'
        b'<V p="58:51" v="120.0" />'
        b'<V p="59[1]:51" v="7" />'
        b'</Values>'
        b'</Root>'
    )
    rows = extract_interface_start_values([("BLOB@0x10", root_xml)])
    assert len(rows) == 4

    with_vals = [r for r in rows if r["start_value"]]
    assert len(with_vals) == 3

    by_path = {r["member_path"]: r for r in rows}
    assert by_path["Setpoint"]["section"] == "Input"
    assert by_path["Setpoint"]["data_type"] == "Real"
    assert by_path["Setpoint"]["offset"] == "2.0"
    assert by_path["Setpoint"]["remanence"] == "Retain"
    assert by_path["Setpoint"]["start_value"] == "42.5"

    assert by_path["Limits.High"]["section"] == "Static"
    assert by_path["Limits.High"]["data_type"] == "LReal"
    assert by_path["Limits.High"]["start_value"] == "120.0"

    assert by_path["Zones[1].Target"]["section"] == "Static"
    assert by_path["Zones[1].Target"]["data_type"] == "Int"
    assert by_path["Zones[1].Target"]["start_value"] == "7"

    assert by_path["Enable"]["data_type"] == "Bool"
    assert by_path["Enable"]["offset"] == "0.0"
    assert by_path["Enable"]["start_value"] == ""


def test_dossier_markdown_and_csv_include_db_start_values() -> None:
    db_inv = [{"name": "DB_Tank", "kind": "instance", "parent_type": "FB_TankCtrl", "refs": 2}]
    db_vals = [
        {
            "section": "Input",
            "member_path": "Setpoint",
            "name": "Setpoint",
            "data_type": "Real",
            "offset": "2.0",
            "remanence": "Retain",
            "accessibility": "Public",
            "start_value": "42.5",
        }
    ]
    proj = _make_sample_project(db_inv, db_vals)

    md = render_markdown_report(proj)
    assert "## Data Blocks & Start Values" in md
    assert "DB_Tank" in md
    assert "FB_TankCtrl" in md
    assert "Setpoint" in md
    assert "42.5" in md

    html_en = render_html_dossier(proj, lang="en")
    assert "Data Blocks &amp; Start Values" in html_en
    assert "Bloques de Datos y Valores Iniciales" in html_en  # i18n dictionary
    assert "DB_Tank" in html_en
    assert "42.5" in html_en
    assert "db_values.csv" in html_en

    artifacts = generate_sysmac_migration(proj)
    assert "db_values.csv" in artifacts
    csv_text = artifacts["db_values.csv"]
    assert "Section,Member,Type,Offset,Remanence,Accessibility,StartValue" in csv_text
    assert "Input,Setpoint,Real,2.0,Retain,Public,42.5" in csv_text


def test_dossier_markdown_and_csv_omit_when_empty() -> None:
    proj = _make_sample_project([], [])

    md = render_markdown_report(proj)
    assert "## Data Blocks & Start Values" not in md

    html = render_html_dossier(proj, lang="en")
    assert 'data-i18n="hw_db_title"' not in html

    artifacts = generate_sysmac_migration(proj)
    assert "db_values.csv" not in artifacts
