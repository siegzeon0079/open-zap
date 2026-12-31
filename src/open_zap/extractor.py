"""
extractor.py — Zero-dependency offline Siemens TIA Portal project inspector
& LAD <FlgNet> extractor with full <Wire> topology preservation.

Supports:
  - .zap* archives (.zap15, .zap16, .zap17, .zap18, .zap19, ...)
  - .zip archives containing a TIA Portal project folder (or nested .zap* bundles)
  - Unzipped TIA Portal project folders (containing System/PEData.plf)
  - Direct paths to System/PEData.plf
"""

from __future__ import annotations

import io
import json
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any

from .limits import (
    MAX_DECOMPRESSED_BYTES,
    MAX_ZIP_DEPTH,
    MAX_ZIP_TOTAL_BYTES,
    check_zip_limits,
    decompress_zlib_bounded,
    parse_xml_safe,
    read_zip_member_bounded,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _is_truthy_attr(val: str | None) -> bool:
    if val is None:
        return False
    return val.strip().lower() in ("true", "1", "yes")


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
            window = plf[idx : min(plf_len, idx + 300_000)]
            dec = decompress_zlib_bounded(window)
            decomp = zlib.decompressobj()
            decomp.decompress(window)
            if decomp.eof and len(dec) > 0:
                comp_len = len(window) - len(decomp.unused_data)
                var_start = read_varint_backwards_match(plf, idx, comp_len)
                if var_start is not None:
                    chunks[var_start] = (idx + comp_len, dec)
        except Exception:  # noqa: BLE001, S110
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

def _load_from_zipfile(
    zf: zipfile.ZipFile,
    source_label: str,
    default_name: str,
    *,
    depth: int = 0,
) -> list[dict[str, Any]]:
    if depth > MAX_ZIP_DEPTH:
        raise ValueError(
            f"Nested ZIP archive depth ({depth}) exceeds maximum ({MAX_ZIP_DEPTH}): {source_label}"
        )
    check_zip_limits(zf)
    total_read = 0

    def _read_member(member: str) -> bytes:
        nonlocal total_read
        data = read_zip_member_bounded(zf, member)
        total_read += len(data)
        if total_read > MAX_ZIP_TOTAL_BYTES:
            raise ValueError(
                f"ZIP archive exceeds maximum total decompressed size ({MAX_ZIP_TOTAL_BYTES} bytes)"
            )
        return data

    names = zf.namelist()
    plf_files = [n for n in names if n.endswith("PEData.plf")]
    if plf_files:
        ap_files = [n for n in names if re.search(r"\.ap\d+(?:_\d+)?$", n, re.IGNORECASE)]
        rt_files = [n for n in names if n.endswith("RtData.plf")]
        return [
            {
                "source": source_label,
                "out_slug": safe_filename(default_name),
                "project_name": Path(ap_files[0]).stem if ap_files else default_name,
                "ap_file": Path(ap_files[0]).name if ap_files else None,
                "ap_xml": _read_member(ap_files[0]) if ap_files else None,
                "plf": _read_member(plf_files[0]),
                "rt_plf": _read_member(rt_files[0]) if rt_files else None,
            }
        ]

    # Check for nested .zap* or .zip archives inside a bundle zip
    nested = [n for n in names if not n.endswith("/") and re.search(r"\.(?:zap\d+(?:_\d+)?|zip)$", n, re.IGNORECASE)]
    if nested:
        bundle_slug = safe_filename(default_name)
        loaded_list: list[dict[str, Any]] = []
        for member in sorted(nested):
            raw_bytes = _read_member(member)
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
                        depth=depth + 1,
                    )
                except FileNotFoundError:
                    continue
                for item in sub_items:
                    item["out_slug"] = f"{bundle_slug}/{item['out_slug']}"
                    loaded_list.append(item)
        if loaded_list:
            return loaded_list

    # Check for standalone HMI runtime backup (RtData.plf without PEData.plf)
    rt_files = [n for n in names if n.endswith("RtData.plf")]
    if rt_files:
        ap_files = [n for n in names if re.search(r"\.ap\d+(?:_\d+)?$", n, re.IGNORECASE)]
        return [
            {
                "source": source_label,
                "out_slug": safe_filename(default_name),
                "project_name": Path(ap_files[0]).stem if ap_files else default_name,
                "ap_file": Path(ap_files[0]).name if ap_files else None,
                "ap_xml": _read_member(ap_files[0]) if ap_files else None,
                "plf": b"",
                "rt_plf": _read_member(rt_files[0]),
                "is_hmi_only": True,
            }
        ]

    raise FileNotFoundError(f"No System/PEData.plf, RtData.plf, or nested .zap* archives found inside: {source_label}")


def load_project_inputs(input_path: Path) -> list[dict[str, Any]]:
    """Load one or more TIA Portal projects from a .zap*, .zip (including nested bundles), folder, PEData.plf, or RtData.plf."""
    if input_path.is_dir():
        root_resolved = input_path.resolve()

        def _directory_candidates(matches: Any) -> list[Path]:
            candidates: list[Path] = []
            for child in matches:
                if child.is_symlink():
                    continue
                resolved = child.resolve()
                if not resolved.is_relative_to(root_resolved):
                    continue
                if not resolved.is_file():
                    continue
                if resolved.stat().st_size > MAX_DECOMPRESSED_BYTES:
                    raise ValueError(
                        f"Project file exceeds maximum size ({MAX_DECOMPRESSED_BYTES} bytes): {child}"
                    )
                candidates.append(child)
            return candidates

        plf_candidates = _directory_candidates(input_path.rglob("PEData.plf"))
        ap_candidates = _directory_candidates(
            p
            for p in input_path.rglob("*.ap*")
            if re.search(r"\.ap\d+(?:_\d+)?$", p.name, re.IGNORECASE)
        )
        rt_candidates = _directory_candidates(input_path.rglob("RtData.plf"))
        if not plf_candidates:
            if rt_candidates:
                return [
                    {
                        "source": str(input_path),
                        "out_slug": safe_filename(input_path.stem),
                        "project_name": ap_candidates[0].stem if ap_candidates else input_path.stem,
                        "ap_file": ap_candidates[0].name if ap_candidates else None,
                        "ap_xml": ap_candidates[0].read_bytes() if ap_candidates else None,
                        "plf": b"",
                        "rt_plf": rt_candidates[0].read_bytes(),
                        "is_hmi_only": True,
                    }
                ]
            raise FileNotFoundError(f"No PEData.plf or RtData.plf found inside directory: {input_path}")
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

    if input_path.name.lower() == "rtdata.plf":
        proj_name = input_path.parent.parent.name or "RtData"
        return [
            {
                "source": str(input_path),
                "out_slug": safe_filename(proj_name),
                "project_name": proj_name,
                "ap_file": None,
                "ap_xml": None,
                "plf": b"",
                "rt_plf": input_path.read_bytes(),
                "is_hmi_only": True,
            }
        ]

    if zipfile.is_zipfile(input_path):
        with zipfile.ZipFile(input_path, "r") as zf:
            return _load_from_zipfile(zf, str(input_path), input_path.stem)

    raise ValueError(f"Unsupported input (expected .zap*, .zip, project folder, or PEData.plf): {input_path}")


def parse_ap_metadata(ap_file: str | None, ap_xml: bytes | None) -> dict[str, Any]:
    meta: dict[str, Any] = {"ap_file": ap_file, "tia_version": None, "products": []}
    if ap_file:
        m = re.search(r"\.ap(\d+(?:_\d+)?)$", ap_file, re.IGNORECASE)
        if m:
            meta["tia_version"] = f"V{m.group(1).replace('_', '.')}"
    if not ap_xml:
        return meta
    try:
        root = parse_xml_safe(ap_xml)
        prods: list[str] = []
        for el in root.iter():
            tag = _local_tag(el.tag)
            if tag == "ProductName" and el.text and el.text.strip():
                prods.append(el.text.strip())
        meta["products"] = list(dict.fromkeys(prods))
    except Exception:  # noqa: BLE001, S110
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
    pat = re.compile(rb"<IdentXmlPart\b.*?</IdentXmlPart>", re.DOTALL)
    by_rid: dict[str, list[dict[str, Any]]] = {}
    part_count = 0

    for src_name, buf in sources:
        for m in pat.finditer(buf):
            part_count += 1
            try:
                root = parse_xml_safe(m.group(0))
            except Exception:  # noqa: BLE001, S112
                continue

            for child in root:
                kind = _local_tag(child.tag)
                id_el = None
                cb_el = None
                td_el = None
                ao_parts: list[str] = []
                bit_offset: int | None = None

                for sub in child.iter():
                    st = _local_tag(sub.tag)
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
                    if _local_tag(c.tag) == "C":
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


def parse_v13_binary_idents(sources: list[tuple[str, bytes]]) -> dict[str, list[dict[str, Any]]]:
    """
    Fallback parser for TIA Portal V13 SP1 binary Ident records in PEData.plf
    (used when no <IdentXmlPart> XML documents are present).

    Recognizes two binary record layouts:
      - Format A: <1:u32> <0:u32> <29:u32> <rid:u32> <kind:u32> <slen:u8> <utf8[slen-1]> (<8,0>|<12,1>)
      - Format B: <29:u32> <1:u32> <0:u32> <37:u32> <rid:u32> <kind:u32> <8:u32> <0:u32> <slen:u8> <utf8[slen-1]>
    """
    kind_map = {1: "GlobalAccess", 15: "Instruction"}
    sig_a = struct.pack("<III", 1, 0, 29)
    sig_b = struct.pack("<IIII", 29, 1, 0, 37)

    by_rid: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str, str, str]] = set()

    def _record(rid_int: int, kind_int: int, raw_name: bytes, src_label: str) -> None:
        mapped_kind = kind_map.get(kind_int)
        if not mapped_kind:
            return
        try:
            name = raw_name.decode("utf-8")
        except UnicodeDecodeError:
            return
        if not name or not name.strip() or not all(ch.isprintable() for ch in name):
            return
        rid_str = str(rid_int)
        key = (rid_str, mapped_kind, name)
        if key in seen:
            return
        seen.add(key)
        by_rid.setdefault(rid_str, []).append(
            {
                "rid": rid_str,
                "kind": mapped_kind,
                "scope": "Global",
                "symbol": name,
                "data_type": "",
                "is_literal": False,
                "bit_offset": None,
                "is_watch_table": False,
                "uids": set(),
                "cs_pairs": set(),
                "source": src_label,
            }
        )

    for src_name, buf in sources:
        n = len(buf)
        # Format A
        pos = 0
        while True:
            p = buf.find(sig_a, pos)
            if p == -1:
                break
            pos = p + 4
            if p + 21 > n:
                continue
            rid, kind = struct.unpack_from("<II", buf, p + 12)
            slen = buf[p + 20]
            if not (1 <= rid <= 100_000) or kind not in kind_map or not (2 <= slen <= 128):
                continue
            end_name = p + 21 + slen - 1
            if end_name + 8 > n:
                continue
            t0, t1 = struct.unpack_from("<II", buf, end_name)
            if not ((t0 == 8 and t1 == 0) or (t0 == 12 and t1 == 1)):
                continue
            _record(rid, kind, buf[p + 21 : end_name], f"{src_name}:V13A@{hex(p)}")

        # Format B
        pos = 0
        while True:
            p = buf.find(sig_b, pos)
            if p == -1:
                break
            pos = p + 4
            if p + 33 > n:
                continue
            rid, kind, t0, t1 = struct.unpack_from("<IIII", buf, p + 16)
            slen = buf[p + 32]
            if not (t0 == 8 and t1 == 0):
                continue
            if not (1 <= rid <= 100_000) or kind not in kind_map or not (2 <= slen <= 128):
                continue
            end_name = p + 33 + slen - 1
            if end_name > n:
                continue
            _record(rid, kind, buf[p + 33 : end_name], f"{src_name}:V13B@{hex(p)}")

    return by_rid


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


def _extract_part_negation(el: ET.Element) -> tuple[bool, set[str]]:
    """Extract element-level and pin-level negation from a <Part> or <LRef> element."""
    negated = _is_truthy_attr(el.attrib.get("Neg")) or _is_truthy_attr(el.attrib.get("Negated"))
    negated_pins: set[str] = set()
    for sub in el:
        st = _local_tag(sub.tag)
        if st in ("Neg", "Negated"):
            pin = sub.attrib.get("Pin") or sub.attrib.get("Name") or sub.attrib.get("PinName") or ""
            if pin:
                negated_pins.add(pin)
                if pin.lower() in ("operand", "in"):
                    negated = True
            else:
                negated = True
    return negated, negated_pins


def parse_flgnets(
    sources: list[tuple[str, bytes]],
    by_rid: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int, int]:
    """
    Extract all <FlgNet> XML networks, resolve every <ORef> and <LRef> via (RID, UID, NID),
    and preserve the full <Wire> connectivity graph (Powerrail links, Part-to-Part PCon->PCon
    links, negated contacts/pins, and OCon->PCon operand bindings).
    """
    pat = re.compile(rb"<FlgNet\b.*?</FlgNet>", re.DOTALL)
    networks: list[dict[str, Any]] = []
    total_refs = 0
    resolved_refs = 0

    for src_name, buf in sources:
        for m in pat.finditer(buf):
            raw_xml = m.group(0)
            try:
                root = parse_xml_safe(raw_xml)
            except Exception:  # noqa: BLE001, S112
                continue

            # Pre-collect (UId, RefId) pairs to determine this network's exact NID
            net_pairs: list[tuple[str, str]] = []
            for el in root.iter():
                t = _local_tag(el.tag)
                if t in ("ORef", "LRef", "CRef", "CodeBlock", "Instance") and el.attrib.get("RefId") and el.attrib.get("UId"):
                    net_pairs.append((el.attrib["UId"], el.attrib["RefId"]))
            nid = infer_network_nid(net_pairs, by_rid)

            parts_by_uid: dict[str, dict[str, Any]] = {}
            orefs_by_uid: dict[str, dict[str, Any]] = {}
            open_oref_uids: set[str] = set()

            for el in root.iter():
                tag = _local_tag(el.tag)
                uid = el.attrib.get("UId", "")
                if tag == "Part":
                    gate = el.attrib.get("Gate") or el.attrib.get("Name") or "Part"
                    part_neg, neg_pins = _extract_part_negation(el)
                    parts_by_uid[uid] = {
                        "kind": "Part",
                        "name": gate,
                        "instance": None,
                        "pins": {},
                        "pin_types": {},
                        "negated": part_neg,
                        "negated_pins": neg_pins,
                    }
                elif tag == "LRef":
                    ref_id = el.attrib.get("RefId")
                    total_refs += 1 if ref_id else 0
                    has_instance = any(_local_tag(sub.tag) == "Instance" for sub in el)
                    res = resolve_rid(ref_id, by_rid, uid=uid, preferred_nid=nid)
                    if res and (
                        res["kind"] == "GlobalAccess"
                        or (not has_instance and res["kind"] in ("FBBlock", "DepDBBlock", "AufDBBlock"))
                    ):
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
                        if _local_tag(sub.tag) == "Instance":
                            irid = sub.attrib.get("RefId")
                            iuid = sub.attrib.get("UId", "")
                            if irid:
                                total_refs += 1
                                ires = resolve_rid(irid, by_rid, uid=iuid, preferred_nid=nid)
                                if ires:
                                    resolved_refs += 1
                                inst_name = ires["symbol"] if ires else f"Inst#{irid}"
                    if inst_name is None:
                        child_oref = next(
                            (sub for sub in el if _local_tag(sub.tag) == "ORef" and sub.attrib.get("RefId")),
                            None,
                        )
                        if child_oref is not None:
                            ires = resolve_rid(
                                child_oref.attrib["RefId"],
                                by_rid,
                                uid=child_oref.attrib.get("UId", ""),
                                preferred_nid=nid,
                            )
                            if ires:
                                inst_name = ires["symbol"]
                    part_neg, neg_pins = _extract_part_negation(el)
                    parts_by_uid[uid] = {
                        "kind": "Call",
                        "name": call_name,
                        "instance": inst_name,
                        "pins": {},
                        "pin_types": {},
                        "negated": part_neg,
                        "negated_pins": neg_pins,
                    }
                elif tag == "CRef":
                    code_block_el = next((sub for sub in el if _local_tag(sub.tag) == "CodeBlock"), None)
                    cb_ref_id = code_block_el.attrib.get("RefId") if code_block_el is not None else None
                    cb_uid = code_block_el.attrib.get("UId", "") if code_block_el is not None else ""
                    ref_id = cb_ref_id or el.attrib.get("RefId")
                    lookup_uid = cb_uid if cb_ref_id else uid
                    total_refs += 1 if ref_id else 0
                    has_instance = any(_local_tag(sub.tag) == "Instance" for sub in el)
                    res = resolve_rid(ref_id, by_rid, uid=lookup_uid, preferred_nid=nid)
                    if res and (
                        res["kind"] == "GlobalAccess"
                        or (not has_instance and res["kind"] in ("FBBlock", "DepDBBlock", "AufDBBlock"))
                    ):
                        fc_cands = [
                            c for c in by_rid.get(ref_id, [])
                            if not c.get("is_watch_table") and c["kind"] in ("FCBlock", "Instruction", "SysFuncBlock")
                        ]
                        if fc_cands:
                            res = fc_cands[-1]
                    child_orefs = [
                        sub for sub in el if _local_tag(sub.tag) == "ORef" and sub.attrib.get("RefId")
                    ]
                    if res is None and code_block_el is None and child_orefs:
                        res = resolve_rid(
                            child_orefs[0].attrib["RefId"],
                            by_rid,
                            uid=child_orefs[0].attrib.get("UId", ""),
                            preferred_nid=nid,
                        )
                    if res:
                        resolved_refs += 1
                    call_name = res["symbol"] if res else f"Block#{ref_id}"
                    inst_name = None
                    for sub in el:
                        if _local_tag(sub.tag) == "Instance":
                            irid = sub.attrib.get("RefId")
                            iuid = sub.attrib.get("UId", "")
                            if irid:
                                total_refs += 1
                                ires = resolve_rid(irid, by_rid, uid=iuid, preferred_nid=nid)
                                if ires:
                                    resolved_refs += 1
                                inst_name = ires["symbol"] if ires else f"Inst#{irid}"
                    if inst_name is None and code_block_el is None and len(child_orefs) >= 2:
                        ires = resolve_rid(
                            child_orefs[1].attrib["RefId"],
                            by_rid,
                            uid=child_orefs[1].attrib.get("UId", ""),
                            preferred_nid=nid,
                        )
                        if ires:
                            inst_name = ires["symbol"]
                    part_neg, neg_pins = _extract_part_negation(el)
                    parts_by_uid[uid] = {
                        "kind": "Call",
                        "name": call_name,
                        "instance": inst_name,
                        "pins": {},
                        "pin_types": {},
                        "negated": part_neg,
                        "negated_pins": neg_pins,
                    }
                elif tag == "ORef":
                    ref_id = el.attrib.get("RefId")
                    if ref_id:
                        total_refs += 1
                        res = resolve_rid(ref_id, by_rid, uid=uid, preferred_nid=nid)
                        if res:
                            resolved_refs += 1
                        orefs_by_uid[uid] = {
                            "uid": uid,
                            "ref_id": ref_id,
                            "symbol": res["symbol"] if res else f"Ref#{ref_id}",
                            "data_type": res["data_type"] if res else "",
                            "is_literal": res["is_literal"] if res else False,
                            "scope": res.get("scope", "") if res else "",
                            "kind": res.get("kind", "") if res else "",
                        }
                    elif uid:
                        open_oref_uids.add(uid)

            # Parse <Wire> topology graph
            wires: list[dict[str, Any]] = []
            for wire in root.iter():
                if _local_tag(wire.tag) != "Wire":
                    continue

                wire_uid = wire.attrib.get("UId", "")
                wire_neg = _is_truthy_attr(wire.attrib.get("Neg")) or _is_truthy_attr(wire.attrib.get("Negated"))
                connections: list[dict[str, Any]] = []
                ocon_items: list[dict[str, Any]] = []
                pcon_items: list[dict[str, Any]] = []
                has_powerrail = False
                pending_neg = False

                for sub in wire:
                    st = _local_tag(sub.tag)
                    if st.lower() == "powerrail":
                        has_powerrail = True
                        connections.append({"kind": "Powerrail"})
                    elif st in ("Neg", "Negated"):
                        neg_pin = sub.attrib.get("Pin") or sub.attrib.get("Name") or sub.attrib.get("PinName") or ""
                        connections.append({"kind": "Neg", "pin": neg_pin})
                        wire_neg = True
                        if neg_pin:
                            for p in pcon_items:
                                if p["pin"] == neg_pin:
                                    p["negated"] = True
                                    if p["uid"] in parts_by_uid:
                                        parts_by_uid[p["uid"]]["negated_pins"].add(neg_pin)
                        else:
                            pending_neg = True
                    elif st == "OCon" and sub.attrib.get("UId"):
                        o_uid = sub.attrib["UId"]
                        oinfo = orefs_by_uid.get(o_uid)
                        if oinfo is not None:
                            entry = {
                                "kind": "OCon",
                                "uid": o_uid,
                                "symbol": oinfo["symbol"],
                                "data_type": oinfo["data_type"],
                                "is_literal": oinfo["is_literal"],
                            }
                            connections.append(entry)
                            ocon_items.append(entry)
                        elif o_uid in open_oref_uids:
                            connections.append({"kind": "OpenCon", "uid": o_uid})
                        else:
                            total_refs += 1
                            entry = {
                                "kind": "OCon",
                                "uid": o_uid,
                                "symbol": f"Ref#{o_uid}",
                                "data_type": "",
                                "is_literal": False,
                            }
                            connections.append(entry)
                            ocon_items.append(entry)
                    elif st == "PCon" and sub.attrib.get("UId"):
                        p_uid = sub.attrib["UId"]
                        pin_name = sub.attrib.get("PinName", "") or sub.attrib.get("Name", "")
                        p_neg = (
                            _is_truthy_attr(sub.attrib.get("Neg"))
                            or _is_truthy_attr(sub.attrib.get("Negated"))
                            or pending_neg
                        )
                        pending_neg = False
                        p_entry = {
                            "kind": "PCon",
                            "uid": p_uid,
                            "pin": pin_name,
                            "negated": p_neg,
                        }
                        connections.append(p_entry)
                        pcon_items.append(p_entry)
                        if p_neg and p_uid in parts_by_uid:
                            parts_by_uid[p_uid]["negated_pins"].add(pin_name or "in")
                    elif st == "OpenCon":
                        connections.append({"kind": "OpenCon", "uid": sub.attrib.get("UId", "")})

                # Record OCon -> PCon operand bindings (backwards-compatible `pins` + explicit links)
                ocon_links: list[dict[str, Any]] = []
                for o_entry in ocon_items:
                    sym = o_entry["symbol"]
                    dtype = o_entry["data_type"]
                    for p_entry in pcon_items:
                        p_uid = p_entry["uid"]
                        pin_key = p_entry["pin"] or "in"
                        if p_uid in parts_by_uid:
                            parts_by_uid[p_uid]["pins"][pin_key] = sym
                            if dtype:
                                parts_by_uid[p_uid]["pin_types"][pin_key] = dtype
                        ocon_links.append(
                            {
                                "ocon_uid": o_entry["uid"],
                                "symbol": sym,
                                "data_type": dtype,
                                "is_literal": o_entry["is_literal"],
                                "to_uid": p_uid,
                                "to_pin": pin_key,
                                "negated": bool(p_entry["negated"] or wire_neg),
                            }
                        )

                # Record Powerrail -> PCon links
                powerrail_links: list[dict[str, Any]] = []
                if has_powerrail:
                    for p_entry in pcon_items:
                        powerrail_links.append(
                            {
                                "to_uid": p_entry["uid"],
                                "to_pin": p_entry["pin"] or "in",
                                "negated": bool(p_entry["negated"] or wire_neg),
                            }
                        )

                # Record Part-to-Part PCon -> PCon links (when no Powerrail and no OCon drives the wire)
                pcon_links: list[dict[str, Any]] = []
                if not has_powerrail and not ocon_items and len(pcon_items) >= 2:
                    src_pcon = pcon_items[0]
                    for dst_pcon in pcon_items[1:]:
                        pcon_links.append(
                            {
                                "from_uid": src_pcon["uid"],
                                "from_pin": src_pcon["pin"] or "out",
                                "to_uid": dst_pcon["uid"],
                                "to_pin": dst_pcon["pin"] or "in",
                                "negated": bool(dst_pcon["negated"] or wire_neg),
                            }
                        )

                wires.append(
                    {
                        "uid": wire_uid,
                        "powerrail": has_powerrail,
                        "negated": wire_neg,
                        "connections": connections,
                        "powerrail_links": powerrail_links,
                        "pcon_links": pcon_links,
                        "ocon_links": ocon_links,
                    }
                )

            elements: list[dict[str, Any]] = []
            for uid, pinfo in parts_by_uid.items():
                elements.append(
                    {
                        "uid": uid,
                        "kind": pinfo["kind"],
                        "name": pinfo["name"],
                        "instance": pinfo["instance"],
                        "pins": pinfo["pins"],
                        "pin_types": pinfo["pin_types"],
                        "negated": bool(pinfo["negated"]),
                        "negated_pins": sorted(pinfo["negated_pins"]),
                    }
                )

            operand_details = list(orefs_by_uid.values())
            el_names = {str(el.get("name") or "").strip().lower() for el in elements}
            is_graph_tr = "trcoil" in el_names
            is_graph_internal = bool(el_names & {"trcoil", "svcoil", "ilcoil"})
            nw_entry: dict[str, Any] = {
                "index": len(networks) + 1,
                "nid": nid,
                "source": src_name,
                "language": root.attrib.get("Lang", "LAD"),
                "elements": elements,
                "wires": wires,
                "operands": list(dict.fromkeys(v["symbol"] for v in operand_details)),
                "operand_details": operand_details,
                "raw_xml": raw_xml.decode("utf-8", errors="replace"),
            }
            if is_graph_tr:
                nw_entry["is_graph_transition"] = True
            if is_graph_internal:
                nw_entry["is_graph_internal"] = True
            networks.append(nw_entry)

    return networks, resolved_refs, total_refs


# ---------------------------------------------------------------------------
# Hardware, Technology Objects, Tag Addresses, & HMI Inventory
# ---------------------------------------------------------------------------

def extract_cpu_devices(raw_bytes: bytes, window: int = 512) -> list[dict[str, str]]:
    """Extract metadata-only (station name, CPU MLFB, family) pairs from raw PEData.plf bytes."""
    if not raw_bytes:
        return []
    plc_ascii = re.compile(rb"\bPLC_\d+\b")
    mlfb_ascii = re.compile(rb"\b(6ES7)\s?([25]1[0-9])-([0-9A-Za-z*]{5})-([0-9A-Za-z*]{4})\b")
    plc_u16 = re.compile(r"(?<!\x00)P\x00L\x00C\x00_\x00(?:\d\x00)+".encode("latin-1"))
    mlfb_u16 = re.compile(
        r"(6\x00E\x00S\x007\x00(?: \x00)?[25]\x001\x00[0-9]\x00-\x00"
        r"(?:[0-9A-Za-z*]\x00){5}-\x00(?:[0-9A-Za-z*]\x00){4})".encode("latin-1")
    )

    pairs: set[tuple[str, str]] = set()

    def _canon_and_add(name: str, mlfb_raw: str) -> None:
        if "xx" in mlfb_raw.lower() or "*" in mlfb_raw:
            return
        compact = re.sub(r"\s+", "", mlfb_raw).upper()
        m = re.match(r"^(6ES7)([25]1[0-9])-([0-9A-Z]{5})-([0-9A-Z]{4})$", compact)
        if not m:
            return
        canon = f"{m.group(1)} {m.group(2)}-{m.group(3)}-{m.group(4)}"
        pairs.add((name, canon))

    mlfb_hits = [(m.start(), m.end(), m.group(0).decode("ascii", errors="ignore")) for m in mlfb_ascii.finditer(raw_bytes)]
    if mlfb_hits:
        for pm in plc_ascii.finditer(raw_bytes):
            pname = pm.group(0).decode("ascii", errors="ignore")
            p_lo = pm.start() - window
            p_hi = pm.end() + window
            for m_start, m_end, m_txt in mlfb_hits:
                if m_end >= p_lo and m_start <= p_hi:
                    _canon_and_add(pname, m_txt)

    u16_mlfb_hits = [
        (m.start(), m.end(), m.group(0).decode("utf-16le", errors="ignore"))
        for m in mlfb_u16.finditer(raw_bytes)
    ]
    if u16_mlfb_hits:
        u16_win = window * 2
        for pm in plc_u16.finditer(raw_bytes):
            pname = pm.group(0).decode("utf-16le", errors="ignore")
            p_lo = pm.start() - u16_win
            p_hi = pm.end() + u16_win
            for m_start, m_end, m_txt in u16_mlfb_hits:
                if m_end >= p_lo and m_start <= p_hi:
                    _canon_and_add(pname, m_txt)

    devices: list[dict[str, str]] = []
    for name, mlfb in sorted(pairs):
        family = "S7-1200" if mlfb.startswith("6ES7 21") else "S7-1500"
        devices.append({"name": name, "mlfb": mlfb, "family": family})
    return devices


def extract_hardware_mlfbs(all_bytes: bytes) -> list[str]:
    """Extract clean Siemens MLFB order numbers (CPU, SINAMICS, Motors, HMI)."""
    pat = re.compile(rb"\b((?:6ES7|6SL3|1FK2|6AV2|6GK7)\s?[0-9A-Za-z]{3,4}-[0-9A-Za-z*]{5}-[0-9A-Za-z*]{4})")
    canon_pat = re.compile(
        r"^(6ES7|6SL3|1FK2|6AV2|6GK7)\s*([0-9A-Za-z]{3,4})-([0-9A-Za-z]{5})-([0-9A-Za-z]{4})$",
        re.IGNORECASE,
    )
    found: set[str] = set()
    for m in pat.finditer(all_bytes):
        code = m.group(1).decode("ascii", errors="ignore").strip()
        if "xx" in code.lower() or "*" in code:
            continue
        parts = canon_pat.match(code)
        if parts:
            code = f"{parts.group(1)} {parts.group(2)}-{parts.group(3)}-{parts.group(4)}".upper()
        else:
            code = re.sub(r"\s+", " ", code).upper()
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
            for m in re.finditer(
                rb"\b(?:PositioningAxis|SpeedAxis|SynchronousAxis|ExternalEncoder|Cam|MeasuringInput|PID_Compact|PID_3Step|PID_Temp|High_Speed_Counter)_[0-9]+\b",
                all_bytes,
            )
        }
    )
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


_HMI_WIDGET_CLASSES: tuple[bytes, ...] = (
    b"Button",
    b"TextField",
    b"IOField",
    b"SymbolicIOField",
    b"GraphicView",
    b"Circle",
    b"Rectangle",
    b"Ellipse",
    b"Bar",
    b"Gauge",
    b"Switch",
    b"AlarmView",
    b"TrendView",
    b"RecipeView",
)

_HMI_WIDGET_ASCII_RE = re.compile(
    rb"\b(?:Button|Circle|Text field|IO field|Symbolic I/O field|Graphic view|Bar|Gauge|Switch|Rectangle|Ellipse)_[0-9]+\b"
)
_HMI_WIDGET_U16_RE = re.compile(
    rb"\b(?:B\x00u\x00t\x00t\x00o\x00n\x00|C\x00i\x00r\x00c\x00l\x00e\x00|T\x00e\x00x\x00t\x00 \x00f\x00i\x00e\x00l\x00d\x00|I\x00O\x00 \x00f\x00i\x00e\x00l\x00d\x00|S\x00y\x00m\x00b\x00o\x00l\x00i\x00c\x00 \x00I\x00/\x00O\x00 \x00f\x00i\x00e\x00l\x00d\x00|G\x00r\x00a\x00p\x00h\x00i\x00c\x00 \x00v\x00i\x00e\x00w\x00|B\x00a\x00r\x00|G\x00a\x00u\x00g\x00e\x00|S\x00w\x00i\x00t\x00c\x00h\x00|R\x00e\x00c\x00t\x00a\x00n\x00g\x00l\x00e\x00|E\x00l\x00l\x00i\x00p\x00s\x00e\x00)_\x00(?:[0-9]\x00)+(?![0-9A-Za-z_]\x00)"
)
_HMI_CAPTION_RE = re.compile(
    rb"([\x00-\xff]{4})([^\x00]{1,120})\x04\x00\x00\x00Text[\x00-\xff]{4}\x0d\x00\x00\x00TextFieldText",
    re.DOTALL,
)
_HMI_GEN_TAG_RE = re.compile(
    rb"\x0fGeneratorHmiTag[\x00-\xff]{1,30}\x01\x00\x00\x00\x00([\x01-\x60])([A-Za-z0-9_.\- ]+)"
)


_HMI_TOOLBOX_DEFAULTS: frozenset[str] = frozenset(
    {
        "Alarm view",
        "Bar",
        "Button",
        "Circle",
        "Ellipse",
        "Gauge",
        "Graphic view",
        "I/O field",
        "IO field",
        "Recipe view",
        "Rectangle",
        "Switch",
        "Symbolic I/O field",
        "Text field",
        "Trend view",
    }
)


_HMI_WIDGET_CLASS_FROM_PREFIX: tuple[tuple[str, str], ...] = (
    ("Symbolic I/O field", "SymbolicIOField"),
    ("Graphic view", "GraphicView"),
    ("Text field", "TextField"),
    ("IO field", "IOField"),
    ("O field", "IOField"),
    ("Rectangle", "Rectangle"),
    ("Ellipse", "Ellipse"),
    ("Button", "Button"),
    ("Circle", "Circle"),
    ("Switch", "Switch"),
    ("Gauge", "Gauge"),
    ("Bar", "Bar"),
)
_HMI_GEOM_HEADER = b"\x20\x00\x00\x00\x10\x00\x00\x00\xff\xff\xff\xff"
_RT_SCREEN_ANCHOR = b"\x39\x00\x39\x80\x40\x00\x00\x40\x00\x00\x00\x00"
_RT_VIEW_CLASS_MAP: dict[str, str] = {
    "VIEW_BUTTONS": "Button",
    "VIEW_OUT": "TextField",
    "VIEW_IN": "IOField",
    "VIEW_STDCTRLS": "Control",
}
_PE_SCREEN_HANDLE_PREFIX = b"\x05\x10\xcb\x00"
_PE_WIDGET_HANDLE_PREFIX = b"\x0a\x10\xcb\x00"
_PE_CAPTION_WIDGET_TAG = b"\x05\x20\x01\x00\x0a\x10\xcb\x00"
_PE_PARENT_HANDLE_TAGS: tuple[bytes, ...] = (
    b"\x02\x20\xb0\x00\x05\x10\xcb\x00",
    b"\x27\x20\xcb\x00\x05\x10\xcb\x00",
)


def _normalize_caption_text(raw: str) -> str:
    cleaned = raw.replace("\x00", "").replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned or not cleaned.isprintable():
        return ""
    return cleaned


def _extract_rt_text_map(r_blobs: list[tuple[int, int, bytes]]) -> dict[int, str]:
    """Resolve RtData.plf text_id -> caption from (possibly multi-page) '\\x05Start' text stores.

    Each '\\x05Start' stream carries:
    - total byte length at d[0:4] (may span consecutive 128 KB r_blobs)
    - directory at 0x17: <count:u32> entries of
      <klen:u8> <key> <text_id:u32> <n_langs:u32> [<lcid:u32> <glen:u8=0x2f> <47-char GUID>] * n_langs
    - payload section immediately after directory: <n_payloads:u32> records of
      <byte_len:u32> <UTF-16LE text> <ref_count:u32> <glen:u8=0x2f> <47-char GUID>
    """
    if not r_blobs:
        return {}

    out: dict[int, str] = {}
    i = 0
    while i < len(r_blobs):
        _, _, d = r_blobs[i]
        if len(d) < 0x1B or d[0x10:0x16] != b"\x05Start" or d[0x16] != 0x1A:
            i += 1
            continue

        total_len = int.from_bytes(d[0:4], "little")
        buf = bytearray(d)
        j = i + 1
        if total_len > len(buf):
            while len(buf) < total_len and j < len(r_blobs):
                _, _, nxt = r_blobs[j]
                if len(nxt) >= 0x1B and nxt[0x10:0x16] == b"\x05Start" and nxt[0x16] == 0x1A:
                    break
                if (
                    len(nxt) >= 10
                    and int.from_bytes(nxt[2:4], "little") == 0x0064
                    and int.from_bytes(nxt[4:6], "little") == 0x0001
                ):
                    break
                buf += nxt
                j += 1
        stream = bytes(buf[:total_len]) if 0x1B <= total_len <= len(buf) else bytes(buf)

        count = int.from_bytes(stream[0x17:0x1B], "little")
        pos = 0x1B
        tid_to_langs: dict[int, list[tuple[int, bytes]]] = {}
        ok = True
        for _ in range(count):
            if pos >= len(stream):
                ok = False
                break
            klen = stream[pos]
            pos += 1 + klen
            if pos + 8 > len(stream):
                ok = False
                break
            text_id = int.from_bytes(stream[pos : pos + 4], "little")
            n_langs = int.from_bytes(stream[pos + 4 : pos + 8], "little")
            pos += 8
            if n_langs > 64:
                ok = False
                break
            lang_entries: list[tuple[int, bytes]] = []
            for _ in range(n_langs):
                if pos + 5 > len(stream):
                    ok = False
                    break
                lcid = int.from_bytes(stream[pos : pos + 4], "little")
                glen = stream[pos + 4]
                pos += 5
                if pos + glen > len(stream):
                    ok = False
                    break
                guid_bytes = stream[pos : pos + glen]
                pos += glen
                if glen == 0x2F:
                    lang_entries.append((lcid, guid_bytes))
            if not ok:
                break
            if lang_entries:
                tid_to_langs[text_id] = lang_entries

        if ok and tid_to_langs and pos + 4 <= len(stream):
            n_payloads = int.from_bytes(stream[pos : pos + 4], "little")
            pos += 4
            guid_to_text: dict[bytes, str] = {}
            for _ in range(n_payloads):
                if pos + 4 > len(stream):
                    break
                byte_len = int.from_bytes(stream[pos : pos + 4], "little")
                pos += 4
                if byte_len > 65536 or (byte_len % 2 != 0) or pos + byte_len + 5 > len(stream):
                    break
                try:
                    decoded = stream[pos : pos + byte_len].decode("utf-16-le")
                except UnicodeDecodeError:
                    decoded = ""
                norm = _normalize_caption_text(decoded)
                pos += byte_len
                # Skip u32 ref_count, then read single <glen:u8> <guid>.
                pos += 4
                glen = stream[pos]
                pos += 1
                if pos + glen > len(stream):
                    break
                guid_bytes = stream[pos : pos + glen]
                pos += glen
                if norm and glen == 0x2F:
                    guid_to_text[guid_bytes] = norm

            for text_id, entries in tid_to_langs.items():
                preferred = ""
                fallback = ""
                for lcid, guid_bytes in entries:
                    txt = guid_to_text.get(guid_bytes, "")
                    if not txt:
                        continue
                    if lcid == 0x0409:
                        preferred = txt
                        break
                    if not fallback:
                        fallback = txt
                chosen = preferred or fallback
                if chosen:
                    out[text_id] = chosen

        i = j

    return out


def _extract_rt_widget_caption(
    rec: bytes,
    tname: str,
    after_name_off: int,
    rt_text_map: dict[int, str] | None,
) -> str:
    if not rt_text_map or after_name_off >= len(rec):
        return ""
    body = rec[after_name_off:]
    if tname == "VIEW_BUTTONS":
        pos = 0
        while True:
            i = body.find(b"\x04\x00\x00\x00", pos)
            if i < 0 or i + 16 > len(body):
                break
            if body[i + 8 : i + 12] == b"\x03\x00\x00\x00":
                tid_off = int.from_bytes(body[i + 4 : i + 8], "little")
                tid_on = int.from_bytes(body[i + 12 : i + 16], "little")
                cap = rt_text_map.get(tid_off) or rt_text_map.get(tid_on) or ""
                if cap:
                    return cap
            pos = i + 4
    elif tname == "VIEW_OUT":
        pos = 0
        while True:
            i = body.find(b"\xfa\xfd\xff\x0f", pos)
            if i < 0 or i + 8 > len(body):
                break
            tid = int.from_bytes(body[i + 4 : i + 8], "little")
            cap = rt_text_map.get(tid) or ""
            if cap:
                return cap
            pos = i + 4
    return ""


def _parse_rt_widget_rec(
    rec: bytes,
    tname: str,
    rt_text_map: dict[int, str] | None = None,
) -> dict[str, Any] | None:
    """Parse a WinCC RT VIEW_* widget record: 03 00 <len:u16> <name_u16> ... <00..03> 50 <L,T,R,B>."""
    if len(rec) < 20 or rec[:2] != b"\x03\x00":
        return None
    slen = int.from_bytes(rec[2:4], "little")
    if not (1 <= slen <= 120) or 4 + slen * 2 > len(rec):
        return None
    try:
        name = rec[4 : 4 + slen * 2].decode("utf-16-le").rstrip("\x00").strip()
    except UnicodeDecodeError:
        return None
    if not name or not name.isprintable():
        return None
    after_name_off = 4 + slen * 2
    tail = rec[after_name_off : after_name_off + 48]
    geom: dict[str, int] | None = None
    for marker in (b"\x00\x50", b"\x01\x50", b"\x02\x50", b"\x03\x50"):
        mi = tail.find(marker)
        if mi >= 0 and mi + 10 <= len(tail):
            left = int.from_bytes(tail[mi + 2 : mi + 4], "little")
            top = int.from_bytes(tail[mi + 4 : mi + 6], "little")
            right = int.from_bytes(tail[mi + 6 : mi + 8], "little")
            bottom = int.from_bytes(tail[mi + 8 : mi + 10], "little")
            width = right - left
            height = bottom - top
            if 0 <= left <= 10000 and 0 <= top <= 10000 and 1 <= width <= 10000 and 1 <= height <= 10000:
                geom = {"left": left, "top": top, "width": width, "height": height}
                break
    if geom is None:
        return None
    cls_name = _RT_VIEW_CLASS_MAP.get(tname) or _infer_hmi_widget_class(name)
    out: dict[str, Any] = {"name": name, "class": cls_name, **geom}
    caption = _extract_rt_widget_caption(rec, tname, after_name_off, rt_text_map)
    if caption:
        out["caption"] = caption
    return out


def _extract_rt_screen_layouts_from_blobs(
    r_blobs: list[tuple[int, int, bytes]],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse compiled WinCC RT SCREEN/VIEW_* relational tables from reconstructed RtData.plf blobs."""
    tables: dict[str, tuple[int, list[bytes]]] = {}
    for _, _, d in r_blobs:
        if len(d) < 56:
            continue
        n_recs = int.from_bytes(d[0:2], "little")
        magic = int.from_bytes(d[2:4], "little")
        ver = int.from_bytes(d[4:6], "little")
        table_type_id = int.from_bytes(d[6:8], "little")
        name_len = int.from_bytes(d[8:10], "little")
        if magic != 0x0064 or ver != 0x0001 or n_recs == 0 or not (3 <= name_len <= 40):
            continue
        if 10 + name_len * 2 > len(d):
            continue
        try:
            tname = d[10 : 10 + name_len * 2].decode("utf-16-le")
        except UnicodeDecodeError:
            continue
        if not (tname.isascii() and tname.isprintable() and all(c.isalnum() or c == "_" for c in tname)):
            continue
        off_base = 0x34
        recs_base = off_base + 4 * n_recs
        if recs_base >= len(d):
            continue
        offs = [
            int.from_bytes(d[off_base + idx * 4 : off_base + (idx + 1) * 4], "little")
            for idx in range(n_recs)
        ]
        if offs[0] != 0:
            continue
        recs: list[bytes] = []
        for idx in range(n_recs):
            s = recs_base + offs[idx]
            e = recs_base + offs[idx + 1] if idx + 1 < n_recs else len(d)
            if s < e <= len(d):
                recs.append(d[s:e])
        # Keep the last blob per table name (latest compiled revision).
        tables[tname] = (table_type_id, recs)

    if "SCREEN" not in tables:
        return [], []

    rt_text_map = _extract_rt_text_map(r_blobs)

    type_to_table: dict[int, tuple[str, list[bytes]]] = {
        tid: (tname, recs) for tname, (tid, recs) in tables.items()
    }
    _, scr_recs = tables["SCREEN"]
    all_screen_names: list[str] = []
    seen_names: set[str] = set()
    layouts: list[dict[str, Any]] = []

    for rec in scr_recs:
        if len(rec) < 36 or rec[:2] != b"\x03\x00":
            continue
        slen = int.from_bytes(rec[2:4], "little")
        if not (1 <= slen <= 120) or 4 + slen * 2 + 24 > len(rec):
            continue
        try:
            sname = rec[4 : 4 + slen * 2].decode("utf-16-le").rstrip("\x00").strip()
        except UnicodeDecodeError:
            continue
        if not sname or not sname.isprintable():
            continue
        if sname not in seen_names:
            seen_names.add(sname)
            all_screen_names.append(sname)

        p = 4 + slen * 2
        if p % 4 != 0:
            p += 4 - (p % 4)
        size_off = -1
        if p + 20 <= len(rec) and rec[p + 8 : p + 20] == _RT_SCREEN_ANCHOR:
            size_off = p + 20
        else:
            anchor_idx = rec.find(_RT_SCREEN_ANCHOR, 4 + slen * 2)
            if anchor_idx >= 0:
                size_off = anchor_idx + len(_RT_SCREEN_ANCHOR)
        if size_off < 0 or size_off + 12 > len(rec):
            continue

        sw_raw = int.from_bytes(rec[size_off : size_off + 2], "little")
        sh_raw = int.from_bytes(rec[size_off + 2 : size_off + 4], "little")
        sw = sw_raw if 100 <= sw_raw <= 10000 else None
        sh = sh_raw if 100 <= sh_raw <= 10000 else None
        n_children = int.from_bytes(rec[size_off + 10 : size_off + 12], "little")

        children: list[dict[str, Any]] = []
        cp = size_off + 12
        for _ in range(n_children):
            if cp + 4 > len(rec):
                break
            ridx = int.from_bytes(rec[cp : cp + 2], "little")
            tid = int.from_bytes(rec[cp + 2 : cp + 4], "little")
            cp += 4
            tbl_entry = type_to_table.get(tid)
            if not tbl_entry:
                continue
            tname, trecs = tbl_entry
            if tname.startswith("VIEW_") and ridx < len(trecs):
                w = _parse_rt_widget_rec(trecs[ridx], tname, rt_text_map=rt_text_map)
                if w is not None:
                    children.append(w)

        if children:
            children.sort(key=lambda w: (w["name"], w["class"], w["top"], w["left"]))
            layouts.append(
                {
                    "name": sname,
                    "width": sw,
                    "height": sh,
                    "widgets": children,
                }
            )

    layouts.sort(key=lambda s: s["name"])
    return sorted(all_screen_names), layouts


def _extract_rt_screen_layouts(rt_plf: bytes) -> list[dict[str, Any]]:
    """Extract per-screen widget layouts from compiled WinCC RT tables in RtData.plf."""
    if not rt_plf:
        return []
    r_blobs, _ = reconstruct_plf_blobs(rt_plf)
    _, layouts = _extract_rt_screen_layouts_from_blobs(r_blobs)
    return layouts


def _find_pe_screen_handle_before(buf: bytes, off: int, max_back: int = 8192) -> bytes | None:
    """Search backwards before a PEData screen record for its 8-byte '05 10 cb 00 <oid:u32>' handle."""
    start = max(0, off - max_back)
    win = buf[start:off]
    pos = len(win)
    while True:
        i = win.rfind(_PE_SCREEN_HANDLE_PREFIX, 0, pos)
        if i < 0:
            break
        if i >= 2 and i + 12 <= len(win) and win[i - 2 : i] == b"\x00\x00" and win[i + 8 : i + 12] == b"\x00\x00\x00\x00":
            return win[i : i + 8]
        pos = i
    return None


def _extract_pe_author_name(buf: bytes, needle_pos: int, cls_text: str) -> str | None:
    """Extract validated object name from '<u32> <author_lp> <name_lp> <cls_lp>!' framing."""
    for slen in range(2, 80):
        start = needle_pos - (slen - 1)
        if start < 6 or buf[start - 1] != slen:
            continue
        try:
            s = buf[start:needle_pos].decode("utf-8")
        except UnicodeDecodeError:
            continue
        if not (s and s.isprintable() and not s.startswith("Siemens.") and s != cls_text):
            continue
        name_lp_pos = start - 1
        for alen in range(2, 64):
            auth_start = name_lp_pos - (alen - 1)
            if auth_start < 5 or buf[auth_start - 1] != alen:
                continue
            auth_bytes = buf[auth_start:name_lp_pos]
            if auth_bytes[-3:] == b"\x00\x00\x00":
                continue
            try:
                auth = auth_bytes.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if auth and auth.isprintable() and buf[auth_start - 4 : auth_start - 1] == b"\x00\x00\x00":
                return s
    return None


def _find_pe_widget_handle_before(buf: bytes, off: int, max_back: int = 400) -> bytes | None:
    """Search backwards before a PEData widget record for its 8-byte '0a 10 cb 00 <oid:u32>' self-handle."""
    start = max(0, off - max_back)
    win = buf[start:off]
    pos = len(win)
    while True:
        i = win.rfind(_PE_WIDGET_HANDLE_PREFIX, 0, pos)
        if i < 0:
            break
        if i >= 2 and i + 12 <= len(win) and win[i - 2 : i] == b"\x00\x00" and win[i + 8 : i + 12] == b"\x00\x00\x00\x00":
            return win[i : i + 8]
        pos = i
    return None


def _extract_pe_caption_by_widget_handle(plf: bytes) -> dict[bytes, str]:
    """Map PEData 8-byte widget handle ('0a 10 cb 00 <oid:u32>') -> latest non-empty caption string."""
    if not plf:
        return {}
    out: dict[bytes, str] = {}
    marker = b"\x04\x00\x00\x00Text"
    pos = 0
    while True:
        idx = plf.find(marker, pos)
        if idx < 0:
            break
        tail_base = idx + len(marker) + 4
        is_caption_rec = (
            plf[tail_base : tail_base + 17] == b"\x0d\x00\x00\x00TextFieldText"
            or plf[tail_base : tail_base + 19] == b"\x0f\x00\x00\x00FormattedText01"
        )
        if is_caption_rec:
            caption = ""
            for back in range(1, min(121, idx - 3)):
                len_pos = idx - back - 4
                if len_pos < 0:
                    break
                clen = int.from_bytes(plf[len_pos : len_pos + 4], "little")
                if clen == back:
                    raw = plf[len_pos + 4 : idx]
                    try:
                        caption = _normalize_caption_text(raw.decode("utf-8"))
                    except UnicodeDecodeError:
                        caption = ""
                    break
            if caption:
                fwd = plf[idx + len(marker) : idx + len(marker) + 250]
                ti = fwd.find(_PE_CAPTION_WIDGET_TAG)
                if ti >= 0 and ti + 12 <= len(fwd):
                    handle = fwd[ti + 4 : ti + 12]
                    out[handle] = caption
        pos = idx + len(marker)
    return out


def _extract_pe_screen_layouts(
    plf: bytes,
    caption_by_handle: dict[bytes, str] | None = None,
) -> list[dict[str, Any]]:
    """Group positioned PEData.plf widgets by parent '05 10 cb 00 <screen_oid>' handle."""
    if not plf:
        return []
    if caption_by_handle is None:
        caption_by_handle = _extract_pe_caption_by_widget_handle(plf)

    scr_map: dict[bytes, str] = {}
    for cls_tok in (b"ScreenView", b"Overview", b"PopupScreen", b"Template"):
        needle = bytes([len(cls_tok) + 1]) + cls_tok + b"!"
        cls_text = cls_tok.decode("ascii")
        pos = 0
        while True:
            i = plf.find(needle, pos)
            if i < 0:
                break
            after = plf[i + len(needle) : i + len(needle) + 120]
            name: str | None = None
            if cls_tok == b"ScreenView" and len(after) >= 34 and after[:12] == _HMI_GEOM_HEADER:
                slen = after[32]
                if 2 <= slen <= 80 and 33 + (slen - 1) <= len(after):
                    try:
                        cand = after[33 : 33 + slen - 1].decode("utf-8")
                    except UnicodeDecodeError:
                        cand = ""
                    if (
                        cand
                        and cand.isprintable()
                        and not cand.startswith("Siemens.")
                        and cand != cls_text
                        and any(ch.isalpha() for ch in cand)
                    ):
                        name = cand
            if not name:
                name = _extract_pe_author_name(plf, i, cls_text)
            if not name and cls_tok == b"Overview":
                name = "Overview"
            if name:
                handle = _find_pe_screen_handle_before(plf, i)
                if handle and (handle not in scr_map or cls_tok == b"ScreenView"):
                    scr_map[handle] = name
            pos = i + len(needle)

    if not scr_map:
        return []

    # Collect positioned widgets in offset order, then dedup by (parent_handle, name) keeping last.
    widget_hits: list[tuple[int, bytes, dict[str, Any]]] = []
    for cls_bytes in _HMI_WIDGET_CLASSES:
        needle = bytes([len(cls_bytes) + 1]) + cls_bytes + b"!"
        cls_text = cls_bytes.decode("ascii")
        pos = 0
        while True:
            i = plf.find(needle, pos)
            if i < 0:
                break
            wname = _extract_pe_author_name(plf, i, cls_text)
            if wname and wname not in _HMI_TOOLBOX_DEFAULTS:
                after = plf[i + len(needle) : i + len(needle) + 60]
                if len(after) >= 56 and after[:12] == _HMI_GEOM_HEADER:
                    height = int.from_bytes(after[36:40], "little")
                    left = int.from_bytes(after[44:48], "little")
                    top = int.from_bytes(after[48:52], "little")
                    width = int.from_bytes(after[52:56], "little")
                    if 0 <= left <= 10000 and 0 <= top <= 10000 and 1 <= width <= 10000 and 1 <= height <= 10000:
                        fwd = plf[i + len(needle) : i + len(needle) + 2048]
                        parent_h: bytes | None = None
                        for tag in _PE_PARENT_HANDLE_TAGS:
                            ti = fwd.find(tag)
                            if ti >= 0 and ti + 12 <= len(fwd):
                                parent_h = fwd[ti + 4 : ti + 12]
                                break
                        if parent_h and parent_h in scr_map:
                            wentry: dict[str, Any] = {
                                "name": wname,
                                "class": cls_text,
                                "left": left,
                                "top": top,
                                "width": width,
                                "height": height,
                            }
                            whandle = _find_pe_widget_handle_before(plf, i, max_back=400)
                            if whandle and whandle in caption_by_handle:
                                wentry["caption"] = caption_by_handle[whandle]
                            widget_hits.append((i, parent_h, wentry))
            pos = i + len(needle)

    widget_hits.sort(key=lambda item: item[0])
    dedup: dict[tuple[bytes, str], dict[str, Any]] = {}
    for _, parent_h, wdict in widget_hits:
        dedup[(parent_h, wdict["name"])] = wdict

    grouped: dict[str, list[dict[str, Any]]] = {}
    for (parent_h, _), wdict in dedup.items():
        grouped.setdefault(scr_map[parent_h], []).append(wdict)

    layouts: list[dict[str, Any]] = []
    for sname in sorted(grouped):
        wlist = sorted(grouped[sname], key=lambda w: (w["name"], w["class"], w["top"], w["left"]))
        layouts.append({"name": sname, "width": None, "height": None, "widgets": wlist})
    return layouts


def _infer_hmi_widget_class(widget_name: str) -> str:
    low = widget_name.lower()
    for prefix, cls_name in _HMI_WIDGET_CLASS_FROM_PREFIX:
        if low.startswith(prefix.lower()):
            return cls_name
    return "Widget"


def _extract_pe_hmi_objects_with_geom(
    buf: bytes,
    cls_name: bytes,
    *,
    filter_toolbox_defaults: bool = False,
) -> dict[str, dict[str, int]]:
    """Extract UTF-8 object names (and optional PEData geometry) from '<u32> <author_lp> <name_lp> <cls_lp>!' records."""
    if not buf:
        return {}
    needle = bytes([len(cls_name) + 1]) + cls_name + b"!"
    cls_text = cls_name.decode("ascii")
    out: dict[str, dict[str, int]] = {}
    pos = 0
    while True:
        i = buf.find(needle, pos)
        if i < 0:
            break
        for slen in range(2, 80):
            start = i - (slen - 1)
            if start < 6 or buf[start - 1] != slen:
                continue
            cand = buf[start:i]
            try:
                s = cand.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if not (s and s.isprintable() and not s.startswith("Siemens.") and s != cls_text):
                continue
            # Verify there is a valid len+1-prefixed author field immediately before <name_lp>.
            # Unnamed records have a little-endian u32 (ending in \x00\x00\x00) instead of an author string.
            name_lp_pos = start - 1
            has_author = False
            for alen in range(2, 64):
                auth_start = name_lp_pos - (alen - 1)
                if auth_start < 5 or buf[auth_start - 1] != alen:
                    continue
                auth_bytes = buf[auth_start:name_lp_pos]
                if auth_bytes[-3:] == b"\x00\x00\x00":
                    continue
                try:
                    auth = auth_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if auth and auth.isprintable() and buf[auth_start - 4 : auth_start - 1] == b"\x00\x00\x00":
                    has_author = True
                    break
            if not has_author:
                continue
            if filter_toolbox_defaults and s in _HMI_TOOLBOX_DEFAULTS:
                break
            geom: dict[str, int] = {}
            after = buf[i + len(needle) : i + len(needle) + 60]
            if len(after) >= 56 and after[:12] == _HMI_GEOM_HEADER:
                height = int.from_bytes(after[36:40], "little")
                left = int.from_bytes(after[44:48], "little")
                top = int.from_bytes(after[48:52], "little")
                width = int.from_bytes(after[52:56], "little")
                if 0 <= left <= 10000 and 0 <= top <= 10000 and 1 <= width <= 10000 and 1 <= height <= 10000:
                    geom = {"left": left, "top": top, "width": width, "height": height}
            if s not in out or (geom and not out[s]):
                out[s] = geom
            break
        pos = i + len(needle)
    return dict(sorted(out.items()))


def _extract_pe_hmi_objects(
    buf: bytes,
    cls_name: bytes,
    *,
    filter_toolbox_defaults: bool = False,
) -> list[str]:
    """Extract UTF-8 object names from PEData '<u32> <author_lp> <name_lp> <cls_lp>!' records."""
    return sorted(_extract_pe_hmi_objects_with_geom(buf, cls_name, filter_toolbox_defaults=filter_toolbox_defaults))


def _extract_pe_screenview_variant_b(buf: bytes) -> list[str]:
    """Extract custom ScreenView names stored at after[32:] as '<len+1:u8> <screen_name>'."""
    if not buf:
        return []
    needle = bytes([len(b"ScreenView") + 1]) + b"ScreenView!"
    out: set[str] = set()
    pos = 0
    while True:
        i = buf.find(needle, pos)
        if i < 0:
            break
        after = buf[i + len(needle) : i + len(needle) + 120]
        if len(after) >= 34 and after[:12] == _HMI_GEOM_HEADER:
            slen = after[32]
            if 2 <= slen <= 80 and 33 + (slen - 1) <= len(after):
                raw = after[33 : 33 + slen - 1]
                try:
                    name = raw.decode("utf-8")
                except UnicodeDecodeError:
                    name = ""
                if (
                    name
                    and name.isprintable()
                    and not name.startswith("Siemens.")
                    and name != "ScreenView"
                    and any(ch.isalpha() for ch in name)
                ):
                    out.add(name)
        pos = i + len(needle)
    return sorted(out)


def _extract_pe_hmi_captions_split(buf: bytes) -> tuple[list[str], list[str]]:
    """Extract deduplicated UTF-8 captions from TextFieldText and FormattedText01 records."""
    if not buf:
        return [], []
    tf_out: set[str] = set()
    btn_out: set[str] = set()
    marker = b"\x04\x00\x00\x00Text"
    pos = 0
    while True:
        idx = buf.find(marker, pos)
        if idx < 0:
            break
        tail_base = idx + len(marker) + 4
        target: set[str] | None = None
        if buf[tail_base : tail_base + 17] == b"\x0d\x00\x00\x00TextFieldText":
            target = tf_out
        elif buf[tail_base : tail_base + 19] == b"\x0f\x00\x00\x00FormattedText01":
            target = btn_out
        if target is not None:
            for back in range(1, min(121, idx - 3)):
                len_pos = idx - back - 4
                if len_pos < 0:
                    break
                clen = int.from_bytes(buf[len_pos : len_pos + 4], "little")
                if clen == back:
                    raw = buf[len_pos + 4 : idx]
                    try:
                        text = raw.decode("utf-8").strip()
                    except UnicodeDecodeError:
                        break
                    if text and all(ch.isprintable() or ch == " " for ch in text):
                        target.add(text)
                    break
        pos = idx + len(marker)
    return sorted(tf_out), sorted(btn_out)


def _extract_pe_hmi_captions(buf: bytes) -> list[str]:
    tf_caps, btn_caps = _extract_pe_hmi_captions_split(buf)
    return sorted(set(tf_caps) | set(btn_caps))


def _extract_rt_hmi_widget_geoms(buf: bytes) -> dict[str, dict[str, int]]:
    """Extract UTF-16LE runtime widget rects from RtData.plf '01 50 <L:u16><T:u16><R:u16><B:u16>' records."""
    if not buf:
        return {}
    out: dict[str, dict[str, int]] = {}
    for m in _HMI_WIDGET_U16_RE.finditer(buf):
        name = m.group(0).decode("utf-16le", errors="ignore")
        if not name:
            continue
        tail = buf[m.end() : m.end() + 48]
        idx50 = tail.find(b"\x01\x50")
        if idx50 >= 0 and idx50 + 10 <= len(tail):
            left = int.from_bytes(tail[idx50 + 2 : idx50 + 4], "little")
            top = int.from_bytes(tail[idx50 + 4 : idx50 + 6], "little")
            right = int.from_bytes(tail[idx50 + 6 : idx50 + 8], "little")
            bottom = int.from_bytes(tail[idx50 + 8 : idx50 + 10], "little")
            width = right - left
            height = bottom - top
            if 0 <= left <= 10000 and 0 <= top <= 10000 and 1 <= width <= 10000 and 1 <= height <= 10000 and name not in out:
                out[name] = {"left": left, "top": top, "width": width, "height": height}
    return out


def link_hmi_tags_to_plc_networks(
    hmi_tags: list[str],
    networks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Cross-reference HMI tag names against PLC network operands (case-insensitive exact or suffix match)."""
    if not hmi_tags or not networks:
        return []
    tag_map: dict[str, str] = {t.strip().lower(): t for t in hmi_tags if t and t.strip()}
    if not tag_map:
        return []
    matches: dict[str, set[int]] = {t: set() for t in tag_map.values()}
    for nw_pos, nw in enumerate(networks, start=1):
        nw_idx = int(nw.get("index") or nw_pos)
        for el in nw.get("elements") or []:
            pins = el.get("pins") or {}
            for raw_sym in pins.values():
                if not isinstance(raw_sym, str):
                    continue
                cleaned = raw_sym.strip().strip('"')
                if not cleaned:
                    continue
                low_full = cleaned.lower()
                low_suffix = cleaned.rsplit(".", 1)[-1].strip('"').lower()
                if low_full in tag_map:
                    matches[tag_map[low_full]].add(nw_idx)
                elif low_suffix in tag_map:
                    matches[tag_map[low_suffix]].add(nw_idx)
    return [
        {"tag": tag, "networks": sorted(idxs)}
        for tag, idxs in sorted(matches.items())
        if idxs
    ]


def _extract_rt_hmi_tags(buf: bytes) -> list[str]:
    """Extract sorted unique UTF-8 HMI tag names from RtData.plf GeneratorHmiTag records."""
    if not buf:
        return []
    out: set[str] = set()
    for m in _HMI_GEN_TAG_RE.finditer(buf):
        expected_len = m.group(1)[0]
        raw = m.group(2)
        if len(raw) < expected_len:
            continue
        cand = raw[:expected_len]
        try:
            tag = cand.decode("utf-8").strip()
        except UnicodeDecodeError:
            continue
        if tag and all(32 <= ord(ch) < 127 for ch in tag):
            out.add(tag)
    return sorted(out)


def extract_hmi_inventory(plf: bytes, rt_plf: bytes | None) -> dict[str, Any]:
    plf_all = plf
    if plf:
        p_blobs, _ = reconstruct_plf_blobs(plf)
        if p_blobs:
            plf_all = plf + b"".join(d for _, _, d in p_blobs)

    rt_raw = rt_plf or b""
    rt_all = rt_raw
    r_blobs: list[tuple[int, int, bytes]] = []
    if rt_raw:
        r_blobs, _ = reconstruct_plf_blobs(rt_raw)
        if r_blobs:
            rt_all = rt_raw + b"".join(d for _, _, d in r_blobs)

    combined = plf_all + rt_all

    # Per-screen widget layouts: prefer compiled RtData SCREEN/VIEW_* tables, else PEData parent handles.
    rt_screen_names: list[str] = []
    rt_screen_layouts: list[dict[str, Any]] = []
    if r_blobs:
        rt_screen_names, rt_screen_layouts = _extract_rt_screen_layouts_from_blobs(r_blobs)
    pe_screen_layouts = _extract_pe_screen_layouts(plf_all) if plf_all else []
    if rt_screen_layouts:
        screen_layouts = rt_screen_layouts
        if pe_screen_layouts:
            pe_cap_by_pair: dict[tuple[str, str], str] = {}
            pe_caps_by_name: dict[str, set[str]] = {}
            for lay in pe_screen_layouts:
                sname = str(lay.get("name") or "")
                for w in lay.get("widgets") or []:
                    cap = str(w.get("caption") or "").strip()
                    if not cap:
                        continue
                    wn = str(w.get("name") or "")
                    pe_cap_by_pair[(sname, wn)] = cap
                    pe_caps_by_name.setdefault(wn, set()).add(cap)
            for lay in screen_layouts:
                sname = str(lay.get("name") or "")
                for w in lay.get("widgets") or []:
                    if w.get("caption"):
                        continue
                    wn = str(w.get("name") or "")
                    cap = pe_cap_by_pair.get((sname, wn), "")
                    if not cap:
                        cands = pe_caps_by_name.get(wn)
                        if cands and len(cands) == 1:
                            cap = next(iter(cands))
                    if cap:
                        w["caption"] = cap
    else:
        screen_layouts = pe_screen_layouts

    # Screens: PEData ScreenView! (preceding-name + variant-B after[32:]) + Screen_<N> + RT/layout names
    screen_set: set[str] = set(_extract_pe_hmi_objects(plf_all, b"ScreenView"))
    screen_set.update(_extract_pe_screenview_variant_b(plf_all))
    screen_set.update(rt_screen_names)
    for lay in screen_layouts:
        if lay.get("name"):
            screen_set.add(lay["name"])
    for m in re.finditer(rb"\bScreen_[0-9]+(?=[^0-9A-Za-z_]|b\x00)", combined):
        screen_set.add(m.group(0).decode("ascii", errors="ignore"))
    screens = sorted(screen_set)

    # Popup screens count from PEData PopupScreen! object records
    popup_screens = len(_extract_pe_hmi_objects(plf_all, b"PopupScreen"))

    # Widgets: PEData <Class>! structured details (+ geometry) + ASCII <Widget>_<N> + RtData UTF-16LE <Widget>_<N> (+ geometry)
    widget_details_map: dict[tuple[str, str], dict[str, Any]] = {}
    widget_names: set[str] = set()
    for cls_bytes in _HMI_WIDGET_CLASSES:
        cls_name = cls_bytes.decode("ascii")
        for wname, geom in _extract_pe_hmi_objects_with_geom(
            plf_all, cls_bytes, filter_toolbox_defaults=True
        ).items():
            widget_names.add(wname)
            entry: dict[str, Any] = {"name": wname, "class": cls_name}
            entry.update(geom)
            widget_details_map[(wname, cls_name)] = entry

    for m in _HMI_WIDGET_ASCII_RE.finditer(combined):
        widget_names.add(m.group(0).decode("ascii", errors="ignore"))

    rt_geoms: dict[str, dict[str, int]] = {}
    if rt_all:
        for m in _HMI_WIDGET_U16_RE.finditer(rt_all):
            name = m.group(0).decode("utf-16le", errors="ignore")
            if name:
                widget_names.add(name)
        rt_geoms = _extract_rt_hmi_widget_geoms(rt_all)
        existing_names: dict[str, dict[str, Any]] = {}
        for (wname, _), entry in widget_details_map.items():
            existing_names.setdefault(wname, entry)
        for rname, geom in rt_geoms.items():
            if rname in existing_names:
                if "left" not in existing_names[rname]:
                    existing_names[rname].update(geom)
            else:
                rcls = _infer_hmi_widget_class(rname)
                entry = {"name": rname, "class": rcls}
                entry.update(geom)
                widget_details_map[(rname, rcls)] = entry

    # Tag optional "screen" and "caption" on matching widget_details entries from screen_layouts,
    # and ensure positioned widgets discovered in screen_layouts are also present in widget_details.
    if screen_layouts:
        exact_screen_by_geom: dict[tuple[str, int, int, int, int], str] = {}
        exact_cap_by_geom: dict[tuple[str, int, int, int, int], str] = {}
        cap_by_screen_name: dict[tuple[str, str], str] = {}
        caps_by_name: dict[str, set[str]] = {}
        name_to_screens: dict[str, set[str]] = {}
        existing_w_names: set[str] = {wn for wn, _ in widget_details_map}
        for lay in screen_layouts:
            sname = str(lay.get("name") or "")
            for w in lay.get("widgets") or []:
                wn = str(w.get("name") or "")
                wcls = str(w.get("class") or "Widget")
                if wn:
                    widget_names.add(wn)
                name_to_screens.setdefault(wn, set()).add(sname)
                gkey = (wn, int(w["left"]), int(w["top"]), int(w["width"]), int(w["height"]))
                exact_screen_by_geom[gkey] = sname
                cap = str(w.get("caption") or "").strip()
                if cap:
                    exact_cap_by_geom[gkey] = cap
                    cap_by_screen_name[(sname, wn)] = cap
                    caps_by_name.setdefault(wn, set()).add(cap)
                if wn and wn not in existing_w_names and (wn, wcls) not in widget_details_map:
                    seeded: dict[str, Any] = {
                        "name": wn,
                        "class": wcls,
                        "left": int(w["left"]),
                        "top": int(w["top"]),
                        "width": int(w["width"]),
                        "height": int(w["height"]),
                    }
                    if sname:
                        seeded["screen"] = sname
                    if cap:
                        seeded["caption"] = cap
                    widget_details_map[(wn, wcls)] = seeded
                    existing_w_names.add(wn)
        for wd in widget_details_map.values():
            wn = str(wd.get("name") or "")
            gkey_wd: tuple[str, int, int, int, int] | None = None
            if "left" in wd and "top" in wd and "width" in wd and "height" in wd:
                gkey_wd = (wn, int(wd["left"]), int(wd["top"]), int(wd["width"]), int(wd["height"]))
                if gkey_wd in exact_screen_by_geom:
                    wd["screen"] = exact_screen_by_geom[gkey_wd]
            if "screen" not in wd:
                owners = name_to_screens.get(wn)
                if owners and len(owners) == 1:
                    wd["screen"] = next(iter(owners))
            cap_val = ""
            if gkey_wd is not None and gkey_wd in exact_cap_by_geom:
                cap_val = exact_cap_by_geom[gkey_wd]
            elif "screen" in wd and (str(wd["screen"]), wn) in cap_by_screen_name:
                cap_val = cap_by_screen_name[(str(wd["screen"]), wn)]
            else:
                cands = caps_by_name.get(wn)
                if cands and len(cands) == 1:
                    cap_val = next(iter(cands))
            if cap_val:
                wd["caption"] = cap_val

    widget_details = [
        widget_details_map[k]
        for k in sorted(widget_details_map, key=lambda pair: (pair[0], pair[1]))
    ]
    widgets = sorted(widget_names)

    text_field_captions, button_captions = _extract_pe_hmi_captions_split(plf_all)
    captions = sorted(set(text_field_captions) | set(button_captions))
    hmi_tags = _extract_rt_hmi_tags(rt_all)

    return {
        "has_hmi_runtime_file": rt_plf is not None,
        "screens": screens,
        "widgets": widgets,
        "widget_details": widget_details,
        "screen_layouts": screen_layouts,
        "captions": captions,
        "text_field_captions": text_field_captions,
        "button_captions": button_captions,
        "hmi_tags": hmi_tags,
        "popup_screens": popup_screens,
        "plc_tag_links": [],
    }


# ---------------------------------------------------------------------------
# TIA Portal DB Inventory & <Root> Interface Start Values
# ---------------------------------------------------------------------------

_TIA_RID_TYPES: dict[str, str] = {
    "0x02000001": "Bool",
    "0x02000002": "Byte",
    "0x02000003": "Char",
    "0x02000004": "Word",
    "0x02000005": "Int",
    "0x02000006": "DWord",
    "0x02000007": "DInt",
    "0x02000008": "Real",
    "0x02000009": "S5Time",
    "0x0200000a": "Date",
    "0x0200000b": "Time",
    "0x0200000c": "TOD",
    "0x0200000d": "DT",
    "0x0200000e": "String",
    "0x02000030": "LReal",
    "0x02000031": "SInt",
    "0x02000032": "USInt",
    "0x02000033": "WChar",
    "0x02000034": "UInt",
    "0x02000035": "UDInt",
    "0x02000036": "LInt",
    "0x02000037": "ULInt",
    "0x02000038": "LWord",
    "0x02000039": "LTime",
    "0x0200003e": "WString",
    "0x0200003f": "LTime",
}

_SECTION_NAMES = frozenset({"Input", "Output", "InOut", "Static", "Temp", "Constant"})
_ARRAY_SEG_RE = re.compile(r"^([^[\]]+)(\[[^\]]+\])$")


def _format_bit_offset(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        return ""
    try:
        bits = int(str(raw).strip(), 10)
    except ValueError:
        return ""
    if bits < 0:
        return ""
    return f"{bits // 8}.{bits % 8}"


def _resolve_tia_member_type(node: ET.Element) -> str:
    explicit = (node.attrib.get("Type") or "").strip()
    rid = (node.attrib.get("RID") or "").strip()
    if explicit and explicit != "Section":
        return explicit
    if rid:
        mapped = _TIA_RID_TYPES.get(rid.lower())
        if mapped:
            return mapped
        return rid
    return explicit if explicit != "Section" else ""


def _clean_db_parent_type(raw_t: str) -> str:
    raw_t = (raw_t or "").strip()
    if not raw_t:
        return ""
    parts = raw_t.split(":")
    if len(parts) >= 3:
        return parts[-1].strip()
    return raw_t


def extract_db_inventory(sources: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
    """Parse <AufDBBlock> and <DepDBBlock> records from <IdentXmlPart> documents."""
    pat = re.compile(rb"<IdentXmlPart\b.*?</IdentXmlPart>", re.DOTALL)
    by_name: dict[str, dict[str, Any]] = {}

    for _src_name, buf in sources:
        for m in pat.finditer(buf):
            try:
                root = parse_xml_safe(m.group(0))
            except Exception:  # noqa: BLE001, S112
                continue
            for child in root:
                tag = _local_tag(child.tag)
                if tag not in ("AufDBBlock", "DepDBBlock"):
                    continue
                id_el = child.find("{*}ID")
                if id_el is None:
                    continue
                name = (id_el.attrib.get("N") or "").strip()
                if not name:
                    continue
                is_inst = False
                parent_type = ""
                td_el = child.find(".//{*}TD")
                if td_el is not None:
                    t_attr = (td_el.attrib.get("T") or "").strip()
                    if "Block_FB" in t_attr or "Multi_FB" in t_attr:
                        is_inst = True
                        parent_type = _clean_db_parent_type(t_attr)
                ref_keys: set[tuple[str, str]] = set()
                for c_el in child.findall(".//{*}C"):
                    if c_el.attrib.get("AK") == "InstanceDB":
                        is_inst = True
                    nid = c_el.attrib.get("NID") or ""
                    uid = c_el.attrib.get("UID") or ""
                    if nid or uid:
                        ref_keys.add((nid, uid))
                entry = by_name.get(name)
                if entry is None:
                    by_name[name] = {
                        "name": name,
                        "kind": "instance" if is_inst else "shared",
                        "parent_type": parent_type,
                        "ref_keys": ref_keys,
                    }
                else:
                    if is_inst:
                        entry["kind"] = "instance"
                    if parent_type and not entry["parent_type"]:
                        entry["parent_type"] = parent_type
                    entry["ref_keys"].update(ref_keys)

    result: list[dict[str, Any]] = []
    for name in sorted(by_name, key=lambda s: s.lower()):
        e = by_name[name]
        result.append(
            {
                "name": e["name"],
                "kind": e["kind"],
                "parent_type": e["parent_type"],
                "refs": len(e["ref_keys"]),
            }
        )
    return result


def extract_interface_start_values(sources: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
    """
    Parse TIA Portal internal <Root> interface XML fragments and join <Values><V p="..." v="..."/></Values>
    start values onto matching <Member> declarations (including nested structs and array indices).
    Returns deduplicated rows sorted with non-empty start values first.
    """
    root_re = re.compile(rb"<Root\b.*?</Root>", re.DOTALL)
    seen: set[tuple[str, str, str, str, str]] = set()
    rows: list[dict[str, Any]] = []

    def _emit(row: dict[str, Any]) -> None:
        key = (
            row["section"],
            row["member_path"],
            row["data_type"],
            row["offset"],
            row["start_value"],
        )
        if key in seen:
            return
        seen.add(key)
        rows.append(row)

    for _src_name, buf in sources:
        for m in root_re.finditer(buf):
            try:
                el = parse_xml_safe(m.group(0))
            except Exception:  # noqa: BLE001, S112
                continue

            # Map id_path -> member info for this <Root>
            members_by_id: dict[str, dict[str, str]] = {}
            id_to_name: dict[str, str] = {}
            leaf_id_paths: list[str] = []

            def _walk(
                parent: ET.Element,
                section: str,
                name_parts: list[str],
                id_parts: list[str],
                rem_inherited: str,
                acc_inherited: str,
                _id_to_name: dict[str, str] = id_to_name,
                _members_by_id: dict[str, dict[str, str]] = members_by_id,
                _leaf_id_paths: list[str] = leaf_id_paths,
            ) -> None:
                # Collect direct <Offsets><o .../></Offsets> for fallback bit offsets
                child_members = [c for c in parent if _local_tag(c.tag) == "Member"]
                offset_list: list[str] = []
                for c in parent:
                    if _local_tag(c.tag) == "Offsets":
                        for o_el in c:
                            if _local_tag(o_el.tag) == "o":
                                offset_list.append(o_el.attrib.get("o") or "")
                        break

                for idx, mem in enumerate(child_members):
                    mname = (mem.attrib.get("Name") or "").strip()
                    mid = (mem.attrib.get("ID") or "").strip()
                    rem = (mem.attrib.get("Remanence") or rem_inherited).strip()
                    acc = (mem.attrib.get("Accessibility") or acc_inherited).strip()

                    if not name_parts and mname in _SECTION_NAMES:
                        _walk(mem, mname, [], [], rem, acc)
                        continue

                    next_names = name_parts + ([mname] if mname else [])
                    next_ids = id_parts + ([mid] if mid else [])
                    id_path = ":".join(next_ids)
                    member_path = ".".join(next_names)
                    dtype = _resolve_tia_member_type(mem)
                    raw_off = mem.attrib.get("StdO")
                    if raw_off is None and idx < len(offset_list) and offset_list[idx]:
                        raw_off = offset_list[idx]
                    off_str = _format_bit_offset(raw_off)

                    if mid:
                        _id_to_name[mid] = mname
                    if id_path:
                        _members_by_id[id_path] = {
                            "section": section,
                            "member_path": member_path,
                            "name": mname or member_path,
                            "data_type": dtype,
                            "offset": off_str,
                            "remanence": rem,
                            "accessibility": acc,
                        }

                    sub_members = [c for c in mem if _local_tag(c.tag) == "Member"]
                    if sub_members:
                        _walk(mem, section, next_names, next_ids, rem, acc)
                    elif id_path and member_path:
                        _leaf_id_paths.append(id_path)

            _walk(el, "", [], [], "", "")

            # Parse <Values><V p="..." v="..."/></Values>
            matched_ids: set[str] = set()
            for v_el in el.iter():
                if _local_tag(v_el.tag) != "V":
                    continue
                v_path = (v_el.attrib.get("p") or "").strip()
                v_val = v_el.attrib.get("v")
                if not v_path or v_val is None:
                    continue

                if v_path in members_by_id:
                    info = members_by_id[v_path]
                    matched_ids.add(v_path)
                    _emit(
                        {
                            "section": info["section"],
                            "member_path": info["member_path"],
                            "name": info["name"],
                            "data_type": info["data_type"],
                            "offset": info["offset"],
                            "remanence": info["remanence"],
                            "accessibility": info["accessibility"],
                            "start_value": str(v_val),
                        }
                    )
                    continue

                # Handle array-element paths like "59[1]:59:51"
                segs = v_path.split(":")
                base_segs: list[str] = []
                display_parts: list[str] = []
                has_array = False
                for seg in segs:
                    am = _ARRAY_SEG_RE.match(seg)
                    if am:
                        has_array = True
                        base_id = am.group(1)
                        arr_idx = am.group(2)
                        base_segs.append(base_id)
                        display_parts.append(f"{id_to_name.get(base_id, base_id)}{arr_idx}")
                    else:
                        base_segs.append(seg)
                        display_parts.append(id_to_name.get(seg, seg))

                base_key = ":".join(base_segs)
                info = members_by_id.get(base_key)
                if info is not None:
                    matched_ids.add(base_key)
                    disp_path = ".".join(display_parts) if has_array else info["member_path"]
                    _emit(
                        {
                            "section": info["section"],
                            "member_path": disp_path,
                            "name": info["name"],
                            "data_type": info["data_type"],
                            "offset": info["offset"],
                            "remanence": info["remanence"],
                            "accessibility": info["accessibility"],
                            "start_value": str(v_val),
                        }
                    )
                elif has_array:
                    _emit(
                        {
                            "section": "",
                            "member_path": ".".join(display_parts),
                            "name": display_parts[-1] if display_parts else v_path,
                            "data_type": "",
                            "offset": "",
                            "remanence": "",
                            "accessibility": "",
                            "start_value": str(v_val),
                        }
                    )

            # Include leaf members without explicit start values as metadata rows
            for lid in leaf_id_paths:
                if lid in matched_ids:
                    continue
                info = members_by_id[lid]
                _emit(
                    {
                        "section": info["section"],
                        "member_path": info["member_path"],
                        "name": info["name"],
                        "data_type": info["data_type"],
                        "offset": info["offset"],
                        "remanence": info["remanence"],
                        "accessibility": info["accessibility"],
                        "start_value": "",
                    }
                )

    rows.sort(
        key=lambda r: (
            0 if r["start_value"] else 1,
            r["section"].lower(),
            r["member_path"].lower(),
        )
    )
    return rows


# ---------------------------------------------------------------------------
# Report Rendering & Processing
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
    lines.append(
        f"- **SCL Extraction:** `{len(data.get('scl_blocks') or [])}` `<SCLSource>` blocks"
    )
    lines.append(
        f"- **GRAPH Extraction:** `{len(data.get('graph_blocks') or [])}` SFC sequences"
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

    hmi = data["hmi_inventory"]
    if (
        hmi.get("screens")
        or hmi.get("widgets")
        or hmi.get("captions")
        or hmi.get("hmi_tags")
        or hmi.get("popup_screens")
    ):
        lines.append("## WinCC HMI (Inventory)")
        lines.append(f"- **Runtime file (`RtData.plf`) present:** {hmi['has_hmi_runtime_file']}")
        lines.append("- **Screens:** " + (", ".join(f"`{s}`" for s in hmi.get("screens") or []) or "None"))
        if hmi.get("popup_screens"):
            lines.append(f"- **Popup Screens:** `{hmi['popup_screens']}`")
        screen_layouts = hmi.get("screen_layouts") or []
        if len(screen_layouts) > 1:
            parts: list[str] = []
            for lay in screen_layouts:
                lw = lay.get("width")
                lh = lay.get("height")
                wcnt = len(lay.get("widgets") or [])
                if lw and lh:
                    parts.append(f"`{lay['name']}` ({lw}×{lh}, {wcnt} widgets)")
                else:
                    parts.append(f"`{lay['name']}` ({wcnt} widgets)")
            lines.append("- **Screen Layouts:** " + ", ".join(parts))
        widget_details = hmi.get("widget_details") or []
        if widget_details:
            has_geom = any("left" in wd and "top" in wd and "width" in wd and "height" in wd for wd in widget_details)
            has_cap = any(bool(str(wd.get("caption") or "").strip()) for wd in widget_details)
            lines.append("- **Widgets:**")
            lines.append("")
            hdr_cols = ["Widget", "Class"]
            if has_cap:
                hdr_cols.append("Caption")
            if has_geom:
                hdr_cols.append("Bounds (L, T, W×H)")
            lines.append("| " + " | ".join(hdr_cols) + " |")
            lines.append("| " + " | ".join("---" for _ in hdr_cols) + " |")
            for wd in widget_details:
                row_cols = [f"`{wd['name']}`", f"`{wd['class']}`"]
                if has_cap:
                    cap_val = str(wd.get("caption") or "").strip()
                    if cap_val:
                        safe_cap = cap_val.replace("|", "\\|")
                        row_cols.append(f"`{safe_cap}`")
                    else:
                        row_cols.append("—")
                if has_geom:
                    if "left" in wd and "top" in wd and "width" in wd and "height" in wd:
                        bstr = f"{wd['left']}, {wd['top']}, {wd['width']}×{wd['height']}"
                    else:
                        bstr = "—"
                    row_cols.append(f"`{bstr}`")
                lines.append("| " + " | ".join(row_cols) + " |")
            extra_widgets = [w for w in (hmi.get("widgets") or []) if w not in {wd["name"] for wd in widget_details}]
            if extra_widgets:
                lines.append("")
                lines.append("- **Additional Runtime Widgets:** " + ", ".join(f"`{w}`" for w in extra_widgets))
        else:
            lines.append("- **Widgets:** " + (", ".join(f"`{w}`" for w in hmi.get("widgets") or []) or "None"))
        if hmi.get("button_captions"):
            lines.append("- **Button Captions:** " + ", ".join(f"`{c}`" for c in hmi["button_captions"]))
        if hmi.get("captions"):
            lines.append("- **Screen Captions:** " + ", ".join(f"`{c}`" for c in hmi["captions"]))
        if hmi.get("hmi_tags"):
            lines.append("- **HMI Tags:** " + ", ".join(f"`{t}`" for t in hmi["hmi_tags"]))
        if hmi.get("plc_tag_links"):
            lines.append("- **HMI ↔ PLC Tag Cross-Reference:**")
            lines.append("")
            lines.append("| HMI Tag | PLC Networks |")
            lines.append("| --- | --- |")
            for lnk in hmi["plc_tag_links"]:
                nw_str = ", ".join(f"NW{n:02d}" for n in lnk["networks"])
                lines.append(f"| `{lnk['tag']}` | `{nw_str}` |")
        lines.append("")

    if data["tag_addresses"]:
        lines.append("## Tag Addresses (Watch Tables)")
        lines.append("| Tag | Address |")
        lines.append("| --- | --- |")
        for t in data["tag_addresses"]:
            lines.append(f"| `{t['name']}` | `{t['address']}` |")
        lines.append("")

    db_inv = data.get("db_inventory") or []
    db_vals = data.get("db_start_values") or []
    if db_inv or db_vals:
        lines.append("## Data Blocks & Start Values")
        lines.append("> Note: Online snapshots and actual values are not stored offline in `PEData.plf`.")
        lines.append("")
        if db_inv:
            lines.append("### DB Inventory")
            lines.append("| Block | Kind | Parent | Refs |")
            lines.append("| --- | --- | --- | ---: |")
            for db in db_inv:
                parent = f"`{db['parent_type']}`" if db.get("parent_type") else "—"
                lines.append(f"| `{db['name']}` | `{db['kind']}` | {parent} | {db.get('refs', 0)} |")
            lines.append("")
        if db_vals:
            val_rows = [r for r in db_vals if r.get("start_value")]
            if val_rows:
                lines.append(f"### Interface Start Values ({len(val_rows)} with start values, {len(db_vals)} total members)")
                lines.append("| Section | Member | Type | Offset | Remanence | Start Value |")
                lines.append("| --- | --- | --- | --- | --- | --- |")
                for r in val_rows[:200]:
                    sec = f"`{r['section']}`" if r.get("section") else "—"
                    typ = f"`{r['data_type']}`" if r.get("data_type") else "—"
                    off = f"`{r['offset']}`" if r.get("offset") else "—"
                    rem = f"`{r['remanence']}`" if r.get("remanence") else "—"
                    sval = str(r["start_value"]).replace("|", "\\|")
                    lines.append(f"| {sec} | `{r['member_path']}` | {typ} | {off} | {rem} | `{sval}` |")
                lines.append("")

    if data.get("scl_blocks"):
        lines.append("## SCL Blocks")
        for blk in data["scl_blocks"]:
            name = blk.get("name") or blk.get("inferred_name") or f"SCL_Block_{blk['index']:02d}"
            lines.append(
                f"### Block {blk['index']:02d}: `{name}` "
                f"(`{blk.get('source', '?')}`, {blk.get('line_count', 0)} lines)"
            )
            lines.append("```pascal")
            lines.append(blk.get("code", "").rstrip("\n"))
            lines.append("```")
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
            if el.get("negated"):
                if el["name"] == "Contact":
                    label = "**NC**"
                elif el["name"] == "Coil":
                    label = "**Coil (NEG)**"
                else:
                    label += " [NEG]"
            if el["pins"]:
                neg_pins_low = {p.lower() for p in (el.get("negated_pins") or [])}
                pin_parts: list[str] = []
                for k, v in el["pins"].items():
                    val_disp = f"/{v}" if (k.lower() in neg_pins_low or (el.get("negated") and k.lower() == "operand")) else v
                    pin_parts.append(f"`{k}`=`{val_disp}`")
                lines.append(f"- {label}: " + ", ".join(pin_parts))
            else:
                lines.append(f"- {label}")
        lines.append("")

    return "\n".join(lines)


def process_loaded_project(
    loaded: dict[str, Any],
    out_root: Path | None,
    *,
    export_plcopen: bool = False,
    export_svg: bool = False,
    svg_theme: str = "light",
    export_sysmac: bool = False,
) -> dict[str, Any]:
    from .graph import extract_graph_sequences_from_sources
    from .scl import parse_scl_sources

    plf: bytes = loaded["plf"]
    rt_plf: bytes | None = loaded.get("rt_plf")
    is_hmi_only = bool(loaded.get("is_hmi_only")) or (not plf and rt_plf is not None)
    blobs, n_chunks = reconstruct_plf_blobs(plf) if plf else ([], 0)

    sources: list[tuple[str, bytes]] = ([("RAW", plf)] if plf else []) + [(f"BLOB@{hex(s)}", d) for s, _, d in blobs]
    all_bytes = plf + b"".join(d for _, _, d in blobs)

    metadata = parse_ap_metadata(loaded["ap_file"], loaded["ap_xml"])
    if is_hmi_only:
        metadata["hmi_only"] = True
        if metadata.get("tia_version") is None:
            metadata["tia_version"] = "unknown (HMI runtime backup)"
    by_rid, ident_count = parse_ident_xml_parts(sources) if sources else ({}, 0)
    if ident_count == 0 and sources:
        for rid_k, entries in parse_v13_binary_idents(sources).items():
            by_rid.setdefault(rid_k, []).extend(entries)
    networks, resolved_refs, total_refs = parse_flgnets(sources, by_rid) if sources else ([], 0, 0)
    scl_blocks = parse_scl_sources(sources) if sources else []
    graph_sequences = (
        extract_graph_sequences_from_sources(sources, by_rid=by_rid, networks=networks) if sources else []
    )
    hardware_mlfbs = extract_hardware_mlfbs(all_bytes) if all_bytes else []
    devices = extract_cpu_devices(plf) if plf else []
    tech_objects = extract_technology_objects(all_bytes) if all_bytes else {"types": [], "instances": []}
    tag_addresses = extract_watch_table_addresses(sources) if sources else []
    db_inventory = extract_db_inventory(sources) if sources else []
    db_start_values = extract_interface_start_values(sources) if sources else []
    hmi_inventory = extract_hmi_inventory(plf, rt_plf)

    res_pct = (100.0 * resolved_refs / total_refs) if total_refs else 100.0
    json_networks = [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in networks]
    hmi_inventory["plc_tag_links"] = link_hmi_tags_to_plc_networks(
        hmi_inventory.get("hmi_tags") or [],
        json_networks,
    )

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
        "devices": devices,
        "technology_objects": tech_objects,
        "hmi_inventory": hmi_inventory,
        "tag_addresses": tag_addresses,
        "db_inventory": db_inventory,
        "db_start_values": db_start_values,
        "networks": json_networks,
        "scl_blocks": scl_blocks,
        "graph_blocks": [g.to_dict() for g in graph_sequences],
    }

    if out_root is not None:
        _write_project_outputs(
            data,
            out_root,
            raw_flgnets=networks,
            export_plcopen=export_plcopen,
            export_svg=export_svg,
            svg_theme=svg_theme,
            export_sysmac=export_sysmac,
        )

    return data


def _write_project_outputs(
    data: dict[str, Any],
    out_root: Path,
    *,
    raw_flgnets: list[dict[str, Any]] | None = None,
    export_plcopen: bool = False,
    export_svg: bool = False,
    svg_theme: str = "light",
    export_sysmac: bool = False,
) -> None:
    from .plcopen import write_plcopen_xml
    from .svg_renderer import write_project_svgs
    from .sysmac_migration import write_sysmac_migration

    proj_dir = out_root / Path(data["out_slug"])
    flg_dir = proj_dir / "flgnets"
    flg_dir.mkdir(parents=True, exist_ok=True)

    (proj_dir / "project_extract.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (proj_dir / "report.md").write_text(render_markdown_report(data), encoding="utf-8")
    for nw in raw_flgnets or []:
        if nw.get("raw_xml"):
            (flg_dir / f"network_{nw['index']:02d}.xml").write_text(nw["raw_xml"], encoding="utf-8")
    scl_blocks = data.get("scl_blocks") or []
    if scl_blocks:
        scl_dir = proj_dir / "scl"
        scl_dir.mkdir(parents=True, exist_ok=True)
        for blk in scl_blocks:
            (scl_dir / f"block_{blk['index']:02d}.scl").write_text(blk["code"], encoding="utf-8")
    if export_plcopen:
        write_plcopen_xml(data, proj_dir / "plcopen.xml")
    if export_svg:
        write_project_svgs(data, proj_dir / "svg", theme=svg_theme)
    if export_sysmac:
        write_sysmac_migration(data, proj_dir / "sysmac")


def process_project(
    input_path: Path,
    out_root: Path | None,
    *,
    export_plcopen: bool = False,
    export_svg: bool = False,
    svg_theme: str = "light",
    export_sysmac: bool = False,
) -> list[dict[str, Any]]:
    from .simaticml import is_simaticml_xml, load_simaticml_project

    # Route single SimaticML .xml files directly.
    if input_path.is_file() and input_path.suffix.lower() == ".xml" and is_simaticml_xml(input_path):
        proj = load_simaticml_project(input_path)
        raw_flgnets = list(proj["networks"])
        proj["networks"] = [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in raw_flgnets]
        if out_root is not None:
            _write_project_outputs(
                proj,
                out_root,
                raw_flgnets=raw_flgnets,
                export_plcopen=export_plcopen,
                export_svg=export_svg,
                svg_theme=svg_theme,
                export_sysmac=export_sysmac,
            )
        return [proj]

    # Route directories containing SimaticML .xml exports (when no PEData.plf is present).
    if (
        input_path.is_dir()
        and not list(input_path.rglob("PEData.plf"))
        and any(is_simaticml_xml(p) for p in input_path.rglob("*.xml"))
    ):
        proj = load_simaticml_project(input_path)
        raw_flgnets = list(proj["networks"])
        proj["networks"] = [{k: v for k, v in nw.items() if k != "raw_xml"} for nw in raw_flgnets]
        if out_root is not None:
            _write_project_outputs(
                proj,
                out_root,
                raw_flgnets=raw_flgnets,
                export_plcopen=export_plcopen,
                export_svg=export_svg,
                svg_theme=svg_theme,
                export_sysmac=export_sysmac,
            )
        return [proj]

    return [
        process_loaded_project(
            item,
            out_root,
            export_plcopen=export_plcopen,
            export_svg=export_svg,
            svg_theme=svg_theme,
            export_sysmac=export_sysmac,
        )
        for item in load_project_inputs(input_path)
    ]
