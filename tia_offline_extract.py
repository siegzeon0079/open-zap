#!/usr/bin/env python3
"""
tia_offline_extract.py — Standalone, zero-dependency offline Siemens TIA Portal
project inspector & LAD extractor (no TIA Portal installation required).

Supports:
  - .zap* archives (.zap15, .zap16, .zap17, .zap18, .zap19, ...)
  - .zip archives containing a TIA Portal project folder
  - Unzipped TIA Portal project folders (containing System/PEData.plf)
  - Direct paths to System/PEData.plf

Extracts:
  - Project metadata (.ap* XML)
  - Hardware MLFB order numbers (CPU, SINAMICS drives, motors, HMI panels)
  - Technology Object inventory (type/version & instance names)
  - WinCC HMI screen & widget inventory (names & types)
  - Watch-table / structured tag addresses (%I/%Q/%M and bit offsets)
  - Complete LAD <FlgNet> networks (raw + LEB128-framed 0x78 0x5E zlib page chains)
    with full <IdentXmlPart> resolution (tags, nested DB/UDT paths, literals,
    and FB/MC_* call + instance DB wiring)

Usage:
  python tia_offline_extract.py 1_servo.zap18
  python tia_offline_extract.py 1_servo.zap18 3_servos.zap18 --out ./offline_exports
  python tia_offline_extract.py "Sorting by Height with S7-1200 V15.zip" --json
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def decode_xml_escapes(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)), text)


def safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" ._") or "unnamed"


def read_varint_backwards_match(buf: bytes, pos: int, expected_len: int) -> int | None:
    """Return start offset if 1..4 bytes before `pos` decode as LEB128 == expected_len."""
    for n in (1, 2, 3, 4):
        if pos - n < 0:
            continue
        val = 0
        shift = 0
        ok = True
        for i in range(n):
            b = buf[pos - n + i]
            val |= (b & 0x7F) << shift
            shift += 7
            if i < n - 1 and not (b & 0x80):
                ok = False
                break
            if i == n - 1 and (b & 0x80):
                ok = False
                break
        if ok and val == expected_len:
            return pos - n
    return None


def reconstruct_plf_blobs(plf: bytes) -> tuple[list[tuple[int, int, bytes]], int]:
    """
    Find all LEB128-length-prefixed 0x78 0x5E zlib pages in PEData.plf and
    chain contiguous back-to-back pages into logical multi-page blobs.
    """
    chunks: dict[int, tuple[int, bytes]] = {}
    start = 0
    plf_len = len(plf)

    while True:
        idx = plf.find(b"\x78\x5e", start)
        if idx == -1:
            break
        start = idx + 1
        try:
            decomp = zlib.decompressobj()
            window = plf[idx : min(plf_len, idx + 300_000)]
            dec = decomp.decompress(window)
            if decomp.eof and len(dec) > 0:
                comp_len = len(window) - len(decomp.unused_data)
                var_start = read_varint_backwards_match(plf, idx, comp_len)
                if var_start is not None:
                    chunks[var_start] = (idx + comp_len, dec)
        except Exception:
            pass

    visited: set[int] = set()
    blobs: list[tuple[int, int, bytes]] = []
    for s in sorted(chunks):
        if s in visited:
            continue
        cur = s
        parts: list[bytes] = []
        while cur in chunks and cur not in visited:
            visited.add(cur)
            nxt, dec = chunks[cur]
            parts.append(dec)
            cur = nxt
        blobs.append((s, len(parts), b"".join(parts)))

    return blobs, len(chunks)


# ---------------------------------------------------------------------------
# Project Input Loader
# ---------------------------------------------------------------------------

def _load_from_zipfile(zf: zipfile.ZipFile, source_label: str, default_name: str) -> list[dict[str, Any]]:
    names = zf.namelist()
    plf_files = [n for n in names if n.endswith("PEData.plf")]
    if plf_files:
        ap_files = [n for n in names if re.search(r"\.ap\d+$", n, re.I)]
        rt_files = [n for n in names if n.endswith("RtData.plf")]
        return [
            {
                "source": source_label,
                "out_slug": safe_filename(default_name),
                "project_name": Path(ap_files[0]).stem if ap_files else default_name,
                "ap_file": Path(ap_files[0]).name if ap_files else None,
                "ap_xml": zf.read(ap_files[0]) if ap_files else None,
                "plf": zf.read(plf_files[0]),
                "rt_plf": zf.read(rt_files[0]) if rt_files else None,
            }
        ]

    # Check for nested .zap* or .zip archives inside a bundle zip
    nested = [n for n in names if not n.endswith("/") and re.search(r"\.(?:zap\d+|zip)$", n, re.I)]
    if nested:
        bundle_slug = safe_filename(default_name)
        loaded_list: list[dict[str, Any]] = []
        for member in sorted(nested):
            raw_bytes = zf.read(member)
            bio = io.BytesIO(raw_bytes)
            if not zipfile.is_zipfile(bio):
                continue
            bio.seek(0)
            with zipfile.ZipFile(bio, "r") as sub_zf:
                try:
                    sub_items = _load_from_zipfile(
                        sub_zf,
                        f"{source_label}::{member}",
                        Path(member).stem,
                    )
                except FileNotFoundError:
                    continue
                for item in sub_items:
                    item["out_slug"] = f"{bundle_slug}/{item['out_slug']}"
                    loaded_list.append(item)
        if loaded_list:
            return loaded_list

    raise FileNotFoundError(f"No System/PEData.plf (or nested .zap* archives) found inside: {source_label}")


def load_project_inputs(input_path: Path) -> list[dict[str, Any]]:
    """Load one or more TIA Portal projects from a .zap*, .zip (including nested bundles), folder, or PEData.plf."""
    if input_path.is_dir():
        plf_candidates = list(input_path.rglob("PEData.plf"))
        if not plf_candidates:
            raise FileNotFoundError(f"No PEData.plf found inside directory: {input_path}")
        ap_candidates = [p for p in input_path.rglob("*.ap*") if re.search(r"\.ap\d+$", p.name, re.I)]
        rt_candidates = list(input_path.rglob("RtData.plf"))
        return [
            {
                "source": str(input_path),
                "out_slug": safe_filename(input_path.stem),
                "project_name": ap_candidates[0].stem if ap_candidates else input_path.stem,
                "ap_file": ap_candidates[0].name if ap_candidates else None,
                "ap_xml": ap_candidates[0].read_bytes() if ap_candidates else None,
                "plf": plf_candidates[0].read_bytes(),
                "rt_plf": rt_candidates[0].read_bytes() if rt_candidates else None,
            }
        ]

    if input_path.name.lower() == "pedata.plf":
        proj_name = input_path.parent.parent.name or "PEData"
        return [
            {
                "source": str(input_path),
                "out_slug": safe_filename(proj_name),
                "project_name": proj_name,
                "ap_file": None,
                "ap_xml": None,
                "plf": input_path.read_bytes(),
                "rt_plf": None,
            }
        ]

    if zipfile.is_zipfile(input_path):
        with zipfile.ZipFile(input_path, "r") as zf:
            return _load_from_zipfile(zf, str(input_path), input_path.stem)

    raise ValueError(f"Unsupported input (expected .zap*, .zip, project folder, or PEData.plf): {input_path}")


def parse_ap_metadata(ap_file: str | None, ap_xml: bytes | None) -> dict[str, Any]:
    meta: dict[str, Any] = {"ap_file": ap_file, "tia_version": None, "products": []}
    if ap_file:
        m = re.search(r"\.ap(\d+)$", ap_file, re.I)
        if m:
            meta["tia_version"] = f"V{m.group(1)}"
    if not ap_xml:
        return meta
    try:
        root = ET.fromstring(ap_xml)
        prods: list[str] = []
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag == "ProductName" and el.text and el.text.strip():
                prods.append(el.text.strip())
        meta["products"] = list(dict.fromkeys(prods))
    except Exception:
        pass
    return meta


# ---------------------------------------------------------------------------
# IdentXmlPart & FlgNet Resolution
# ---------------------------------------------------------------------------

def parse_ident_xml_parts(sources: list[tuple[str, bytes]]) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """
    Parse all <IdentXmlPart> XML documents and index entries by RID, recording
    each entry's exact (NID, UID) call-site references from <CS><C .../></CS>.
    """
    pat = re.compile(rb"<IdentXmlPart\b.*?</IdentXmlPart>", re.S)
    by_rid: dict[str, list[dict[str, Any]]] = {}
    part_count = 0

    for src_name, buf in sources:
        for m in pat.finditer(buf):
            part_count += 1
            try:
                root = ET.fromstring(m.group(0))
            except Exception:
                continue

            for child in root:
                kind = child.tag.split("}")[-1]
                id_el = None
                cb_el = None
                td_el = None
                ao_parts: list[str] = []
                bit_offset: int | None = None

                for sub in child.iter():
                    st = sub.tag.split("}")[-1]
                    if st == "ID" and id_el is None:
                        id_el = sub
                    elif st == "CB" and cb_el is None:
                        cb_el = sub
                    elif st == "TD" and td_el is None:
                        td_el = sub
                    elif st == "AO":
                        n_attr = decode_xml_escapes(sub.attrib.get("N", ""))
                        if n_attr:
                            ao_parts.append(n_attr)
                        if bit_offset is None and sub.attrib.get("BO", "").isdigit():
                            bit_offset = int(sub.attrib["BO"])

                if id_el is None:
                    continue
                rid = id_el.attrib.get("RID")
                if not rid:
                    continue

                raw_name = decode_xml_escapes(id_el.attrib.get("N", ""))
                scope = id_el.attrib.get("S", "")
                cs_pairs: set[tuple[str, str]] = set()
                uids: set[str] = set()
                nids: set[str] = set()
                for c in id_el.iter():
                    if c.tag.split("}")[-1] == "C":
                        cnid = c.attrib.get("NID", "")
                        cuid = c.attrib.get("UID", "")
                        if cnid:
                            nids.add(cnid)
                        if cuid:
                            uids.add(cuid)
                        if cnid and cuid:
                            cs_pairs.add((cnid, cuid))

                is_watch_table = bool(nids) and all(n == "-2147483648" for n in nids)
                lit_val = decode_xml_escapes(cb_el.attrib.get("SV", "")) if cb_el is not None else ""
                dtype = ""
                if td_el is not None and td_el.attrib.get("T"):
                    parts_t = td_el.attrib["T"].split(":")
                    dtype = parts_t[-1] if parts_t[-1] else parts_t[0]

                if ao_parts:
                    symbol = ".".join(ao_parts)
                elif raw_name:
                    symbol = raw_name
                elif lit_val:
                    symbol = lit_val
                else:
                    symbol = f"<{kind}>"

                entry = {
                    "rid": rid,
                    "kind": kind,
                    "scope": scope,
                    "symbol": symbol,
                    "data_type": dtype,
                    "is_literal": bool(lit_val and not raw_name and not ao_parts),
                    "bit_offset": bit_offset,
                    "is_watch_table": is_watch_table,
                    "uids": uids,
                    "cs_pairs": cs_pairs,
                    "source": src_name,
                }
                by_rid.setdefault(rid, []).append(entry)

    return by_rid, part_count


def infer_network_nid(
    net_pairs: list[tuple[str, str]],
    by_rid: dict[str, list[dict[str, Any]]],
) -> str | None:
    """Vote on the exact NID for a <FlgNet> using its (UId, RefId) pairs."""
    scores: dict[str, int] = {}
    for uid, rid in net_pairs:
        for entry in by_rid.get(rid, []):
            if entry.get("is_watch_table"):
                continue
            for cnid, cuid in entry["cs_pairs"]:
                if cuid == uid and cnid != "-2147483648":
                    scores[cnid] = scores.get(cnid, 0) + 1
    if not scores:
        return None
    return max(scores.items(), key=lambda kv: kv[1])[0]


def resolve_rid(
    rid: str | None,
    by_rid: dict[str, list[dict[str, Any]]],
    uid: str | None = None,
    preferred_nid: str | None = None,
) -> dict[str, Any] | None:
    if not rid or rid not in by_rid:
        return None
    candidates = by_rid[rid]
    block_cands = [c for c in candidates if not c.get("is_watch_table")]
    pool = block_cands if block_cands else candidates

    # 1. Exact (preferred_nid, uid) match
    if preferred_nid and uid:
        exact = [c for c in pool if (preferred_nid, uid) in c["cs_pairs"]]
        if exact:
            return exact[-1]

    # 2. Exact uid match
    if uid:
        by_uid = [c for c in pool if uid in c["uids"]]
        if by_uid:
            return by_uid[-1]

    # 3. Fallback: prefer access/literal kinds over bare block refs
    for c in reversed(pool):
        if c["kind"] in ("GlobalAccess", "StructuredTagAccess", "SimpleAccess", "InterfaceAccess", "LiteralConstant"):
            return c
    return pool[-1]


def parse_flgnets(
    sources: list[tuple[str, bytes]],
    by_rid: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int, int]:
    """Extract all <FlgNet> XML networks and resolve every <ORef> and <LRef> via (RID, UID, NID)."""
    pat = re.compile(rb"<FlgNet\b.*?</FlgNet>", re.S)
    networks: list[dict[str, Any]] = []
    total_refs = 0
    resolved_refs = 0

    for src_name, buf in sources:
        for m in pat.finditer(buf):
            raw_xml = m.group(0)
            try:
                root = ET.fromstring(raw_xml)
            except Exception:
                continue

            # Pre-collect (UId, RefId) pairs to determine this network's exact NID
            net_pairs: list[tuple[str, str]] = []
            for el in root.iter():
                t = el.tag.split("}")[-1]
                if t in ("ORef", "LRef", "Instance") and el.attrib.get("RefId") and el.attrib.get("UId"):
                    net_pairs.append((el.attrib["UId"], el.attrib["RefId"]))
            nid = infer_network_nid(net_pairs, by_rid)

            parts_by_uid: dict[str, dict[str, Any]] = {}
            orefs_by_uid: dict[str, dict[str, Any]] = {}

            for el in root.iter():
                tag = el.tag.split("}")[-1]
                uid = el.attrib.get("UId", "")
                if tag == "Part":
                    gate = el.attrib.get("Gate") or el.attrib.get("Name") or "Part"
                    parts_by_uid[uid] = {"kind": "Part", "name": gate, "instance": None, "pins": {}}
                elif tag == "LRef":
                    ref_id = el.attrib.get("RefId")
                    total_refs += 1 if ref_id else 0
                    has_instance = any(sub.tag.split("}")[-1] == "Instance" for sub in el)
                    res = resolve_rid(ref_id, by_rid, uid=uid, preferred_nid=nid)
                    if res and not has_instance and res["kind"] in ("FBBlock", "DepDBBlock", "AufDBBlock"):
                        # Prefer FC/Instruction candidate if available for this RID
                        fc_cands = [
                            c for c in by_rid.get(ref_id, [])
                            if not c.get("is_watch_table") and c["kind"] in ("FCBlock", "Instruction", "SysFuncBlock")
                        ]
                        if fc_cands:
                            res = fc_cands[-1]
                    if res:
                        resolved_refs += 1
                    call_name = res["symbol"] if res else f"Block#{ref_id}"
                    inst_name = None
                    for sub in el:
                        if sub.tag.split("}")[-1] == "Instance":
                            irid = sub.attrib.get("RefId")
                            iuid = sub.attrib.get("UId", "")
                            if irid:
                                total_refs += 1
                                ires = resolve_rid(irid, by_rid, uid=iuid, preferred_nid=nid)
                                if ires:
                                    resolved_refs += 1
                                inst_name = ires["symbol"] if ires else f"Inst#{irid}"
                    parts_by_uid[uid] = {
                        "kind": "Call",
                        "name": call_name,
                        "instance": inst_name,
                        "pins": {},
                    }
                elif tag == "ORef":
                    ref_id = el.attrib.get("RefId")
                    if ref_id:
                        total_refs += 1
                        res = resolve_rid(ref_id, by_rid, uid=uid, preferred_nid=nid)
                        if res:
                            resolved_refs += 1
                        orefs_by_uid[uid] = {
                            "ref_id": ref_id,
                            "symbol": res["symbol"] if res else f"Ref#{ref_id}",
                            "data_type": res["data_type"] if res else "",
                            "is_literal": res["is_literal"] if res else False,
                        }

            # Map <Wire> operand connections (OCon -> PCon)
            for wire in root.iter():
                if wire.tag.split("}")[-1] != "Wire":
                    continue
                ocon_uids: list[str] = []
                pcons: list[tuple[str, str]] = []
                for sub in wire:
                    st = sub.tag.split("}")[-1]
                    if st == "OCon" and sub.attrib.get("UId"):
                        ocon_uids.append(sub.attrib["UId"])
                    elif st == "PCon" and sub.attrib.get("UId"):
                        pcons.append((sub.attrib["UId"], sub.attrib.get("PinName", "")))
                for o_uid in ocon_uids:
                    if o_uid in orefs_by_uid:
                        sym = orefs_by_uid[o_uid]["symbol"]
                        for p_uid, pin_name in pcons:
                            if p_uid in parts_by_uid:
                                parts_by_uid[p_uid]["pins"][pin_name or "in"] = sym

            elements: list[dict[str, Any]] = []
            for uid, pinfo in parts_by_uid.items():
                elements.append(
                    {
                        "uid": uid,
                        "kind": pinfo["kind"],
                        "name": pinfo["name"],
                        "instance": pinfo["instance"],
                        "pins": pinfo["pins"],
                    }
                )

            networks.append(
                {
                    "index": len(networks) + 1,
                    "nid": nid,
                    "source": src_name,
                    "language": root.attrib.get("Lang", "LAD"),
                    "elements": elements,
                    "operands": list(dict.fromkeys(v["symbol"] for v in orefs_by_uid.values())),
                    "raw_xml": raw_xml.decode("utf-8", errors="replace"),
                }
            )

    return networks, resolved_refs, total_refs


# ---------------------------------------------------------------------------
# Hardware, Technology Objects, Tag Addresses, & HMI Inventory
# ---------------------------------------------------------------------------

def extract_hardware_mlfbs(all_bytes: bytes) -> list[str]:
    """Extract clean Siemens MLFB order numbers (CPU, SINAMICS, Motors, HMI)."""
    pat = re.compile(rb"\b((?:6ES7|6SL3|1FK2|6AV2|6GK7)\s?[0-9A-Za-z]{3,4}-[0-9A-Za-z*]{5}-[0-9A-Za-z*]{4})")
    found: set[str] = set()
    for m in pat.finditer(all_bytes):
        code = m.group(1).decode("ascii", errors="ignore").strip()
        # Filter generic wildcard templates like 1FK2xxx-xxxxx-xxxx
        if "xxxxx" in code.lower():
            continue
        found.add(code)
    return sorted(found)


def extract_technology_objects(all_bytes: bytes) -> dict[str, Any]:
    to_types = sorted(
        {
            m.group(0).decode("ascii", errors="ignore")
            for m in re.finditer(rb"FBT\.TO\.[A-Za-z0-9_.-]+", all_bytes)
        }
    )
    to_names = sorted(
        {
            m.group(0).decode("ascii", errors="ignore")
            for m in re.finditer(rb"\b(?:PositioningAxis|SpeedAxis|SynchronousAxis|ExternalEncoder|Cam|MeasuringInput|PID_Compact|PID_3Step|PID_Temp|High_Speed_Counter)_[0-9]+\b", all_bytes)
        }
    )
    # Exclude generated interface helper tags like PositioningAxis_1_Actor_Interface_AddressIn
    to_names = [n for n in to_names if "_Actor_" not in n and "_Sensor_" not in n]
    return {"types": to_types, "instances": to_names}


def extract_watch_table_addresses(sources: list[tuple[str, bytes]]) -> list[dict[str, str]]:
    pat = re.compile(rb"<Address>([^<]+)</Address>\s*<Name>([^<]+)</Name>")
    seen: set[tuple[str, str]] = set()
    tags: list[dict[str, str]] = []
    for _, buf in sources:
        for m in pat.finditer(buf):
            addr = m.group(1).decode("utf-8", errors="ignore").strip()
            name = m.group(2).decode("utf-8", errors="ignore").strip().replace('"', "")
            if (name, addr) not in seen:
                seen.add((name, addr))
                tags.append({"name": name, "address": addr})
    return sorted(tags, key=lambda x: (x["address"], x["name"]))


def extract_hmi_inventory(plf: bytes, rt_plf: bytes | None) -> dict[str, Any]:
    combined = plf + (rt_plf or b"")
    screens = sorted(
        {
            m.group(0).decode("ascii", errors="ignore")
            for m in re.finditer(rb"\bScreen_[0-9]+(?=[^0-9A-Za-z_]|b\x00)", combined)
        }
    )
    widgets = sorted(
        {
            m.group(0).decode("ascii", errors="ignore")
            for m in re.finditer(
                rb"\b(?:Button|Circle|Text field|IO field|Symbolic I/O field|Graphic view|Bar|Gauge|Switch|Rectangle|Ellipse)_[0-9]+\b",
                combined,
            )
        }
    )
    return {
        "has_hmi_runtime_file": rt_plf is not None,
        "screens": screens,
        "widgets": widgets,
    }


# ---------------------------------------------------------------------------
# Report Rendering & CLI
# ---------------------------------------------------------------------------

def render_markdown_report(data: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# TIA Portal Offline Extract: {data['project_name']}")
    lines.append("")
    lines.append(f"- **Source:** `{data['source']}`")
    lines.append(f"- **TIA Version:** {data['metadata'].get('tia_version') or 'Unknown'} (`{data['metadata'].get('ap_file') or 'N/A'}`)")
    lines.append(
        f"- **PLF Stats:** `{data['plf_stats']['plf_bytes']:,}` bytes | "
        f"`{data['plf_stats']['chained_blobs']}` logical blobs (`{data['plf_stats']['zlib_chunks']}` zlib chunks)"
    )
    lines.append(
        f"- **LAD Extraction:** `{len(data['networks'])}` `<FlgNet>` networks | "
        f"`{data['plf_stats']['resolved_refs']}/{data['plf_stats']['total_refs']}` "
        f"({data['plf_stats']['resolution_pct']:.1f}%) operands resolved"
    )
    lines.append("")

    lines.append("## Hardware MLFBs")
    if data["hardware_mlfbs"]:
        for code in data["hardware_mlfbs"]:
            lines.append(f"- `{code}`")
    else:
        lines.append("- *(None detected)*")
    lines.append("")

    if data["technology_objects"]["instances"] or data["technology_objects"]["types"]:
        lines.append("## Technology Objects (Inventory)")
        if data["technology_objects"]["types"]:
            lines.append("- **Types:** " + ", ".join(f"`{t}`" for t in data["technology_objects"]["types"]))
        if data["technology_objects"]["instances"]:
            lines.append("- **Instances:** " + ", ".join(f"`{i}`" for i in data["technology_objects"]["instances"]))
        lines.append("")

    if data["hmi_inventory"]["screens"] or data["hmi_inventory"]["widgets"]:
        lines.append("## WinCC HMI (Inventory)")
        lines.append(f"- **Runtime file (`RtData.plf`) present:** {data['hmi_inventory']['has_hmi_runtime_file']}")
        lines.append("- **Screens:** " + (", ".join(f"`{s}`" for s in data["hmi_inventory"]["screens"]) or "None"))
        lines.append("- **Widgets:** " + (", ".join(f"`{w}`" for w in data["hmi_inventory"]["widgets"]) or "None"))
        lines.append("")

    if data["tag_addresses"]:
        lines.append("## Tag Addresses (Watch Tables)")
        lines.append("| Tag | Address |")
        lines.append("| --- | --- |")
        for t in data["tag_addresses"]:
            lines.append(f"| `{t['name']}` | `{t['address']}` |")
        lines.append("")

    lines.append("## Decoded LAD Networks")
    for nw in data["networks"]:
        lines.append(f"### Network {nw['index']:02d} (`{nw['source']}`)")
        if not nw["elements"]:
            lines.append("- *(Empty network)*")
        for el in nw["elements"]:
            label = f"**{el['name']}**"
            if el["instance"]:
                label += f" (`{el['instance']}`)"
            if el["pins"]:
                pin_str = ", ".join(f"`{k}`=`{v}`" for k, v in el["pins"].items())
                lines.append(f"- {label}: {pin_str}")
            else:
                lines.append(f"- {label}")
        lines.append("")

    return "\n".join(lines)


def process_loaded_project(loaded: dict[str, Any], out_root: Path | None) -> dict[str, Any]:
    plf: bytes = loaded["plf"]
    blobs, n_chunks = reconstruct_plf_blobs(plf)

    sources: list[tuple[str, bytes]] = [("RAW", plf)] + [(f"BLOB@{hex(s)}", d) for s, _, d in blobs]
    all_bytes = plf + b"".join(d for _, _, d in blobs)

    metadata = parse_ap_metadata(loaded["ap_file"], loaded["ap_xml"])
    by_rid, ident_count = parse_ident_xml_parts(sources)
    networks, resolved_refs, total_refs = parse_flgnets(sources, by_rid)
    hardware_mlfbs = extract_hardware_mlfbs(all_bytes)
    tech_objects = extract_technology_objects(all_bytes)
    tag_addresses = extract_watch_table_addresses(sources)
    hmi_inventory = extract_hmi_inventory(plf, loaded["rt_plf"])

    res_pct = (100.0 * resolved_refs / total_refs) if total_refs else 100.0
    json_networks = [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in networks]

    data: dict[str, Any] = {
        "project_name": loaded["project_name"],
        "source": loaded["source"],
        "out_slug": loaded["out_slug"],
        "metadata": metadata,
        "plf_stats": {
            "plf_bytes": len(plf),
            "zlib_chunks": n_chunks,
            "chained_blobs": len(blobs),
            "ident_xml_parts": ident_count,
            "unique_rids": len(by_rid),
            "resolved_refs": resolved_refs,
            "total_refs": total_refs,
            "resolution_pct": round(res_pct, 2),
        },
        "hardware_mlfbs": hardware_mlfbs,
        "technology_objects": tech_objects,
        "hmi_inventory": hmi_inventory,
        "tag_addresses": tag_addresses,
        "networks": json_networks,
    }

    if out_root is not None:
        proj_dir = out_root / Path(loaded["out_slug"])
        flg_dir = proj_dir / "flgnets"
        flg_dir.mkdir(parents=True, exist_ok=True)

        (proj_dir / "project_extract.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (proj_dir / "report.md").write_text(render_markdown_report(data), encoding="utf-8")
        for nw in networks:
            (flg_dir / f"network_{nw['index']:02d}.xml").write_text(nw["raw_xml"], encoding="utf-8")

    return data


def process_project(input_path: Path, out_root: Path | None) -> list[dict[str, Any]]:
    return [process_loaded_project(item, out_root) for item in load_project_inputs(input_path)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline Siemens TIA Portal (.zap15-.zap18 / .ap* / PEData.plf) extractor."
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="One or more .zap* archives, .zip project archives, project folders, or PEData.plf files.",
    )
    parser.add_argument(
        "--out",
        default="./tia_offline_exports",
        help="Output directory for report.md, project_extract.json, and flgnets/*.xml (default: ./tia_offline_exports).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON summary to stdout instead of human-readable console summary.",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="Inspect only; do not write output files to disk.",
    )
    args = parser.parse_args(argv)

    out_root = None if args.no_write else Path(args.out)
    results: list[dict[str, Any]] = []

    for raw_inp in args.inputs:
        p = Path(raw_inp)
        try:
            items = process_project(p, out_root)
        except Exception as exc:
            print(f"[SKIP] {p}: {exc}", file=sys.stderr)
            continue
        for data in items:
            results.append(data)
            if not args.json:
                st = data["plf_stats"]
                print(f"=== {data['project_name']} ({data['metadata'].get('tia_version') or '?'}) ===")
                print(f"  Source: {data['source']}")
                print(
                    f"  PLF: {st['plf_bytes']:,} B | {st['chained_blobs']} blobs ({st['zlib_chunks']} chunks) | "
                    f"LAD: {len(data['networks'])} networks | Refs: {st['resolved_refs']}/{st['total_refs']} ({st['resolution_pct']:.1f}%)"
                )
                print(f"  HW MLFBs: {data['hardware_mlfbs']}")
                if data["technology_objects"]["instances"]:
                    print(f"  TechObjects: {data['technology_objects']['instances']}")
                if data["hmi_inventory"]["screens"] or data["hmi_inventory"]["widgets"]:
                    print(
                        f"  HMI: screens={data['hmi_inventory']['screens']} "
                        f"widgets={len(data['hmi_inventory']['widgets'])}"
                    )
                if out_root is not None:
                    print(f"  Written to: {out_root / Path(data['out_slug'])}")

    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())