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

_LITERAL_RE = re.compile(
    r"^(?:TRUE|FALSE|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|T#[^ ]+|TIME#[^ ]+|'.*'|\"[^\"]*\"|16#[0-9A-Fa-f_]+|2#[01_]+|8#[0-7_]+)$",
    re.I,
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

_CONTACT_NAMES = {"contact", "pcontact", "ncontact", "nc_contact", "nocontact", "nccontact"}
_COIL_NAMES = {"coil", "scoil", "rcoil", "setcoil", "resetcoil", "ncoil", "pcoil"}
_OR_NAMES = {"o", "or"}

_OUTPUT_PIN_RE = re.compile(r"^out\d*$", re.I)
_OUTPUT_PIN_HINTS = {
    "out",
    "eno",
    "q",
    "q1",
    "qv",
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
_DINT_PINS = {"direction", "buffermode", "mode", "stopmode", "donecode"}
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
        if not s or _is_literal(s) or s.startswith("Ref#") or s.startswith("Inst#") or s.startswith("<"):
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

    # Pre-register R_TRIG / F_TRIG instances for edge contacts in this network
    edge_map: dict[str, str] = {}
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

        if kind != "Call" and (name_low in _CONTACT_NAMES or name_low in _OR_NAMES):
            # Register contact variable even if not terminal.
            if name_low in _CONTACT_NAMES:
                raw_op = _primary_operand(el)
                if raw_op:
                    record_var(raw_op, _infer_var_type("operand", raw_op, pin_types.get("operand", "")))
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
            src_dt = _infer_var_type("in", raw_in, pin_types.get("in", ""))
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
        if not direction_todo_note and not neg_kinematics and kind == "Call" and name_up not in _SYSMAC_MOTION_MAP:
            todo = f"NW{idx:02d}: Map vendor FB '{name}' ({inst_ident}) to Sysmac Studio equivalent."
            lines.append(f"(* TODO: {todo} *)")
            todo_items.append(todo)

    if has_ld_edge_note:
        ld_lines.append("> Note: Sysmac Studio LD supports inline edge contacts (`↑`/`↓`) directly on contacts instead of separate `R_TRIG`/`F_TRIG` blocks.")

    return lines, ld_lines


def generate_sysmac_migration(project: dict[str, Any]) -> dict[str, str]:
    """
    Generate Sysmac Studio (Omron NJ/NX) migration pack artifacts:
      - sysmac_program.st
      - global_variables.csv
      - migration_checklist.md
    """
    proj_name = project.get("project_name") or "ExtractedProject"
    tia_ver = (project.get("metadata") or {}).get("tia_version") or "Unknown"

    var_registry: dict[str, tuple[str, str]] = {}
    fb_instances: dict[str, str] = {}
    todo_items: list[str] = []

    # Seed Technology Object axes as _sAXIS_REF
    to_instances: list[str] = (project.get("technology_objects") or {}).get("instances") or []
    for to_name in to_instances:
        ident = _sanitize_ident(to_name)
        if "axis" in to_name.lower():
            var_registry[ident] = ("_sAXIS_REF", f"Technology Object axis ({to_name})")

    # Pre-scan all networks for declared FB instance names so forward references
    # (e.g., NW01 reading MC_MOVEVELOCITY_DB_3.InVelocity) preserve dot-access.
    known_fb_instances: dict[str, str] = {}
    for nw in project.get("networks") or []:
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
        f"- **Networks:** {len(project.get('networks') or [])}",
        "",
        "Paste global tags from `global_variables.csv` into **Global Variables** and FB instances from `local_variables.csv` into the POU **Internals** tab.",
        "",
    ]
    for nw in project.get("networks") or []:
        st_nw, ld_nw = _translate_network(nw, var_registry, fb_instances, known_fb_instances, todo_items)
        body_blocks.extend(st_nw)
        body_blocks.append("")
        ld_guide_lines.extend(ld_nw)
        ld_guide_lines.append("")

    st_blocks: list[str] = [
        f"(* Sysmac Studio (Omron NJ/NX) Migration ST — Project: {proj_name} (TIA {tia_ver}) *)",
        "",
    ]
    if fb_instances:
        st_blocks.append("VAR")
        for inst_name in sorted(fb_instances):
            st_blocks.append(f"    {inst_name} : {fb_instances[inst_name]};")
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
        lwriter.writerow([inst_name, fb_type, "", "", "False", "False", "DoNotPublish", cmt])
    local_csv = local_buf.getvalue()

    # global_variables.csv
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(["Name", "DataType", "InitialValue", "AT", "Retain", "Constant", "NetworkPublish", "Comment"])
    for vname in sorted(var_registry):
        dtype, comment = var_registry[vname]
        writer.writerow([vname, dtype, "", "", "False", "False", "DoNotPublish", comment])
    global_csv = csv_buf.getvalue()

    # migration_checklist.md
    chk: list[str] = [
        f"# Sysmac Studio Migration Checklist: {proj_name}",
        "",
        f"- **Source TIA Version:** {tia_ver}",
        f"- **Networks Translated:** {len(project.get('networks') or [])}",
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

    return {
        "sysmac_program.st": sysmac_st,
        "local_variables.csv": local_csv,
        "global_variables.csv": global_csv,
        "sysmac_ladder_guide.md": "\n".join(ld_guide_lines).rstrip() + "\n",
        "migration_checklist.md": "\n".join(chk),
    }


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
