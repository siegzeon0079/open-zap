#!/usr/bin/env python3
"""
tia_offline_extract.py — Standalone entrypoint wrapper around `open_zap.cli`.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from open_zap.cli import main  # noqa: E402
from open_zap.extractor import (  # noqa: E402, F401
    decode_xml_escapes,
    extract_hardware_mlfbs,
    extract_hmi_inventory,
    extract_technology_objects,
    extract_watch_table_addresses,
    infer_network_nid,
    load_project_inputs,
    parse_ap_metadata,
    parse_flgnets,
    parse_ident_xml_parts,
    process_loaded_project,
    process_project,
    read_varint_backwards_match,
    reconstruct_plf_blobs,
    render_markdown_report,
    resolve_rid,
    safe_filename,
)


if __name__ == "__main__":
    raise SystemExit(main())
