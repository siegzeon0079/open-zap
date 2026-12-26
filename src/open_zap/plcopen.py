"""
plcopen.py — Zero-dependency PLCopen TC6 XML 2.01 (IEC 61131-10) exporter
for extracted open-zap LAD networks.
"""

from __future__ import annotations

import datetime as _dt
import re
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from typing import Any

from . import __version__
from .svg_renderer import is_fbd_network, is_graph_internal_network

TC6_NS = "http://www.plcopen.org/xml/tc6_0201"
XHTML_NS = "http://www.w3.org/1999/xhtml"
ET.register_namespace("xhtml", XHTML_NS)

# Standard IEC 61131-3 elementary types supported directly as <type><TYPE/></type>.
_ELEMENTARY_TYPES: dict[str, str] = {
    "BOOL": "BOOL",
    "BYTE": "BYTE",
    "WORD": "WORD",
    "DWORD": "DWORD",
    "LWORD": "LWORD",
    "SINT": "SINT",
    "INT": "INT",
    "DINT": "DINT",
    "LINT": "LINT",
    "USINT": "USINT",
    "UINT": "UINT",
    "UDINT": "UDINT",
    "ULINT": "ULINT",
    "REAL": "REAL",
    "LREAL": "LREAL",
    "TIME": "TIME",
    "DATE": "DATE",
    "DT": "DT",
    "DATE_AND_TIME": "DT",
    "TOD": "TOD",
    "TIME_OF_DAY": "TOD",
    "STRING": "STRING",
    "WSTRING": "WSTRING",
}

_CONTACT_NAMES = {"contact", "pcontact", "ncontact", "nc_contact", "nocontact", "nccontact"}
_COIL_NAMES = {"coil", "scoil", "rcoil", "setcoil", "resetcoil", "ncoil", "pcoil"}
_POWER_PINS = {"en", "in", "power", "pre", "req"}
_OUTPUT_PIN_HINTS = {
    "out",
    "eno",
    "q",
    "q1",
    "done",
    "busy",
    "active",
    "error",
    "status",
    "errorid",
    "commandaborted",
    "output",
    "ret_val",
    "retval",
}

_LITERAL_RE = re.compile(
    r"^(?:TRUE|FALSE|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|T#[^ ]+|TIME#[^ ]+|'.*'|\"[^\"]*\"|16#[0-9A-Fa-f_]+|2#[01_]+|8#[0-7_]+)$",
    re.I,
)
_BLOCK_TABLE_ADDR_RE = re.compile(r"^(?:OB|FB|FC|DB|SFC|SFB|UDT|VAT)\s*\d+$", re.IGNORECASE)
_IEC_ADDR_RE = re.compile(r"^%[IQM][XBWDL]?\d+(?:\.\d+)?$", re.IGNORECASE)
_S7_BIT_ADDR_RE = re.compile(r"^([IQM])\s*(\d+\.\d+)$", re.IGNORECASE)
_S7_MULTI_ADDR_RE = re.compile(r"^([IQM])([BWD])\s*(\d+)$", re.IGNORECASE)
_S7_PERIPH_ADDR_RE = re.compile(r"^P([IQ])([BWD])\s*(\d+)$", re.IGNORECASE)


def _tag(name: str) -> str:
    return f"{{{TC6_NS}}}{name}"


def _append_doc(parent: ET.Element, text: str) -> None:
    doc_el = ET.SubElement(parent, _tag("documentation"))
    p_el = ET.SubElement(doc_el, f"{{{XHTML_NS}}}p")
    p_el.text = text


def _is_block_table_address(raw_addr: str) -> bool:
    return bool(_BLOCK_TABLE_ADDR_RE.match((raw_addr or "").strip()))


def _normalize_iec_address(raw_addr: str) -> str | None:
    cleaned = (raw_addr or "").strip()
    if not cleaned or _is_block_table_address(cleaned):
        return None
    compact = re.sub(r"\s+", "", cleaned)
    if _IEC_ADDR_RE.match(compact):
        return compact.upper()
    m = _S7_PERIPH_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}"
    m = _S7_MULTI_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}"
    m = _S7_BIT_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}X{m.group(2)}"
    return None


def _sanitize_iec_identifier(raw_name: str, fallback: str = "POU") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (raw_name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        return f"{fallback}_{cleaned}"
    return cleaned


def _unique_name(base: str, used: set[str]) -> str:
    name = base
    suffix = 2
    while name in used:
        name = f"{base}_{suffix}"
        suffix += 1
    used.add(name)
    return name


def _is_literal_symbol(symbol: str, explicit_flag: bool = False) -> bool:
    if explicit_flag:
        return True
    s = symbol.strip()
    if not s or s.startswith("<") or s.startswith("Ref#"):
        return False
    return bool(_LITERAL_RE.match(s))


def _is_external_operand(symbol: str, scope: str, watch_names: set[str]) -> bool:
    if symbol in watch_names:
        return True
    if symbol.startswith("%"):
        return True
    sc = (scope or "").lower()
    if "global" in sc or "extern" in sc:
        return True
    # Dotted DB/struct references (e.g., "DB_Axis.Enable") are treated as external.
    if "." in symbol and not _is_literal_symbol(symbol):
        return True
    return False


def _append_type(parent: ET.Element, data_type: str, default_type: str = "BOOL") -> None:
    type_el = ET.SubElement(parent, _tag("type"))
    cleaned = (data_type or "").strip()
    if not cleaned:
        ET.SubElement(type_el, _tag(default_type))
        return
    upper = cleaned.upper()
    if upper in _ELEMENTARY_TYPES:
        ET.SubElement(type_el, _tag(_ELEMENTARY_TYPES[upper]))
    else:
        ET.SubElement(type_el, _tag("derived"), {"name": cleaned})


def _append_position(parent: ET.Element, x: int, y: int) -> None:
    ET.SubElement(parent, _tag("position"), {"x": str(int(x)), "y": str(int(y))})


def _append_connection_point_in(
    parent: ET.Element,
    connections: list[tuple[str, str | None]],
) -> ET.Element:
    cpi = ET.SubElement(parent, _tag("connectionPointIn"))
    for ref_id, formal_param in connections:
        attrs = {"refLocalId": str(ref_id)}
        if formal_param:
            attrs["formalParameter"] = formal_param
        ET.SubElement(cpi, _tag("connection"), attrs)
    return cpi


def _classify_element(el: dict[str, Any]) -> str:
    """Return 'contact', 'coil', or 'block' for an extracted network element."""
    kind = el.get("kind", "Part")
    name = (el.get("name") or "").strip().lower()
    if kind == "Call":
        return "block"
    if name in _CONTACT_NAMES:
        return "contact"
    if name in _COIL_NAMES:
        return "coil"
    return "block"


def _contact_attrs(el: dict[str, Any]) -> dict[str, str]:
    name = (el.get("name") or "").strip().lower()
    neg_pins = {p.strip().lower() for p in (el.get("negated_pins") or [])}
    negated = bool(el.get("negated")) or ("operand" in neg_pins) or ("in" in neg_pins)
    if name == "nccontact" or name == "nc_contact":
        negated = True
    attrs: dict[str, str] = {"negated": "true" if negated else "false"}
    if name == "pcontact":
        attrs["edge"] = "rising"
    elif name == "ncontact":
        attrs["edge"] = "falling"
    return attrs


def _coil_attrs(el: dict[str, Any]) -> dict[str, str]:
    name = (el.get("name") or "").strip().lower()
    neg_pins = {p.strip().lower() for p in (el.get("negated_pins") or [])}
    negated = bool(el.get("negated")) or ("operand" in neg_pins) or ("in" in neg_pins)
    attrs: dict[str, str] = {"negated": "true" if negated else "false"}
    if name in ("scoil", "setcoil"):
        attrs["storage"] = "set"
    elif name in ("rcoil", "resetcoil"):
        attrs["storage"] = "reset"
    return attrs


def _primary_operand(el: dict[str, Any]) -> str:
    pins: dict[str, str] = el.get("pins") or {}
    for key in ("operand", "in", "bit", "Operand"):
        if key in pins and pins[key]:
            return pins[key]
    for val in pins.values():
        if val:
            return val
    return ""


def _guess_block_output_pins(el: dict[str, Any], pcon_out_pins: set[str]) -> list[str]:
    out_pins: list[str] = []
    seen: set[str] = set()
    for p in pcon_out_pins:
        if p and p not in seen:
            out_pins.append(p)
            seen.add(p)
    for p in (el.get("pins") or {}):
        if p.lower() in _OUTPUT_PIN_HINTS and p not in seen:
            out_pins.append(p)
            seen.add(p)
    if not out_pins and el.get("kind") == "Call":
        out_pins.append("ENO")
    return out_pins


def _compute_columns(
    elements: list[dict[str, Any]],
    powerrail_uids: set[str],
    pcon_links: list[dict[str, Any]],
) -> dict[str, int]:
    """Compute deterministic left-to-right column index for each element in a network."""
    uids = [str(el["uid"]) for el in elements]
    uid_set = set(uids)
    adj: dict[str, list[str]] = {u: [] for u in uids}
    indeg: dict[str, int] = {u: 0 for u in uids}

    for link in pcon_links:
        src = str(link.get("from_uid", ""))
        dst = str(link.get("to_uid", ""))
        if src in uid_set and dst in uid_set and src != dst:
            adj[src].append(dst)
            indeg[dst] += 1

    col: dict[str, int] = {}
    queue: deque[str] = deque()
    for u in uids:
        if u in powerrail_uids or indeg[u] == 0:
            col[u] = 1
            queue.append(u)

    visited_order: list[str] = []
    while queue:
        u = queue.popleft()
        visited_order.append(u)
        for v in adj[u]:
            cand = col[u] + 1
            if v not in col or cand > col[v]:
                col[v] = cand
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    # Handle cycles or disconnected nodes deterministically.
    next_col = max(col.values(), default=0)
    for u in uids:
        if u not in col:
            col[u] = max(1, next_col)
    return col


def _collect_variables(
    data: dict[str, Any],
) -> tuple[dict[str, str], dict[str, str]]:
    """
    Collect (local_vars, external_vars) mapping variable name -> IEC type name
    from resolved network operands, pin types, FB instances, and watch tables.
    """
    watch_names = {t["name"] for t in data.get("tag_addresses", []) if t.get("name")}
    local_vars: dict[str, str] = {}
    external_vars: dict[str, str] = {}

    def record(name: str, dtype: str, scope: str = "", is_literal: bool = False, default_type: str = "BOOL") -> None:
        sym = (name or "").strip()
        if not sym or sym.startswith("<") or sym.startswith("Ref#") or sym.startswith("Inst#"):
            return
        if _is_literal_symbol(sym, is_literal):
            return
        resolved_type = (dtype or "").strip() or default_type
        if _is_external_operand(sym, scope, watch_names):
            if sym not in external_vars or (external_vars[sym] == "BOOL" and resolved_type != "BOOL"):
                external_vars[sym] = resolved_type
        else:
            if sym not in local_vars or (local_vars[sym] == "BOOL" and resolved_type != "BOOL"):
                local_vars[sym] = resolved_type

    for nw in data.get("networks", []):
        for od in nw.get("operand_details", []):
            record(
                od.get("symbol", ""),
                od.get("data_type", ""),
                scope=od.get("scope", ""),
                is_literal=bool(od.get("is_literal")),
                default_type="BOOL",
            )
        for el in nw.get("elements", []):
            kind = _classify_element(el)
            inst = el.get("instance")
            if inst and not str(inst).startswith("Inst#"):
                call_type = el.get("name") or "FB"
                if inst not in local_vars:
                    local_vars[inst] = call_type
            pin_types: dict[str, str] = el.get("pin_types") or {}
            for pin_name, sym in (el.get("pins") or {}).items():
                dtype = pin_types.get(pin_name, "")
                default_t = "BOOL" if kind in ("contact", "coil") else "ANY"
                if default_t == "ANY" and not dtype:
                    dtype = "BOOL"
                record(sym, dtype, default_type="BOOL")

    # Include watch-table tags in externalVars if not already declared.
    for tag in data.get("tag_addresses", []):
        tname = (tag.get("name") or "").strip()
        if tname and tname not in external_vars and tname not in local_vars:
            external_vars[tname] = "BOOL"

    return local_vars, external_vars


def build_plcopen_tree(
    data: dict[str, Any],
    *,
    product_version: str | None = None,
    pou_name: str = "Extracted_LAD",
    creation_datetime: str | None = None,
) -> ET.ElementTree:
    """Build an ElementTree representing a PLCopen TC6 XML 2.01 project."""
    ET.register_namespace("", TC6_NS)

    project_name = data.get("project_name") or "open_zap_project"
    ts = creation_datetime or _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
    resolved_version = __version__ if product_version is None else product_version

    root = ET.Element(_tag("project"))

    ET.SubElement(
        root,
        _tag("fileHeader"),
        {
            "companyName": "open-zap",
            "productName": "open-zap",
            "productVersion": resolved_version,
            "creationDateTime": ts,
        },
    )

    content_header = ET.SubElement(root, _tag("contentHeader"), {"name": project_name})
    coord_info = ET.SubElement(content_header, _tag("coordinateInfo"))
    for lang in ("fbd", "ld", "sfc"):
        lang_el = ET.SubElement(coord_info, _tag(lang))
        ET.SubElement(lang_el, _tag("scaling"), {"x": "1", "y": "1"})

    types_el = ET.SubElement(root, _tag("types"))
    ET.SubElement(types_el, _tag("dataTypes"))
    pous_el = ET.SubElement(types_el, _tag("pous"))

    used_pou_names: set[str] = set()
    exported_pous: list[tuple[str, str]] = []  # (pou_type, pou_name)

    raw_lad_name = pou_name
    safe_lad_name = _unique_name(_sanitize_iec_identifier(raw_lad_name, fallback="Extracted_LAD"), used_pou_names)
    exported_pous.append(("program", safe_lad_name))
    pou_el = ET.SubElement(pous_el, _tag("pou"), {"name": safe_lad_name, "pouType": "program"})

    # Interface variables
    iface_el = ET.SubElement(pou_el, _tag("interface"))
    local_vars, external_vars = _collect_variables(data)
    if local_vars:
        lv_el = ET.SubElement(iface_el, _tag("localVars"))
        for vname, vtype in sorted(local_vars.items()):
            var_el = ET.SubElement(lv_el, _tag("variable"), {"name": vname})
            _append_type(var_el, vtype)
    if external_vars:
        ev_el = ET.SubElement(iface_el, _tag("externalVars"))
        for vname, vtype in sorted(external_vars.items()):
            var_el = ET.SubElement(ev_el, _tag("variable"), {"name": vname})
            _append_type(var_el, vtype)

    # Body -> LD
    body_el = ET.SubElement(pou_el, _tag("body"))
    ld_el = ET.SubElement(body_el, _tag("LD"))

    next_local_id = 1

    def alloc_id() -> str:
        nonlocal next_local_id
        val = str(next_local_id)
        next_local_id += 1
        return val

    dx = 160
    dy_pin = 40
    y_cursor = 60

    for nw in data.get("networks", []):
        elements: list[dict[str, Any]] = nw.get("elements") or []
        wires: list[dict[str, Any]] = nw.get("wires") or []

        if not elements:
            continue

        # Aggregate wire links
        powerrail_uids: set[str] = set()
        pcon_links: list[dict[str, Any]] = []
        pcon_incoming: dict[str, list[tuple[str, str, str, bool]]] = {}
        pcon_outgoing_pins: dict[str, set[str]] = {}

        for w in wires:
            for pr in w.get("powerrail_links", []):
                to_uid = str(pr.get("to_uid", ""))
                if to_uid:
                    powerrail_uids.add(to_uid)
            for link in w.get("pcon_links", []):
                pcon_links.append(link)
                src_uid = str(link.get("from_uid", ""))
                src_pin = str(link.get("from_pin") or "out")
                dst_uid = str(link.get("to_uid", ""))
                dst_pin = str(link.get("to_pin") or "in")
                neg = bool(link.get("negated"))
                pcon_incoming.setdefault(dst_uid, []).append((src_uid, src_pin, dst_pin, neg))
                pcon_outgoing_pins.setdefault(src_uid, set()).add(src_pin)

        # If no explicit powerrail wire was recorded, connect root elements to left rail.
        if not powerrail_uids:
            has_in = set(pcon_incoming.keys())
            for el in elements:
                uid = str(el["uid"])
                if uid not in has_in:
                    powerrail_uids.add(uid)

        col_map = _compute_columns(elements, powerrail_uids, pcon_links)
        max_col = max(col_map.values(), default=1)

        # Assign localIds up front so forward/cross links resolve cleanly.
        uid_to_local_id: dict[str, str] = {}
        left_rail_id = alloc_id()
        for el in elements:
            uid_to_local_id[str(el["uid"])] = alloc_id()

        # Assign deterministic row positions within each column.
        col_row_counter: dict[int, int] = {}
        elem_pos: dict[str, tuple[int, int]] = {}
        elem_height_rows = 1
        for el in elements:
            uid = str(el["uid"])
            c = col_map.get(uid, 1)
            r = col_row_counter.get(c, 0)
            col_row_counter[c] = r + 1
            x = c * dx
            y = y_cursor + r * 80
            elem_pos[uid] = (x, y)
            pin_count = len(el.get("pins") or {})
            if _classify_element(el) == "block" and pin_count > 1:
                elem_height_rows = max(elem_height_rows, pin_count)
                col_row_counter[c] = r + max(1, (pin_count + 1) // 2)

        # Left power rail
        lpr = ET.SubElement(ld_el, _tag("leftPowerRail"), {"localId": left_rail_id})
        _append_position(lpr, 0, y_cursor)
        ET.SubElement(lpr, _tag("connectionPointOut"))

        coil_local_ids: list[str] = []
        has_outgoing_uid = set(pcon_outgoing_pins.keys())

        for el in elements:
            uid = str(el["uid"])
            lid = uid_to_local_id[uid]
            kind = _classify_element(el)
            x, y = elem_pos[uid]

            # Build power/data incoming connection list
            incoming_all = pcon_incoming.get(uid, [])
            incoming_power: list[tuple[str, str | None]] = []
            if uid in powerrail_uids:
                incoming_power.append((left_rail_id, None))
            for src_uid, src_pin, dst_pin, _neg in incoming_all:
                if src_uid in uid_to_local_id and (kind != "block" or dst_pin.lower() in _POWER_PINS):
                    fp = src_pin if src_pin and src_pin.lower() not in ("out",) else None
                    incoming_power.append((uid_to_local_id[src_uid], fp))

            if kind == "contact":
                attrs = {"localId": lid, **_contact_attrs(el)}
                c_el = ET.SubElement(ld_el, _tag("contact"), attrs)
                _append_position(c_el, x, y)
                _append_connection_point_in(c_el, incoming_power)
                ET.SubElement(c_el, _tag("connectionPointOut"))
                var_el = ET.SubElement(c_el, _tag("variable"))
                var_el.text = _primary_operand(el)

            elif kind == "coil":
                attrs = {"localId": lid, **_coil_attrs(el)}
                c_el = ET.SubElement(ld_el, _tag("coil"), attrs)
                _append_position(c_el, x, y)
                _append_connection_point_in(c_el, incoming_power)
                ET.SubElement(c_el, _tag("connectionPointOut"))
                var_el = ET.SubElement(c_el, _tag("variable"))
                var_el.text = _primary_operand(el)
                coil_local_ids.append(lid)

            else:
                type_name = el.get("name") or "Block"
                blk_attrs = {"localId": lid, "typeName": type_name}
                if el.get("instance"):
                    blk_attrs["instanceName"] = str(el["instance"])
                blk_el = ET.SubElement(ld_el, _tag("block"), blk_attrs)
                _append_position(blk_el, x, y)

                pins: dict[str, str] = el.get("pins") or {}
                out_pins = _guess_block_output_pins(el, pcon_outgoing_pins.get(uid, set()))
                out_pin_set = set(out_pins)

                # Create <inVariable> nodes for operand-bound input pins
                in_pin_conns: dict[str, list[tuple[str, str | None]]] = {}
                for src_uid, src_pin, dst_pin, _neg in incoming_all:
                    if src_uid in uid_to_local_id:
                        fp = src_pin if src_pin and src_pin.lower() not in ("out",) else None
                        in_pin_conns.setdefault(dst_pin, []).append((uid_to_local_id[src_uid], fp))

                if uid in powerrail_uids and "EN" not in in_pin_conns and "en" not in {k.lower() for k in in_pin_conns}:
                    in_pin_conns.setdefault("EN", []).append((left_rail_id, None))

                in_var_idx = 0
                for pin_name, sym in pins.items():
                    if pin_name in out_pin_set:
                        continue
                    iv_id = alloc_id()
                    iv_el = ET.SubElement(ld_el, _tag("inVariable"), {"localId": iv_id, "negated": "false"})
                    _append_position(iv_el, max(20, x - 90), y + in_var_idx * dy_pin)
                    ET.SubElement(iv_el, _tag("connectionPointOut"))
                    expr_el = ET.SubElement(iv_el, _tag("expression"))
                    expr_el.text = sym
                    in_pin_conns.setdefault(pin_name, []).append((iv_id, None))
                    in_var_idx += 1

                # <inputVariables>
                if in_pin_conns:
                    ivars_el = ET.SubElement(blk_el, _tag("inputVariables"))
                    for pin_name, conns in in_pin_conns.items():
                        v_el = ET.SubElement(ivars_el, _tag("variable"), {"formalParameter": pin_name})
                        _append_connection_point_in(v_el, conns)

                # <outputVariables> + <outVariable> nodes for operand-bound output pins
                if out_pins:
                    ovars_el = ET.SubElement(blk_el, _tag("outputVariables"))
                    out_var_idx = 0
                    for pin_name in out_pins:
                        v_el = ET.SubElement(ovars_el, _tag("variable"), {"formalParameter": pin_name})
                        ET.SubElement(v_el, _tag("connectionPointOut"))
                        sym = pins.get(pin_name)
                        if sym:
                            ov_id = alloc_id()
                            ov_el = ET.SubElement(ld_el, _tag("outVariable"), {"localId": ov_id, "negated": "false"})
                            _append_position(ov_el, x + 120, y + out_var_idx * dy_pin)
                            _append_connection_point_in(ov_el, [(lid, pin_name)])
                            expr_el = ET.SubElement(ov_el, _tag("expression"))
                            expr_el.text = sym
                            out_var_idx += 1

                if uid not in has_outgoing_uid:
                    coil_local_ids.append(lid)

        # Right power rail connected to terminal coils/elements
        right_rail_id = alloc_id()
        rpr = ET.SubElement(ld_el, _tag("rightPowerRail"), {"localId": right_rail_id})
        _append_position(rpr, (max_col + 1) * dx, y_cursor)
        right_conns = [(lid, None) for lid in coil_local_ids]
        if right_conns:
            _append_connection_point_in(rpr, right_conns)
        else:
            ET.SubElement(rpr, _tag("connectionPointIn"))

        max_rows = max(col_row_counter.values(), default=1)
        y_cursor += max(120, max(max_rows, elem_height_rows) * 60 + 60)

    if raw_lad_name and raw_lad_name != safe_lad_name:
        _append_doc(pou_el, raw_lad_name)

    # Emit one PLCopen ST POU per extracted SCL block alongside the LAD POU.
    for i, blk in enumerate(data.get("scl_blocks") or [], start=1):
        raw_scl_name = str(blk.get("name") or blk.get("inferred_name") or f"SCL_Block_{i:02d}")
        scl_name = _unique_name(
            _sanitize_iec_identifier(raw_scl_name, fallback=f"SCL_Block_{i:02d}"),
            used_pou_names,
        )
        exported_pous.append(("program", scl_name))
        scl_pou = ET.SubElement(pous_el, _tag("pou"), {"name": scl_name, "pouType": "program"})
        ET.SubElement(scl_pou, _tag("interface"))
        scl_body = ET.SubElement(scl_pou, _tag("body"))
        st_el = ET.SubElement(scl_body, _tag("ST"))
        p_el = ET.SubElement(st_el, f"{{{XHTML_NS}}}p")
        p_el.text = str(blk.get("code") or "")
        if raw_scl_name and raw_scl_name != scl_name:
            _append_doc(scl_pou, raw_scl_name)

    # Emit one PLCopen SFC functionBlock POU per decoded TIA Portal GRAPH block.
    for i, gblk in enumerate(data.get("graph_blocks") or [], start=1):
        g_name = _emit_sfc_pou(pous_el, gblk, index=i, used_pou_names=used_pou_names)
        exported_pous.append(("functionBlock", g_name))

    # Emit one PLCopen FBD program POU per non-empty FBD / FBD_CLASSIC network.
    for nw in data.get("networks") or []:
        if (nw.get("elements") or []) and not is_graph_internal_network(nw) and is_fbd_network(nw):
            fbd_name = _emit_fbd_pou(pous_el, nw, used_pou_names=used_pou_names)
            exported_pous.append(("program", fbd_name))

    entry_pou: str | None = None
    for _ptype, pname in exported_pous:
        if pname.lower() in ("ob1", "main"):
            entry_pou = pname
            break
    if entry_pou is None:
        for ptype, pname in exported_pous:
            if ptype == "program":
                entry_pou = pname
                break
    if entry_pou is None and exported_pous:
        entry_pou = exported_pous[0][1]

    instances_el = ET.SubElement(root, _tag("instances"))
    configs_el = ET.SubElement(instances_el, _tag("configurations"))
    config_el = ET.SubElement(configs_el, _tag("configuration"), {"name": "Config0"})
    resource_el = ET.SubElement(config_el, _tag("resource"), {"name": "Res0"})
    task_el = ET.SubElement(
        resource_el,
        _tag("task"),
        {"name": "MainTask", "priority": "0", "interval": "T#20ms"},
    )
    if entry_pou is not None:
        ET.SubElement(task_el, _tag("pouInstance"), {"name": "Inst0", "typeName": entry_pou})

    tag_addresses = data.get("tag_addresses") or []
    global_entries: list[tuple[dict[str, str], str, list[str]]] = []
    used_global_names: set[str] = set()
    for tag in tag_addresses:
        raw_tname = str(tag.get("name") or "").strip()
        raw_addr = str(tag.get("address") or "").strip()
        if raw_addr and _is_block_table_address(raw_addr):
            continue
        if not raw_tname and not raw_addr:
            continue
        safe_name = _unique_name(
            _sanitize_iec_identifier(raw_tname or raw_addr, fallback="VAR"),
            used_global_names,
        )
        attrs: dict[str, str] = {"name": safe_name}
        if raw_addr:
            norm_addr = _normalize_iec_address(raw_addr)
            if norm_addr is not None:
                attrs["address"] = norm_addr
        docs: list[str] = []
        if raw_tname and raw_tname != safe_name:
            docs.append(raw_tname)
        comment = str(tag.get("comment") or "").strip()
        if comment:
            docs.append(comment)
        global_entries.append((attrs, str(tag.get("data_type") or "BOOL"), docs))

    if global_entries:
        global_vars_el = ET.SubElement(config_el, _tag("globalVars"))
        for attrs, dtype, docs in global_entries:
            var_el = ET.SubElement(global_vars_el, _tag("variable"), attrs)
            _append_type(var_el, dtype)
            if docs:
                _append_doc(var_el, " — ".join(docs))

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    return tree


_BRANCH_TYPE_TAGS: dict[str, str] = {
    "AltBegin": "selectionDivergence",
    "AltEnd": "selectionConvergence",
    "SimBegin": "simultaneousDivergence",
    "SimEnd": "simultaneousConvergence",
}


def _emit_fbd_pou(
    pous_el: ET.Element,
    nw: dict[str, Any],
    *,
    used_pou_names: set[str] | None = None,
) -> str:
    """Emit a PLCopen TC6 XML 2.01 <pou pouType='program'> containing <FBD>."""
    idx = int(nw.get("index") or 1)
    raw_name = f"FBD_NW{idx:02d}"
    pou_name = (
        _unique_name(_sanitize_iec_identifier(raw_name, fallback=raw_name), used_pou_names)
        if used_pou_names is not None
        else _sanitize_iec_identifier(raw_name, fallback=raw_name)
    )
    pou_el = ET.SubElement(pous_el, _tag("pou"), {"name": pou_name, "pouType": "program"})
    ET.SubElement(pou_el, _tag("interface"))
    body_el = ET.SubElement(pou_el, _tag("body"))
    fbd_el = ET.SubElement(body_el, _tag("FBD"))

    elements: list[dict[str, Any]] = list(nw.get("elements") or [])
    wires: list[dict[str, Any]] = list(nw.get("wires") or [])

    next_id = 1

    def alloc_id() -> str:
        nonlocal next_id
        val = str(next_id)
        next_id += 1
        return val

    el_by_uid = {str(e.get("uid", i)): e for i, e in enumerate(elements)}
    uid_to_lid: dict[str, str] = {}
    in_links: dict[str, dict[str, str]] = {}
    for w in wires:
        for link in w.get("pcon_links") or []:
            su = str(link.get("from_uid") or "")
            du = str(link.get("to_uid") or "")
            dp = str(link.get("to_pin") or "in")
            if su in el_by_uid and du in el_by_uid and su != du:
                in_links.setdefault(du, {})[dp] = su

    for uid in el_by_uid:
        uid_to_lid[uid] = alloc_id()

    x_cursor = 140
    y_cursor = 60
    for uid, el in el_by_uid.items():
        lid = uid_to_lid[uid]
        name = str(el.get("name") or "Block")
        low = name.lower()
        pins = el.get("pins") or {}
        neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
        wired = in_links.get(uid, {})

        if low in ("coil", "scoil", "rcoil", "setcoil", "resetcoil"):
            is_neg = ("operand" in neg_pins or "in" in neg_pins or bool(el.get("negated")))
            ov_el = ET.SubElement(
                fbd_el,
                _tag("outVariable"),
                {"localId": lid, "negated": "true" if is_neg else "false"},
            )
            _append_position(ov_el, x_cursor + 140, y_cursor)
            conns: list[tuple[str, str | None]] = []
            if "in" in wired:
                conns.append((uid_to_lid[wired["in"]], None))
            elif "in" in pins:
                iv_id = alloc_id()
                iv_el = ET.SubElement(fbd_el, _tag("inVariable"), {"localId": iv_id, "negated": "false"})
                _append_position(iv_el, x_cursor, y_cursor)
                ET.SubElement(iv_el, _tag("connectionPointOut"))
                expr_el = ET.SubElement(iv_el, _tag("expression"))
                expr_el.text = str(pins["in"])
                conns.append((iv_id, None))
            if conns:
                _append_connection_point_in(ov_el, conns)
            else:
                ET.SubElement(ov_el, _tag("connectionPointIn"))
            expr_out = ET.SubElement(ov_el, _tag("expression"))
            expr_out.text = str(pins.get("operand") or "Out")
            y_cursor += 60
            continue

        blk_type = {"a": "AND", "o": "OR", "x": "XOR", "not": "NOT"}.get(low, name)
        blk_el = ET.SubElement(
            fbd_el,
            _tag("block"),
            {"localId": lid, "typeName": blk_type, "width": "80", "height": "60"},
        )
        _append_position(blk_el, x_cursor, y_cursor)
        ivars = ET.SubElement(blk_el, _tag("inputVariables"))
        all_in_pins = sorted(set(wired.keys()) | {k for k in pins if k.lower() not in _OUTPUT_PIN_HINTS})
        for i_p, pname in enumerate(all_in_pins):
            v_attrs = {"formalParameter": pname}
            v_el = ET.SubElement(ivars, _tag("variable"), v_attrs)
            p_neg = pname.strip().lower() in neg_pins
            if pname in wired:
                cpi = _append_connection_point_in(v_el, [(uid_to_lid[wired[pname]], None)])
            else:
                iv_id = alloc_id()
                iv_el = ET.SubElement(
                    fbd_el,
                    _tag("inVariable"),
                    {"localId": iv_id, "negated": "true" if p_neg else "false"},
                )
                _append_position(iv_el, max(20, x_cursor - 90), y_cursor + i_p * 24)
                ET.SubElement(iv_el, _tag("connectionPointOut"))
                expr_el = ET.SubElement(iv_el, _tag("expression"))
                expr_el.text = str(pins.get(pname) or "")
                cpi = _append_connection_point_in(v_el, [(iv_id, None)])
            if p_neg:
                cpi.set("negated", "true")
        ovars = ET.SubElement(blk_el, _tag("outputVariables"))
        ov = ET.SubElement(ovars, _tag("variable"), {"formalParameter": "OUT"})
        ET.SubElement(ov, _tag("connectionPointOut"))
        y_cursor += max(80, len(all_in_pins) * 28 + 20)
    return pou_name


def _emit_sfc_pou(
    pous_el: ET.Element,
    gblk: dict[str, Any],
    *,
    index: int,
    used_pou_names: set[str] | None = None,
) -> str:
    """Emit a PLCopen TC6 XML 2.01 <pou pouType='functionBlock'> containing <SFC>."""
    raw_name = str(gblk.get("name") or gblk.get("block_id") or f"GRAPH_Block_{index:02d}")
    pou_name = (
        _unique_name(_sanitize_iec_identifier(raw_name, fallback=f"GRAPH_Block_{index:02d}"), used_pou_names)
        if used_pou_names is not None
        else _sanitize_iec_identifier(raw_name, fallback=f"GRAPH_Block_{index:02d}")
    )
    pou_el = ET.SubElement(pous_el, _tag("pou"), {"name": pou_name, "pouType": "functionBlock"})
    if raw_name and raw_name != pou_name:
        _append_doc(pou_el, raw_name)
    ET.SubElement(pou_el, _tag("interface"))
    body_el = ET.SubElement(pou_el, _tag("body"))
    sfc_el = ET.SubElement(body_el, _tag("SFC"))

    steps: list[dict[str, Any]] = list(gblk.get("steps") or [])
    transitions: list[dict[str, Any]] = list(gblk.get("transitions") or [])
    branches: list[dict[str, Any]] = list(gblk.get("branches") or [])
    connections: list[dict[str, Any]] = list(gblk.get("connections") or [])

    next_id = 1

    def alloc_id() -> str:
        nonlocal next_id
        val = str(next_id)
        next_id += 1
        return val

    node_lid: dict[tuple[str, int], str] = {}
    step_name_by_no: dict[int, str] = {}

    for s in steps:
        no = int(s.get("number") or 0)
        node_lid[("Step", no)] = alloc_id()
        step_name_by_no[no] = str(s.get("name") or f"S{no}")
    for t in transitions:
        no = int(t.get("number") or 0)
        node_lid[("Transition", no)] = alloc_id()
    for b in branches:
        no = int(b.get("number") or 0)
        node_lid[("Branch", no)] = alloc_id()

    incoming: dict[tuple[str, int], list[tuple[str, int]]] = {}
    jump_conns: list[dict[str, Any]] = []
    for c in connections:
        fk = str(c.get("from_kind") or "Step")
        fno = int(c.get("from_no") or 0)
        tk = str(c.get("to_kind") or "Transition")
        tno = int(c.get("to_no") or 0)
        ltype = str(c.get("link_type") or "")
        if ltype.lower() == "jump":
            jump_conns.append(c)
        elif (fk, fno) in node_lid and (tk, tno) in node_lid:
            incoming.setdefault((tk, tno), []).append((fk, fno))

    y_pos = 40
    for s in steps:
        no = int(s.get("number") or 0)
        lid = node_lid[("Step", no)]
        sname = step_name_by_no[no]
        is_init = "true" if s.get("init") else "false"
        step_el = ET.SubElement(
            sfc_el,
            _tag("step"),
            {"localId": lid, "name": sname, "initialStep": is_init},
        )
        _append_position(step_el, 120, y_pos)
        preds = [(node_lid[p], None) for p in incoming.get(("Step", no), []) if p in node_lid]
        if preds:
            _append_connection_point_in(step_el, preds)
        else:
            ET.SubElement(step_el, _tag("connectionPointIn"))
        ET.SubElement(step_el, _tag("connectionPointOut"))

        actions = list(s.get("actions") or [])
        if actions:
            ab_el = ET.SubElement(sfc_el, _tag("actionBlock"), {"localId": alloc_id()})
            _append_position(ab_el, 240, y_pos)
            _append_connection_point_in(ab_el, [(lid, None)])
            for act in actions:
                qual = str(act.get("qualifier") or "N")
                tgt = str(act.get("target") or act.get("raw") or "")
                a_el = ET.SubElement(ab_el, _tag("action"), {"localId": alloc_id(), "qualifier": qual})
                if tgt:
                    inl = ET.SubElement(a_el, _tag("inline"))
                    st = ET.SubElement(inl, _tag("ST"))
                    p = ET.SubElement(st, f"{{{XHTML_NS}}}p")
                    p.text = f"{tgt}"
        y_pos += 80

    for t in transitions:
        no = int(t.get("number") or 0)
        lid = node_lid[("Transition", no)]
        tr_el = ET.SubElement(sfc_el, _tag("transition"), {"localId": lid, "priority": "0"})
        _append_position(tr_el, 120, y_pos)
        preds = [(node_lid[p], None) for p in incoming.get(("Transition", no), []) if p in node_lid]
        if preds:
            _append_connection_point_in(tr_el, preds)
        else:
            ET.SubElement(tr_el, _tag("connectionPointIn"))
        ET.SubElement(tr_el, _tag("connectionPointOut"))

        cond = str(t.get("condition") or "").strip()
        cond_el = ET.SubElement(tr_el, _tag("condition"))
        inl = ET.SubElement(cond_el, _tag("inline"))
        st = ET.SubElement(inl, _tag("ST"))
        p = ET.SubElement(st, f"{{{XHTML_NS}}}p")
        p.text = cond or "TRUE"
        y_pos += 60

    for b in branches:
        no = int(b.get("number") or 0)
        btype = str(b.get("type") or "AltBegin")
        tag_name = _BRANCH_TYPE_TAGS.get(btype, "selectionDivergence")
        lid = node_lid[("Branch", no)]
        br_el = ET.SubElement(sfc_el, _tag(tag_name), {"localId": lid})
        _append_position(br_el, 120, y_pos)
        preds = [(node_lid[p], None) for p in incoming.get(("Branch", no), []) if p in node_lid]
        if preds:
            _append_connection_point_in(br_el, preds)
        else:
            ET.SubElement(br_el, _tag("connectionPointIn"))
        ET.SubElement(br_el, _tag("connectionPointOut"))
        y_pos += 40

    for jc in jump_conns:
        fk = str(jc.get("from_kind") or "Transition")
        fno = int(jc.get("from_no") or 0)
        tno = int(jc.get("to_no") or 0)
        target_name = step_name_by_no.get(tno, f"S{tno}")
        j_el = ET.SubElement(
            sfc_el,
            _tag("jumpStep"),
            {"localId": alloc_id(), "targetName": target_name},
        )
        _append_position(j_el, 240, y_pos)
        src_lid = node_lid.get((fk, fno))
        if src_lid:
            _append_connection_point_in(j_el, [(src_lid, None)])
        else:
            ET.SubElement(j_el, _tag("connectionPointIn"))
        y_pos += 40
    return pou_name


def export_plcopen_xml(
    data: dict[str, Any],
    *,
    product_version: str | None = None,
    pou_name: str = "Extracted_LAD",
    creation_datetime: str | None = None,
) -> str:
    """Serialize extracted project data to a pretty-printed PLCopen TC6 XML 2.01 string."""
    tree = build_plcopen_tree(
        data,
        product_version=product_version,
        pou_name=pou_name,
        creation_datetime=creation_datetime,
    )
    ET.indent(tree, space="  ")
    return ET.tostring(tree.getroot(), encoding="unicode", xml_declaration=True) + "\n"


def write_plcopen_xml(
    data: dict[str, Any],
    output_path: Path,
    *,
    product_version: str | None = None,
    pou_name: str = "Extracted_LAD",
    creation_datetime: str | None = None,
) -> Path:
    """Write extracted project data to a UTF-8 PLCopen TC6 XML 2.01 file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    xml_text = export_plcopen_xml(
        data,
        product_version=product_version,
        pou_name=pou_name,
        creation_datetime=creation_datetime,
    )
    output_path.write_text(xml_text, encoding="utf-8")
    return output_path
