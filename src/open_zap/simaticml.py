"""
simaticml.py — Zero-dependency SimaticML / TIA Openness / VCI `.xml` loader
supporting both LAD (<FlgNet>) and SCL (<StructuredText>) block exports.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .limits import parse_xml_safe

_SIMATICML_TAGS = {
    "SW.Blocks.OB",
    "SW.Blocks.FB",
    "SW.Blocks.FC",
    "SW.Blocks.GlobalDB",
    "SW.Blocks.InstanceDB",
    "SW.Blocks.CompileUnit",
    "FlgNet",
    "StructuredText",
}

_BLOCK_TAGS = {"SW.Blocks.OB", "SW.Blocks.FB", "SW.Blocks.FC"}


def _local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _safe_slug(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" ._") or "simaticml"


def _safe_int(val: str | None, default: int = 1) -> int:
    try:
        return max(0, int(str(val)))
    except (TypeError, ValueError):
        return default


def _add_unique(items: list[str], seen: set[str], value: str) -> None:
    v = value.strip()
    if v and v not in seen:
        seen.add(v)
        items.append(v)


def is_simaticml_xml(path: Path) -> bool:
    """Return True if `path` is a parseable SimaticML / TIA Openness XML file."""
    if not path.is_file() or path.suffix.lower() != ".xml":
        return False
    try:
        root = parse_xml_safe(path.read_bytes())
    except (ET.ParseError, OSError, ValueError):
        return False
    if _local_tag(root.tag) in _SIMATICML_TAGS:
        return True
    for el in root.iter():
        if _local_tag(el.tag) in _SIMATICML_TAGS:
            return True
    return False


def _extract_symbol_path(symbol_el: ET.Element) -> str:
    parts: list[str] = []
    for ch in symbol_el:
        if _local_tag(ch.tag) == "Component":
            nm = ch.attrib.get("Name")
            if nm:
                parts.append(nm)
    return ".".join(parts)


def _extract_access_info(access_el: ET.Element) -> tuple[str, str, bool]:
    """Return (operand_text, data_type, is_literal) for a SimaticML <Access> element."""
    scope = str(access_el.attrib.get("Scope") or "").strip()
    is_literal = scope in ("LiteralConstant", "TypedConstant")
    data_type = ""
    sym_text = ""

    for ch in access_el:
        t = _local_tag(ch.tag)
        if t == "Symbol":
            sym_text = _extract_symbol_path(ch)
        elif t == "Constant":
            const_val = ""
            const_type = ""
            for sub in ch:
                st = _local_tag(sub.tag)
                if st == "ConstantValue" and sub.text is not None:
                    const_val = sub.text.strip()
                elif st == "ConstantType" and sub.text is not None:
                    const_type = sub.text.strip()
            data_type = const_type
            if scope == "TypedConstant" and const_type and const_val and "#" not in const_val:
                sym_text = f"{const_type}#{const_val}"
            else:
                sym_text = const_val

    return sym_text, data_type, is_literal


def _extract_call_instance(call_info_el: ET.Element) -> str | None:
    for ch in call_info_el:
        if _local_tag(ch.tag) == "Instance":
            parts = [
                sub.attrib["Name"]
                for sub in ch.iter()
                if _local_tag(sub.tag) == "Component" and sub.attrib.get("Name")
            ]
            if parts:
                return ".".join(parts)
    return None


def _parse_simaticml_flgnet(flg_el: ET.Element, nw_index: int, block_name: str, nid: str) -> dict[str, Any]:
    access_by_uid: dict[str, dict[str, Any]] = {}
    elements: list[dict[str, Any]] = []
    elem_by_uid: dict[str, dict[str, Any]] = {}
    operands: list[str] = []
    seen_ops: set[str] = set()
    operand_details: list[dict[str, Any]] = []

    parts_el = next((c for c in flg_el if _local_tag(c.tag) == "Parts"), None)
    wires_el = next((c for c in flg_el if _local_tag(c.tag) == "Wires"), None)

    if parts_el is not None:
        for child in parts_el:
            tag = _local_tag(child.tag)
            uid = str(child.attrib.get("UId") or "")

            if tag == "Access":
                sym, dt, is_lit = _extract_access_info(child)
                scope = str(child.attrib.get("Scope") or "")
                det = {
                    "uid": uid,
                    "ref_id": None,
                    "symbol": sym,
                    "data_type": dt,
                    "is_literal": is_lit,
                    "scope": scope,
                    "kind": scope,
                }
                access_by_uid[uid] = det
                operand_details.append(det)
                if sym:
                    _add_unique(operands, seen_ops, sym)
                continue

            if tag == "Part":
                part_name = str(child.attrib.get("Name") or "Part")
                neg_pins: list[str] = []
                for sub in child:
                    st = _local_tag(sub.tag)
                    if st in ("Neg", "Negated"):
                        pname = str(sub.attrib.get("Name") or "operand")
                        if pname not in neg_pins:
                            neg_pins.append(pname)
                neg_low = {p.lower() for p in neg_pins}
                is_neg = ("operand" in neg_low) or ("in" in neg_low)
                el_dict: dict[str, Any] = {
                    "uid": uid,
                    "kind": "Part",
                    "name": part_name,
                    "instance": None,
                    "pins": {},
                    "pin_types": {},
                    "negated": is_neg,
                    "negated_pins": neg_pins,
                }
                elements.append(el_dict)
                elem_by_uid[uid] = el_dict
                continue

            if tag == "Call":
                call_info = next((c for c in child if _local_tag(c.tag) == "CallInfo"), None)
                call_name = str(call_info.attrib.get("Name") or "Call") if call_info is not None else "Call"
                instance = _extract_call_instance(call_info) if call_info is not None else None
                neg_pins = []
                for sub in child:
                    if _local_tag(sub.tag) in ("Neg", "Negated"):
                        pname = str(sub.attrib.get("Name") or "")
                        if pname and pname not in neg_pins:
                            neg_pins.append(pname)
                el_dict = {
                    "uid": uid,
                    "kind": "Call",
                    "name": call_name,
                    "instance": instance,
                    "pins": {},
                    "pin_types": {},
                    "negated": False,
                    "negated_pins": neg_pins,
                }
                elements.append(el_dict)
                elem_by_uid[uid] = el_dict

    wires: list[dict[str, Any]] = []
    if wires_el is not None:
        for w_el in wires_el:
            if _local_tag(w_el.tag) != "Wire":
                continue
            w_uid = str(w_el.attrib.get("UId") or "")
            has_powerrail = False
            ident_uids: list[str] = []
            name_cons: list[tuple[str, str]] = []
            connections: list[dict[str, Any]] = []

            for conn in w_el:
                ctag = _local_tag(conn.tag)
                if ctag == "Powerrail":
                    has_powerrail = True
                    connections.append({"kind": "Powerrail"})
                elif ctag == "IdentCon":
                    aid = str(conn.attrib.get("UId") or "")
                    ident_uids.append(aid)
                    det = access_by_uid.get(aid)
                    connections.append(
                        {
                            "kind": "OCon",
                            "uid": aid,
                            "symbol": det["symbol"] if det else "",
                            "data_type": det["data_type"] if det else "",
                            "is_literal": det["is_literal"] if det else False,
                        }
                    )
                elif ctag == "NameCon":
                    target_uid = str(conn.attrib.get("UId") or "")
                    pin_name = str(conn.attrib.get("Name") or "")
                    name_cons.append((target_uid, pin_name))
                    connections.append(
                        {
                            "kind": "PCon",
                            "uid": target_uid,
                            "pin": pin_name,
                            "negated": False,
                        }
                    )

            powerrail_links: list[dict[str, Any]] = []
            pcon_links: list[dict[str, Any]] = []
            ocon_links: list[dict[str, Any]] = []

            if has_powerrail:
                for dst_u, dst_p in name_cons:
                    powerrail_links.append({"to_uid": dst_u, "to_pin": dst_p, "negated": False})
            elif ident_uids:
                for aid in ident_uids:
                    det = access_by_uid.get(aid)
                    sym = det["symbol"] if det else ""
                    dt = det["data_type"] if det else ""
                    is_lit = det["is_literal"] if det else False
                    for dst_u, dst_p in name_cons:
                        ocon_links.append(
                            {
                                "ocon_uid": aid,
                                "symbol": sym,
                                "data_type": dt,
                                "is_literal": is_lit,
                                "to_uid": dst_u,
                                "to_pin": dst_p,
                                "negated": False,
                            }
                        )
                        target_el = elem_by_uid.get(dst_u)
                        if target_el is not None and dst_p:
                            target_el["pins"][dst_p] = sym
                            if dt:
                                target_el["pin_types"][dst_p] = dt
            elif len(name_cons) >= 2:
                src_u, src_p = name_cons[0]
                for dst_u, dst_p in name_cons[1:]:
                    pcon_links.append(
                        {
                            "from_uid": src_u,
                            "from_pin": src_p,
                            "to_uid": dst_u,
                            "to_pin": dst_p,
                            "negated": False,
                        }
                    )

            wires.append(
                {
                    "uid": w_uid,
                    "powerrail": has_powerrail,
                    "negated": False,
                    "connections": connections,
                    "powerrail_links": powerrail_links,
                    "pcon_links": pcon_links,
                    "ocon_links": ocon_links,
                }
            )

    raw_xml = ET.tostring(flg_el, encoding="unicode")
    lang_attr = str(flg_el.attrib.get("Lang") or "LAD").strip() or "LAD"
    nw_entry: dict[str, Any] = {
        "index": nw_index,
        "nid": nid,
        "source": f"SimaticML:{block_name}",
        "block_name": block_name,
        "language": lang_attr,
        "elements": elements,
        "wires": wires,
        "operands": operands,
        "operand_details": operand_details,
        "raw_xml": raw_xml,
    }
    el_names = {str(el.get("name") or "").strip().lower() for el in elements}
    if "trcoil" in el_names:
        nw_entry["is_graph_transition"] = True
    if el_names & {"trcoil", "svcoil", "ilcoil"}:
        nw_entry["is_graph_internal"] = True
    return nw_entry


def _parse_simaticml_scl(st_el: ET.Element) -> tuple[str, list[str], list[str]]:
    chunks: list[str] = []
    symbols: list[str] = []
    seen_syms: set[str] = set()
    calls: list[str] = []
    seen_calls: set[str] = set()

    def walk(node: ET.Element) -> None:
        tag = _local_tag(node.tag)

        if tag == "Token":
            chunks.append(node.attrib.get("Text", ""))
            return
        if tag == "Blank":
            chunks.append(" " * _safe_int(node.attrib.get("Num"), 1))
            return
        if tag == "NewLine":
            chunks.append("\n" * _safe_int(node.attrib.get("Num"), 1))
            return
        if tag == "LineComment":
            text_el = next((c for c in node if _local_tag(c.tag) == "Text"), None)
            txt = text_el.text if (text_el is not None and text_el.text is not None) else ""
            chunks.append("//" + txt)
            return
        if tag == "Comment":
            txt = ""
            for sub in node.iter():
                if _local_tag(sub.tag) in ("MultiLanguageText", "Text") and sub.text:
                    txt = sub.text
                    break
            chunks.append("(*" + txt + "*)")
            return
        if tag == "Access":
            sym, _, is_lit = _extract_access_info(node)
            if sym:
                chunks.append(sym)
                if not is_lit:
                    _add_unique(symbols, seen_syms, sym)
            return
        if tag == "Parameter":
            pname = node.attrib.get("Name", "")
            if pname:
                chunks.append(pname)
                _add_unique(symbols, seen_syms, pname)
            for ch in node:
                walk(ch)
            return
        if tag == "Call":
            call_info = next((c for c in node if _local_tag(c.tag) == "CallInfo"), None)
            if call_info is not None:
                cname = call_info.attrib.get("Name", "")
                if cname:
                    _add_unique(calls, seen_calls, cname)
                    if not any(_local_tag(c.tag) == "Token" for c in node):
                        chunks.append(cname)
            for ch in node:
                walk(ch)
            return

        for ch in node:
            walk(ch)

    walk(st_el)
    return "".join(chunks), symbols, calls


def _extract_block_name(block_el: ET.Element, fallback: str) -> str:
    attr_list = next((c for c in block_el if _local_tag(c.tag) == "AttributeList"), None)
    if attr_list is not None:
        name_el = next((c for c in attr_list if _local_tag(c.tag) == "Name"), None)
        if name_el is not None and name_el.text and name_el.text.strip():
            return name_el.text.strip()
    return fallback


def _extract_eng_version(root: ET.Element) -> str | None:
    for el in root.iter():
        if _local_tag(el.tag) == "Engineering" and el.attrib.get("version"):
            return str(el.attrib["version"]).strip()
    return None


def load_simaticml_project(path: Path) -> dict[str, Any]:
    """
    Load a single SimaticML `.xml` file or a directory of `.xml` block exports
    into the normalized `open-zap` project dict schema.
    """
    if path.is_dir():
        xml_files = [p for p in sorted(path.rglob("*.xml")) if is_simaticml_xml(p)]
        if not xml_files:
            raise FileNotFoundError(f"No SimaticML .xml files found inside directory: {path}")
        project_name = path.name
    elif is_simaticml_xml(path):
        xml_files = [path]
        project_name = path.stem
    else:
        raise ValueError(f"Not a valid SimaticML .xml file or directory: {path}")

    networks: list[dict[str, Any]] = []
    scl_blocks: list[dict[str, Any]] = []
    graph_blocks: list[dict[str, Any]] = []
    total_bytes = 0
    total_refs = 0
    eng_version: str | None = None

    from .graph import parse_graph_structure_xml, parse_simaticml_graph

    for xf in xml_files:
        total_bytes += xf.stat().st_size
        root = parse_xml_safe(xf.read_bytes())
        if eng_version is None:
            eng_version = _extract_eng_version(root)

        block_els = [el for el in root.iter() if _local_tag(el.tag) in _BLOCK_TAGS]
        if not block_els:
            block_els = [root]

        for block_el in block_els:
            block_name = _extract_block_name(block_el, xf.stem)
            unit_num = 0
            found_graph_in_block = False
            for cu in block_el.iter():
                if _local_tag(cu.tag) != "SW.Blocks.CompileUnit":
                    continue
                unit_num += 1
                cu_id = str(cu.attrib.get("ID") or f"{block_name}_{unit_num}")
                for ns in cu.iter():
                    if _local_tag(ns.tag) != "NetworkSource":
                        continue
                    for src_child in ns:
                        stag = _local_tag(src_child.tag)
                        if stag == "FlgNet":
                            nw_idx = len(networks) + 1
                            nw = _parse_simaticml_flgnet(src_child, nw_idx, block_name, cu_id)
                            total_refs += len(nw["operand_details"])
                            networks.append(nw)
                        elif stag == "StructuredText":
                            code, syms, calls = _parse_simaticml_scl(src_child)
                            if code.strip():
                                scl_idx = len(scl_blocks) + 1
                                scl_blocks.append(
                                    {
                                        "index": scl_idx,
                                        "name": block_name,
                                        "inferred_name": block_name,
                                        "source": f"SimaticML:{xf.name}",
                                        "version": eng_version or "SimaticML",
                                        "line_count": len(code.splitlines()),
                                        "code": code,
                                        "symbols": syms,
                                        "calls": calls,
                                    }
                                )
                        elif stag == "Graph":
                            seq = parse_simaticml_graph(
                                src_child,
                                block_name=block_name,
                                source=f"SimaticML:{xf.name}",
                            )
                            if seq is not None:
                                graph_blocks.append(seq.to_dict())
                                found_graph_in_block = True
                        elif stag == "GraphStructure":
                            seq = parse_graph_structure_xml(
                                ET.tostring(src_child, encoding="unicode"),
                                source=f"SimaticML:{xf.name}",
                                name=block_name,
                                block_id=block_name,
                            )
                            if seq is not None:
                                graph_blocks.append(seq.to_dict())
                                found_graph_in_block = True

            if not found_graph_in_block:
                prog_lang = next(
                    (
                        el.text.strip().upper()
                        for el in block_el.iter()
                        if _local_tag(el.tag) == "ProgrammingLanguage" and el.text
                    ),
                    "",
                )
                if prog_lang == "GRAPH":
                    g_el = next((el for el in block_el.iter() if _local_tag(el.tag) == "Graph"), None)
                    if g_el is not None:
                        seq = parse_simaticml_graph(
                            g_el,
                            block_name=block_name,
                            source=f"SimaticML:{xf.name}",
                        )
                        if seq is not None:
                            graph_blocks.append(seq.to_dict())

    return {
        "project_name": project_name,
        "source": str(path),
        "out_slug": _safe_slug(project_name),
        "metadata": {
            "ap_file": None,
            "tia_version": eng_version or "SimaticML",
            "products": [],
        },
        "plf_stats": {
            "plf_bytes": total_bytes,
            "zlib_chunks": 0,
            "chained_blobs": 0,
            "ident_xml_parts": 0,
            "unique_rids": 0,
            "resolved_refs": total_refs,
            "total_refs": total_refs,
            "resolution_pct": 100.0,
        },
        "hardware_mlfbs": [],
        "devices": [],
        "technology_objects": {"types": [], "instances": []},
        "hmi_inventory": {"has_hmi_runtime_file": False, "screens": [], "widgets": []},
        "tag_addresses": [],
        "networks": networks,
        "scl_blocks": scl_blocks,
        "graph_blocks": graph_blocks,
    }
