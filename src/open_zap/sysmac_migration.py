"""
sysmac_migration.py — Clean-room, zero-dependency Sysmac Studio (Omron NJ/NX)
Migration Pack generator for extracted open-zap TIA Portal projects.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from .limits import sanitize_csv_cell
from .svg_renderer import is_fbd_network, is_graph_internal_network

_LITERAL_RE = re.compile(
    r"^(?:TRUE|FALSE|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|T#[^ ]+|TIME#[^ ]+|'.*'|\"[^\"]*\"|16#[0-9A-Fa-f_]+|2#[01_]+|8#[0-7_]+)$",
    re.IGNORECASE,
)

_SYSMAC_MOTION_MAP: dict[str, str] = {
    "MC_POWER": "MC_Power",
    "MC_RESET": "MC_Reset",
    "MC_HOME": "MC_Home",
    "MC_MOVEABSOLUTE": "MC_MoveAbsolute",
    "MC_MOVERELATIVE": "MC_MoveRelative",
    "MC_MOVEVELOCITY": "MC_MoveVelocity",
    "MC_STOP": "MC_Stop",
    "MC_HALT": "MC_Stop",
}

_STANDARD_IEC_FBS: set[str] = {
    "TON",
    "TOF",
    "TP",
    "CTU",
    "CTD",
    "CTUD",
    "R_TRIG",
    "F_TRIG",
    "SR",
    "RS",
    "LIMIT",
    "MIN",
    "MAX",
    "SEL",
    "MUX",
}

_MATH_OPS: dict[str, str] = {
    "add": "+",
    "sub": "-",
    "mul": "*",
    "div": "/",
    "mod": "MOD",
}

_CONTACT_NAMES = {"contact", "pcontact", "ncontact", "nc_contact", "nocontact", "nccontact"}
_COIL_NAMES = {"coil", "scoil", "rcoil", "setcoil", "resetcoil", "ncoil", "pcoil"}
_COMPARATOR_OPS: dict[str, str] = {
    "gt": ">",
    "lt": "<",
    "ge": ">=",
    "le": "<=",
    "eq": "=",
    "ne": "<>",
}
_OR_NAMES = {"o", "or"}

_OUTPUT_PIN_RE = re.compile(r"^out\d*$", re.IGNORECASE)
_OUTPUT_PIN_HINTS = {
    "out",
    "eno",
    "q",
    "q1",
    "qu",
    "qd",
    "qv",
    "cv",
    "et",
    "done",
    "busy",
    "active",
    "error",
    "status",
    "errorid",
    "commandaborted",
    "invelocity",
    "inposition",
    "output",
    "ret_val",
    "retval",
}

_LREAL_PINS = {
    "position",
    "distance",
    "velocity",
    "acceleration",
    "deceleration",
    "jerk",
    "overv",
    "overacc",
    "overdec",
}
_DINT_PINS = {"direction", "buffermode", "mode", "stopmode", "donecode", "pv", "cv"}
_BOOL_PINS = {
    "en",
    "eno",
    "enable",
    "execute",
    "stop",
    "halt",
    "status",
    "done",
    "busy",
    "active",
    "error",
    "commandaborted",
    "invelocity",
    "inposition",
    "g",
    "operand",
    "cu",
    "cd",
    "r",
    "ld",
    "clk",
    "in",
    "s",
    "s1",
    "r1",
    "qu",
    "qd",
}


def _is_literal(sym: str) -> bool:
    s = (sym or "").strip()
    return bool(s and _LITERAL_RE.match(s))


def _sanitize_ident(sym: str) -> str:
    s = (sym or "").strip()
    if not s or _is_literal(s):
        return s
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", s)
    if cleaned and cleaned[0].isdigit():
        cleaned = f"V_{cleaned}"
    return cleaned or "UnnamedVar"


def _is_negated(el: dict[str, Any]) -> bool:
    neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
    name_low = (el.get("name") or "").strip().lower()
    return (
        bool(el.get("negated"))
        or ("operand" in neg_pins)
        or ("in" in neg_pins)
        or name_low in ("nccontact", "nc_contact")
    )


def _primary_operand(el: dict[str, Any]) -> str:
    pins = el.get("pins") or {}
    for key in ("operand", "in", "bit", "Operand"):
        if pins.get(key):
            return str(pins[key]).strip()
    for val in pins.values():
        if val:
            return str(val).strip()
    return ""


def _is_output_pin(pin_name: str) -> bool:
    low = pin_name.strip().lower()
    return low in _OUTPUT_PIN_HINTS or bool(_OUTPUT_PIN_RE.match(low))


def _infer_var_type(pin_name: str, sym: str, siemens_dtype: str = "") -> str:
    plow = pin_name.strip().lower()
    dt_up = (siemens_dtype or "").strip().upper()
    if plow == "axis" or "AXIS" in dt_up:
        return "_sAXIS_REF"
    if plow in _LREAL_PINS or dt_up in ("REAL", "LREAL"):
        return "LREAL"
    if plow in _DINT_PINS or dt_up in ("INT", "DINT", "UINT", "UDINT", "SINT", "USINT"):
        return "DINT"
    if plow in _BOOL_PINS or dt_up == "BOOL":
        return "BOOL"
    if _is_literal(sym):
        return "LREAL" if "." in sym else "DINT"
    return "BOOL"


_DIRECTION_TODO_FBS = {"MC_MOVEABSOLUTE", "MC_MOVEVELOCITY", "MC_MOVERELATIVE"}
_DIRECTION_ENUM_MAP: dict[str, str] = {
    "0": "_mcCurrentDirection",
    "1": "_mcPositiveDirection",
    "2": "_mcNegativeDirection",
    "3": "_mcShortestWay",
}
_KINEMATICS_NONNEG_PINS = {"velocity", "acceleration", "deceleration", "jerk"}


def _is_negative_literal(sym: str) -> bool:
    s = (sym or "").strip()
    if not s:
        return False
    try:
        return float(s) < 0.0
    except ValueError:
        return False


def _match_fb_output_access(orig_sym: str, known_fb_instances: dict[str, str]) -> str | None:
    """Return preserved `<inst>.<member>` if `orig_sym` references a known FB instance output pin."""
    s = (orig_sym or "").strip()
    if "." not in s:
        return None
    prefix, member = s.split(".", 1)
    if not prefix or not member or "." in member:
        return None
    prefix_ident = _sanitize_ident(prefix)
    canonical = known_fb_instances.get(prefix_ident.lower())
    if canonical is not None and _is_output_pin(member):
        return f"{canonical}.{member}"
    return None


def _translate_network(
    nw: dict[str, Any],
    var_registry: dict[str, tuple[str, str]],
    fb_instances: dict[str, str],
    known_fb_instances: dict[str, str],
    todo_items: list[str],
) -> tuple[list[str], list[str]]:
    idx = int(nw.get("index") or 1)
    nid = nw.get("nid")
    hdr = f"(* Network {idx:02d}" + (f" — NID: {nid}" if nid else "") + " *)"
    lines: list[str] = [hdr]
    ld_lines: list[str] = [f"### Network {idx:02d}" + (f" (`NID: {nid}`)" if nid else "")]

    elements: list[dict[str, Any]] = nw.get("elements") or []
    wires: list[dict[str, Any]] = nw.get("wires") or []
    if not elements:
        lines.append("(* Empty network *)")
        ld_lines.append("*(Empty network)*")
        return lines, ld_lines

    el_by_uid = {str(el.get("uid", i)): el for i, el in enumerate(elements)}
    powerrail_uids: set[str] = set()
    in_links: dict[str, list[tuple[str, str, str]]] = {}

    for w in wires:
        for pr in w.get("powerrail_links") or []:
            to_u = str(pr.get("to_uid", ""))
            if to_u:
                powerrail_uids.add(to_u)
        for lnk in w.get("pcon_links") or []:
            src_u = str(lnk.get("from_uid", ""))
            src_p = str(lnk.get("from_pin") or "out")
            dst_u = str(lnk.get("to_uid", ""))
            dst_p = str(lnk.get("to_pin") or "in")
            if src_u in el_by_uid and dst_u in el_by_uid:
                in_links.setdefault(dst_u, []).append((src_u, src_p, dst_p))

    def record_var(orig_sym: str, dtype: str, comment_override: str = "") -> str:
        s = (orig_sym or "").strip()
        if not s or _is_literal(s) or s.startswith(("Ref#", "Inst#", "<")):
            return _sanitize_ident(s)
        fb_out_expr = _match_fb_output_access(s, known_fb_instances)
        if fb_out_expr is not None:
            return fb_out_expr
        ident = _sanitize_ident(s)
        comment = comment_override or (f"Original Siemens tag: {s}" if ident != s else "")
        if ident not in var_registry:
            var_registry[ident] = (dtype, comment)
        else:
            prev_dt, prev_cmt = var_registry[ident]
            # Prefer more specific types over fallback BOOL.
            if prev_dt == "BOOL" and dtype != "BOOL":
                prev_dt = dtype
            if not prev_cmt and comment:
                prev_cmt = comment
            var_registry[ident] = (prev_dt, prev_cmt)
        return ident

    # Pre-register R_TRIG / F_TRIG instances for edge contacts and edge boxes in this network
    edge_map: dict[str, str] = {}
    edge_box_uids: set[str] = set()
    edge_counter = 0
    has_ld_edge_note = False
    for el in elements:
        if el.get("kind") == "Call":
            continue
        nl = (el.get("name") or "").strip().lower()
        if nl in ("pcontact", "ncontact"):
            edge_counter += 1
            trig_type = "R_TRIG" if nl == "pcontact" else "F_TRIG"
            trig_inst = f"{trig_type}_NW{idx:02d}_{edge_counter}"
            uid_str = str(el.get("uid", ""))
            edge_map[uid_str] = trig_inst
            fb_instances.setdefault(trig_inst, trig_type)
            raw_op = _primary_operand(el)
            pin_dt = (el.get("pin_types") or {}).get("operand", "")
            ident = record_var(raw_op, _infer_var_type("operand", raw_op, pin_dt)) if raw_op else "TRUE"
            lines.append(f"{trig_inst}(Clk := {ident});")
            has_ld_edge_note = True
        elif nl in ("pbox", "nbox"):
            edge_counter += 1
            trig_type = "R_TRIG" if nl == "pbox" else "F_TRIG"
            raw_mem = _primary_operand(el)
            trig_inst = _sanitize_ident(raw_mem) if raw_mem else f"{trig_type}_NW{idx:02d}_{edge_counter}"
            uid_str = str(el.get("uid", ""))
            edge_map[uid_str] = trig_inst
            edge_box_uids.add(uid_str)
            fb_instances.setdefault(trig_inst, trig_type)
            has_ld_edge_note = True

    def expr_for(uid: str, visiting: set[str] | None = None) -> str:
        vis = set(visiting or ())
        if uid in vis or uid not in el_by_uid:
            return "TRUE"
        vis.add(uid)
        el = el_by_uid[uid]
        name_low = (el.get("name") or "").strip().lower()

        if name_low in _OR_NAMES:
            branches: list[str] = []
            if uid in powerrail_uids:
                branches.append("TRUE")
            for src_u, _sp, _dp in in_links.get(uid, []):
                branches.append(expr_for(src_u, vis))
            if not branches:
                return "TRUE"
            if len(branches) == 1:
                return branches[0]
            wrapped = [f"({b})" if (" AND " in b or " OR " in b) else b for b in branches]
            return " OR ".join(wrapped)

        up_branches: list[str] = []
        if uid in powerrail_uids:
            up_branches.append("TRUE")
        for src_u, _sp, dst_p in in_links.get(uid, []):
            if dst_p.strip().lower() in ("en", "in"):
                up_branches.append(expr_for(src_u, vis))
        if not up_branches:
            up = "TRUE"
        elif len(up_branches) == 1:
            up = up_branches[0]
        else:
            up = " OR ".join(f"({b})" if " AND " in b else b for b in up_branches)

        if name_low in _COMPARATOR_OPS and el.get("kind") != "Call":
            pins_map = el.get("pins") or {}
            ptypes = el.get("pin_types") or {}
            raw_in1 = str(pins_map.get("in1") or pins_map.get("IN1") or "0")
            raw_in2 = str(pins_map.get("in2") or pins_map.get("IN2") or "0")
            dt1 = _infer_var_type("in1", raw_in1, ptypes.get("in1", ptypes.get("IN1", "")))
            dt2 = _infer_var_type("in2", raw_in2, ptypes.get("in2", ptypes.get("IN2", "")))
            lhs = record_var(raw_in1, dt1)
            rhs = record_var(raw_in2, dt2)
            op = _COMPARATOR_OPS[name_low]
            cmp_expr = f"({lhs} {op} {rhs})"
            if up == "TRUE":
                return cmp_expr
            up_wrapped = f"({up})" if " OR " in up else up
            return f"{up_wrapped} AND {cmp_expr}"

        if name_low == "not" and el.get("kind") != "Call":
            return f"NOT ({up})"

        if name_low in ("pbox", "nbox") and el.get("kind") != "Call" and uid in edge_map:
            return f"{edge_map[uid]}.Q"

        if name_low in _CONTACT_NAMES and el.get("kind") != "Call":
            if uid in edge_map:
                term = f"NOT {edge_map[uid]}.Q" if _is_negated(el) else f"{edge_map[uid]}.Q"
            else:
                raw_op = _primary_operand(el)
                pin_dt = (el.get("pin_types") or {}).get("operand", "")
                ident = record_var(raw_op, _infer_var_type("operand", raw_op, pin_dt)) if raw_op else "TRUE"
                term = f"NOT {ident}" if _is_negated(el) else ident
            if up == "TRUE":
                return term
            up_wrapped = f"({up})" if " OR " in up else up
            return f"{up_wrapped} AND {term}"

        return up

    def ld_expr_for(uid: str, visiting: set[str] | None = None) -> str:
        vis = set(visiting or ())
        if uid in vis or uid not in el_by_uid:
            return "PWR"
        vis.add(uid)
        el = el_by_uid[uid]
        name_low = (el.get("name") or "").strip().lower()

        if name_low in _OR_NAMES:
            branches: list[str] = []
            if uid in powerrail_uids:
                branches.append("PWR")
            for src_u, _sp, _dp in in_links.get(uid, []):
                branches.append(ld_expr_for(src_u, vis))
            if not branches:
                return "PWR"
            return " OR ".join(branches)

        up_branches: list[str] = []
        if uid in powerrail_uids:
            up_branches.append("PWR")
        for src_u, _sp, dst_p in in_links.get(uid, []):
            if dst_p.strip().lower() in ("en", "in"):
                up_branches.append(ld_expr_for(src_u, vis))
        up = " OR ".join(up_branches) if up_branches else "PWR"

        if name_low in _COMPARATOR_OPS and el.get("kind") != "Call":
            pins_map = el.get("pins") or {}
            raw_in1 = str(pins_map.get("in1") or pins_map.get("IN1") or "0")
            raw_in2 = str(pins_map.get("in2") or pins_map.get("IN2") or "0")
            op = _COMPARATOR_OPS[name_low]
            sym = f"[{_sanitize_ident(raw_in1)} {op} {_sanitize_ident(raw_in2)}]"
            if up == "PWR":
                return sym
            return f"({up}) -- {sym}" if " OR " in up else f"{up} -- {sym}"

        if name_low == "not" and el.get("kind") != "Call":
            return f"NOT ({up})"

        if name_low in ("pbox", "nbox") and el.get("kind") != "Call" and uid in edge_map:
            return f"{edge_map[uid]}.Q"

        if name_low in _CONTACT_NAMES and el.get("kind") != "Call":
            raw_op = _primary_operand(el)
            ident = record_var(raw_op, "BOOL") if raw_op else "TRUE"
            if name_low == "pcontact":
                sym = f"[|↑| {ident}]"
            elif name_low == "ncontact":
                sym = f"[|↓| {ident}]"
            elif _is_negated(el):
                sym = f"[|/| {ident}]"
            else:
                sym = f"[| | {ident}]"
            if up == "PWR":
                return sym
            return f"({up}) -- {sym}" if " OR " in up else f"{up} -- {sym}"
        return up

    def upstream_en(uid: str) -> str:
        ups = []
        if uid in powerrail_uids:
            ups.append("TRUE")
        for src_u, _sp, dst_p in in_links.get(uid, []):
            if dst_p.strip().lower() in ("en", "in"):
                ups.append(expr_for(src_u))
        if not ups:
            return "TRUE"
        if len(ups) == 1:
            return ups[0]
        return " OR ".join(f"({b})" if " AND " in b else b for b in ups)

    def upstream_ld(uid: str) -> str:
        ups = []
        if uid in powerrail_uids:
            ups.append("PWR")
        for src_u, _sp, dst_p in in_links.get(uid, []):
            if dst_p.strip().lower() in ("en", "in"):
                ups.append(ld_expr_for(src_u))
        if not ups:
            return "PWR"
        return " OR ".join(ups)

    for el in elements:
        uid = str(el.get("uid", ""))
        kind = el.get("kind", "Part")
        name = (el.get("name") or "").strip()
        name_low = name.lower()
        pins = el.get("pins") or {}
        pin_types = el.get("pin_types") or {}

        if kind != "Call" and name_low in _COMPARATOR_OPS:
            # Handled inline as boolean expression in expr_for(); register operands only.
            for pk in ("in1", "IN1", "in2", "IN2"):
                if pins.get(pk):
                    raw_val = str(pins[pk])
                    record_var(raw_val, _infer_var_type(pk, raw_val, pin_types.get(pk, "")))
            continue

        if kind != "Call" and (name_low in _CONTACT_NAMES or name_low in _OR_NAMES):
            # Register contact variable even if not terminal.
            if name_low in _CONTACT_NAMES:
                raw_op = _primary_operand(el)
                if raw_op:
                    record_var(raw_op, _infer_var_type("operand", raw_op, pin_types.get("operand", "")))
            continue

        if kind != "Call" and name_low == "not":
            continue

        if kind != "Call" and name_low in ("pbox", "nbox") and uid in edge_box_uids:
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            trig_inst = edge_map[uid]
            lines.append(f"{trig_inst}(Clk := {en_expr});")
            ld_lines.append(f"- `{ld_en} -- [{name.upper()}] {trig_inst}.Q`")
            continue

        if kind != "Call" and name_low == "resetiectimercoil":
            raw_op = _primary_operand(el)
            timer_inst = _sanitize_ident(raw_op) if raw_op else f"Timer_{uid}"
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            if en_expr == "TRUE":
                lines.append(f"{timer_inst}(IN := FALSE, PT := T#0s);")
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {timer_inst}(IN := FALSE, PT := T#0s);")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- (RT) {timer_inst}`")
            continue

        if kind != "Call" and name_low in _MATH_OPS:
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            math_op = _MATH_OPS[name_low]
            in_keys = sorted(
                [k for k in pins if k.strip().lower() not in ("en", "eno") and not _is_output_pin(k)],
                key=lambda p: (0, int(p[2:])) if p.lower().startswith("in") and p[2:].isdigit() else (1, 0),
            )
            terms: list[str] = []
            prop_dt = "DINT"
            for pk in in_keys:
                raw_v = str(pins[pk])
                v_dt = _infer_var_type(pk, raw_v, pin_types.get(pk, ""))
                if v_dt == "LREAL":
                    prop_dt = "LREAL"
                terms.append(record_var(raw_v, v_dt))
            expr_txt = f" {math_op} ".join(terms) if terms else "0"
            raw_out = str(pins.get("out") or pins.get("OUT") or pins.get("out1") or pins.get("OUT1") or "OUT")
            explicit_out_dt = pin_types.get("out") or pin_types.get("OUT") or pin_types.get("out1") or pin_types.get("OUT1") or ""
            out_dt = _infer_var_type("out", raw_out, explicit_out_dt) if explicit_out_dt else prop_dt
            dst_expr = record_var(raw_out, out_dt)
            stmt = f"{dst_expr} := ({expr_txt});"
            if en_expr == "TRUE":
                lines.append(stmt)
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {stmt}")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- [{name.upper()}] {expr_txt} -> {dst_expr}`")
            continue

        if kind != "Call" and name_low == "convert":
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            raw_in = str(pins.get("in") or pins.get("IN") or "0")
            raw_out = str(pins.get("out") or pins.get("OUT") or pins.get("out1") or pins.get("OUT1") or "OUT")
            src_dt = _infer_var_type("", raw_in, pin_types.get("in", pin_types.get("IN", "")))
            explicit_out_dt = pin_types.get("out") or pin_types.get("OUT") or pin_types.get("out1") or pin_types.get("OUT1") or ""
            out_dt = _infer_var_type("out", raw_out, explicit_out_dt) if explicit_out_dt else src_dt
            src_expr = record_var(raw_in, src_dt)
            dst_expr = record_var(raw_out, out_dt)
            stmt = f"{dst_expr} := {src_expr}; (* Convert *)"
            if en_expr == "TRUE":
                lines.append(stmt)
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {stmt}")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- [CONVERT] {src_expr} -> {dst_expr}`")
            continue

        if name_low == "limit":
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            raw_mn = str(pins.get("MN") or pins.get("mn") or "0")
            raw_in = str(pins.get("IN") or pins.get("in") or "0")
            raw_mx = str(pins.get("MX") or pins.get("mx") or "0")
            raw_out = str(pins.get("OUT") or pins.get("out") or pins.get("out1") or pins.get("OUT1") or "OUT")
            mn_dt = _infer_var_type("MN", raw_mn, pin_types.get("MN", pin_types.get("mn", "")))
            in_dt = _infer_var_type("", raw_in, pin_types.get("IN", pin_types.get("in", "")))
            mx_dt = _infer_var_type("MX", raw_mx, pin_types.get("MX", pin_types.get("mx", "")))
            prop_dt = "LREAL" if "LREAL" in (mn_dt, in_dt, mx_dt) else "DINT"
            explicit_out_dt = pin_types.get("OUT") or pin_types.get("out") or pin_types.get("out1") or pin_types.get("OUT1") or ""
            out_dt = _infer_var_type("OUT", raw_out, explicit_out_dt) if explicit_out_dt else prop_dt
            mn_expr = record_var(raw_mn, mn_dt)
            in_expr = record_var(raw_in, in_dt)
            mx_expr = record_var(raw_mx, mx_dt)
            out_expr = record_var(raw_out, out_dt)
            stmt = f"{out_expr} := LIMIT(MN := {mn_expr}, IN := {in_expr}, MX := {mx_expr});"
            if en_expr == "TRUE":
                lines.append(stmt)
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {stmt}")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- [LIMIT] MN={mn_expr}, IN={in_expr}, MX={mx_expr} -> {out_expr}`")
            continue

        if kind != "Call" and name_low in _COIL_NAMES:
            raw_op = _primary_operand(el)
            target = record_var(raw_op, "BOOL") if raw_op else "CoilOut"
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            if name_low in ("scoil", "setcoil"):
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {target} := TRUE;")
                lines.append("END_IF;")
                ld_lines.append(f"- `{ld_en} -- (S) {target}`")
            elif name_low in ("rcoil", "resetcoil"):
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {target} := FALSE;")
                lines.append("END_IF;")
                ld_lines.append(f"- `{ld_en} -- (R) {target}`")
            elif _is_negated(el):
                lines.append(f"{target} := NOT ({en_expr});")
                ld_lines.append(f"- `{ld_en} -- (/) {target}`")
            else:
                lines.append(f"{target} := {en_expr};")
                ld_lines.append(f"- `{ld_en} -- ( ) {target}`")
            continue

        if kind != "Call" and name_low == "move":
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            raw_in = str(pins.get("in") or pins.get("IN") or "0")
            raw_out = str(pins.get("out1") or pins.get("OUT") or pins.get("out") or "OUT")
            src_dt = _infer_var_type("", raw_in, pin_types.get("in", ""))
            explicit_out_dt = pin_types.get("out1") or pin_types.get("OUT") or pin_types.get("out") or ""
            out_dt = _infer_var_type("out1", raw_out, explicit_out_dt) if explicit_out_dt else src_dt
            src_expr = record_var(raw_in, src_dt)
            dst_expr = record_var(raw_out, out_dt)
            if en_expr == "TRUE":
                lines.append(f"{dst_expr} := {src_expr};")
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {dst_expr} := {src_expr};")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- [MOVE] {src_expr} -> {dst_expr}`")
            if "." in raw_out:
                prefix, pin_part = raw_out.split(".", 1)
                if _sanitize_ident(prefix) in fb_instances or prefix.upper().startswith("MC_") or prefix.upper().endswith("_DB"):
                    todo = f"NW{idx:02d}: pass {pin_part} inside the FB call; Sysmac ST disallows external assignment to FB input pins ({raw_out})."
                    lines.append(f"(* TODO: pass {pin_part} inside the FB call; Sysmac ST disallows external assignment to FB input pins *)")
                    todo_items.append(todo)
            continue

        if kind != "Call" and name_low == "sel":
            en_expr = upstream_en(uid)
            ld_en = upstream_ld(uid)
            raw_g = str(pins.get("G") or pins.get("g") or en_expr)
            raw_in0 = str(pins.get("IN0") or pins.get("in0") or "0")
            raw_in1 = str(pins.get("IN1") or pins.get("in1") or "0")
            raw_out = str(pins.get("OUT") or pins.get("out") or "OUT")
            in0_dt = _infer_var_type("IN0", raw_in0, pin_types.get("IN0", ""))
            in1_dt = _infer_var_type("IN1", raw_in1, pin_types.get("IN1", ""))
            if "LREAL" in (in0_dt, in1_dt):
                prop_dt = "LREAL"
            elif "DINT" in (in0_dt, in1_dt):
                prop_dt = "DINT"
            else:
                prop_dt = "BOOL"
            explicit_out_dt = pin_types.get("OUT") or pin_types.get("out") or ""
            out_dt = _infer_var_type("OUT", raw_out, explicit_out_dt) if explicit_out_dt else prop_dt
            g_expr = record_var(raw_g, "BOOL") if raw_g != en_expr else en_expr
            in0_expr = record_var(raw_in0, in0_dt)
            in1_expr = record_var(raw_in1, in1_dt)
            out_expr = record_var(raw_out, out_dt)
            stmt = f"{out_expr} := SEL({g_expr}, {in0_expr}, {in1_expr});"
            if en_expr == "TRUE":
                lines.append(stmt)
            else:
                lines.append(f"IF {en_expr} THEN")
                lines.append(f"    {stmt}")
                lines.append("END_IF;")
            ld_lines.append(f"- `{ld_en} -- [SEL] G={g_expr}, IN0={in0_expr}, IN1={in1_expr} -> {out_expr}`")
            continue

        # FB / FC / Motion call
        en_expr = upstream_en(uid)
        ld_en = upstream_ld(uid)
        name_up = name.upper()
        omron_fb = _SYSMAC_MOTION_MAP.get(name_up, name)
        fb_type = omron_fb if name_up in _SYSMAC_MOTION_MAP else name
        raw_inst = el.get("instance")
        if raw_inst:
            inst_ident = _sanitize_ident(str(raw_inst))
            fb_instances.setdefault(inst_ident, fb_type)
        else:
            inst_ident = f"{omron_fb}_Inst_{uid}"
            if kind == "Call":
                fb_instances.setdefault(inst_ident, fb_type)

        args_list: list[str] = []
        ld_pin_rows: list[tuple[str, str, str]] = [("EN", "In", ld_en)]
        wired_pin_names: set[str] = set()
        for src_u, _sp, dst_p in in_links.get(uid, []):
            if dst_p.strip().lower() == "en":
                continue
            wired_pin_names.add(dst_p)
            args_list.append(f"{dst_p} := {expr_for(src_u)}")
            ld_pin_rows.append((dst_p, "In (Wire)", ld_expr_for(src_u)))

        direction_todo_note: str | None = None
        neg_kinematics: list[tuple[str, str]] = []
        for p_name, raw_val in pins.items():
            if p_name.strip().lower() in ("en", "eno") or p_name in wired_pin_names:
                continue
            val_str = str(raw_val).strip()
            p_low = p_name.strip().lower()
            if name_up in _DIRECTION_TODO_FBS and p_low == "direction":
                if val_str in _DIRECTION_ENUM_MAP:
                    mapped_enum = _DIRECTION_ENUM_MAP[val_str]
                    args_list.append(f"{p_name} := {mapped_enum}")
                    ld_pin_rows.append((p_name, "In", mapped_enum))
                    direction_todo_note = (
                        f"NW{idx:02d}: Verify {inst_ident}.Direction enum mapping "
                        f"(Siemens integer {val_str} -> {mapped_enum})."
                    )
                else:
                    dt = _infer_var_type(p_name, val_str, pin_types.get(p_name, ""))
                    val_ident = record_var(val_str, dt)
                    args_list.append(f"{p_name} := {val_ident}")
                    ld_pin_rows.append((p_name, "In", val_ident))
                    direction_todo_note = (
                        f"NW{idx:02d}: Verify {inst_ident}.Direction enum mapping "
                        f"(_mcCurrentDirection / _mcPositiveDirection / _mcNegativeDirection / _mcShortestWay)."
                    )
                continue

            dt = _infer_var_type(p_name, val_str, pin_types.get(p_name, ""))
            val_ident = record_var(val_str, dt)
            if _is_output_pin(p_name):
                args_list.append(f"{p_name} => {val_ident}")
                ld_pin_rows.append((p_name, "Out", val_ident))
            else:
                args_list.append(f"{p_name} := {val_ident}")
                ld_pin_rows.append((p_name, "In", val_ident))
            if name_up.startswith("MC_") and p_low in _KINEMATICS_NONNEG_PINS and _is_negative_literal(val_str):
                neg_kinematics.append((p_name, val_str))

        call_stmt = f"{inst_ident}({', '.join(args_list)});"
        if en_expr == "TRUE":
            lines.append(call_stmt)
        else:
            lines.append(f"IF {en_expr} THEN")
            lines.append(f"    {call_stmt}")
            lines.append("END_IF;")

        ld_lines.append(f"- **FB `{fb_type}`** (Instance: `{inst_ident}`)")
        ld_lines.append("")
        ld_lines.append("  | Pin | Direction | Value / Wire |")
        ld_lines.append("  | --- | --- | --- |")
        for pn, pd, pv in ld_pin_rows:
            ld_lines.append(f"  | `{pn}` | {pd} | `{pv}` |")
        ld_lines.append("")

        if direction_todo_note:
            lines.append(f"(* TODO: {direction_todo_note} *)")
            todo_items.append(direction_todo_note)
        for kp_name, kp_val in neg_kinematics:
            todo = (
                f"NW{idx:02d}: Replace negative {kp_name} := {kp_val} on {inst_ident}; "
                f"Siemens -1.0 means 'use axis default', whereas Omron NJ/NX requires non-negative LREAL (>= 0.0)."
            )
            lines.append(f"(* TODO: {todo} *)")
            todo_items.append(todo)
        if (
            not direction_todo_note
            and not neg_kinematics
            and kind == "Call"
            and name_up not in _SYSMAC_MOTION_MAP
            and name_up not in _STANDARD_IEC_FBS
        ):
            todo = f"NW{idx:02d}: Map vendor FB '{name}' ({inst_ident}) to Sysmac Studio equivalent."
            lines.append(f"(* TODO: {todo} *)")
            todo_items.append(todo)

    if has_ld_edge_note:
        ld_lines.append("> Note: Sysmac Studio LD supports inline edge contacts (`↑`/`↓`) directly on contacts instead of separate `R_TRIG`/`F_TRIG` blocks.")

    return lines, ld_lines


def _translate_fbd_network(
    nw: dict[str, Any],
    var_registry: dict[str, tuple[str, str]],
    fb_instances: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Translate an FBD / FBD_CLASSIC network into clean Sysmac Studio ST."""
    idx = int(nw.get("index", 1))
    elements: list[dict[str, Any]] = list(nw.get("elements") or [])
    wires: list[dict[str, Any]] = list(nw.get("wires") or [])
    if not elements:
        return [], []

    def _reg(raw_sym: str) -> str:
        s = (raw_sym or "").strip()
        if not s or _is_literal(s):
            return s
        ident = _sanitize_ident(s)
        var_registry.setdefault(ident, ("BOOL", f"FBD signal ({s})"))
        return ident

    el_by_uid: dict[str, dict[str, Any]] = {str(e.get("uid", i)): e for i, e in enumerate(elements)}
    in_links: dict[str, dict[str, str]] = {}  # dst_uid -> {dst_pin: src_uid}
    out_links_pin: dict[str, list[tuple[str, str, str]]] = {}  # src_uid -> [(src_pin, dst_uid, dst_pin)]
    has_outgoing: set[str] = set()
    for w in wires:
        for link in w.get("pcon_links") or []:
            su = str(link.get("from_uid") or "")
            sp = str(link.get("from_pin") or "out")
            du = str(link.get("to_uid") or "")
            dp = str(link.get("to_pin") or "in")
            if su in el_by_uid and du in el_by_uid and su != du:
                in_links.setdefault(du, {})[dp] = su
                out_links_pin.setdefault(su, []).append((sp, du, dp))
                has_outgoing.add(su)

    emitted_coils: dict[str, str] = {}
    emitted_blocks: dict[str, str] = {}
    st_lines: list[str] = [f"(* Network {idx:02d} (FBD) *)"]
    ld_lines: list[str] = [f"## Network {idx:02d} (FBD)", ""]

    def _is_modeled_fbd_block(el: dict[str, Any]) -> bool:
        name = str(el.get("name") or "").strip()
        low = name.lower()
        return (
            low in _MATH_OPS
            or low in ("move", "convert", "limit")
            or name.upper() in _STANDARD_IEC_FBS
            or el.get("kind") == "Call"
        )

    def _emit_stmt_with_en(stmt: str, en_expr: str | None) -> None:
        if en_expr and en_expr != "TRUE":
            st_lines.append(f"IF {en_expr} THEN")
            st_lines.append(f"    {stmt}")
            st_lines.append("END_IF;")
        else:
            st_lines.append(stmt)

    def _eval(uid: str, visiting: set[str]) -> str:
        if uid in emitted_coils:
            return emitted_coils[uid]
        if uid in emitted_blocks:
            return emitted_blocks[uid]
        if uid in visiting or uid not in el_by_uid:
            return "TRUE"
        visiting.add(uid)
        el = el_by_uid[uid]
        name = str(el.get("name") or "").strip()
        low = name.lower()
        pins = el.get("pins") or {}
        neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
        wired = in_links.get(uid, {})

        def _pin_expr(pname: str) -> str:
            if pname in wired:
                base = _eval(wired[pname], set(visiting))
            else:
                base = _reg(str(pins.get(pname) or "TRUE"))
            if pname.strip().lower() in neg_pins:
                return f"NOT ({base})"
            return base

        def _en_expr() -> str | None:
            for k in ("en", "EN"):
                if k in wired:
                    return _eval(wired[k], set(visiting))
            return None

        if low in ("a", "o", "x"):
            op = {"a": "AND", "o": "OR", "x": "XOR"}[low]
            all_pins = sorted(
                set(wired.keys()) | {k for k in pins if not _is_output_pin(k)},
                key=lambda p: (0, int(p[2:])) if p.lower().startswith("in") and p[2:].isdigit() else (1, 0),
            )
            terms = [_pin_expr(p) for p in all_pins] or ["TRUE"]
            return f" {op} ".join(f"({t})" if (" AND " in t or " OR " in t or " XOR " in t) else t for t in terms)

        if low == "not":
            src_pin = next(iter(wired.keys()), next(iter(pins.keys()), "in"))
            return f"NOT ({_pin_expr(src_pin)})"

        if low in _COMPARATOR_OPS:
            op = _COMPARATOR_OPS[low]
            lhs = _pin_expr("in1") if ("in1" in wired or "in1" in pins) else _pin_expr("IN1")
            rhs = _pin_expr("in2") if ("in2" in wired or "in2" in pins) else _pin_expr("IN2")
            return f"({lhs} {op} {rhs})"

        if low in _MATH_OPS:
            op = _MATH_OPS[low]
            in_keys = sorted(
                [
                    k for k in (set(wired.keys()) | set(pins.keys()))
                    if k.strip().lower() not in ("en", "eno") and not _is_output_pin(k)
                ],
                key=lambda p: (0, int(p[2:])) if p.lower().startswith("in") and p[2:].isdigit() else (1, 0),
            )
            terms = [_pin_expr(k) for k in in_keys] or ["0"]
            math_expr = f"({f' {op} '.join(terms)})"
            raw_out = str(pins.get("out") or pins.get("OUT") or pins.get("out1") or pins.get("OUT1") or "")
            if raw_out:
                tgt = _reg(raw_out)
                _emit_stmt_with_en(f"{tgt} := {math_expr};", _en_expr())
                emitted_blocks[uid] = tgt
                ld_lines.append(f"- `{tgt} := {math_expr}`")
                return tgt
            return math_expr

        if low in ("move", "convert"):
            in_key = "in" if ("in" in wired or "in" in pins) else "IN"
            src_val = _pin_expr(in_key) if (in_key in wired or in_key in pins) else "0"
            raw_out = str(pins.get("out1") or pins.get("out") or pins.get("OUT") or pins.get("OUT1") or "")
            if raw_out:
                tgt = _reg(raw_out)
                suffix = " (* Convert *)" if low == "convert" else ""
                _emit_stmt_with_en(f"{tgt} := {src_val};{suffix}", _en_expr())
                emitted_blocks[uid] = tgt
                ld_lines.append(f"- `{tgt} := {src_val}`")
                return tgt
            return src_val

        if low == "limit":
            mn_e = _pin_expr("mn") if ("mn" in wired or "mn" in pins) else _pin_expr("MN")
            in_e = _pin_expr("in") if ("in" in wired or "in" in pins) else _pin_expr("IN")
            mx_e = _pin_expr("mx") if ("mx" in wired or "mx" in pins) else _pin_expr("MX")
            call_expr = f"LIMIT(MN := {mn_e}, IN := {in_e}, MX := {mx_e})"
            raw_out = str(pins.get("out") or pins.get("OUT") or pins.get("out1") or pins.get("OUT1") or "")
            if raw_out:
                tgt = _reg(raw_out)
                _emit_stmt_with_en(f"{tgt} := {call_expr};", _en_expr())
                emitted_blocks[uid] = tgt
                ld_lines.append(f"- `{tgt} := {call_expr}`")
                return tgt
            return call_expr

        if name.upper() in _STANDARD_IEC_FBS or el.get("kind") == "Call":
            raw_inst = el.get("instance")
            inst_ident = _sanitize_ident(str(raw_inst)) if raw_inst else f"{_sanitize_ident(name)}_Inst_{uid}"
            if fb_instances is not None:
                fb_instances.setdefault(inst_ident, name)
            args: list[str] = []
            handled_pins: set[str] = set()
            for dp, su in wired.items():
                if dp.strip().lower() in ("en", "eno"):
                    continue
                handled_pins.add(dp)
                val_e = _eval(su, set(visiting))
                if dp.strip().lower() in neg_pins:
                    val_e = f"NOT ({val_e})"
                args.append(f"{dp} := {val_e}")
            for pk, pv in pins.items():
                if pk.strip().lower() in ("en", "eno") or pk in handled_pins:
                    continue
                val_s = _reg(str(pv))
                if _is_output_pin(pk):
                    args.append(f"{pk} => {val_s}")
                else:
                    if pk.strip().lower() in neg_pins:
                        val_s = f"NOT ({val_s})"
                    args.append(f"{pk} := {val_s}")
            _emit_stmt_with_en(f"{inst_ident}({', '.join(args)});", _en_expr())
            ld_lines.append(f"- `{inst_ident}({', '.join(args)})`")
            out_pin = "Q"
            for sp, _du, _dp in out_links_pin.get(uid, []):
                if sp.strip().lower() != "eno":
                    out_pin = sp
                    break
            ref = f"{inst_ident}.{out_pin}"
            emitted_blocks[uid] = ref
            return ref

        if low in ("coil", "scoil", "rcoil", "setcoil", "resetcoil"):
            raw_tgt = str(pins.get("operand") or "Out")
            tgt = _reg(raw_tgt)
            if "in" in wired:
                rhs = _eval(wired["in"], set(visiting))
            elif "in" in pins:
                rhs = _reg(str(pins["in"]))
            else:
                rhs = "TRUE"
            if ("operand" in neg_pins or "in" in neg_pins or bool(el.get("negated"))) and not rhs.startswith("NOT ("):
                rhs = f"NOT ({rhs})"
            if low in ("scoil", "setcoil"):
                st_lines.append(f"IF {rhs} THEN")
                st_lines.append(f"    {tgt} := TRUE;")
                st_lines.append("END_IF;")
            elif low in ("rcoil", "resetcoil"):
                st_lines.append(f"IF {rhs} THEN")
                st_lines.append(f"    {tgt} := FALSE;")
                st_lines.append("END_IF;")
            else:
                st_lines.append(f"{tgt} := {rhs};")
            emitted_coils[uid] = tgt
            ld_lines.append(f"- `{tgt} := {rhs}`")
            return tgt

        return _reg(name or "Expr")

    # Emit coils first (in topological order so midline Coil.out is defined before downstream gates)
    coil_uids = [
        uid for uid, el in el_by_uid.items()
        if str(el.get("name") or "").strip().lower() in ("coil", "scoil", "rcoil", "setcoil", "resetcoil")
    ]
    for cuid in coil_uids:
        if cuid not in emitted_coils:
            _eval(cuid, set())

    # Emit standalone modeled blocks (math, Move, Convert, LIMIT, IEC timers/counters, Call)
    for uid, el in el_by_uid.items():
        if uid in emitted_blocks or uid in emitted_coils:
            continue
        if _is_modeled_fbd_block(el):
            _eval(uid, set())

    # Report truly orphan/unterminated gates (no outgoing wire, not a coil, not a modeled block)
    for uid, el in el_by_uid.items():
        low = str(el.get("name") or "").strip().lower()
        if (
            uid not in has_outgoing
            and uid not in emitted_blocks
            and uid not in emitted_coils
            and low not in ("coil", "scoil", "rcoil", "setcoil", "resetcoil")
        ):
            expr = _eval(uid, set())
            st_lines.append(f"(* Unterminated FBD expression: {expr} *)")
            ld_lines.append(f"- *Unterminated:* `{expr}`")

    return st_lines, ld_lines


def _translate_graph_block_to_st(
    gdict: dict[str, Any],
) -> tuple[str, int, list[str]]:
    """Translate a GRAPH SFC block dict into an IEC 61131-3 ST CASE state machine."""
    raw_name = str(gdict.get("name") or "GraphSeq").strip()
    step_var = f"{_sanitize_ident(raw_name)}_Step"
    steps: list[dict[str, Any]] = list(gdict.get("steps") or [])
    transitions: list[dict[str, Any]] = list(gdict.get("transitions") or [])
    connections: list[dict[str, Any]] = list(gdict.get("connections") or [])

    if not steps:
        return step_var, 1, [f"(* GRAPH SFC {raw_name}: no steps decoded *)"]

    init_step_no = next((int(s.get("number", 1)) for s in steps if s.get("init")), int(steps[0].get("number", 1)))
    tr_by_no = {int(t.get("number", 0)): t for t in transitions if t.get("number") is not None}

    # Build adjacency maps: step -> [tr_no], tr -> [step_no]
    step_to_tr: dict[int, list[int]] = {}
    tr_to_step: dict[int, list[int]] = {}
    for c in connections:
        fk = str(c.get("from_kind") or "").lower()
        tk = str(c.get("to_kind") or "").lower()
        fn = int(c.get("from_no") or 0)
        tn = int(c.get("to_no") or 0)
        if fk == "step" and tk == "transition":
            step_to_tr.setdefault(fn, []).append(tn)
        elif fk == "transition" and tk == "step":
            tr_to_step.setdefault(fn, []).append(tn)

    lines: list[str] = [
        f"(* === GRAPH SFC State Machine: {raw_name} === *)",
        f"CASE {step_var} OF",
    ]
    for step in sorted(steps, key=lambda s: int(s.get("number", 0))):
        sno = int(step.get("number", 0))
        sname = str(step.get("name") or f"Step{sno}").strip()
        lines.append(f"    {sno}: (* {sname} *)")
        actions = list(step.get("actions") or [])
        if actions:
            for act in actions:
                qual = str(act.get("qualifier") or "N").strip().upper()
                target = str(act.get("target") or "").strip()
                raw_act = str(act.get("raw") or "").strip()
                if target:
                    target_id = _sanitize_ident(target)
                    if qual == "R":
                        lines.append(f"        {target_id} := FALSE;")
                    else:
                        lines.append(f"        {target_id} := TRUE; (* {qual} *)")
                elif raw_act:
                    lines.append(f"        (* {qual}: {raw_act} *)")
        out_trs = step_to_tr.get(sno, [])
        if out_trs:
            first_branch = True
            for tno in out_trs:
                tr = tr_by_no.get(tno, {})
                cond = str(tr.get("condition") or "").strip()
                tname = str(tr.get("name") or f"T{tno}").strip()
                targets = tr_to_step.get(tno, [])
                next_no = targets[0] if targets else init_step_no
                kw = "IF" if first_branch else "ELSIF"
                first_branch = False
                if cond:
                    lines.append(f"        {kw} {cond} THEN (* {tname} *)")
                else:
                    lines.append(f"        {kw} TRUE THEN (* {tname}: review transition condition *)")
                lines.append(f"            {step_var} := {next_no};")
            lines.append("        END_IF;")
        elif not actions:
            lines.append("        ; (* No actions or outgoing transitions *)")
    lines.append("    ELSE")
    lines.append(f"        {step_var} := {init_step_no};")
    lines.append("END_CASE;")
    return step_var, init_step_no, lines


def generate_sysmac_migration(project: dict[str, Any]) -> dict[str, str]:
    """
    Generate Sysmac Studio (Omron NJ/NX) migration pack artifacts:
      - sysmac_program.st
      - local_variables.csv
      - global_variables.csv
      - sysmac_ladder_guide.md
      - migration_checklist.md
    """
    proj_name = project.get("project_name") or "ExtractedProject"
    tia_ver = (project.get("metadata") or {}).get("tia_version") or "Unknown"

    var_registry: dict[str, tuple[str, str]] = {}
    fb_instances: dict[str, str] = {}
    step_vars: list[tuple[str, int, str]] = []
    todo_items: list[str] = []

    lad_networks = [
        nw
        for nw in (project.get("networks") or [])
        if (nw.get("elements") or [])
        and not is_graph_internal_network(nw)
        and not is_fbd_network(nw)
    ]
    fbd_networks = [
        nw
        for nw in (project.get("networks") or [])
        if (nw.get("elements") or [])
        and not is_graph_internal_network(nw)
        and is_fbd_network(nw)
    ]

    # Seed Technology Object axes as _sAXIS_REF
    to_instances: list[str] = (project.get("technology_objects") or {}).get("instances") or []
    for to_name in to_instances:
        ident = _sanitize_ident(to_name)
        if "axis" in to_name.lower():
            var_registry[ident] = ("_sAXIS_REF", f"Technology Object axis ({to_name})")

    # Pre-scan pure LAD networks for declared FB instance names so forward references
    # (e.g., NW01 reading MC_MOVEVELOCITY_DB_3.InVelocity) preserve dot-access.
    known_fb_instances: dict[str, str] = {}
    for nw in lad_networks:
        for el in nw.get("elements") or []:
            raw_inst = el.get("instance")
            if raw_inst:
                inst_ident = _sanitize_ident(str(raw_inst))
                known_fb_instances.setdefault(inst_ident.lower(), inst_ident)

    body_blocks: list[str] = []
    ld_guide_lines: list[str] = [
        f"# Sysmac Studio Ladder (LD) Migration Guide: {proj_name}",
        "",
        f"- **Source TIA Version:** {tia_ver}",
        f"- **Networks:** {len(lad_networks)}",
        "",
        "Paste global tags from `global_variables.csv` into **Global Variables** and FB instances from `local_variables.csv` into the POU **Internals** tab.",
        "",
    ]
    for nw in lad_networks:
        st_nw, ld_nw = _translate_network(nw, var_registry, fb_instances, known_fb_instances, todo_items)
        body_blocks.extend(st_nw)
        body_blocks.append("")
        ld_guide_lines.extend(ld_nw)
        ld_guide_lines.append("")

    for nw in fbd_networks:
        st_fbd, ld_fbd = _translate_fbd_network(nw, var_registry, fb_instances)
        body_blocks.extend(st_fbd)
        body_blocks.append("")
        ld_guide_lines.extend(ld_fbd)
        ld_guide_lines.append("")

    for gdict in project.get("graph_blocks") or []:
        step_var, init_no, g_lines = _translate_graph_block_to_st(gdict)
        step_vars.append((step_var, init_no, str(gdict.get("name") or "GraphSeq")))
        body_blocks.extend(g_lines)
        body_blocks.append("")

    st_blocks: list[str] = [
        f"(* Sysmac Studio (Omron NJ/NX) Migration ST — Project: {proj_name} (TIA {tia_ver}) *)",
        "",
    ]
    if fb_instances or step_vars:
        st_blocks.append("VAR")
        for inst_name in sorted(fb_instances):
            st_blocks.append(f"    {inst_name} : {fb_instances[inst_name]};")
        for sv_name, init_no, _gname in step_vars:
            st_blocks.append(f"    {sv_name} : INT := {init_no};")
        st_blocks.append("END_VAR")
        st_blocks.append("")
    st_blocks.extend(body_blocks)
    sysmac_st = "\n".join(st_blocks).rstrip() + "\n"

    # local_variables.csv (POU Internals tab)
    local_buf = io.StringIO()
    lwriter = csv.writer(local_buf, lineterminator="\n")
    lwriter.writerow(["Name", "DataType", "InitialValue", "AT", "Retain", "Constant", "NetworkPublish", "Comment"])
    for inst_name in sorted(fb_instances):
        fb_type = fb_instances[inst_name]
        cmt = "Auto-generated edge trigger instance" if fb_type in ("R_TRIG", "F_TRIG") else f"POU-local FB instance ({fb_type})"
        lwriter.writerow([sanitize_csv_cell(c) for c in [inst_name, fb_type, "", "", "False", "False", "DoNotPublish", cmt]])
    for sv_name, init_no, gname in step_vars:
        lwriter.writerow([sanitize_csv_cell(c) for c in [sv_name, "INT", str(init_no), "", "False", "False", "DoNotPublish", f"GRAPH SFC step register ({gname})"]])
    local_csv = local_buf.getvalue()

    # global_variables.csv
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(["Name", "DataType", "InitialValue", "AT", "Retain", "Constant", "NetworkPublish", "Comment"])
    for vname in sorted(var_registry):
        dtype, comment = var_registry[vname]
        writer.writerow([sanitize_csv_cell(c) for c in [vname, dtype, "", "", "False", "False", "DoNotPublish", comment]])
    global_csv = csv_buf.getvalue()

    # migration_checklist.md
    chk: list[str] = [
        f"# Sysmac Studio Migration Checklist: {proj_name}",
        "",
        f"- **Source TIA Version:** {tia_ver}",
        f"- **Networks Translated:** {len(lad_networks)}",
        "",
        "## Hardware MLFB Mapping",
    ]
    hw_list = project.get("hardware_mlfbs") or []
    if hw_list:
        for mlfb in hw_list:
            chk.append(f"- [ ] `{mlfb}` -> Select equivalent Omron NJ/NX CPU, EtherCAT servo drive (1S / G5), or NX I/O slice.")
    else:
        chk.append("- *(No Siemens MLFBs detected)*")
    chk.append("")

    chk.append("## Technology Objects & Axis Settings")
    if to_instances:
        for to_inst in to_instances:
            chk.append(f"- [ ] `{to_inst}` (`_sAXIS_REF`): configure EtherCAT node PDO mapping, gear ratio, lead screw pitch, homing mode, and software/hardware limits in Sysmac Axis Settings.")
    else:
        chk.append("- *(No Technology Objects detected)*")
    chk.append("")

    hmi_screens = (project.get("hmi_inventory") or {}).get("screens") or []
    if hmi_screens:
        chk.append("## HMI Screen Migration (WinCC -> NA Series)")
        for scr in hmi_screens:
            chk.append(f"- [ ] `{scr}` -> Recreate screen layout and tag bindings in Sysmac NA HMI.")
        chk.append("")

    chk.append("## Manual Review Items (`TODO`)")
    if todo_items:
        for item in todo_items:
            chk.append(f"- [ ] {item}")
    else:
        chk.append("- *(No manual TODO items flagged)*")
    chk.append("")

    artifacts: dict[str, str] = {
        "sysmac_program.st": sysmac_st,
        "local_variables.csv": local_csv,
        "global_variables.csv": global_csv,
        "sysmac_ladder_guide.md": "\n".join(ld_guide_lines).rstrip() + "\n",
        "migration_checklist.md": "\n".join(chk),
    }

    db_start_values = project.get("db_start_values") or []
    if db_start_values:
        db_buf = io.StringIO()
        dwriter = csv.writer(db_buf, lineterminator="\n")
        dwriter.writerow(["Section", "Member", "Type", "Offset", "Remanence", "Accessibility", "StartValue"])
        for row in db_start_values:
            dwriter.writerow([
                sanitize_csv_cell(c)
                for c in [
                    row.get("section", ""),
                    row.get("member_path", ""),
                    row.get("data_type", ""),
                    row.get("offset", ""),
                    row.get("remanence", ""),
                    row.get("accessibility", ""),
                    row.get("start_value", ""),
                ]
            ])
        artifacts["db_values.csv"] = db_buf.getvalue()

    return artifacts


def render_network_st(network: dict[str, Any]) -> str:
    """Translate a single LAD or FBD network dict into standalone IEC 61131-3 ST."""
    var_registry: dict[str, tuple[str, str]] = {}
    if is_fbd_network(network):
        st_lines, _ld_lines = _translate_fbd_network(network, var_registry)
    else:
        fb_instances: dict[str, str] = {}
        known_fb_instances: dict[str, str] = {}
        for el in network.get("elements") or []:
            raw_inst = el.get("instance")
            if raw_inst:
                inst_ident = _sanitize_ident(str(raw_inst))
                known_fb_instances.setdefault(inst_ident.lower(), inst_ident)
        todo_items: list[str] = []
        st_lines, _ld_lines = _translate_network(
            network,
            var_registry,
            fb_instances,
            known_fb_instances,
            todo_items,
        )
    text = "\n".join(st_lines).strip()
    if not text:
        return "(* Empty network *)\n"
    return text + "\n"


def write_sysmac_migration(project: dict[str, Any], out_dir: Path) -> dict[str, Path]:
    """Write all Sysmac Studio migration pack artifacts into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts = generate_sysmac_migration(project)
    written: dict[str, Path] = {}
    for filename, content in artifacts.items():
        target = out_dir / filename
        target.write_text(content, encoding="utf-8")
        written[filename] = target
    return written
