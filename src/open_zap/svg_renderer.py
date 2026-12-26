"""
svg_renderer.py — Standalone, zero-dependency SVG Ladder Diagram renderer
for extracted open-zap networks (matching crisp engineering IEC style).
"""

from __future__ import annotations

import html
import re
from collections import deque
from pathlib import Path
from typing import Any

# Layout constants (px)
_MARGIN_X = 24
_HEADER_H = 44
_RUNG_GAP = 12
_RUNG_PAD_TOP = 18
_RUNG_PAD_BOT = 14
_GUTTER_W = 42
_RAIL_PAD = 22
_CONTACT_W = 128
_COIL_W = 128
_FB_MIN_W = 148
_FB_HEADER_H = 26
_FB_PAD_BOTTOM = 12
_PIN_ROW_H = 22
_WIRED_PIN_GAP = 48.0
_ROW_H = 56
_COL_GAP = 26
_CHAR_W = 7.2
_PIN_LABEL_GAP = 10
_MIN_LAD_WIDTH = 960.0
_FONT_STACK = 'ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace'

_CONTACT_NAMES = {"contact", "pcontact", "ncontact", "nc_contact", "nocontact", "nccontact"}
_COIL_NAMES = {
    "coil",
    "scoil",
    "rcoil",
    "setcoil",
    "resetcoil",
    "trcoil",
    "svcoil",
    "ilcoil",
    "ncoil",
    "pcoil",
    "resetiectimercoil",
    "rt",
    "jump",
    "jmp",
    "jumpn",
    "jmpn",
    "return",
    "ret",
}
_NOT_NAMES = {"not"}
_IEC_TIMER_COUNTER_NAMES = {"ton", "tof", "tp", "tonr", "ctu", "ctd", "ctud"}
_OR_NAMES = {"o", "or"}
_OUTPUT_PIN_RE = re.compile(r"^out\d*$", re.IGNORECASE)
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
_POWER_PINS = {"en", "in", "power", "pre", "req"}


def _fmt_pin_label(pin_name: str) -> str:
    low = pin_name.strip().lower()
    if low == "en":
        return "EN"
    if low == "eno":
        return "ENO"
    return pin_name


def _is_output_pin(pin_name: str, pcon_out_pins: set[str]) -> bool:
    if pin_name in pcon_out_pins:
        return True
    low = pin_name.strip().lower()
    return low in _OUTPUT_PIN_HINTS or bool(_OUTPUT_PIN_RE.match(low))


def _esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _theme_css(theme: str) -> str:
    t = (theme or "light").strip().lower()
    if t == "light":
        return "\n".join(
            [
                "  .bg { fill: var(--svg-bg, #FFFFFF); }",
                "  .hdr-bg { fill: var(--svg-hdr-bg, #E8EEF5); }",
                "  .hdr-line { stroke: var(--svg-hdr-line, #CFD5DE); stroke-width: 1; }",
                f"  .hdr-title {{ font-family: {_FONT_STACK}; font-size: 13px; font-weight: 700; fill: var(--svg-hdr-title, #1E242B); }}",
                "  .badge-bg { fill: var(--svg-badge-bg, #2563EB); }",
                f"  .badge-txt {{ font-family: {_FONT_STACK}; font-size: 10px; font-weight: 700; fill: var(--svg-badge-txt, #FFFFFF); }}",
                "  .rung-card { fill: var(--svg-bg, #FFFFFF); stroke: var(--svg-hdr-line, #CFD5DE); stroke-width: 1; }",
                "  .rung-hdr { fill: var(--svg-hdr-bg, #F1F5F9); stroke: var(--svg-hdr-line, #CFD5DE); stroke-width: 1; }",
                "  .rung-num-bg { fill: var(--svg-box-hdr, #E2E8F0); }",
                f"  .rung-num {{ font-family: {_FONT_STACK}; font-size: 11px; font-weight: 700; fill: var(--svg-pin-lbl, #525D6B); }}",
                f"  .rung-title {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: var(--svg-var-lbl, #1E242B); }}",
                f"  .rung-nid {{ font-family: {_FONT_STACK}; font-size: 10.5px; fill: var(--svg-pin-lbl, #525D6B); }}",
                "  .rail { stroke: var(--svg-rail, #1E242B); stroke-width: 2.5; stroke-linecap: square; }",
                "  .wire { stroke: var(--svg-wire, #525D6B); stroke-width: 1.6; fill: none; }",
                "  .sym { stroke: var(--svg-sym, #1E242B); stroke-width: 2; fill: none; }",
                f"  .sym-accent {{ font-family: {_FONT_STACK}; font-size: 12px; font-weight: 700; fill: var(--svg-sym-accent, #2563EB); }}",
                f"  .var-lbl {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 600; fill: var(--svg-var-lbl, #1E242B); }}",
                f"  .pin-var {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 600; fill: var(--svg-var-lbl, #1E242B); }}",
                f"  .pin-lbl {{ font-family: {_FONT_STACK}; font-size: 10.5px; font-weight: 500; fill: var(--svg-pin-lbl, #525D6B); }}",
                "  .fb-box { fill: var(--svg-box, #FFFFFF); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.5; }",
                "  .fb-hdr { fill: var(--svg-box-hdr, #E2E8F0); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.2; }",
                f"  .fb-def {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: var(--svg-box-title, #1E242B); }}",
                f"  .fb-inst {{ font-family: {_FONT_STACK}; font-size: 10.5px; font-weight: 600; fill: var(--svg-inst-lbl, #525D6B); }}",
                "  .fn-box { fill: var(--svg-box, #FFFFFF); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.5; }",
                "  .fn-hdr { fill: var(--svg-box-hdr, #E2E8F0); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.2; }",
                f"  .fn-def, .fn-title {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: var(--svg-box-title, #1E242B); }}",
                "  .neg-dot { fill: var(--svg-neg-dot, #FFFFFF); stroke: var(--svg-sym, #1E242B); stroke-width: 1.6; }",
            ]
        )
    if t == "dark":
        return "\n".join(
            [
                "  .bg { fill: #2D3540; }",
                "  .hdr-bg { fill: #252B33; }",
                "  .hdr-line { stroke: #38414D; stroke-width: 1; }",
                f"  .hdr-title {{ font-family: {_FONT_STACK}; font-size: 13px; font-weight: 700; fill: #E2E6EC; }}",
                "  .badge-bg { fill: #2563EB; }",
                f"  .badge-txt {{ font-family: {_FONT_STACK}; font-size: 10px; font-weight: 700; fill: #FFFFFF; }}",
                "  .rung-card { fill: #252B33; stroke: #38414D; stroke-width: 1; }",
                "  .rung-hdr { fill: #252B33; stroke: #38414D; stroke-width: 1; }",
                "  .rung-num-bg { fill: #333C48; }",
                f"  .rung-num {{ font-family: {_FONT_STACK}; font-size: 11px; font-weight: 700; fill: #E2E6EC; }}",
                f"  .rung-title {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: #E2E6EC; }}",
                f"  .rung-nid {{ font-family: {_FONT_STACK}; font-size: 10.5px; fill: #98A2B3; }}",
                "  .rail { stroke: #CBD5E1; stroke-width: 2.5; stroke-linecap: square; }",
                "  .wire { stroke: #98A2B3; stroke-width: 1.6; fill: none; }",
                "  .sym { stroke: #E2E6EC; stroke-width: 2; fill: none; }",
                f"  .sym-accent {{ font-family: {_FONT_STACK}; font-size: 12px; font-weight: 700; fill: #60A5FA; }}",
                f"  .var-lbl {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 600; fill: #E2E6EC; }}",
                f"  .pin-var {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 600; fill: #E2E6EC; }}",
                f"  .pin-lbl {{ font-family: {_FONT_STACK}; font-size: 10.5px; font-weight: 500; fill: #98A2B3; }}",
                "  .fb-box { fill: #252B33; stroke: #98A2B3; stroke-width: 1.5; }",
                "  .fb-hdr { fill: #333C48; stroke: #98A2B3; stroke-width: 1.2; }",
                f"  .fb-def {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: #E2E6EC; }}",
                f"  .fb-inst {{ font-family: {_FONT_STACK}; font-size: 10.5px; font-weight: 600; fill: #93C5FD; }}",
                "  .fn-box { fill: #252B33; stroke: #98A2B3; stroke-width: 1.5; }",
                "  .fn-hdr { fill: #333C48; stroke: #98A2B3; stroke-width: 1.2; }",
                f"  .fn-def, .fn-title {{ font-family: {_FONT_STACK}; font-size: 11.5px; font-weight: 700; fill: #E2E6EC; }}",
                "  .neg-dot { fill: #2D3540; stroke: #E2E6EC; stroke-width: 1.6; }",
            ]
        )
    raise ValueError(f"Unsupported SVG theme: {theme!r} (expected 'light' or 'dark')")


def _classify(el: dict[str, Any]) -> str:
    kind = el.get("kind", "Part")
    name = (el.get("name") or "").strip().lower()
    if kind == "Call":
        return "block"
    if name in _CONTACT_NAMES:
        return "contact"
    if name in _COIL_NAMES:
        return "coil"
    if name in _NOT_NAMES:
        return "not"
    if name in _OR_NAMES:
        if any(str(v).strip() for v in (el.get("pins") or {}).values()):
            return "block"
        return "or"
    return "block"


def _primary_operand(el: dict[str, Any]) -> str:
    pins: dict[str, str] = el.get("pins") or {}
    for key in ("operand", "in", "bit", "Operand", "label", "Label"):
        if pins.get(key):
            return str(pins[key])
    for val in pins.values():
        if val:
            return str(val)
    return ""


def _split_block_pins(
    el: dict[str, Any],
    pcon_in_pins: list[str] | set[str],
    pcon_out_pins: set[str],
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    pins: dict[str, str] = el.get("pins") or {}
    in_pins: list[tuple[str, str]] = []
    out_pins: list[tuple[str, str]] = []
    seen_in: set[str] = set()
    seen_out: set[str] = set()
    wired_in_set = set(pcon_in_pins)

    name_low = (el.get("name") or "").strip().lower()
    has_en = any(p.strip().lower() == "en" for p in pcon_in_pins) or any(
        p.strip().lower() == "en" for p in pins
    )
    has_eno = any(p.strip().lower() == "eno" for p in pcon_out_pins) or any(
        p.strip().lower() == "eno" for p in pins
    )
    has_pre = any(p.strip().lower() == "pre" for p in pcon_in_pins) or any(
        p.strip().lower() == "pre" for p in pins
    )
    omit_synthetic_en_eno = (
        ((name_low in _IEC_TIMER_COUNTER_NAMES) or has_pre)
        and not has_en
        and not has_eno
    )

    if has_pre and not has_en and not has_eno:
        pre_key = next((p for p in pcon_in_pins if p.strip().lower() == "pre"), None)
        if pre_key is None:
            pre_key = next((p for p in pins if p.strip().lower() == "pre"), None)
        if pre_key is not None:
            val = "" if pre_key in wired_in_set else str(pins.get(pre_key, ""))
            in_pins.append((pre_key, val))
            seen_in.add(pre_key)

        out_key = next((p for p in pcon_out_pins if p.strip().lower() == "out"), None)
        if out_key is None:
            out_key = next((p for p in pins if p.strip().lower() == "out"), None)
        if out_key is not None:
            out_pins.append((out_key, str(pins.get(out_key, ""))))
            seen_out.add(out_key)
    elif omit_synthetic_en_eno:
        in_key = next(
            (p for cand in ("in", "cu", "cd", "clk", "s", "s1") for p in pcon_in_pins if p.strip().lower() == cand),
            None,
        )
        if in_key is None:
            in_key = next(
                (p for cand in ("in", "cu", "cd", "clk", "s", "s1") for p in pins if p.strip().lower() == cand),
                None,
            )
        if in_key is not None:
            val = "" if in_key in wired_in_set else str(pins.get(in_key, ""))
            in_pins.append((in_key, val))
            seen_in.add(in_key)

        out_key = next(
            (p for cand in ("q", "qu", "qd", "out") for p in pcon_out_pins if p.strip().lower() == cand),
            None,
        )
        if out_key is None:
            out_key = next(
                (p for cand in ("q", "qu", "qd", "out") for p in pins if p.strip().lower() == cand),
                None,
            )
        if out_key is not None:
            out_pins.append((out_key, str(pins.get(out_key, ""))))
            seen_out.add(out_key)
    else:
        # Pin EN/en to left row 0.
        en_key = next((p for p in pcon_in_pins if p.strip().lower() == "en"), None)
        if en_key is None:
            en_key = next((p for p in pins if p.strip().lower() == "en"), None)
        if en_key is not None:
            val = "" if en_key in wired_in_set else str(pins.get(en_key, ""))
            in_pins.append((en_key, val))
            seen_in.add(en_key)
        else:
            in_pins.append(("EN", ""))
            seen_in.add("EN")

        # Reserve right row 0 for ENO/eno (aligned with EN on left row 0).
        eno_key = next((p for p in pcon_out_pins if p.strip().lower() == "eno"), None)
        if eno_key is None:
            eno_key = next((p for p in pins if p.strip().lower() == "eno"), None)
        if eno_key is not None:
            out_pins.append((eno_key, str(pins.get(eno_key, ""))))
            seen_out.add(eno_key)
        else:
            out_pins.append(("ENO", ""))
            seen_out.add("ENO")

    for p, val in pins.items():
        if p in seen_in or p in seen_out:
            continue
        if _is_output_pin(p, pcon_out_pins):
            out_pins.append((p, str(val)))
            seen_out.add(p)
        else:
            # Omit static operand text when the pin is driven by a ladder wire.
            in_pins.append((p, "" if p in wired_in_set else str(val)))
            seen_in.add(p)

    # Preserve ladder-wired non-EN input pins that have no static <OCon> operand.
    for p in pcon_in_pins:
        if p not in seen_in and p not in seen_out and not _is_output_pin(p, pcon_out_pins):
            in_pins.append((p, ""))
            seen_in.add(p)

    for p in sorted(pcon_out_pins):
        if p not in seen_out:
            out_pins.append((p, str(pins.get(p, ""))))
            seen_out.add(p)

    return in_pins, out_pins


def _compute_columns(
    elements: list[dict[str, Any]],
    powerrail_uids: set[str],
    pcon_links: list[dict[str, Any]],
) -> dict[str, int]:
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
    q: deque[str] = deque()
    for u in uids:
        if u in powerrail_uids or indeg[u] == 0:
            col[u] = 0
            q.append(u)

    while q:
        u = q.popleft()
        for v in adj[u]:
            cand = col[u] + 1
            if v not in col or cand > col[v]:
                col[v] = cand
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    for u in uids:
        if u not in col:
            col[u] = 0
    return col


def _assign_rows(
    elements: list[dict[str, Any]],
    col_map: dict[str, int],
    powerrail_uids: set[str],
    pcon_links: list[dict[str, Any]],
) -> tuple[dict[str, int], dict[str, int]]:
    """
    Assign distinct horizontal rows to parallel branches so OR merges and fan-out
    splits never overlap or route wires across intermediate contacts/coils.
    Returns (row_map, or_powerrail_row_map).
    """
    uids = [str(el["uid"]) for el in elements]
    uid_order = {u: i for i, u in enumerate(uids)}
    kind_by_uid = {str(el["uid"]): _classify(el) for el in elements}

    out_edges: dict[str, list[str]] = {u: [] for u in uids}
    in_edges: dict[str, list[str]] = {u: [] for u in uids}
    for lnk in pcon_links:
        src = str(lnk.get("from_uid", ""))
        dst = str(lnk.get("to_uid", ""))
        if src in out_edges and dst in in_edges and src != dst:
            if dst not in out_edges[src]:
                out_edges[src].append(dst)
            if src not in in_edges[dst]:
                in_edges[dst].append(src)

    for u in uids:
        out_edges[u].sort(key=lambda v: uid_order[v])
        in_edges[u].sort(key=lambda v: uid_order[v])

    # Topological order preserving element order for ties
    indeg = {u: len(in_edges[u]) for u in uids}
    ready = [u for u in uids if indeg[u] == 0]
    topo: list[str] = []
    while ready:
        ready.sort(key=lambda u: uid_order[u])
        u = ready.pop(0)
        topo.append(u)
        for v in out_edges[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                ready.append(v)
    for u in uids:
        if u not in topo:
            topo.append(u)

    occupied: set[tuple[int, int]] = set()

    def lane_free(c_start: int, c_end: int, r: int) -> bool:
        return all((c, r) not in occupied for c in range(c_start, c_end + 1))

    def reserve_lane(c_start: int, c_end: int, r: int) -> None:
        for c in range(c_start, c_end + 1):
            occupied.add((c, r))

    row_map: dict[str, int] = {}
    or_pr_row: dict[str, int] = {}

    # Pre-reserve Powerrail -> Box.EN lanes so upstream contacts feeding non-EN
    # pins (e.g. Contact -> MC_POWER.Enable) are placed on separate rows below EN.
    for u in topo:
        if kind_by_uid[u] == "block" and u in powerrail_uids and in_edges[u]:
            cu = col_map.get(u, 0)
            r = 0
            while not lane_free(0, cu, r):
                r += 1
            row_map[u] = r
            reserve_lane(0, cu, r)

    for u in topo:
        cu = col_map.get(u, 0)
        if kind_by_uid[u] == "or":
            branch_rows = [row_map[s] for s in in_edges[u] if s in row_map]
            if u in powerrail_uids:
                r_pr = 0
                while r_pr in branch_rows or not lane_free(0, cu, r_pr):
                    r_pr += 1
                reserve_lane(0, cu, r_pr)
                or_pr_row[u] = r_pr
                branch_rows.append(r_pr)
            if branch_rows:
                row_map[u] = min(branch_rows)
            else:
                r = 0
                while not lane_free(cu, cu, r):
                    r += 1
                row_map[u] = r
            reserve_lane(cu, cu, row_map[u])
        elif u not in row_map:
            c_start = 0 if u in powerrail_uids else cu
            r = 0
            while not lane_free(c_start, cu, r):
                r += 1
            row_map[u] = r
            reserve_lane(c_start, cu, r)

        ru = row_map[u]
        for idx, v in enumerate(out_edges[u]):
            cv = col_map.get(v, 0)
            if kind_by_uid[v] == "or":
                if cv > cu + 1:
                    reserve_lane(cu + 1, cv - 1, ru)
                continue
            if v not in row_map:
                start_r = ru if idx == 0 else ru + 1
                r = start_r
                while not lane_free(cu + 1, cv, r):
                    r += 1
                row_map[v] = r
                reserve_lane(cu + 1, cv, r)

    return row_map, or_pr_row


def _measure_node(
    el: dict[str, Any],
    pcon_in_pins: list[str] | set[str],
    pcon_out_pins: set[str],
) -> dict[str, Any]:
    kind = _classify(el)
    if kind == "contact":
        lbl = _primary_operand(el)
        w = max(_CONTACT_W, len(lbl) * _CHAR_W + 24.0)
        return {
            "kind": kind,
            "el": el,
            "w": w,
            "h": 46.0,
            "left_lbl_w": 0.0,
            "right_lbl_w": 0.0,
            "above_power": 32.0,
            "below_power": 24.0,
        }
    if kind == "not":
        return {
            "kind": kind,
            "el": el,
            "w": _CONTACT_W,
            "h": 46.0,
            "left_lbl_w": 0.0,
            "right_lbl_w": 0.0,
            "above_power": 32.0,
            "below_power": 24.0,
        }
    if kind == "coil":
        lbl = _primary_operand(el)
        w = max(_COIL_W, len(lbl) * _CHAR_W + 24.0)
        return {
            "kind": kind,
            "el": el,
            "w": w,
            "h": 46.0,
            "left_lbl_w": 0.0,
            "right_lbl_w": 0.0,
            "above_power": 32.0,
            "below_power": 24.0,
        }
    if kind == "or":
        return {
            "kind": kind,
            "el": el,
            "w": 0.0,
            "h": 0.0,
            "left_lbl_w": 0.0,
            "right_lbl_w": 0.0,
            "above_power": 20.0,
            "below_power": 20.0,
        }

    in_pins, out_pins = _split_block_pins(el, pcon_in_pins, pcon_out_pins)
    max_in_lbl = max((len(p) for p, _ in in_pins), default=0)
    max_out_lbl = max((len(p) for p, _ in out_pins), default=0)
    max_in_var = max((len(v) for _, v in in_pins if v), default=0)
    max_out_var = max((len(v) for _, v in out_pins if v), default=0)
    name = el.get("name") or "Block"
    inst = el.get("instance") or ""

    inner_w = max(
        _FB_MIN_W,
        len(name) * _CHAR_W + 28.0,
        (max_in_lbl + max_out_lbl) * _CHAR_W + 34.0,
    )
    pcon_in_set = set(pcon_in_pins)
    in_pin_offsets: list[float] = []
    if in_pins:
        y_off = _FB_HEADER_H + _PIN_ROW_H * 0.5
        in_pin_offsets.append(y_off)
        last_wired_y: float | None = y_off if in_pins[0][0] in pcon_in_set else None
        for i in range(1, len(in_pins)):
            pname = in_pins[i][0]
            is_wired = pname in pcon_in_set
            step = _PIN_ROW_H
            if is_wired and last_wired_y is not None:
                needed = last_wired_y + _WIRED_PIN_GAP
                if y_off + step < needed:
                    step = needed - y_off
            y_off += step
            in_pin_offsets.append(y_off)
            if is_wired:
                last_wired_y = y_off
    in_bottom = (in_pin_offsets[-1] + _PIN_ROW_H * 0.5) if in_pin_offsets else (_FB_HEADER_H + _PIN_ROW_H)
    out_bottom = _FB_HEADER_H + max(len(out_pins), 1) * _PIN_ROW_H
    box_h = max(in_bottom, out_bottom) + _FB_PAD_BOTTOM
    left_lbl_w = (max_in_var * _CHAR_W + _PIN_LABEL_GAP) if max_in_var else 14.0
    right_lbl_w = (max_out_var * _CHAR_W + _PIN_LABEL_GAP) if max_out_var else 14.0
    top_pad = 34.0 if inst else 20.0
    en_offset = in_pin_offsets[0] if in_pin_offsets else (_FB_HEADER_H + _PIN_ROW_H * 0.5)
    return {
        "kind": "block",
        "el": el,
        "w": inner_w,
        "h": box_h,
        "in_pins": in_pins,
        "in_pin_offsets": in_pin_offsets,
        "out_pins": out_pins,
        "left_lbl_w": left_lbl_w,
        "right_lbl_w": right_lbl_w,
        "top_pad": top_pad,
        "en_offset": en_offset,
        "above_power": top_pad + en_offset,
        "below_power": (box_h - en_offset) + 14.0,
    }


def _layout_network(network: dict[str, Any]) -> dict[str, Any]:
    elements: list[dict[str, Any]] = network.get("elements") or []
    wires: list[dict[str, Any]] = network.get("wires") or []

    powerrail_uids: set[str] = set()
    pcon_links: list[dict[str, Any]] = []
    pcon_in_by_uid: dict[str, list[str]] = {}
    pcon_out_by_uid: dict[str, set[str]] = {}
    incoming_edges: dict[str, list[tuple[str, str, str]]] = {}

    for w in wires:
        for pr in w.get("powerrail_links", []):
            to_uid = str(pr.get("to_uid", ""))
            to_pin = str(pr.get("to_pin") or "")
            if to_uid:
                powerrail_uids.add(to_uid)
                if to_pin:
                    dst_list = pcon_in_by_uid.setdefault(to_uid, [])
                    if to_pin not in dst_list:
                        dst_list.append(to_pin)
        for lnk in w.get("pcon_links", []):
            pcon_links.append(lnk)
            src = str(lnk.get("from_uid", ""))
            src_pin = str(lnk.get("from_pin") or "out")
            dst = str(lnk.get("to_uid", ""))
            dst_pin = str(lnk.get("to_pin") or "in")
            pcon_out_by_uid.setdefault(src, set()).add(src_pin)
            dst_list = pcon_in_by_uid.setdefault(dst, [])
            if dst_pin not in dst_list:
                dst_list.append(dst_pin)
            incoming_edges.setdefault(dst, []).append((src, src_pin, dst_pin))

    if not powerrail_uids and elements:
        has_in = set(incoming_edges.keys())
        for el in elements:
            u = str(el["uid"])
            if u not in has_in:
                powerrail_uids.add(u)

    if not elements:
        return {
            "network": network,
            "nodes": [],
            "col_widths": [160.0],
            "num_rows": 1,
            "rung_h": 92.0,
            "powerrail_uids": powerrail_uids,
            "pcon_links": pcon_links,
            "pcon_out_by_uid": pcon_out_by_uid,
            "row_heights": [64.0],
        }

    col_map = _compute_columns(elements, powerrail_uids, pcon_links)
    row_map, or_pr_row = _assign_rows(elements, col_map, powerrail_uids, pcon_links)
    num_cols = max(col_map.values(), default=0) + 1
    col_widths = [0.0] * num_cols
    row_above: dict[int, float] = {}
    row_below: dict[int, float] = {}
    nodes: list[dict[str, Any]] = []

    for el in elements:
        u = str(el["uid"])
        c = col_map.get(u, 0)
        r = row_map.get(u, 0)
        meta = _measure_node(el, pcon_in_by_uid.get(u, []), pcon_out_by_uid.get(u, set()))
        meta["uid"] = u
        meta["col"] = c
        meta["row"] = r
        if u in or_pr_row:
            meta["pr_row"] = or_pr_row[u]
        cell_w = 14.0 if meta["kind"] == "or" else (meta["left_lbl_w"] + meta["w"] + meta["right_lbl_w"] + 16.0)
        col_widths[c] = max(col_widths[c], cell_w)
        row_above[r] = max(row_above.get(r, 32.0), meta["above_power"])
        row_below[r] = max(row_below.get(r, 24.0), meta["below_power"])
        nodes.append(meta)

    for r_pr in or_pr_row.values():
        row_above.setdefault(r_pr, 32.0)
        row_below.setdefault(r_pr, 24.0)

    num_rows = max(row_above.keys(), default=0) + 1
    row_above_list = [row_above.get(r, 32.0) for r in range(num_rows)]
    rh_list = [max(_ROW_H, row_above_list[r] + row_below.get(r, 24.0)) for r in range(num_rows)]
    rung_h = _RUNG_PAD_TOP + sum(rh_list) + _RUNG_PAD_BOT
    return {
        "network": network,
        "nodes": nodes,
        "col_widths": col_widths,
        "num_rows": num_rows,
        "row_heights": rh_list,
        "row_above": row_above_list,
        "rung_h": rung_h,
        "powerrail_uids": powerrail_uids,
        "pcon_links": pcon_links,
        "pcon_out_by_uid": pcon_out_by_uid,
    }


def _isa_header_parts(svg_w: float, title: str, badge: str) -> list[str]:
    """Return canonical 44px ISA-101 schematic header strip matching open-awl and open-smc2."""
    badge_w = max(38, int(len(badge) * 7.5 + 16))
    badge_x = max(_MARGIN_X, svg_w - _MARGIN_X - badge_w)
    return [
        '<g class="svg-hdr">',
        f'<rect class="hdr-bg" x="0" y="0" width="{svg_w:.0f}" height="{_HEADER_H}" />',
        f'<line class="hdr-line" x1="0" y1="{_HEADER_H}" x2="{svg_w:.0f}" y2="{_HEADER_H}" />',
        f'<text class="hdr-title" x="{_MARGIN_X}" y="27">{_esc(title)}</text>',
        f'<rect class="badge-bg" x="{badge_x:.0f}" y="12" width="{badge_w}" height="20" rx="3" />',
        f'<text class="badge-txt" x="{badge_x + badge_w / 2:.1f}" y="26" text-anchor="middle">{_esc(badge)}</text>',
        '</g>',
    ]


def _render_rung_svg(
    lay: dict[str, Any],
    top_y: float,
    svg_w: float,
    left_rail_x: float,
    right_rail_x: float,
    *,
    show_inner_hdr: bool = True,
) -> list[str]:
    nw = lay["network"]
    idx = int(nw.get("index", 1))
    nid = nw.get("nid")
    rung_h = lay["rung_h"]
    nodes: list[dict[str, Any]] = lay["nodes"]
    col_widths: list[float] = lay["col_widths"]
    row_heights: list[float] = lay["row_heights"]
    row_above: list[float] = lay.get("row_above") or [32.0] * len(row_heights)
    powerrail_uids: set[str] = lay["powerrail_uids"]
    pcon_links: list[dict[str, Any]] = lay["pcon_links"]
    pcon_out_by_uid: dict[str, set[str]] = lay["pcon_out_by_uid"]

    parts: list[str] = [f'<g id="network-{idx:02d}">']
    if show_inner_hdr:
        parts.append(
            f'  <rect class="rung-card" x="12" y="{top_y:.1f}" rx="6" ry="6" '
            f'width="{svg_w - 24:.1f}" height="{rung_h:.1f}" />'
        )
        # Network header bar (stacked multi-network sheet only)
        parts.append(
            f'  <rect class="rung-hdr" x="12" y="{top_y:.1f}" rx="6" ry="6" '
            f'width="{svg_w - 24:.1f}" height="28" />'
        )
        parts.append(f'  <rect class="rung-num-bg" x="18" y="{top_y + 4:.1f}" width="32" height="20" rx="4" ry="4" />')
        parts.append(
            f'  <text class="rung-num" x="34" y="{top_y + 18:.1f}" text-anchor="middle">{idx:02d}</text>'
        )
        parts.append(
            f'  <text class="rung-title" x="60" y="{top_y + 18:.1f}">Network {idx:02d}</text>'
        )
        if nid:
            parts.append(
                f'  <text class="rung-nid" x="{svg_w - 24:.1f}" y="{top_y + 18:.1f}" text-anchor="end">'
                f'NID: {_esc(nid)}</text>'
            )
        rail_top = top_y + 34.0
        rail_bot = top_y + rung_h - 10.0
    else:
        rail_top = top_y + 8.0
        rail_bot = top_y + rung_h - 8.0
    parts.append(
        f'  <line class="rail" x1="{left_rail_x:.1f}" y1="{rail_top:.1f}" x2="{left_rail_x:.1f}" y2="{rail_bot:.1f}" />'
    )
    parts.append(
        f'  <line class="rail" x1="{right_rail_x:.1f}" y1="{rail_top:.1f}" x2="{right_rail_x:.1f}" y2="{rail_bot:.1f}" />'
    )

    if not nodes:
        parts.append(
            f'  <line class="wire" x1="{left_rail_x:.1f}" y1="{(rail_top + rail_bot)/2:.1f}" '
            f'x2="{right_rail_x:.1f}" y2="{(rail_top + rail_bot)/2:.1f}" />'
        )
        parts.append("</g>")
        return parts

    # Compute column X starts
    col_x: list[float] = []
    cx = left_rail_x + _RAIL_PAD
    for cw in col_widths:
        col_x.append(cx)
        cx += cw + _COL_GAP

    # Compute row Y base and power-flow baseline Y coordinates
    row_y_top: list[float] = []
    row_power_y: list[float] = []
    ry = top_y + _RUNG_PAD_TOP
    for r, rh in enumerate(row_heights):
        row_y_top.append(ry)
        row_power_y.append(ry + row_above[r])
        ry += rh

    # Place nodes aligned on row_power_y[r]
    node_by_uid: dict[str, dict[str, Any]] = {}
    num_cols = len(col_widths)
    for n in nodes:
        u = n["uid"]
        c = n["col"]
        r = n["row"]
        cell_x = col_x[c]
        cell_w = col_widths[c]
        power_y = row_power_y[r]
        if n["kind"] == "block":
            n["x"] = cell_x + n["left_lbl_w"] + 8.0
            n["box_y"] = power_y - n["en_offset"]
            n["in_y"] = power_y
            n["out_y"] = power_y
            in_pin_y: dict[str, float] = {}
            in_offsets = n.get("in_pin_offsets") or []
            for i, (pin_name, _) in enumerate(n["in_pins"]):
                off = in_offsets[i] if i < len(in_offsets) else (_FB_HEADER_H + (i + 0.5) * _PIN_ROW_H)
                py = n["box_y"] + off
                in_pin_y[pin_name] = py
                in_pin_y[pin_name.strip().lower()] = py
            n["in_pin_y"] = in_pin_y
            out_pin_y: dict[str, float] = {}
            for i, (pin_name, _) in enumerate(n["out_pins"]):
                py = n["box_y"] + _FB_HEADER_H + (i + 0.5) * _PIN_ROW_H
                out_pin_y[pin_name] = py
                out_pin_y[pin_name.strip().lower()] = py
            n["out_pin_y"] = out_pin_y
        elif n["kind"] == "or":
            n["x"] = cell_x + cell_w * 0.5
            n["in_y"] = power_y
            n["out_y"] = power_y
        elif n["kind"] == "coil" and c == num_cols - 1:
            n["x"] = right_rail_x - _RAIL_PAD - n["w"]
            n["in_y"] = power_y
            n["out_y"] = power_y
        else:
            n["x"] = cell_x + (cell_w - n["w"]) * 0.5
            n["in_y"] = power_y
            n["out_y"] = power_y
        n["right_x"] = n["x"] + n["w"]
        node_by_uid[u] = n

    # Index incoming/outgoing pcon links for native OR merge & fan-out split routing
    in_links_by_uid: dict[str, list[dict[str, Any]]] = {}
    out_links_by_uid: dict[str, list[dict[str, Any]]] = {}
    for lnk in pcon_links:
        src_u = str(lnk.get("from_uid", ""))
        dst_u = str(lnk.get("to_uid", ""))
        if src_u in node_by_uid and dst_u in node_by_uid:
            out_links_by_uid.setdefault(src_u, []).append(lnk)
            in_links_by_uid.setdefault(dst_u, []).append(lnk)

    # Align upstream branches feeding non-EN box pins to the exact destination pin Y
    for n in nodes:
        if n["kind"] != "block":
            continue
        pin_y_map: dict[str, float] = n.get("in_pin_y") or {}
        row0_pin = (n["in_pins"][0][0].strip().lower()) if n.get("in_pins") else ""
        snapped_by_col: dict[int, list[float]] = {}
        for lnk in in_links_by_uid.get(n["uid"], []):
            dst_pin = str(lnk.get("to_pin") or "in")
            dst_low = dst_pin.strip().lower()
            if dst_low in ("en", "pre") or (dst_low and dst_low == row0_pin) or dst_pin not in pin_y_map:
                continue
            target_y = pin_y_map[dst_pin]
            src_u = str(lnk.get("from_uid", ""))
            src = node_by_uid.get(src_u)
            if src is None or src["row"] == n["row"]:
                continue
            col_ys = snapped_by_col.setdefault(src["col"], [])
            if any(abs(target_y - prev_y) < 44.0 for prev_y in col_ys):
                continue
            if len(out_links_by_uid.get(src_u, [])) == 1:
                col_ys.append(target_y)
                branch_row = src["row"]
                cur = src
                visited_b: set[str] = set()
                while cur is not None and cur["uid"] not in visited_b and cur["row"] == branch_row:
                    visited_b.add(cur["uid"])
                    cur["in_y"] = target_y
                    cur["out_y"] = target_y
                    in_ls = in_links_by_uid.get(cur["uid"], [])
                    if len(in_ls) == 1:
                        prev_u = str(in_ls[0].get("from_uid", ""))
                        cur = node_by_uid.get(prev_u)
                    else:
                        cur = None

    # Draw power rail -> node wires
    for u in sorted(powerrail_uids):
        if u not in node_by_uid:
            continue
        dst = node_by_uid[u]
        pr_y = row_power_y[dst["pr_row"]] if "pr_row" in dst else dst["in_y"]
        parts.append(
            f'  <line class="wire" x1="{left_rail_x:.1f}" y1="{pr_y:.1f}" '
            f'x2="{dst["x"]:.1f}" y2="{pr_y:.1f}" />'
        )

    def _resolve_out_y(src_node: dict[str, Any], from_pin: Any) -> float:
        if src_node["kind"] == "block" and from_pin:
            fp = str(from_pin).strip()
            omap = src_node.get("out_pin_y") or {}
            if fp in omap:
                return omap[fp]
            if fp.lower() in omap:
                return omap[fp.lower()]
        return float(src_node["out_y"])

    def _resolve_in_y(dst_node: dict[str, Any], to_pin: Any) -> float:
        if dst_node["kind"] == "block" and to_pin:
            tp = str(to_pin).strip()
            imap = dst_node.get("in_pin_y") or {}
            if tp in imap:
                return imap[tp]
            if tp.lower() in imap:
                return imap[tp.lower()]
        return float(dst_node["in_y"])

    # Draw Part-to-Part orthogonal wires (with native OR merges & fan-out splits)
    handled_edges: set[tuple[str, str]] = set()

    # 1. Native OR merge junctions (no box, horizontal branches + vertical merge line)
    for n in nodes:
        if n["kind"] != "or":
            continue
        u = n["uid"]
        merge_x = n["x"]
        incoming_ys: list[float] = []
        if "pr_row" in n:
            incoming_ys.append(row_power_y[n["pr_row"]])
        for lnk in in_links_by_uid.get(u, []):
            src_u = str(lnk.get("from_uid", ""))
            src = node_by_uid[src_u]
            sy = _resolve_out_y(src, lnk.get("from_pin"))
            incoming_ys.append(sy)
            parts.append(
                f'  <line class="wire" x1="{src["right_x"]:.1f}" y1="{sy:.1f}" '
                f'x2="{merge_x:.1f}" y2="{sy:.1f}" />'
            )
            handled_edges.add((src_u, u))
        if len(incoming_ys) >= 2:
            parts.append(
                f'  <line class="wire" x1="{merge_x:.1f}" y1="{min(incoming_ys):.1f}" '
                f'x2="{merge_x:.1f}" y2="{max(incoming_ys):.1f}" />'
            )
        if incoming_ys:
            n["out_y"] = min(incoming_ys)
            n["in_y"] = min(incoming_ys)

    # 2. Fan-out split junctions (grouped by exact source output-pin Y)
    for n in nodes:
        u = n["uid"]
        outs = [lnk for lnk in out_links_by_uid.get(u, []) if (u, str(lnk.get("to_uid", ""))) not in handled_edges]
        by_src_y: dict[float, list[dict[str, Any]]] = {}
        for lnk in outs:
            sy = round(_resolve_out_y(n, lnk.get("from_pin")), 2)
            by_src_y.setdefault(sy, []).append(lnk)
        for sy, grp in by_src_y.items():
            if len(grp) < 2:
                continue
            targets = [node_by_uid[str(lnk["to_uid"])] for lnk in grp]
            target_ys = [_resolve_in_y(t, lnk.get("to_pin")) for t, lnk in zip(targets, grp)]
            min_dst_x = min(t["x"] for t in targets)
            split_x = min(n["right_x"] + _COL_GAP * 0.5, (n["right_x"] + min_dst_x) * 0.5)
            ys = [sy] + target_ys
            parts.append(
                f'  <line class="wire" x1="{n["right_x"]:.1f}" y1="{sy:.1f}" '
                f'x2="{split_x:.1f}" y2="{sy:.1f}" />'
            )
            parts.append(
                f'  <line class="wire" x1="{split_x:.1f}" y1="{min(ys):.1f}" '
                f'x2="{split_x:.1f}" y2="{max(ys):.1f}" />'
            )
            for t, ty in zip(targets, target_ys):
                parts.append(
                    f'  <line class="wire" x1="{split_x:.1f}" y1="{ty:.1f}" '
                    f'x2="{t["x"]:.1f}" y2="{ty:.1f}" />'
                )
                handled_edges.add((u, t["uid"]))

    # 3. Remaining single Part-to-Part wires
    for lnk in pcon_links:
        src_u = str(lnk.get("from_uid", ""))
        dst_u = str(lnk.get("to_uid", ""))
        if (src_u, dst_u) in handled_edges:
            continue
        if src_u not in node_by_uid or dst_u not in node_by_uid:
            continue
        src = node_by_uid[src_u]
        dst = node_by_uid[dst_u]
        x1 = src["right_x"]
        y1 = _resolve_out_y(src, lnk.get("from_pin"))
        x2 = dst["x"]
        y2 = _resolve_in_y(dst, lnk.get("to_pin"))
        if abs(y1 - y2) < 1.0:
            parts.append(f'  <line class="wire" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" />')
        else:
            mid_x = (x1 + x2) * 0.5
            parts.append(
                f'  <polyline class="wire" points="{x1:.1f},{y1:.1f} {mid_x:.1f},{y1:.1f} '
                f'{mid_x:.1f},{y2:.1f} {x2:.1f},{y2:.1f}" />'
            )

    # Connect terminal nodes (no outgoing pcon link) to right power rail
    for n in nodes:
        u = n["uid"]
        if u not in pcon_out_by_uid:
            parts.append(
                f'  <line class="wire" x1="{n["right_x"]:.1f}" y1="{n["out_y"]:.1f}" '
                f'x2="{right_rail_x:.1f}" y2="{n["out_y"]:.1f}" />'
            )

    # Render node glyphs
    for n in nodes:
        kind = n["kind"]
        el = n["el"]
        name_low = (el.get("name") or "").strip().lower()
        x = n["x"]
        w = n["w"]
        mid_x = x + w * 0.5
        y = n["in_y"]

        neg_pins_low = {p.strip().lower() for p in (el.get("negated_pins") or [])}

        if kind == "contact":
            lbl = _primary_operand(el)
            negated = (
                bool(el.get("negated"))
                or ("operand" in neg_pins_low)
                or ("in" in neg_pins_low)
                or name_low in ("nccontact", "nc_contact")
            )
            bar_gap = 12.0
            parts.append(f'  <line class="wire" x1="{x:.1f}" y1="{y:.1f}" x2="{mid_x - bar_gap:.1f}" y2="{y:.1f}" />')
            parts.append(f'  <line class="wire" x1="{mid_x + bar_gap:.1f}" y1="{y:.1f}" x2="{x + w:.1f}" y2="{y:.1f}" />')
            parts.append(f'  <line class="sym" x1="{mid_x - bar_gap:.1f}" y1="{y - 12:.1f}" x2="{mid_x - bar_gap:.1f}" y2="{y + 12:.1f}" />')
            parts.append(f'  <line class="sym" x1="{mid_x + bar_gap:.1f}" y1="{y - 12:.1f}" x2="{mid_x + bar_gap:.1f}" y2="{y + 12:.1f}" />')
            if negated:
                parts.append(f'  <line class="sym" x1="{mid_x - 8:.1f}" y1="{y + 10:.1f}" x2="{mid_x + 8:.1f}" y2="{y - 10:.1f}" />')
            if name_low == "pcontact":
                parts.append(f'  <text class="sym-accent" x="{mid_x:.1f}" y="{y + 4:.1f}" text-anchor="middle">P</text>')
            elif name_low == "ncontact":
                parts.append(f'  <text class="sym-accent" x="{mid_x:.1f}" y="{y + 4:.1f}" text-anchor="middle">N</text>')
            if lbl:
                parts.append(f'  <text class="var-lbl" x="{mid_x:.1f}" y="{y - 18:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        elif kind == "not":
            bar_gap = 18.0
            parts.append(f'  <line class="wire" x1="{x:.1f}" y1="{y:.1f}" x2="{mid_x - bar_gap:.1f}" y2="{y:.1f}" />')
            parts.append(f'  <line class="wire" x1="{mid_x + bar_gap:.1f}" y1="{y:.1f}" x2="{x + w:.1f}" y2="{y:.1f}" />')
            parts.append(f'  <line class="sym" x1="{mid_x - bar_gap:.1f}" y1="{y - 12:.1f}" x2="{mid_x - bar_gap:.1f}" y2="{y + 12:.1f}" />')
            parts.append(f'  <line class="sym" x1="{mid_x + bar_gap:.1f}" y1="{y - 12:.1f}" x2="{mid_x + bar_gap:.1f}" y2="{y + 12:.1f}" />')
            parts.append(f'  <text class="var-lbl" x="{mid_x:.1f}" y="{y + 4:.1f}" text-anchor="middle">NOT</text>')

        elif kind == "coil":
            lbl = _primary_operand(el)
            negated = (
                bool(el.get("negated"))
                or ("operand" in neg_pins_low)
                or ("in" in neg_pins_low)
            )
            coil_txt = ""
            if name_low in ("scoil", "setcoil"):
                coil_txt = "S"
            elif name_low in ("rcoil", "resetcoil"):
                coil_txt = "R"
            elif name_low == "trcoil":
                coil_txt = "#"
            elif name_low == "svcoil":
                coil_txt = "V"
            elif name_low == "ilcoil":
                coil_txt = "C"
            elif name_low in ("resetiectimercoil", "rt"):
                coil_txt = "RT"
            elif name_low in ("jump", "jmp"):
                coil_txt = "JMP"
            elif name_low in ("jumpn", "jmpn"):
                coil_txt = "JMPN"
            elif name_low in ("return", "ret"):
                coil_txt = "RET"

            arc_dx = 12.0 if len(coil_txt) >= 3 else 7.0
            wire_gap = arc_dx + 7.0
            parts.append(f'  <line class="wire" x1="{x:.1f}" y1="{y:.1f}" x2="{mid_x - wire_gap:.1f}" y2="{y:.1f}" />')
            parts.append(f'  <line class="wire" x1="{mid_x + wire_gap:.1f}" y1="{y:.1f}" x2="{x + w:.1f}" y2="{y:.1f}" />')
            parts.append(
                f'  <path class="sym" d="M {mid_x - arc_dx:.1f} {y - 12:.1f} A 13 13 0 0 0 {mid_x - arc_dx:.1f} {y + 12:.1f}" />'
            )
            parts.append(
                f'  <path class="sym" d="M {mid_x + arc_dx:.1f} {y - 12:.1f} A 13 13 0 0 1 {mid_x + arc_dx:.1f} {y + 12:.1f}" />'
            )
            if negated:
                parts.append(f'  <line class="sym" x1="{mid_x - 7:.1f}" y1="{y + 9:.1f}" x2="{mid_x + 7:.1f}" y2="{y - 9:.1f}" />')
            if coil_txt:
                parts.append(f'  <text class="sym-accent" x="{mid_x:.1f}" y="{y + 4:.1f}" text-anchor="middle">{coil_txt}</text>')
            if lbl:
                parts.append(f'  <text class="var-lbl" x="{mid_x:.1f}" y="{y - 18:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        elif kind == "or":
            # Native parallel branch junction already drawn via orthogonal wires above.
            continue

        else:
            # FB / FC / instruction box
            box_y = n["box_y"]
            box_h = n["h"]
            is_fb = bool(el.get("instance")) or el.get("kind") == "Call"
            box_cls = "fb-box" if is_fb else "fn-box"
            hdr_cls = "fb-hdr" if is_fb else "fn-hdr"
            def_cls = "fb-def" if is_fb else "fn-def"
            blk_name = el.get("name") or "Block"
            inst = el.get("instance") or ""

            if inst:
                parts.append(
                    f'  <text class="fb-inst" x="{mid_x:.1f}" y="{box_y - 7:.1f}" text-anchor="middle">{_esc(inst)}</text>'
                )
            parts.append(f'  <rect class="{box_cls}" x="{x:.1f}" y="{box_y:.1f}" width="{w:.1f}" height="{box_h:.1f}" rx="0" ry="0" />')
            parts.append(f'  <rect class="{hdr_cls}" x="{x:.1f}" y="{box_y:.1f}" width="{w:.1f}" height="{_FB_HEADER_H:.1f}" rx="0" ry="0" />')
            parts.append(
                f'  <text class="{def_cls}" x="{mid_x:.1f}" y="{box_y + 17:.1f}" text-anchor="middle">{_esc(blk_name)}</text>'
            )

            in_offsets = n.get("in_pin_offsets") or []
            for i, (pin_name, pin_var) in enumerate(n["in_pins"]):
                off = in_offsets[i] if i < len(in_offsets) else (_FB_HEADER_H + (i + 0.5) * _PIN_ROW_H)
                py = box_y + off
                parts.append(f'  <line class="wire" x1="{x - 10:.1f}" y1="{py:.1f}" x2="{x:.1f}" y2="{py:.1f}" />')
                if pin_name.strip().lower() in neg_pins_low:
                    parts.append(f'  <circle class="neg-dot" cx="{x - 3.5:.1f}" cy="{py:.1f}" r="3.5" />')
                parts.append(f'  <text class="pin-lbl" x="{x + 6:.1f}" y="{py + 3.5:.1f}">{_esc(_fmt_pin_label(pin_name))}</text>')
                if pin_var:
                    parts.append(
                        f'  <text class="pin-var" x="{x - 14:.1f}" y="{py + 3.5:.1f}" text-anchor="end">{_esc(pin_var)}</text>'
                    )

            for i, (pin_name, pin_var) in enumerate(n["out_pins"]):
                py = box_y + _FB_HEADER_H + (i + 0.5) * _PIN_ROW_H
                parts.append(f'  <line class="wire" x1="{x + w:.1f}" y1="{py:.1f}" x2="{x + w + 10:.1f}" y2="{py:.1f}" />')
                if pin_name.strip().lower() in neg_pins_low:
                    parts.append(f'  <circle class="neg-dot" cx="{x + w + 3.5:.1f}" cy="{py:.1f}" r="3.5" />')
                parts.append(
                    f'  <text class="pin-lbl" x="{x + w - 6:.1f}" y="{py + 3.5:.1f}" text-anchor="end">{_esc(_fmt_pin_label(pin_name))}</text>'
                )
                if pin_var:
                    parts.append(
                        f'  <text class="pin-var" x="{x + w + 14:.1f}" y="{py + 3.5:.1f}">{_esc(pin_var)}</text>'
                    )

    parts.append("</g>")
    return parts


def _render_svg_sheet(
    networks: list[dict[str, Any]],
    *,
    header_title: str,
    header_meta: str,
    theme: str = "light",
    badge: str = "LAD",
) -> str:
    css = _theme_css(theme)
    layouts = [_layout_network(nw) for nw in networks]
    show_inner_hdr = len(layouts) > 1

    max_content_w = 560.0
    for lay in layouts:
        cw_sum = sum(lay["col_widths"]) + max(0, len(lay["col_widths"]) - 1) * _COL_GAP
        max_content_w = max(max_content_w, cw_sum)

    left_rail_x = float(_MARGIN_X + _GUTTER_W) if show_inner_hdr else float(_MARGIN_X)
    natural_w = left_rail_x + _RAIL_PAD * 2 + max_content_w + float(_MARGIN_X) + (18.0 if show_inner_hdr else 0.0)
    svg_w = max(natural_w, _MIN_LAD_WIDTH)
    right_rail_x = svg_w - float(_MARGIN_X) - (18.0 if show_inner_hdr else 0.0)

    y_cursor = float(_HEADER_H + (12 if show_inner_hdr else 0))
    rung_tops: list[float] = []
    for lay in layouts:
        rung_tops.append(y_cursor)
        y_cursor += lay["rung_h"] + _RUNG_GAP

    svg_h = max(y_cursor + 6.0, 140.0)
    lad_svg_class = "logic-svg lad-svg wide-svg" if svg_w > 1600 else "logic-svg lad-svg"

    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" '
            f'viewBox="0 0 {svg_w:.0f} {svg_h:.0f}" class="{lad_svg_class}">'
        ),
        "<defs><style><![CDATA[",
        css,
        "]]></style></defs>",
        f'<rect class="bg" x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" />',
        *_isa_header_parts(svg_w, header_title, badge),
    ]

    if not layouts:
        parts.append(
            f'<text class="var-lbl" x="{_MARGIN_X}" y="{_HEADER_H + 36}">(No LAD networks found)</text>'
        )
    else:
        for lay, top_y in zip(layouts, rung_tops):
            parts.extend(
                _render_rung_svg(
                    lay,
                    top_y,
                    svg_w,
                    left_rail_x,
                    right_rail_x,
                    show_inner_hdr=show_inner_hdr,
                )
            )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


_FBD_GATE_HEADERS: dict[str, str] = {
    "a": "&",
    "o": ">=1",
    "x": "=1",
    "not": "NOT",
    "coil": "=",
    "scoil": "S",
    "rcoil": "R",
    "setcoil": "S",
    "resetcoil": "R",
}


def is_fbd_network(network: dict[str, Any]) -> bool:
    """Return True when a FlgNet network uses FBD / FBD_CLASSIC semantics."""
    lang = str(network.get("language") or "").strip().lower()
    if "fbd" in lang:
        return True
    wires = network.get("wires") or []
    if any(bool(w.get("powerrail")) for w in wires):
        return False
    elements = network.get("elements") or []
    return any(
        str(el.get("name") or "").strip().lower() in {"a", "x"}
        for el in elements
    )


def _fbd_pin_sort_key(pin: str) -> tuple[int, int, str]:
    p = pin.strip().lower()
    if p in ("en", "in"):
        return (0, 0, p)
    m = re.match(r"^in(\d+)$", p)
    if m:
        return (0, int(m.group(1)), p)
    if p == "operand":
        return (1, 0, p)
    return (2, 0, p)


def _fbd_header_for_element(el: dict[str, Any]) -> str:
    name = str(el.get("name") or "Box").strip()
    low = name.lower()
    neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
    if low == "coil" and (bool(el.get("negated")) or "operand" in neg_pins or "in" in neg_pins):
        return "/="
    if low in _FBD_GATE_HEADERS:
        return _FBD_GATE_HEADERS[low]
    return name


def render_fbd_network_svg(
    network: dict[str, Any],
    *,
    theme: str = "light",
    title: str | None = None,
) -> str:
    """Render an IEC 61131-3 FBD / FBD_CLASSIC network as a standalone SVG without power rails."""
    idx = int(network.get("index", 1))
    nid = network.get("nid")
    hdr_title = title or f"Network {idx:02d}"
    meta_parts = [f"Lang: {network.get('language', 'FBD')}"]
    if nid:
        meta_parts.append(f"NID: {nid}")
    meta_parts.append(f"Theme: {theme}")
    css = _theme_css(theme)

    elements: list[dict[str, Any]] = list(network.get("elements") or [])
    wires: list[dict[str, Any]] = list(network.get("wires") or [])

    if not elements:
        svg_w, svg_h = 520.0, 140.0
        return "\n".join([
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" '
                f'viewBox="0 0 {svg_w:.0f} {svg_h:.0f}" class="logic-svg fbd-svg">'
            ),
            "<defs><style><![CDATA[",
            css,
            "]]></style></defs>",
            f'<rect class="bg" x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" />',
            *_isa_header_parts(svg_w, hdr_title, "FBD"),
            f'<text class="var-lbl" x="{_MARGIN_X}" y="{_HEADER_H + 36}">(Empty FBD network)</text>',
            "</svg>",
        ]) + "\n"

    el_by_uid: dict[str, dict[str, Any]] = {str(e.get("uid", i)): e for i, e in enumerate(elements)}
    in_links: dict[str, list[tuple[str, str, str]]] = {}  # dst_uid -> [(src_uid, src_pin, dst_pin)]
    out_links: dict[str, list[tuple[str, str, str]]] = {}  # src_uid -> [(src_pin, dst_uid, dst_pin)]
    for w in wires:
        for link in w.get("pcon_links") or []:
            su = str(link.get("from_uid") or "")
            sp = str(link.get("from_pin") or "out")
            du = str(link.get("to_uid") or "")
            dp = str(link.get("to_pin") or "in")
            if su in el_by_uid and du in el_by_uid and su != du:
                in_links.setdefault(du, []).append((su, sp, dp))
                out_links.setdefault(su, []).append((sp, du, dp))

    # Topological column placement with cycle guard
    col_map: dict[str, int] = {}

    def _compute_col(uid: str, visiting: set[str]) -> int:
        if uid in col_map:
            return col_map[uid]
        if uid in visiting:
            return 0
        visiting.add(uid)
        preds = [su for su, _sp, _dp in in_links.get(uid, [])]
        c = (max(_compute_col(p, visiting) for p in preds) + 1) if preds else 0
        visiting.remove(uid)
        col_map[uid] = c
        return c

    el_order: list[str] = list(el_by_uid.keys())
    order_idx: dict[str, int] = {uid: i for i, uid in enumerate(el_order)}
    for uid in el_order:
        _compute_col(uid, set())

    # Weakly connected components (undirected adjacency), preserving original element order
    adj: dict[str, set[str]] = {uid: set() for uid in el_order}
    for du, links in in_links.items():
        for su, _sp, _dp in links:
            if su in adj and du in adj:
                adj[su].add(du)
                adj[du].add(su)

    visited_comp: set[str] = set()
    components: list[list[str]] = []
    for seed in el_order:
        if seed in visited_comp:
            continue
        queue = [seed]
        visited_comp.add(seed)
        comp: list[str] = []
        while queue:
            cur = queue.pop(0)
            comp.append(cur)
            for nb in adj.get(cur, ()):
                if nb not in visited_comp:
                    visited_comp.add(nb)
                    queue.append(nb)
        comp.sort(key=lambda u: order_idx[u])
        components.append(comp)

    by_col: dict[int, list[str]] = {}
    for uid in el_order:
        by_col.setdefault(col_map[uid], []).append(uid)

    # Collect per-element input pins & detect ENO/out separation
    in_pins_by_uid: dict[str, list[str]] = {}
    out_lbl_by_uid: dict[str, str] = {}
    split_eno_out: dict[str, bool] = {}
    for uid, el in el_by_uid.items():
        low = str(el.get("name") or "").strip().lower()
        pins = el.get("pins") or {}
        wired_dst_pins = [dp for _su, _sp, dp in in_links.get(uid, [])]
        in_set: set[str] = set(wired_dst_pins)
        is_coil = low in ("coil", "scoil", "rcoil", "setcoil", "resetcoil")
        if is_coil:
            for pk in pins:
                if pk.lower() != "operand":
                    in_set.add(pk)
            if not in_set:
                in_set.add("in")
            out_lbl_by_uid[uid] = str(pins.get("operand") or "")
            split_eno_out[uid] = False
        else:
            for pk in pins:
                if not _is_output_pin(pk, set()):
                    in_set.add(pk)
                elif not out_lbl_by_uid.get(uid):
                    out_lbl_by_uid[uid] = str(pins[pk])
            if not in_set:
                in_set.add("in1")
            has_eno_wire = any(sp.strip().lower() == "eno" for sp, _du, _dp in out_links.get(uid, []))
            split_eno_out[uid] = has_eno_wire and bool(out_lbl_by_uid.get(uid))
        in_pins_by_uid[uid] = sorted(in_set, key=_fbd_pin_sort_key)

    hdr_h = 24.0
    pin_step = 24.0
    top_pad = float(_HEADER_H + 38.0)

    # Compute per-element box widths/heights and per-column label/wire clearances
    el_box_w: dict[str, float] = {}
    el_box_h: dict[str, float] = {}
    col_box_w: dict[int, float] = {}
    col_left_lbl_w: dict[int, float] = {}
    col_right_lbl_w: dict[int, float] = {}
    col_wired_lbl_pad: dict[int, float] = {}

    for c, uids in by_col.items():
        max_bw = 108.0
        max_left = 0.0
        max_right = 0.0
        for uid in uids:
            el = el_by_uid[uid]
            hdr_txt = _fbd_header_for_element(el)
            inst_txt = str(el.get("instance") or "")
            ipins = in_pins_by_uid[uid]
            max_pin_chars = max((len(p) for p in ipins), default=3)
            bw = max(
                108.0,
                len(hdr_txt) * 7.6 + 24.0,
                (len(inst_txt) * 7.0 + 20.0) if inst_txt else 0.0,
                max_pin_chars * 7.0 + 48.0 if split_eno_out.get(uid) else max_pin_chars * 7.0 + 36.0,
            )
            n_rows = max(len(ipins), 2 if split_eno_out.get(uid) else 1)
            el_box_w[uid] = bw
            el_box_h[uid] = max(50.0, hdr_h + n_rows * pin_step + 10.0)
            max_bw = max(max_bw, bw)

            pins = el.get("pins") or {}
            wired_dst = {dp for _su, _sp, dp in in_links.get(uid, [])}
            for pname in ipins:
                if pname not in wired_dst:
                    val = str(pins.get(pname) or "")
                    if val:
                        # 8 (neg dot) + 24 (stub) + 4 (gap) + text width + 16 (pad)
                        max_left = max(max_left, len(val) * 7.2 + 52.0)

            out_lbl = out_lbl_by_uid.get(uid, "")
            low = str(el.get("name") or "").strip().lower()
            if out_lbl:
                if low in ("coil", "scoil", "rcoil", "setcoil", "resetcoil"):
                    # Centered above the coil box: half overhang past right/left edge
                    half_overhang = max(0.0, (len(out_lbl) * 7.2 - bw) * 0.5 + 16.0)
                    max_right = max(max_right, half_overhang)
                    max_left = max(max_left, half_overhang)
                elif uid not in out_links or split_eno_out.get(uid):
                    max_right = max(max_right, len(out_lbl) * 7.2 + 44.0)

        col_box_w[c] = max_bw
        col_left_lbl_w[c] = max_left
        col_right_lbl_w[c] = max_right
        col_wired_lbl_pad[c] = max_left

    max_col = max(by_col.keys(), default=0)
    left_pad = max(140.0, col_left_lbl_w.get(0, 0.0) + 12.0)
    right_pad = max(140.0, col_right_lbl_w.get(max_col, 0.0) + 24.0)

    # Count inter-column edges leaving each column for staggered routing channel width
    col_edge_counts: dict[int, int] = {}
    for su, outs in out_links.items():
        sc = col_map.get(su, 0)
        col_edge_counts[sc] = col_edge_counts.get(sc, 0) + len(outs)

    col_x: dict[int, float] = {}
    cur_x = left_pad
    sorted_cols = sorted(by_col.keys())
    for idx_c, c in enumerate(sorted_cols):
        col_x[c] = cur_x
        if idx_c < len(sorted_cols) - 1:
            next_c = sorted_cols[idx_c + 1]
            n_edges = col_edge_counts.get(c, 0)
            channel_w = max(56.0, 28.0 + n_edges * 12.0)
            gap = max(120.0, col_right_lbl_w.get(c, 0.0) + col_wired_lbl_pad.get(next_c, 0.0) + channel_w)
            cur_x += col_box_w[c] + gap

    # Compute per-band box positions with Col 0 ordering and pin-exact vertical alignment
    box_geom: dict[str, tuple[float, float, float, float]] = {}  # uid -> (x, y, w, h)
    pin_pos: dict[tuple[str, str], tuple[float, float]] = {}
    band_sep_ys: list[float] = []
    skip_detour_y: dict[tuple[str, str, str, str], float] = {}

    def _pin_offset_y(dst_uid: str, dst_pin: str) -> float:
        ipins = in_pins_by_uid[dst_uid]
        try:
            idx_p = ipins.index(dst_pin)
        except ValueError:
            idx_p = 0
        return hdr_h + 14.0 + idx_p * pin_step

    band_y = top_pad
    for b_idx, comp_uids in enumerate(components):
        band_by_col: dict[int, list[str]] = {}
        for uid in comp_uids:
            band_by_col.setdefault(col_map[uid], []).append(uid)

        rel_y: dict[str, float] = {}

        def _rel_out_y(src_uid: str, src_pin: str, _rel_y: dict[str, float] = rel_y) -> float:
            if split_eno_out.get(src_uid) and src_pin.strip().lower() == "eno":
                return _rel_y[src_uid] + hdr_h + 14.0
            return _rel_y[src_uid] + hdr_h + (el_box_h[src_uid] - hdr_h) / 2.0

        band_cols = sorted(band_by_col.keys())
        for c_i, c in enumerate(band_cols):
            c_uids = band_by_col[c]
            if c_i == 0:
                def _col0_sort_key(uid: str, _c: int = c) -> tuple[int, int, int, int]:
                    outs = out_links.get(uid, [])
                    if not outs:
                        return (0, 999, 999, order_idx[uid])
                    tier = 0
                    min_dcol = 999
                    min_pidx = 999
                    for _sp, du, dp in outs:
                        dcol = col_map.get(du, _c)
                        ipins = in_pins_by_uid.get(du, [])
                        pidx = ipins.index(dp) if dp in ipins else 0
                        min_dcol = min(min_dcol, dcol)
                        min_pidx = min(min_pidx, pidx)
                        if dcol > _c + 1:
                            if pidx < len(ipins) / 2.0:
                                tier = -1
                            elif tier == 0:
                                tier = 1
                    return (tier, min_dcol, min_pidx, order_idx[uid])

                ordered_c0 = sorted(c_uids, key=_col0_sort_key)
                cursor_y = 0.0
                for uid in ordered_c0:
                    bh = el_box_h[uid]
                    rel_y[uid] = cursor_y
                    cursor_y += bh + 34.0
                continue

            desired: list[tuple[float, int, str, float | None]] = []
            for uid in c_uids:
                preds = [(su, sp, dp) for su, sp, dp in in_links.get(uid, []) if su in rel_y]
                bh = el_box_h[uid]
                if len(preds) == 1:
                    su, sp, dp = preds[0]
                    target_top = _rel_out_y(su, sp) - _pin_offset_y(uid, dp)
                    desired.append((target_top + bh * 0.5, order_idx[uid], uid, target_top))
                elif preds:
                    avg_src_y = sum(_rel_out_y(su, sp) for su, sp, _dp in preds) / float(len(preds))
                    avg_pin_off = sum(_pin_offset_y(uid, dp) for _su, _sp, dp in preds) / float(len(preds))
                    target_top = avg_src_y - avg_pin_off
                    desired.append((target_top + bh * 0.5, order_idx[uid], uid, target_top))
                else:
                    desired.append((1e9, order_idx[uid], uid, None))
            desired.sort()

            cursor_y = -1e9
            for _cy, _oi, uid, target_top in desired:
                bh = el_box_h[uid]
                if target_top is not None:
                    actual_y = target_top if cursor_y < -1e8 else max(cursor_y, target_top)
                else:
                    actual_y = 0.0 if cursor_y < -1e8 else cursor_y
                rel_y[uid] = actual_y
                cursor_y = actual_y + bh + 34.0

        band_min_y = min(rel_y.values(), default=0.0)
        band_max_y = max((rel_y[u] + el_box_h[u] for u in comp_uids), default=50.0)

        # Partition skip-column edges into top vs bottom detour corridors
        top_skips: list[tuple[str, str, str, str]] = []
        bot_skips: list[tuple[str, str, str, str]] = []
        for su in comp_uids:
            sc = col_map[su]
            for sp, du, dp in out_links.get(su, []):
                if du in rel_y and col_map[du] > sc + 1:
                    ipins = in_pins_by_uid.get(du, [])
                    pidx = ipins.index(dp) if dp in ipins else 0
                    if pidx < len(ipins) / 2.0:
                        top_skips.append((su, sp, du, dp))
                    else:
                        bot_skips.append((su, sp, du, dp))

        top_detour_offset = (18.0 + len(top_skips) * 14.0) if top_skips else 0.0
        bot_detour_offset = (18.0 + len(bot_skips) * 14.0) if bot_skips else 0.0

        for k, edge_key in enumerate(top_skips):
            skip_detour_y[edge_key] = band_y + 10.0 + k * 14.0
        if bot_skips:
            base_bot = band_y + top_detour_offset + (band_max_y - band_min_y) + 18.0
            for k, edge_key in enumerate(bot_skips):
                skip_detour_y[edge_key] = base_bot + k * 14.0

        for uid in comp_uids:
            c = col_map[uid]
            cell_x = col_x[c]
            cell_w = col_box_w[c]
            bw = el_box_w[uid]
            bh = el_box_h[uid]
            bx = cell_x + (cell_w - bw) * 0.5
            by = band_y + top_detour_offset + (rel_y[uid] - band_min_y)
            box_geom[uid] = (bx, by, bw, bh)
            for idx_p, pname in enumerate(in_pins_by_uid[uid]):
                py = by + hdr_h + 14.0 + idx_p * pin_step
                pin_pos[(uid, pname)] = (bx, py)

        band_h = top_detour_offset + (band_max_y - band_min_y) + bot_detour_offset
        if b_idx < len(components) - 1:
            band_sep_ys.append(band_y + band_h + 14.0)
        band_y += band_h + 28.0

    svg_w = max(520.0, col_x[max_col] + col_box_w[max_col] + right_pad)
    svg_h = max(180.0, band_y + 10.0)

    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" '
            f'viewBox="0 0 {svg_w:.0f} {svg_h:.0f}" class="logic-svg fbd-svg">'
        ),
        "<defs><style><![CDATA[",
        css,
        "]]></style></defs>",
        f'<rect class="bg" x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" />',
        *_isa_header_parts(svg_w, hdr_title, "FBD"),
    ]

    # Subtle dashed separators between weakly connected component bands
    for sep_y in band_sep_ys:
        parts.append(
            f'  <line class="wire" x1="20.0" y1="{sep_y:.1f}" x2="{svg_w - 20.0:.1f}" y2="{sep_y:.1f}" '
            f'stroke-dasharray="5,5" stroke-opacity="0.35" />'
        )

    def _fbd_out_y(src_uid: str, src_pin: str) -> float:
        _sx, sy, _sw, sh = box_geom[src_uid]
        if split_eno_out.get(src_uid) and src_pin.strip().lower() == "eno":
            return sy + hdr_h + 14.0
        return sy + hdr_h + (sh - hdr_h) / 2.0

    # Orthogonal wires between columns (staggered channels + skip-column bottom detours)
    routed_edges: list[tuple[int, float, str, str, str, str]] = []
    for su, outs in out_links.items():
        if su not in box_geom:
            continue
        sc = col_map[su]
        for sp, du, dp in outs:
            if (du, dp) not in pin_pos:
                continue
            out_y = _fbd_out_y(su, sp)
            edge_key = (su, sp, du, dp)
            if edge_key in skip_detour_y:
                sx, _sy, sw, _sh = box_geom[su]
                out_x = sx + sw
                dx, dy = pin_pos[(du, dp)]
                du_el = el_by_uid[du]
                du_neg = {str(p).strip().lower() for p in (du_el.get("negated_pins") or [])}
                end_x = dx - 8.0 if dp.strip().lower() in du_neg else dx
                det_y = skip_detour_y[edge_key]
                drop_x = out_x + 16.0
                rise_x = max(drop_x + 12.0, end_x - 16.0)
                parts.append(
                    f'  <polyline class="wire" fill="none" '
                    f'points="{out_x:.1f},{out_y:.1f} {drop_x:.1f},{out_y:.1f} {drop_x:.1f},{det_y:.1f} '
                    f'{rise_x:.1f},{det_y:.1f} {rise_x:.1f},{dy:.1f} {end_x:.1f},{dy:.1f}" />'
                )
            else:
                routed_edges.append((sc, out_y, su, sp, du, dp))

    edges_by_src_col: dict[int, list[tuple[float, str, str, str, str]]] = {}
    for sc, out_y, su, sp, du, dp in routed_edges:
        edges_by_src_col.setdefault(sc, []).append((out_y, su, sp, du, dp))

    for sc, grp in edges_by_src_col.items():
        # Concentric fan-in nesting: downward edges sorted src_y asc, upward src_y desc,
        # both assigned strictly decreasing mid_x so outer sources take rightmost channels.
        down_edges: list[tuple[float, float, str, str, str, str]] = []
        flat_edges: list[tuple[float, float, str, str, str, str]] = []
        up_edges: list[tuple[float, float, str, str, str, str]] = []
        for out_y, su, sp, du, dp in grp:
            dy = pin_pos[(du, dp)][1]
            if out_y < dy - 0.5:
                down_edges.append((out_y, dy, su, sp, du, dp))
            elif out_y > dy + 0.5:
                up_edges.append((out_y, dy, su, sp, du, dp))
            else:
                flat_edges.append((out_y, dy, su, sp, du, dp))

        down_edges.sort(key=lambda item: (item[0], item[1]))
        up_edges.sort(key=lambda item: (-item[0], -item[1]))

        def _emit_edge(out_y: float, dy: float, su: str, du: str, dp: str, mid_x: float | None) -> None:
            sx, _sy, sw, _sh = box_geom[su]
            out_x = sx + sw
            dx = pin_pos[(du, dp)][0]
            du_el = el_by_uid[du]
            du_neg = {str(p).strip().lower() for p in (du_el.get("negated_pins") or [])}
            end_x = dx - 8.0 if dp.strip().lower() in du_neg else dx
            if mid_x is None:
                parts.append(
                    f'  <polyline class="wire" fill="none" '
                    f'points="{out_x:.1f},{out_y:.1f} {end_x:.1f},{dy:.1f}" />'
                )
            else:
                parts.append(
                    f'  <polyline class="wire" fill="none" '
                    f'points="{out_x:.1f},{out_y:.1f} {mid_x:.1f},{out_y:.1f} {mid_x:.1f},{dy:.1f} {end_x:.1f},{dy:.1f}" />'
                )

        for out_y, dy, su, _sp, du, dp in flat_edges:
            _emit_edge(out_y, dy, su, du, dp, None)

        for half in (down_edges, up_edges):
            if not half:
                continue
            total_h = len(half)
            for e_idx, (out_y, dy, su, _sp, du, dp) in enumerate(half):
                sx, _sy, sw, _sh = box_geom[su]
                out_x = sx + sw
                dx = pin_pos[(du, dp)][0]
                du_el = el_by_uid[du]
                du_neg = {str(p).strip().lower() for p in (du_el.get("negated_pins") or [])}
                end_x = dx - 8.0 if dp.strip().lower() in du_neg else dx
                next_lbl_clear = col_wired_lbl_pad.get(col_map[du], 0.0)
                src_lbl_clear = col_right_lbl_w.get(sc, 0.0) if split_eno_out.get(su) else 0.0
                ch_left = out_x + max(18.0, src_lbl_clear)
                ch_right = max(ch_left + 12.0, end_x - max(18.0, next_lbl_clear))
                if total_h == 1:
                    mid_x = (ch_left + ch_right) * 0.5
                else:
                    # Strictly decreasing mid_x from rightmost (e_idx=0) to leftmost (e_idx=total_h-1)
                    frac = e_idx / float(total_h - 1)
                    mid_x = ch_right - frac * (ch_right - ch_left)
                _emit_edge(out_y, dy, su, du, dp, mid_x)

    # Boxes, pins, inversion bubbles, and operand labels
    for uid, el in el_by_uid.items():
        bx, by, bw, bh = box_geom[uid]
        hdr_txt = _fbd_header_for_element(el)
        inst_txt = str(el.get("instance") or "")
        pins = el.get("pins") or {}
        low = str(el.get("name") or "").strip().lower()
        neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
        wired_dst_pins = {dp for _su, _sp, dp in in_links.get(uid, [])}

        if inst_txt:
            parts.append(
                f'  <text class="fb-inst" x="{bx + bw / 2.0:.1f}" y="{by - 6.0:.1f}" text-anchor="middle">{_esc(inst_txt)}</text>'
            )
        parts.append(f'  <rect class="fn-box" x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="0" />')
        parts.append(f'  <rect class="fn-hdr" x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{hdr_h:.1f}" rx="0" />')
        parts.append(
            f'  <text class="fn-title" x="{bx + bw / 2.0:.1f}" y="{by + 16.0:.1f}" text-anchor="middle">{_esc(hdr_txt)}</text>'
        )

        for pname in in_pins_by_uid[uid]:
            px, py = pin_pos[(uid, pname)]
            is_neg = pname.strip().lower() in neg_pins
            if is_neg:
                parts.append(f'  <circle class="neg-dot" cx="{px - 4.0:.1f}" cy="{py:.1f}" r="4.0" />')
            stub_x = px - 8.0 if is_neg else px
            if pname not in wired_dst_pins:
                parts.append(f'  <line class="wire" x1="{stub_x - 24.0:.1f}" y1="{py:.1f}" x2="{stub_x:.1f}" y2="{py:.1f}" />')
                val = str(pins.get(pname) or "")
                if val:
                    parts.append(
                        f'  <text class="var-lbl" x="{stub_x - 28.0:.1f}" y="{py + 4.0:.1f}" text-anchor="end">{_esc(val)}</text>'
                    )
            parts.append(f'  <text class="pin-lbl" x="{px + 6.0:.1f}" y="{py + 4.0:.1f}">{_esc(_fmt_pin_label(pname))}</text>')

        out_lbl = out_lbl_by_uid.get(uid, "")
        out_y = by + hdr_h + (bh - hdr_h) / 2.0
        if low in ("coil", "scoil", "rcoil", "setcoil", "resetcoil"):
            if out_lbl:
                lbl_x = bx + bw / 2.0
                parts.append(
                    f'  <text class="var-lbl" x="{lbl_x:.1f}" y="{by - 6.0:.1f}" text-anchor="middle">{_esc(out_lbl)}</text>'
                )
            if "operand" in neg_pins or bool(el.get("negated")):
                parts.append(f'  <circle class="neg-dot" cx="{bx + bw + 4.0:.1f}" cy="{out_y:.1f}" r="4.0" />')
        elif split_eno_out.get(uid):
            eno_y = by + hdr_h + 14.0
            val_y = by + hdr_h + 14.0 + pin_step
            parts.append(f'  <text class="pin-lbl" x="{bx + bw - 6.0:.1f}" y="{eno_y + 4.0:.1f}" text-anchor="end">ENO</text>')
            parts.append(f'  <text class="pin-lbl" x="{bx + bw - 6.0:.1f}" y="{val_y + 4.0:.1f}" text-anchor="end">out</text>')
            parts.append(f'  <line class="wire" x1="{bx + bw:.1f}" y1="{val_y:.1f}" x2="{bx + bw + 24.0:.1f}" y2="{val_y:.1f}" />')
            parts.append(f'  <text class="var-lbl" x="{bx + bw + 28.0:.1f}" y="{val_y + 4.0:.1f}">{_esc(out_lbl)}</text>')
        elif out_lbl and uid not in out_links:
            parts.append(f'  <line class="wire" x1="{bx + bw:.1f}" y1="{out_y:.1f}" x2="{bx + bw + 24.0:.1f}" y2="{out_y:.1f}" />')
            parts.append(f'  <text class="var-lbl" x="{bx + bw + 28.0:.1f}" y="{out_y + 4.0:.1f}">{_esc(out_lbl)}</text>')

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_network_svg(
    network: dict[str, Any],
    *,
    theme: str = "light",
    title: str | None = None,
    force_mode: str | None = None,
) -> str:
    """Render a single extracted LAD or FBD network to a standalone SVG string.

    Args:
        network: Extracted network dict.
        theme: ``"light"`` or ``"dark"``.
        title: Optional header title override.
        force_mode: ``None`` for auto-dispatch, ``"fbd"`` to force FBD rendering,
            or ``"lad"`` to force LAD rendering.
    """
    mode = force_mode.strip().lower() if isinstance(force_mode, str) and force_mode.strip() else None
    if mode not in (None, "lad", "fbd"):
        raise ValueError(f"Unsupported force_mode: {force_mode!r} (expected None, 'lad', or 'fbd')")

    use_fbd = (mode == "fbd") if mode is not None else is_fbd_network(network)
    if use_fbd:
        return render_fbd_network_svg(network, theme=theme, title=title)

    idx = int(network.get("index", 1))
    nid = network.get("nid")
    hdr_title = title or f"Network {idx:02d}"
    lang_label = "LAD" if mode == "lad" else str(network.get("language", "LAD"))
    meta_parts = [f"Lang: {lang_label}"]
    if nid:
        meta_parts.append(f"NID: {nid}")
    meta_parts.append(f"Theme: {theme}")
    return _render_svg_sheet(
        [network],
        header_title=hdr_title,
        header_meta="  |  ".join(meta_parts),
        theme=theme,
    )


_GRAPH_INTERNAL_COILS = {"trcoil", "svcoil", "ilcoil"}


def is_graph_transition_network(network: dict[str, Any]) -> bool:
    """Return True when a FlgNet network represents a GRAPH TrCoil transition rung."""
    if network.get("is_graph_transition"):
        return True
    return any(
        str(el.get("name") or "").strip().lower() == "trcoil"
        for el in (network.get("elements") or [])
    )


def is_graph_internal_network(network: dict[str, Any]) -> bool:
    """Return True when a FlgNet network contains GRAPH internal coils (TrCoil, SvCoil, IlCoil)."""
    if network.get("is_graph_internal") or network.get("is_graph_transition"):
        return True
    return any(
        str(el.get("name") or "").strip().lower() in _GRAPH_INTERNAL_COILS
        for el in (network.get("elements") or [])
    )


def render_project_svg(
    data: dict[str, Any],
    *,
    theme: str = "light",
    title: str | None = None,
    include_graph_transitions: bool = False,
) -> str:
    """Render extracted pure LAD networks in a project as a stacked SVG sheet."""
    proj_name = data.get("project_name") or "open-zap Project"
    all_networks = data.get("networks") or []
    networks = (
        all_networks
        if include_graph_transitions
        else [
            nw
            for nw in all_networks
            if (nw.get("elements") or [])
            and not is_graph_internal_network(nw)
            and not is_fbd_network(nw)
        ]
    )
    hdr_title = title or f"{proj_name} — Ladder Diagram"
    hdr_meta = f"Networks: {len(networks)}  |  Theme: {theme}"
    return _render_svg_sheet(
        networks,
        header_title=hdr_title,
        header_meta=hdr_meta,
        theme=theme,
    )


_VB_RE = re.compile(r'viewBox="0\s+0\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)"')
_SVG_OPEN_RE = re.compile(r"^<svg[^>]*>", re.IGNORECASE)
_SVG_CLOSE_RE = re.compile(r"</svg>\s*$", re.IGNORECASE)
_STYLE_BLK_RE = re.compile(r"<style[^>]*>.*?</style>", re.IGNORECASE | re.DOTALL)


def render_graph_sheet_svg(data: dict[str, Any], *, theme: str = "light") -> str:
    """Stack all decoded GRAPH SFC blocks in `data['graph_blocks']` into one combined SVG sheet."""
    from .graph import graph_sequence_from_dict

    graph_blocks: list[dict[str, Any]] = list(data.get("graph_blocks") or [])
    if not graph_blocks:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="64">'
            '<text x="16" y="36" fill="currentColor">No GRAPH SFC blocks found.</text>'
            "</svg>"
        )

    is_dark = (theme or "light").strip().lower() == "dark"
    bg_fill = "#1C2026" if is_dark else "#ECEEF2"
    ink_fill = "#E2E6EC" if is_dark else "#1E242B"
    border_col = "#38414D" if is_dark else "#CFD5DE"

    sections: list[str] = []
    style_blocks: list[str] = []
    max_w = 420
    y_off = 16
    for idx, gdict in enumerate(graph_blocks):
        seq = graph_sequence_from_dict(gdict)
        raw_svg = seq.to_svg()
        vb_match = _VB_RE.search(raw_svg)
        w = int(float(vb_match.group(1))) if vb_match else 420
        h = int(float(vb_match.group(2))) if vb_match else 180
        if not style_blocks:
            for m in _STYLE_BLK_RE.finditer(raw_svg):
                style_blocks.append(m.group(0))
        inner = _SVG_OPEN_RE.sub("", raw_svg, count=1)
        inner = _SVG_CLOSE_RE.sub("", inner, count=1)
        inner = _STYLE_BLK_RE.sub("", inner).strip()

        if idx > 0:
            sections.append(
                f'<line x1="16" y1="{y_off - 8}" x2="{max(max_w, w) - 16}" y2="{y_off - 8}" '
                f'stroke="{border_col}" stroke-width="1"/>'
            )
        sections.append(
            f'<text x="20" y="{y_off + 18}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="13" font-weight="700" fill="{ink_fill}">{_esc(seq.name)}</text>'
        )
        sections.append(f'<g transform="translate(0,{y_off + 26})">{inner}</g>')
        max_w = max(max_w, w)
        y_off += h + 46

    total_h = max(180, y_off)
    return "\n".join(
        [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{max_w}" height="{total_h}" '
                f'viewBox="0 0 {max_w} {total_h}">'
            ),
            *style_blocks,
            f'<rect x="0" y="0" width="{max_w}" height="{total_h}" fill="{bg_fill}"/>',
            *sections,
            "</svg>",
        ]
    ) + "\n"


def _slug_name(name: str, fallback: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", (name or "").strip()).strip("_").lower()
    return slug or fallback


def write_project_svgs(
    data: dict[str, Any],
    svg_dir: Path,
    *,
    theme: str = "light",
) -> list[Path]:
    """
    Write separated SVG outputs:
      - Pure LAD networks -> svg/network_XX.svg + svg/ladder_all.svg
      - GRAPH SFC diagrams -> svg/graph/graph_<slug>.svg + svg/graph/graph_all.svg
      - GRAPH TrCoil transition rungs -> svg/graph_transitions/transition_XX.svg
    """
    svg_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    networks = data.get("networks") or []
    graph_blocks: list[dict[str, Any]] = list(data.get("graph_blocks") or [])

    lad_networks = [
        nw
        for nw in networks
        if (nw.get("elements") or [])
        and not is_graph_internal_network(nw)
        and not is_fbd_network(nw)
    ]
    fbd_networks = [nw for nw in networks if (nw.get("elements") or []) and is_fbd_network(nw)]
    tr_networks = [nw for nw in networks if is_graph_transition_network(nw)]

    for nw in lad_networks:
        idx = int(nw.get("index", 1))
        out_path = svg_dir / f"network_{idx:02d}.svg"
        out_path.write_text(render_network_svg(nw, theme=theme), encoding="utf-8")
        written.append(out_path)

    all_path = svg_dir / "ladder_all.svg"
    all_path.write_text(
        render_project_svg(data, theme=theme, include_graph_transitions=False),
        encoding="utf-8",
    )
    written.append(all_path)

    if fbd_networks:
        fbd_dir = svg_dir / "fbd"
        fbd_dir.mkdir(parents=True, exist_ok=True)
        for nw in fbd_networks:
            idx = int(nw.get("index", 1))
            out_path = fbd_dir / f"fbd_{idx:02d}.svg"
            out_path.write_text(render_fbd_network_svg(nw, theme=theme), encoding="utf-8")
            written.append(out_path)

    if tr_networks:
        tr_dir = svg_dir / "graph_transitions"
        tr_dir.mkdir(parents=True, exist_ok=True)
        for nw in tr_networks:
            idx = int(nw.get("index", 1))
            out_path = tr_dir / f"transition_{idx:02d}.svg"
            out_path.write_text(
                render_network_svg(nw, theme=theme, title=f"GRAPH Transition {idx:02d}"),
                encoding="utf-8",
            )
            written.append(out_path)

    if graph_blocks:
        from .graph import graph_sequence_from_dict

        g_dir = svg_dir / "graph"
        g_dir.mkdir(parents=True, exist_ok=True)
        for g_idx, gdict in enumerate(graph_blocks, 1):
            seq = graph_sequence_from_dict(gdict)
            slug = _slug_name(seq.name, f"graph_{g_idx:02d}")
            out_path = g_dir / f"graph_{slug}.svg"
            out_path.write_text(seq.to_svg(), encoding="utf-8")
            written.append(out_path)
        g_all_path = g_dir / "graph_all.svg"
        g_all_path.write_text(render_graph_sheet_svg(data, theme=theme), encoding="utf-8")
        written.append(g_all_path)

    return written
