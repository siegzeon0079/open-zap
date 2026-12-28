"""
html_dossier.py — Zero-dependency, single-file ISA-101 interactive HTML dossier
for extracted open-zap TIA Portal projects.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from .graph import graph_sequence_from_dict
from .hmi_svg import render_hmi_screen_wireframes
from .linter import lint_project
from .plcopen import export_plcopen_xml
from .svg_renderer import (
    is_fbd_network,
    is_graph_internal_network,
    render_network_svg,
)
from .sysmac_migration import generate_sysmac_migration, render_network_st
from .xref import build_xref

_STYLE_TAG_RE = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.DOTALL | re.IGNORECASE)
_CDATA_RE = re.compile(r"^\s*<!\[CDATA\[(.*?)\]\]>\s*$", re.DOTALL)
_SCL_ST_TOKEN_RE = re.compile(
    r"(?P<cmt>//[^\n]*|\(\*[\s\S]*?\*\))"
    r"|(?P<str>'[^'\n]*'|\"[^\"\n]*\")"
    r"|(?P<kw>\b(?:IF|THEN|ELSIF|ELSE|END_IF|CASE|OF|END_CASE|FOR|TO|BY|DO|END_FOR|WHILE|END_WHILE|REPEAT|UNTIL|END_REPEAT|VAR|VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR_TEMP|END_VAR|FUNCTION|FUNCTION_BLOCK|ORGANIZATION_BLOCK|DATA_BLOCK|BEGIN|END_FUNCTION|END_FUNCTION_BLOCK|END_ORGANIZATION_BLOCK|REGION|END_REGION|AND|OR|XOR|NOT|MOD|RETURN|EXIT)\b)"
    r"|(?P<num>\b(?:TRUE|FALSE)\b|\bT#[0-9A-Za-z_]+\b|\b\d+(?:\.\d+)?\b)"
    r"|(?P<op>:=)",
    re.IGNORECASE,
)


def _highlight_scl_st(source: str) -> str:
    """Single-pass stdlib SCL/ST syntax highlighter returning safe HTML."""
    text = source or ""
    parts: list[str] = []
    pos = 0
    for m in _SCL_ST_TOKEN_RE.finditer(text):
        start, end = m.span()
        if start > pos:
            parts.append(html.escape(text[pos:start], quote=False))
        tok = html.escape(m.group(0), quote=False)
        kind = m.lastgroup
        if kind:
            parts.append(f'<span class="hl-{kind}">{tok}</span>')
        else:
            parts.append(tok)
        pos = end
    if pos < len(text):
        parts.append(html.escape(text[pos:], quote=False))
    return "".join(parts)


def _scope_inline_svg_styles(svg_text: str, scope_selector: str) -> str:
    """Prefix CSS selectors inside inline SVG <style> blocks with `scope_selector`."""

    def _prefix_block(css_text: str) -> str:
        out_lines: list[str] = []
        for raw_line in css_text.splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("@") or "{" not in raw_line:
                out_lines.append(raw_line)
                continue
            selector_part, rest = raw_line.split("{", 1)
            selectors = [s.strip() for s in selector_part.split(",") if s.strip()]
            if not selectors:
                out_lines.append(raw_line)
                continue
            scoped = ", ".join(
                s if s.startswith(scope_selector) else f"{scope_selector} {s}"
                for s in selectors
            )
            out_lines.append(f"  {scoped} {{{rest}")
        return "\n".join(out_lines)

    def _replace_style(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        cdata_match = _CDATA_RE.match(body)
        if cdata_match:
            body = cdata_match.group(1)
        scoped_css = _prefix_block(body)
        return f"{open_tag}\n{scoped_css}\n{close_tag}"

    return _STYLE_TAG_RE.sub(_replace_style, svg_text)


def _format_xref_loc(rec: dict[str, Any], prefix: str) -> str:
    if rec.get("source") == "scl" or rec.get("network_index") is None:
        title = rec.get("block_title")
        bidx = rec.get("block_index")
        line = rec.get("line")
        head = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
        if line is not None:
            head += f":L{line}"
        return f"{prefix}:{head}"
    idx = rec.get("network_index")
    lbl = f"NW{idx:02d}" if isinstance(idx, int) else "NW?"
    return f"{prefix}:{lbl} ({rec.get('element', '')}.{rec.get('pin', '')})"


def classify_mlfb(mlfb: str) -> str:
    """Classify a Siemens MLFB order number into an ISA-101 Section 3g category."""
    compact = re.sub(r"[^A-Za-z0-9]", "", str(mlfb or "")).upper()
    if compact.startswith(("6ES721", "6ES731", "6ES741", "6ES751", "6ES761", "6ES767")):
        return "CPU"
    if compact.startswith(("6ES7", "6ES5")):
        return "I/O"
    if compact.startswith("6GK7"):
        return "CP"
    if compact.startswith("6SL3"):
        return "DRIVE"
    if compact.startswith("1FK2"):
        return "MOTOR"
    if compact.startswith(("6AV2", "6AV6")):
        return "HMI"
    return "DEVICE"


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _severity_badge(severity: str) -> tuple[str, str, str]:
    sev = (severity or "INFO").upper()
    if sev == "ERROR":
        return "sev-error", "!", "ERROR"
    if sev == "WARNING":
        return "sev-warn", "▲", "WARNING"
    return "sev-info", "◆", "INFO"


def render_html_dossier(project: dict[str, Any], *, theme: str = "light", lang: str = "en") -> str:
    """
    Render a self-contained ISA-101 interactive HTML dossier for `project`.
    Contains zero external CDN, font, stylesheet, or script URLs.
    """
    initial_theme = "dark" if (theme or "light").strip().lower() == "dark" else "light"
    initial_lang = "es" if (lang or "en").strip().lower() == "es" else "en"
    proj_name = str(project.get("project_name") or "ExtractedProject")
    tia_ver = str((project.get("metadata") or {}).get("tia_version") or "Unknown")
    networks: list[dict[str, Any]] = list(project.get("networks") or [])
    lad_networks: list[dict[str, Any]] = [
        nw
        for nw in networks
        if (nw.get("elements") or [])
        and not is_graph_internal_network(nw)
        and not is_fbd_network(nw)
    ]
    fbd_networks: list[dict[str, Any]] = [
        nw
        for nw in networks
        if (nw.get("elements") or [])
        and not is_graph_internal_network(nw)
        and is_fbd_network(nw)
    ]
    scl_blocks: list[dict[str, Any]] = list(project.get("scl_blocks") or [])
    graph_blocks: list[dict[str, Any]] = list(project.get("graph_blocks") or [])

    xref = build_xref(project)
    symbols_map: dict[str, dict[str, Any]] = xref.get("symbols") or {}
    findings = lint_project(project)
    sysmac_files = generate_sysmac_migration(project)
    plcopen_xml = export_plcopen_xml(project)

    err_count = sum(1 for f in findings if f.get("severity") == "ERROR")
    warn_count = sum(1 for f in findings if f.get("severity") == "WARNING")
    info_count = sum(1 for f in findings if f.get("severity") == "INFO")

    # Map network_index -> list of symbols touched (for ladder highlighting)
    nw_symbols: dict[Any, list[str]] = {}
    for sym, info in symbols_map.items():
        for rec in (info.get("reads") or []) + (info.get("writes") or []):
            idx = rec.get("network_index")
            nw_symbols.setdefault(idx, [])
            if sym not in nw_symbols[idx]:
                nw_symbols[idx].append(sym)

    graph_panels: list[str] = []
    for g_idx, gdict in enumerate(graph_blocks, 1):
        seq = graph_sequence_from_dict(gdict)
        g_scope = f"graph-card-{g_idx}"
        raw_g_svg = seq.to_svg()
        scoped_g_svg = _scope_inline_svg_styles(raw_g_svg, f"#{g_scope}")
        raw_g_svg_safe = raw_g_svg.replace("</", "<\\/")
        display_g_svg = scoped_g_svg.replace(
            'width="100%"',
            'style="max-height:460px;width:auto;max-width:100%"',
        )
        g_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", seq.name.strip()).strip("_").lower() or f"graph_{g_idx:02d}"
        step_row_parts: list[str] = []
        for s in seq.steps:
            actions_txt = ", ".join(f"{a.qualifier} {a.target}".strip() for a in s.actions) or "—"
            init_txt = "INIT" if s.init else ""
            step_row_parts.append(
                f'<tr><td class="mono">S{s.number}</td><td>{_esc(s.name)}</td>'
                f"<td>{init_txt}</td>"
                f'<td class="mono">{_esc(actions_txt)}</td></tr>'
            )
        step_rows = "".join(step_row_parts)
        trans_rows = "".join(
            f"<tr><td class=\"mono\">T{t.number}</td><td>{_esc(t.name)}</td>"
            f"<td class=\"mono\">{_esc(t.condition or '—')}</td>"
            f"<td class=\"mono\">{_esc(', '.join(t.operands) or '—')}</td></tr>"
            for t in seq.transitions
        )
        graph_panels.append(
            f'<div class="card nw-card" id="{g_scope}" data-search="{_esc(seq.name.lower())}">'
            f'<div class="nw-head"><div class="nw-title-row"><strong>{_esc(seq.name)}</strong> '
            f'<span class="badge meta-pill">{len(seq.steps)} <span data-i18n="graph_steps">Steps</span> · '
            f'{len(seq.transitions)} <span data-i18n="graph_transitions">Transitions</span> · '
            f'{len(seq.branches)} <span data-i18n="graph_branches">Branches</span></span></div>'
            f'<div class="nw-actions">'
            f'<button type="button" class="btn copy-png-btn" data-copy-png="{g_scope}-raw-svg" data-png-name="graph_{_esc(g_slug)}.png" data-i18n="copy_png">Copy PNG</button>'
            f'</div></div>'
            f'<script type="text/plain" id="{g_scope}-raw-svg">{raw_g_svg_safe}</script>'
            f'<div class="nw-svg" style="overflow-x:auto;text-align:center">{display_g_svg}</div>'
            f'<details open style="margin-top:10px">'
            f'<summary class="small" style="cursor:pointer;font-weight:600">'
            f'<span data-i18n="graph_steps">Steps</span> &amp; <span data-i18n="graph_transitions">Transitions</span></summary>'
            f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin-top:8px">'
            f'<table><thead><tr><th data-i18n="th_step">Step</th><th>Name</th><th data-i18n="th_init">Init</th><th data-i18n="th_actions">Actions</th></tr></thead><tbody>{step_rows}</tbody></table>'
            f'<table><thead><tr><th data-i18n="th_transition">Transition</th><th>Name</th><th data-i18n="th_condition">Condition</th><th data-i18n="th_operands">Operands</th></tr></thead><tbody>{trans_rows}</tbody></table>'
            f'</div></details></div>'
        )
    def _build_nw_views_html(card_id: str, nw: dict[str, Any], default_view: str, file_stem: str) -> tuple[str, str]:
        raw_lad = render_network_svg(nw, theme="light", force_mode="lad")
        raw_fbd = render_network_svg(nw, theme="light", force_mode="fbd")
        raw_st = render_network_st(nw)
        lad_light = _scope_inline_svg_styles(raw_lad, ".svg-light")
        lad_dark = _scope_inline_svg_styles(render_network_svg(nw, theme="dark", force_mode="lad"), ".svg-dark")
        fbd_light = _scope_inline_svg_styles(raw_fbd, ".svg-light")
        fbd_dark = _scope_inline_svg_styles(render_network_svg(nw, theme="dark", force_mode="fbd"), ".svg-dark")
        raw_lad_safe = raw_lad.replace("</", "<\\/")
        raw_fbd_safe = raw_fbd.replace("</", "<\\/")
        raw_st_safe = raw_st.replace("</", "<\\/")
        lad_act = " active" if default_view == "lad" else ""
        fbd_act = " active" if default_view == "fbd" else ""
        cid = _esc(card_id)
        stem = _esc(file_stem)
        actions_html = (
            f'<div class="nw-actions">'
            f'<div class="view-toggle" role="group" aria-label="View mode">'
            f'<button type="button" class="view-toggle-btn{lad_act}" data-card="{cid}" data-view="lad" data-i18n-title="view_lad_title" title="Ladder Diagram (LAD)">LAD</button>'
            f'<button type="button" class="view-toggle-btn{fbd_act}" data-card="{cid}" data-view="fbd" data-i18n-title="view_fbd_title" title="Function Block Diagram (FBD)">FBD</button>'
            f'<button type="button" class="view-toggle-btn" data-card="{cid}" data-view="st" data-i18n-title="view_st_title" title="Structured Text (ST)">ST</button>'
            f'</div>'
            f'<button type="button" class="btn copy-active-png-btn" data-card="{cid}" data-dl-stem="{stem}" data-i18n="copy_png">Copy PNG</button>'
            f'<button type="button" class="btn copy-active-btn hidden" data-card="{cid}" data-i18n="copy">Copy</button>'
            f'<button type="button" class="btn btn-primary dl-active-btn hidden" data-card="{cid}" data-dl-stem="{stem}" data-i18n="download">Download</button>'
            f'</div>'
        )
        body_html = (
            f'<script type="text/plain" id="{cid}-raw-lad">{raw_lad_safe}</script>'
            f'<script type="text/plain" id="{cid}-raw-fbd">{raw_fbd_safe}</script>'
            f'<script type="text/plain" id="{cid}-raw-st">{raw_st_safe}</script>'
            f'<div class="nw-svg-wrap">'
            f'<div class="view-pane{lad_act}" data-view="lad">'
            f'<div class="svg-slot svg-light">{lad_light}</div>'
            f'<div class="svg-slot svg-dark">{lad_dark}</div>'
            f'</div>'
            f'<div class="view-pane{fbd_act}" data-view="fbd">'
            f'<div class="svg-slot svg-light">{fbd_light}</div>'
            f'<div class="svg-slot svg-dark">{fbd_dark}</div>'
            f'</div>'
            f'<div class="view-pane" data-view="st">'
            f'<pre class="code-box code-block"><code>{_highlight_scl_st(raw_st)}</code></pre>'
            f'</div>'
            f'</div>'
        )
        return actions_html, body_html

    # Build FBD tab cards (when non-empty FBD / FBD_CLASSIC networks exist)
    fbd_cards: list[str] = []
    for nw in fbd_networks:
        idx = nw.get("index")
        nid = nw.get("nid") or ""
        nw_label = f"FBD{idx:02d}" if isinstance(idx, int) else f"FBD{idx or '?'}"
        fbd_id = f"fbd-{idx}"
        actions_html, body_html = _build_nw_views_html(fbd_id, nw, "fbd", nw_label.lower())
        fbd_cards.append(
            f'<article class="card nw-card" id="{_esc(fbd_id)}" data-active-view="fbd" data-default-view="fbd" data-search="{_esc(nw_label.lower())} nid:{_esc(str(nid).lower())}">'
            f'<div class="nw-head"><div class="nw-title-row">'
            f'<span class="nw-id">{_esc(nw_label)}</span>'
            f'<span class="nw-nid">NID: {_esc(nid or "-")}</span>'
            f'<span class="nw-lang">{_esc(nw.get("language") or "FBD")}</span>'
            f'</div>{actions_html}</div>'
            f'{body_html}</article>'
        )

    default_tab = "tab-graph" if (not lad_networks and not scl_blocks and not fbd_networks and graph_blocks) else ("tab-fbd" if (not lad_networks and not scl_blocks and fbd_networks) else "tab-ladder")
    fbd_active = " active" if default_tab == "tab-fbd" else ""
    fbd_tab_btn = (
        f'<button type="button" class="tab-btn{fbd_active}" data-tab="tab-fbd" data-i18n="tab_fbd" data-parens-count="{len(fbd_networks)}">FBD ({len(fbd_networks)})</button>'
        if fbd_networks
        else ""
    )
    fbd_tab_section = (
        f'<section id="tab-fbd" class="tab-panel{fbd_active}">{"".join(fbd_cards)}</section>'
        if fbd_networks
        else ""
    )
    lad_active = " active" if default_tab == "tab-ladder" else ""
    graph_active = " active" if default_tab == "tab-graph" else ""
    graph_tab_btn = (
        f'<button type="button" class="tab-btn{graph_active}" data-tab="tab-graph" data-i18n="tab_graph" '
        f'data-parens-count="{len(graph_blocks)}">GRAPH SFC ({len(graph_blocks)})</button>'
        if graph_blocks
        else ""
    )
    graph_tab_section = (
        f'<section id="tab-graph" class="tab-panel{graph_active}">{"".join(graph_panels)}</section>'
        if graph_blocks
        else ""
    )

    # Build Ladder tab network cards & Block Explorer sidebar items (pure LAD only; GRAPH TrCoil rungs excluded)
    ladder_explorer_items: list[str] = []
    ladder_cards: list[str] = []
    for nw_pos, nw in enumerate(lad_networks):
        idx = nw.get("index")
        nid = nw.get("nid") or ""
        nw_label = f"NW{idx:02d}" if isinstance(idx, int) else f"NW{idx or '?'}"
        syms = nw_symbols.get(idx, [])
        syms_json = _esc(json.dumps(syms))
        syms_lower = _esc(" ".join(s.lower() for s in syms))
        nw_findings = [f for f in findings if f.get("network_index") == idx]
        badge_html = ""
        for nf in nw_findings:
            cls, glyph, label = _severity_badge(nf.get("severity", "INFO"))
            badge_html += f'<span class="badge {cls}" title="{_esc(nf.get("message", ""))}">{glyph} {_esc(nf.get("rule_id", label))}</span>'

        chips_html = "".join(
            f'<button type="button" class="sym-chip" data-sym="{_esc(s)}">{_esc(s)}</button>'
            for s in syms[:16]
        )
        if len(syms) > 16:
            chips_html += f'<span class="muted">+{len(syms) - 16} more</span>'

        nw_id = f"nw-{idx}"
        sel_cls = " active" if nw_pos == 0 else ""
        card_sel_cls = " selected" if nw_pos == 0 else ""
        lang_tag = str(nw.get("language") or "LAD")
        actions_html, body_html = _build_nw_views_html(nw_id, nw, "lad", nw_label.lower())

        ladder_explorer_items.append(
            f'<button type="button" class="explorer-item{sel_cls}" data-explorer-group="ladder" data-target-card="{_esc(nw_id)}" data-symbols="{syms_json}" data-search="{_esc(nw_label.lower())} nid:{_esc(str(nid).lower())} {syms_lower}">'
            f'<span class="explorer-name">{_esc(nw_label)}</span>'
            f'<span class="badge badge-neutral">{_esc(lang_tag)}</span>'
            f'</button>'
        )

        ladder_cards.append(
            f"""
            <article class="card nw-card{card_sel_cls}" id="{_esc(nw_id)}" data-active-view="lad" data-default-view="lad" data-nw-index="{_esc(idx)}" data-nid="{_esc(nid)}" data-symbols="{syms_json}" data-search="{_esc(nw_label.lower())} nid:{_esc(str(nid).lower())} {syms_lower}">
              <div class="nw-head">
                <div class="nw-title-row">
                  <span class="nw-id">{_esc(nw_label)}</span>
                  <span class="nw-nid">NID: {_esc(nid or "-")}</span>
                  <span class="nw-lang">{_esc(lang_tag)}</span>
                  {badge_html}
                </div>
                {actions_html}
                <div class="nw-chips">{chips_html}</div>
              </div>
              {body_html}
            </article>"""
        )

    if not ladder_cards:
        ladder_section_html = '<div class="card empty" data-i18n="empty_lad">No LAD networks extracted.</div>'
    else:
        ladder_section_html = (
            '<div class="explorer-layout" data-explorer="ladder">'
            '<aside class="explorer-sidebar">'
            '<div class="explorer-hdr" data-i18n="block_explorer">Block Explorer</div>'
            f'<div class="explorer-list">{"".join(ladder_explorer_items)}</div>'
            '</aside>'
            f'<div class="explorer-detail">{"".join(ladder_cards)}</div>'
            '</div>'
        )

    # Build XRef tab rows
    xref_rows: list[str] = []
    for sym, info in symbols_map.items():
        reads = info.get("reads") or []
        writes = info.get("writes") or []
        cls = str(info.get("classification") or "")
        loc_parts: list[str] = []
        for r in reads:
            loc_parts.append(_format_xref_loc(r, "R"))
        for w in writes:
            loc_parts.append(_format_xref_loc(w, "W"))
        loc_str = ", ".join(loc_parts) or "-"
        class_badge = (
            '<span class="badge sev-warn">▲ <span data-i18n="class_write_only">write_only</span></span>'
            if cls == "write_only"
            else (
                '<span class="badge sev-info">◆ <span data-i18n="class_read_only">read_only</span></span>'
                if cls == "read_only"
                else '<span class="badge badge-neutral" data-i18n="class_internal">internal</span>'
            )
        )
        xref_rows.append(
            f"""
            <tr class="xref-row" data-sym="{_esc(sym)}" data-class="{_esc(cls)}" data-search="{_esc(sym.lower())} {_esc(cls.lower())} {_esc(loc_str.lower())}">
              <td><button type="button" class="sym-link" data-sym="{_esc(sym)}">{_esc(sym)}</button></td>
              <td>{class_badge}</td>
              <td class="num">{len(reads)}</td>
              <td class="num">{len(writes)}</td>
              <td class="mono small">{_esc(loc_str)}</td>
            </tr>"""
        )

    if not xref_rows:
        xref_rows.append('<tr><td colspan="5" class="empty" data-i18n="empty_xref">No non-literal symbols extracted.</td></tr>')

    # Build Lint tab rows
    lint_rows: list[str] = []
    for f in findings:
        cls, glyph, _ = _severity_badge(f.get("severity", "INFO"))
        nw_idx = f.get("network_index")
        if isinstance(nw_idx, int):
            nw_lbl = f"NW{nw_idx:02d}"
            loc_btn = f'<button type="button" class="nw-jump" data-nw="{_esc(nw_idx)}">{_esc(nw_lbl)}</button>'
        elif f.get("source") == "scl" or f.get("block_title") or f.get("block_index") is not None:
            bidx = f.get("block_index")
            title = f.get("block_title")
            line = f.get("line")
            nw_lbl = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
            if line is not None:
                nw_lbl += f":L{line}"
            loc_btn = f'<button type="button" class="scl-jump" data-scl-block="{_esc(bidx or 1)}">{_esc(nw_lbl)}</button>'
        else:
            nw_lbl = "NW?"
            loc_btn = f'<button type="button" class="nw-jump" data-nw="">{_esc(nw_lbl)}</button>'
        lint_rows.append(
            f"""
            <tr class="lint-row" data-search="{_esc(str(f.get('rule_id', '')).lower())} {_esc(str(f.get('symbol', '')).lower())} {_esc(str(f.get('message', '')).lower())}">
              <td><span class="badge {cls}">{glyph} {_esc(f.get("severity"))}</span></td>
              <td class="mono">{_esc(f.get("rule_id"))}</td>
              <td>{loc_btn}</td>
              <td class="mono">{_esc(f.get("symbol"))}</td>
              <td>{_esc(f.get("message"))}</td>
            </tr>"""
        )

    if not lint_rows:
        lint_rows.append('<tr><td colspan="5" class="empty" data-i18n="empty_lint">0 lint findings.</td></tr>')

    # Hardware & TOs
    hw_list = list(project.get("hardware_mlfbs") or [])
    cpu_devices = list(project.get("devices") or [])
    hw_cpu_rows: list[str] = []
    for dev in cpu_devices:
        if not isinstance(dev, dict):
            continue
        d_name = str(dev.get("name") or "")
        d_mlfb = str(dev.get("mlfb") or "")
        d_fam = str(dev.get("family") or "")
        hay = _esc(f"{d_name} {d_mlfb} {d_fam}".lower())
        hw_cpu_rows.append(
            f'<tr class="hw-filter-row" data-hw-search="{hay}">'
            f'<td class="mono"><strong>{_esc(d_name)}</strong></td>'
            f'<td class="mono">{_esc(d_mlfb)}</td>'
            f'<td><span class="badge badge-neutral">{_esc(d_fam)}</span></td>'
            "</tr>"
        )
    hw_cpu_section = (
        '<div class="hw-subhdr" data-i18n="hw_sec_cpu_stations">DETECTED CPU STATIONS</div>'
        '<div style="overflow-x:auto"><table class="data-table"><thead><tr>'
        '<th data-i18n="hw_col_cpu_station">Station</th>'
        '<th data-i18n="hw_col_cpu_mlfb">MLFB</th>'
        '<th data-i18n="hw_col_cpu_family">Family</th>'
        f'</tr></thead><tbody>{"".join(hw_cpu_rows)}</tbody></table></div>'
        if hw_cpu_rows
        else ""
    )
    to_obj = project.get("technology_objects") or {}
    to_instances = list(to_obj.get("instances") or [])
    to_types = list(to_obj.get("types") or [])
    hmi_obj = project.get("hmi_inventory") or {}
    hmi_screens = list(hmi_obj.get("screens") or [])
    hmi_widgets = list(hmi_obj.get("widgets") or [])
    hmi_widget_details = list(hmi_obj.get("widget_details") or [])
    hmi_captions = list(hmi_obj.get("captions") or [])
    hmi_btn_captions = list(hmi_obj.get("button_captions") or [])
    hmi_tags = list(hmi_obj.get("hmi_tags") or [])
    hmi_plc_links = list(hmi_obj.get("plc_tag_links") or [])
    hmi_popup_count = int(hmi_obj.get("popup_screens") or 0)

    hw_csv_rows: list[list[str]] = [["name", "model", "category", "location", "details"]]
    hw_dev_rows: list[str] = []
    for idx, m in enumerate(hw_list, start=1):
        cat = classify_mlfb(str(m))
        name = f"{cat}_{idx:02d}"
        hw_csv_rows.append([name, str(m), cat, "-", "PEData.plf"])
        hay = _esc(f"{name} {m} {cat}".lower())
        hw_dev_rows.append(
            f'<tr class="hw-filter-row" data-hw-search="{hay}">'
            f'<td class="mono"><strong>{_esc(name)}</strong></td>'
            f'<td class="mono">{_esc(m)}</td>'
            f'<td><span class="badge badge-neutral">{_esc(cat)}</span></td>'
            '<td class="mono num">-</td>'
            '<td>PEData.plf</td>'
            '</tr>'
        )
    if not hw_dev_rows:
        hw_dev_rows.append(
            '<tr><td colspan="5" class="muted" data-i18n="hw_empty_note">'
            'Hardware inventory requires a full TIA Portal archive (.zap/.ap); '
            'source-only inputs do not contain station configuration.'
            '</td></tr>'
        )

    hw_to_rows: list[str] = []
    for inst in to_instances:
        hw_csv_rows.append([str(inst), "Technology Object", "TO", "-", "TIA Motion"])
        hay = _esc(f"{inst} technology object to".lower())
        hw_to_rows.append(
            f'<tr class="hw-filter-row" data-hw-search="{hay}">'
            f'<td class="mono"><strong>{_esc(inst)}</strong></td>'
            '<td class="mono">Technology Object</td>'
            '<td class="mono num">-</td>'
            '<td>TIA Motion</td>'
            '</tr>'
        )
    for ttype in to_types:
        hw_csv_rows.append([str(ttype), "TO Type", "TO", "-", "Definition"])
        hay = _esc(f"{ttype} to type".lower())
        hw_to_rows.append(
            f'<tr class="hw-filter-row" data-hw-search="{hay}">'
            f'<td class="mono"><strong>{_esc(ttype)}</strong></td>'
            '<td class="mono">TO Type</td>'
            '<td class="mono num">-</td>'
            '<td>Definition</td>'
            '</tr>'
        )
    hw_to_section = (
        '<div class="hw-subhdr sub-next" data-i18n="hw_sec_drives">DRIVES, AXES &amp; TECHNOLOGY OBJECTS</div>'
        '<div style="overflow-x:auto"><table class="data-table"><thead><tr>'
        '<th data-i18n="hw_col_name">Name</th>'
        '<th data-i18n="hw_col_type_model">Type / Model</th>'
        '<th class="num" data-i18n="hw_col_bus_addr">Bus / Address</th>'
        '<th data-i18n="hw_col_details">Details / Parameters</th>'
        f'</tr></thead><tbody>{"".join(hw_to_rows)}</tbody></table></div>'
        if hw_to_rows
        else ""
    )

    hw_hmi_rows: list[str] = []
    for scr in hmi_screens:
        hw_csv_rows.append([str(scr), "HMI Screen", "HMI", "-", f"{len(hmi_widgets)} widgets"])
        hay = _esc(f"{scr} hmi screen".lower())
        hw_hmi_rows.append(
            f'<tr class="hw-filter-row" data-hw-search="{hay}">'
            f'<td class="mono"><strong>{_esc(scr)}</strong></td>'
            '<td><span class="badge badge-neutral">SCREEN</span></td>'
            '<td>WinCC HMI</td>'
            '</tr>'
        )
    if hmi_popup_count > 0:
        hw_hmi_rows.append(
            '<tr class="hw-filter-row" data-hw-search="popup screens hmi">'
            '<td class="mono" data-i18n="hw_popup_screens">Popup screens</td>'
            '<td><span class="badge badge-neutral">POPUP</span></td>'
            f'<td class="num"><strong>{hmi_popup_count}</strong></td>'
            '</tr>'
        )
    hw_hmi_section = (
        '<div class="hw-subhdr sub-next" data-i18n="hw_sec_hmi">HMI INVENTORY</div>'
        '<div style="overflow-x:auto"><table class="data-table"><thead><tr>'
        '<th data-i18n="hw_col_screen">Name / Screen</th>'
        '<th data-i18n="hw_col_type">Type</th>'
        '<th data-i18n="hw_col_details">Details</th>'
        f'</tr></thead><tbody>{"".join(hw_hmi_rows)}</tbody></table></div>'
        if hw_hmi_rows
        else ""
    )

    has_hw_items = bool(hw_list or to_instances or to_types or hmi_screens)
    def _csv_cell(v: str) -> str:
        return f'"{v.replace(chr(34), chr(34)*2)}"' if any(c in v for c in '",\n') else v
    hw_csv_text = "\n".join(",".join(_csv_cell(c) for c in r) for r in hw_csv_rows) + "\n"
    hw_dl_btn = (
        '<button type="button" class="btn btn-primary dl-btn" '
        'data-dl-target="hw-csv-raw" data-dl-name="hardware.csv" '
        'data-dl-mime="text/csv;charset=utf-8" data-i18n="hw_dl_csv">Download hardware.csv</button>'
        if has_hw_items
        else ""
    )
    hw_html = "".join(hw_dev_rows)
    if hmi_widget_details:
        hmi_has_geom = any(
            "left" in wd and "top" in wd and "width" in wd and "height" in wd
            for wd in hmi_widget_details
        )
        hmi_has_cap = any(bool(str(wd.get("caption") or "").strip()) for wd in hmi_widget_details)
        th_cells = [
            '<th data-i18n="hw_col_widget">Widget</th>',
            '<th data-i18n="hw_col_class">Class</th>',
        ]
        if hmi_has_cap:
            th_cells.append('<th data-i18n="hw_col_caption">Caption</th>')
        if hmi_has_geom:
            th_cells.append('<th data-i18n="hw_col_bounds">Bounds (L, T, W×H)</th>')
        rows_list: list[str] = []
        for wd in hmi_widget_details:
            td_cells = [
                f"<td><code>{_esc(wd.get('name', ''))}</code></td>",
                f"<td><code>{_esc(wd.get('class', ''))}</code></td>",
            ]
            if hmi_has_cap:
                cap_txt = str(wd.get("caption") or "").strip()
                if cap_txt:
                    td_cells.append(f"<td><code>{_esc(cap_txt)}</code></td>")
                else:
                    td_cells.append('<td class="muted">—</td>')
            if hmi_has_geom:
                if "left" in wd and "top" in wd and "width" in wd and "height" in wd:
                    bounds_txt = f"{wd['left']}, {wd['top']}, {wd['width']}×{wd['height']}"
                else:
                    bounds_txt = "—"
                td_cells.append(f"<td><code>{_esc(bounds_txt)}</code></td>")
            rows_list.append("<tr>" + "".join(td_cells) + "</tr>")
        hmi_widget_rows = "".join(rows_list)
        hmi_widgets_section = (
            f'<h4 data-i18n="hw_widgets_label">Widgets</h4>'
            f'<table class="data-table"><thead><tr>{"".join(th_cells)}'
            f'</tr></thead><tbody>{hmi_widget_rows}</tbody></table>'
        )
    elif hmi_widgets:
        hmi_widgets_section = (
            f'<h4 data-i18n="hw_widgets_label">Widgets</h4>'
            f'<ul>{"".join(f"<li><code>{_esc(w)}</code></li>" for w in hmi_widgets)}</ul>'
        )
    else:
        hmi_widgets_section = ""
    hmi_btn_captions_section = (
        f'<h4 data-i18n="hw_btn_captions">Button Captions</h4>'
        f'<ul>{"".join(f"<li><code>{_esc(c)}</code></li>" for c in hmi_btn_captions)}</ul>'
        if hmi_btn_captions
        else ""
    )
    hmi_captions_section = (
        f'<h4 data-i18n="hw_captions">Screen Captions</h4>'
        f'<ul>{"".join(f"<li><code>{_esc(c)}</code></li>" for c in hmi_captions)}</ul>'
        if hmi_captions
        else ""
    )
    hmi_tags_section = (
        f'<h4 data-i18n="hw_hmi_tags">HMI Tags</h4>'
        f'<ul>{"".join(f"<li><code>{_esc(t)}</code></li>" for t in hmi_tags)}</ul>'
        if hmi_tags
        else ""
    )
    if hmi_plc_links:
        link_rows = "".join(
            f"<tr><td><code>{_esc(lnk.get('tag', ''))}</code></td>"
            f"<td><code>{_esc(', '.join(f'NW{int(n):02d}' for n in (lnk.get('networks') or [])))}</code></td></tr>"
            for lnk in hmi_plc_links
        )
        hmi_plc_links_section = (
            f'<h4 data-i18n="hw_hmi_plc_links">HMI ↔ PLC Tag Cross-Reference</h4>'
            f'<table class="data-table"><thead><tr>'
            f'<th data-i18n="hw_col_hmi_tag">HMI Tag</th>'
            f'<th data-i18n="hw_col_plc_nws">PLC Networks</th>'
            f'</tr></thead><tbody>{link_rows}</tbody></table>'
        )
    else:
        hmi_plc_links_section = ""

    hmi_wireframes = render_hmi_screen_wireframes(hmi_obj)
    if len(hmi_wireframes) == 1:
        wf0 = hmi_wireframes[0]
        hmi_wireframe_raw = wf0["svg"].replace("</", "<\\/")
        hmi_wireframe_section = (
            '<div class="card pad" id="compact-hmi" style="margin-bottom:14px">'
            '<div class="code-toolbar" style="margin-bottom:8px">'
            '<div><strong data-i18n="hw_wireframe_title">HMI Screen Wireframe Preview</strong>'
            ' <span class="small muted" data-i18n="hw_wireframe_sub">(ISA-101 layout from extracted widget bounds)</span></div>'
            '<div style="display:flex;gap:6px">'
            '<button type="button" class="btn copy-png-btn" data-copy-png="hmi-wireframe-raw-svg" data-png-name="hmi_wireframe.png" data-i18n="copy_png">Copy PNG</button>'
            '</div></div>'
            f'<div class="svg-wrap">{wf0["svg"]}</div>'
            f'<script type="text/plain" id="hmi-wireframe-raw-svg">{hmi_wireframe_raw}</script>'
            '</div>'
        )
    elif len(hmi_wireframes) > 1:
        scr_tab_btns: list[str] = []
        scr_panels: list[str] = []
        first_dl_name = "screen_01_wireframe.svg"
        for i, wf in enumerate(hmi_wireframes):
            sname = str(wf.get("name") or f"Screen_{i + 1}")
            wcnt = int(wf.get("widget_count") or 0)
            slug = re.sub(r"[^A-Za-z0-9_-]+", "_", sname.strip()).strip("_") or f"screen_{i + 1:02d}"
            dl_name = f"{slug}_wireframe.svg"
            if i == 0:
                first_dl_name = dl_name
            active_cls = " active" if i == 0 else ""
            aria_sel = "true" if i == 0 else "false"
            raw_id = f"hmi-wireframe-raw-svg-{i}"
            wf_raw = wf["svg"].replace("</", "<\\/")
            scr_tab_btns.append(
                f'<button type="button" class="subtab-btn hmi-screen-tab{active_cls}" '
                f'role="tab" aria-selected="{aria_sel}" data-hmi-screen-idx="{i}" '
                f'data-hmi-raw-id="{raw_id}" data-hmi-dl-name="{_esc(dl_name)}">'
                f'{_esc(sname)} ({wcnt})</button>'
            )
            scr_panels.append(
                f'<div class="subtab-panel hmi-screen-panel{active_cls}" data-hmi-screen-idx="{i}">'
                f'<div class="svg-wrap">{wf["svg"]}</div>'
                f'<script type="text/plain" id="{raw_id}">{wf_raw}</script>'
                '</div>'
            )
        hmi_wireframe_section = (
            '<div class="card pad" id="compact-hmi" style="margin-bottom:14px">'
            '<div class="code-toolbar" style="margin-bottom:8px">'
            '<div><strong data-i18n="hw_wireframe_title">HMI Screen Wireframe Preview</strong>'
            ' <span class="small muted" data-i18n="hw_wireframe_sub">(ISA-101 layout from extracted widget bounds)</span></div>'
            '<div style="display:flex;gap:6px">'
            f'<button type="button" id="hmi-wireframe-copy-btn" class="btn copy-png-btn" data-copy-png="hmi-wireframe-raw-svg-0" data-png-name="{_esc(first_dl_name.replace(".svg", ".png"))}" data-i18n="copy_png">Copy PNG</button>'
            '</div></div>'
            f'<div class="subtabs hmi-screen-tabs" role="tablist" aria-label="HMI screens">{"".join(scr_tab_btns)}</div>'
            f'{"".join(scr_panels)}'
            '</div>'
        )
    else:
        hmi_wireframe_section = ""

    db_inventory = project.get("db_inventory") or []
    db_start_values = project.get("db_start_values") or []
    db_start_only = [r for r in db_start_values if r.get("start_value")]
    if db_inventory or db_start_values:
        db_parts: list[str] = [
            '<div class="card pad" id="compact-db" style="margin-top:14px">',
            '<h3 data-i18n="hw_db_title">Data Blocks &amp; Start Values</h3>',
            '<p class="small muted" data-i18n="hw_db_note">Online snapshots and actual values are not stored offline in PEData.plf.</p>',
        ]
        if db_inventory:
            db_inv_rows = "".join(
                f"<tr><td><code>{_esc(db.get('name', ''))}</code></td>"
                f"<td><code>{_esc(db.get('kind', ''))}</code></td>"
                f"<td><code>{_esc(db.get('parent_type') or '—')}</code></td>"
                f"<td>{int(db.get('refs') or 0)}</td></tr>"
                for db in db_inventory
            )
            db_parts.append(
                f'<h4><span data-i18n="hw_db_inv">DB Inventory</span> ({len(db_inventory)})</h4>'
                f'<table class="data-table"><thead><tr>'
                f'<th data-i18n="hw_db_col_block">Block</th>'
                f'<th data-i18n="hw_db_col_kind">Kind</th>'
                f'<th data-i18n="hw_db_col_parent">Parent</th>'
                f'<th data-i18n="hw_db_col_refs">Refs</th>'
                f'</tr></thead><tbody>{db_inv_rows}</tbody></table>'
            )
        if db_start_only:
            cap_rows = db_start_only[:200]
            sv_rows = "".join(
                f"<tr><td><code>{_esc(r.get('section') or '—')}</code></td>"
                f"<td><code>{_esc(r.get('member_path', ''))}</code></td>"
                f"<td><code>{_esc(r.get('data_type') or '—')}</code></td>"
                f"<td><code>{_esc(r.get('offset') or '—')}</code></td>"
                f"<td><code>{_esc(r.get('remanence') or '—')}</code></td>"
                f"<td><code>{_esc(r.get('start_value', ''))}</code></td></tr>"
                for r in cap_rows
            )
            trunc_note = (
                f' <span class="small muted">(showing {len(cap_rows)} of {len(db_start_only)})</span>'
                if len(db_start_only) > len(cap_rows)
                else ""
            )
            db_parts.append(
                f'<h4 style="margin-top:12px"><span data-i18n="hw_db_start_vals">Interface Start Values</span> '
                f'({len(db_start_only)} / {len(db_start_values)}){trunc_note}</h4>'
                f'<div style="overflow-x:auto"><table class="data-table"><thead><tr>'
                f'<th data-i18n="hw_db_col_section">Section</th>'
                f'<th data-i18n="hw_db_col_member">Member</th>'
                f'<th data-i18n="hw_db_col_type">Type</th>'
                f'<th data-i18n="hw_db_col_offset">Offset</th>'
                f'<th data-i18n="hw_db_col_rem">Remanence</th>'
                f'<th data-i18n="hw_db_col_start">Start Value</th>'
                f'</tr></thead><tbody>{sv_rows}</tbody></table></div>'
            )
        db_parts.append('</div>')
        db_section_html = "".join(db_parts)
    else:
        db_section_html = ""

    # Sysmac Migration sub-tabs
    sysmac_order = [
        ("sysmac_program.st", "sysmac_program.st"),
        ("sysmac_ladder_guide.md", "sysmac_ladder_guide.md"),
        ("global_variables.csv", "global_variables.csv"),
        ("local_variables.csv", "local_variables.csv"),
        ("migration_checklist.md", "migration_checklist.md"),
    ]
    if "db_values.csv" in sysmac_files:
        sysmac_order.append(("db_values.csv", "db_values.csv"))
    sysmac_btns: list[str] = []
    sysmac_panels: list[str] = []
    for i, (fname, label) in enumerate(sysmac_order):
        active_cls = " active" if i == 0 else ""
        content = sysmac_files.get(fname, "")
        panel_id = f"sysmac-{i}"
        sysmac_btns.append(
            f'<button type="button" class="subtab-btn{active_cls}" data-subtab="{panel_id}">{_esc(label)}</button>'
        )
        sysmac_panels.append(
            f"""
            <div class="subtab-panel{active_cls}" id="{panel_id}">
              <div class="code-toolbar">
                <span class="mono small"><strong>{_esc(label)}</strong></span>
                <div style="display:flex;gap:6px">
                  <button type="button" class="btn copy-btn" data-copy-target="{panel_id}-code" data-i18n="copy">Copy</button>
                  <button type="button" class="btn btn-primary dl-btn" data-dl-target="{panel_id}-code" data-dl-name="{_esc(fname)}" data-dl-mime="text/plain;charset=utf-8" data-i18n="download">Download</button>
                </div>
              </div>
              <pre class="code-box" id="{panel_id}-code">{_esc(content)}</pre>
            </div>"""
        )

    bulk_view_toggle_html = (
        '<div class="view-toggle bulk-view-toggle" role="group" aria-label="Global view mode">'
        '<button type="button" class="view-toggle-btn bulk-view-btn active" data-bulk-view="default" data-i18n="bulk_view_default" data-i18n-title="bulk_view_default_title" title="Restore authored view for all networks">Default</button>'
        '<button type="button" class="view-toggle-btn bulk-view-btn" data-bulk-view="lad" data-i18n="bulk_view_lad" data-i18n-title="bulk_view_lad_title" title="Show all networks as LAD">All LAD</button>'
        '<button type="button" class="view-toggle-btn bulk-view-btn" data-bulk-view="fbd" data-i18n="bulk_view_fbd" data-i18n-title="bulk_view_fbd_title" title="Show all networks as FBD">All FBD</button>'
        '<button type="button" class="view-toggle-btn bulk-view-btn" data-bulk-view="st" data-i18n="bulk_view_st" data-i18n-title="bulk_view_st_title" title="Show all networks as ST">All ST</button>'
        '</div>'
        if (lad_networks or fbd_networks)
        else ""
    )

    known_symbols_json = json.dumps(list(symbols_map.keys()))

    # Build SCL Blocks tab panels & Block Explorer sidebar items
    scl_explorer_items: list[str] = []
    scl_panels: list[str] = []
    for i, blk in enumerate(scl_blocks, start=1):
        bname = str(blk.get("name") or blk.get("inferred_name") or f"SCL_Block_{i:02d}")
        scl_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", bname.strip()).strip("_") or f"SCL_Block_{i:02d}"
        code = str(blk.get("code") or "")
        code_id = f"scl-block-{i}-code"
        card_id = f"scl-block-{i}"
        sel_cls = " active" if i == 1 else ""
        card_sel_cls = " selected" if i == 1 else ""
        src_val = str(blk.get("source") or "?")
        search_val = _esc(f"{bname} {src_val}".lower())
        scl_explorer_items.append(
            f'<button type="button" class="explorer-item{sel_cls}" data-explorer-group="scl" data-target-card="{card_id}" data-search="{search_val}">'
            f'<span class="explorer-name">{_esc(bname)}</span>'
            f'<span class="badge badge-neutral">SCL</span>'
            f'</button>'
        )
        scl_panels.append(
            f"""
            <article class="card scl-card{card_sel_cls}" id="{card_id}" data-search="{search_val}">
              <div class="code-toolbar">
                <div class="nw-title-row">
                  <strong class="code-title">{_esc(bname)}</strong>
                  <span class="badge meta-pill">{_esc(src_val)} &middot; {blk.get("line_count", 0)} lines</span>
                </div>
                <div style="display:flex;gap:6px">
                  <button type="button" class="btn copy-btn" data-copy-target="{code_id}" data-i18n="copy">Copy</button>
                  <button type="button" class="btn btn-primary dl-btn" data-dl-target="{code_id}" data-dl-name="{_esc(scl_slug)}.scl" data-dl-mime="text/plain;charset=utf-8" data-i18n="download">Download</button>
                </div>
              </div>
              <pre class="code-box" id="{code_id}">{_highlight_scl_st(code)}</pre>
            </article>"""
        )
    if not scl_panels:
        scl_section_html = '<div class="card empty" data-i18n="empty_scl">No SCL blocks extracted.</div>'
    else:
        scl_section_html = (
            '<div class="explorer-layout" data-explorer="scl">'
            '<aside class="explorer-sidebar">'
            '<div class="explorer-hdr" data-i18n="block_explorer">Block Explorer</div>'
            f'<div class="explorer-list">{"".join(scl_explorer_items)}</div>'
            '</aside>'
            f'<div class="explorer-detail">{"".join(scl_panels)}</div>'
            '</div>'
        )

    compact_fbd_nav = (
        '<a href="#compact-fbd" data-i18n="tab_fbd">FBD</a>'
        if fbd_networks
        else ""
    )
    compact_fbd_section = (
        '<section id="compact-fbd" class="compact-section">'
        f'<h2 data-i18n="tab_fbd">FBD ({len(fbd_networks)})</h2>'
        '<div id="compact-fbd-body"></div>'
        '</section>'
        if fbd_networks
        else ""
    )
    compact_graph_nav = (
        '<a href="#compact-graph" data-i18n="tab_graph">GRAPH SFC</a>'
        if graph_blocks
        else ""
    )
    compact_graph_section = (
        '<section id="compact-graph" class="compact-section">'
        f'<h2 data-i18n="tab_graph">GRAPH SFC ({len(graph_blocks)})</h2>'
        '<div id="compact-graph-body"></div>'
        '</section>'
        if graph_blocks
        else ""
    )
    compact_hmi_nav = (
        '<a href="#compact-hmi" data-i18n="nav_hmi">WinCC HMI</a>'
        if (hmi_screens or hmi_wireframes)
        else ""
    )
    compact_db_nav = (
        '<a href="#compact-db" data-i18n="nav_db_data">DB Data</a>'
        if (db_inventory or db_start_values)
        else ""
    )
    compact_kpi_cards = "".join(
        f'<div class="kpi-card"><div class="kpi-card-label" data-i18n="{_esc(lbl_key)}">{_esc(lbl)}</div>'
        f'<div class="kpi-card-value">{_esc(val)}</div></div>'
        for lbl_key, lbl, val in [
            ("kpi_networks", "Networks", len(lad_networks)),
            ("kpi_scl", "SCL Blocks", len(scl_blocks)),
            ("kpi_symbols", "Symbols", xref.get("total_symbols", 0)),
            ("kpi_errors", "Errors", err_count),
            ("kpi_warnings", "Warnings", warn_count),
            ("kpi_info", "Info", info_count),
        ]
    )

    return f"""<!DOCTYPE html>
<html lang="{initial_lang}" data-theme="{initial_theme}" data-layout="classic">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(proj_name)} — open-zap ISA-101 Dossier</title>
<style>
  :root, [data-theme="light"] {{
    --font-mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-error: #DC2626;
    --accent-error-bg: #FEE2E2;
    --accent-warn: #D97706;
    --accent-warn-bg: #FEF3C7;
    --accent-info: #0369A1;
    --accent-info-bg: #E0F2FE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --code-bg: #F1F3F6;
    --svg-bg: #FFFFFF;
    --svg-hdr-bg: #E8EEF5;
    --svg-hdr-line: #CFD5DE;
    --svg-hdr-title: #1E242B;
    --svg-badge-bg: #2563EB;
    --svg-badge-txt: #FFFFFF;
    --svg-wire: #525D6B;
    --svg-rail: #1E242B;
    --svg-sym: #1E242B;
    --svg-sym-accent: #2563EB;
    --svg-var-lbl: #1E242B;
    --svg-pin-lbl: #525D6B;
    --svg-inst-lbl: #525D6B;
    --svg-box: #FFFFFF;
    --svg-box-stroke: #525D6B;
    --svg-box-hdr: #E2E8F0;
    --svg-box-title: #1E242B;
    --svg-neg-dot: #FFFFFF;
  }}
  [data-theme="dark"] {{
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-error: #DC2626;
    --accent-error-bg: rgba(220, 38, 38, 0.22);
    --accent-warn: #D97706;
    --accent-warn-bg: rgba(217, 119, 6, 0.22);
    --accent-info: #0369A1;
    --accent-info-bg: rgba(3, 105, 161, 0.24);
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --code-bg: #161A20;
    --svg-bg: #2D3540;
    --svg-hdr-bg: #252B33;
    --svg-hdr-line: #38414D;
    --svg-hdr-title: #E2E6EC;
    --svg-badge-bg: #2563EB;
    --svg-badge-txt: #FFFFFF;
    --svg-wire: #98A2B3;
    --svg-rail: #CBD5E1;
    --svg-sym: #E2E6EC;
    --svg-sym-accent: #60A5FA;
    --svg-var-lbl: #E2E6EC;
    --svg-pin-lbl: #98A2B3;
    --svg-inst-lbl: #93C5FD;
    --svg-box: #252B33;
    --svg-box-stroke: #98A2B3;
    --svg-box-hdr: #333C48;
    --svg-box-title: #E2E6EC;
    --svg-neg-dot: #2D3540;
  }}
  [data-theme="light"] .svg-dark {{ display: none; }}
  [data-theme="dark"] .svg-light {{ display: none; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    font-size: 14px;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    line-height: 1.5;
  }}
  header.topbar {{
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 8px 18px;
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }}
  .brand {{ display: flex; flex-direction: column; gap: 2px; }}
  .brand h1 {{ margin: 0; font-size: 20px; font-weight: 700; letter-spacing: 0.01em; }}
  .brand .meta {{ font-size: 12px; color: var(--ink-secondary); }}
  .kpis {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .kpi {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    height: 26px;
    padding: 0 10px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid #CFD5DE;
    background: #FFFFFF;
    border-radius: 4px;
    color: #1E242B;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}
  [data-theme="dark"] .kpi {{
    background: #2D3540;
    border-color: #38414D;
    color: #E2E6EC;
  }}
  .kpi.sev-error {{ background: #FEE2E2; border-color: #DC2626; color: #B91C1C; }}
  [data-theme="dark"] .kpi.sev-error {{ background: rgba(220, 38, 38, 0.22); border-color: #EF4444; color: #FCA5A5; }}
  .kpi.sev-warn {{ background: #FEF3C7; border-color: #D97706; color: #B45309; }}
  [data-theme="dark"] .kpi.sev-warn {{ background: rgba(217, 119, 6, 0.22); border-color: #F59E0B; color: #FCD34D; }}
  .kpi.sev-info {{ background: #E0F2FE; border-color: #0369A1; color: #0369A1; }}
  [data-theme="dark"] .kpi.sev-info {{ background: rgba(3, 105, 161, 0.24); border-color: #38BDF8; color: #93C5FD; }}
  .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  input.search {{
    padding: 6px 10px;
    font-size: 13px;
    min-width: 210px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
  }}
  input.search:focus {{ outline: 2px solid var(--accent-active); outline-offset: 1px; }}
  .btn {{
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
  }}
  .btn:hover {{ border-color: var(--accent-active); }}
  .btn-primary {{
    background: var(--accent-active);
    border-color: var(--accent-active);
    color: #FFFFFF;
  }}
  .btn-primary:hover {{ filter: brightness(0.95); }}
  nav.tabs {{
    display: flex;
    flex-wrap: nowrap;
    overflow-x: auto;
    gap: 2px;
    padding: 0 14px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    align-items: center;
  }}
  .tabs-right {{
    margin-left: auto;
    display: inline-flex;
    align-items: center;
    flex-shrink: 0;
    padding: 4px 0;
  }}
  .tab-btn {{
    font-family: inherit;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.3;
    padding: 8px 12px;
    color: var(--ink-secondary);
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    cursor: pointer;
    white-space: nowrap;
  }}
  .tab-btn:focus {{ outline: none; }}
  .tab-btn:focus-visible {{ outline: 2px solid var(--accent-active); outline-offset: -2px; border-radius: 3px; }}
  .tab-btn.active {{
    color: #1D4ED8;
    border-bottom: 2px solid #2563EB;
  }}
  [data-theme="dark"] .tab-btn.active {{
    color: #93C5FD;
    border-bottom: 2px solid #2563EB;
  }}
  main {{ padding: 12px; max-width: none; width: 100%; margin: 0; }}
  .explorer-layout {{
    display: grid;
    grid-template-columns: 260px minmax(0, 1fr);
    gap: 12px;
    background: var(--bg-canvas);
    align-items: stretch;
    min-height: 520px;
  }}
  .explorer-sidebar {{
    display: flex;
    flex-direction: column;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 6px;
    overflow: hidden;
    min-height: 520px;
  }}
  .explorer-hdr {{
    padding: 8px 12px;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--ink-secondary);
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  .explorer-list {{
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    flex: 1;
  }}
  .explorer-item {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    text-align: left;
    border: 0;
    border-left: 3px solid transparent;
    background: transparent;
    color: var(--ink-primary);
    padding: 7px 10px;
    cursor: pointer;
    font-family: inherit;
    font-size: 13px;
    font-weight: 400;
  }}
  .explorer-item:hover {{ background: #F7F8FA; }}
  [data-theme="dark"] .explorer-item:hover {{ background: #333C48; }}
  .explorer-item.active,
  .explorer-item.active:hover {{
    background: #DBEAFE;
    border-left: 3px solid #2563EB;
    color: #1D4ED8;
    font-weight: 600;
  }}
  [data-theme="dark"] .explorer-item.active,
  [data-theme="dark"] .explorer-item.active:hover {{
    background: rgba(37, 99, 235, 0.24);
    border-left: 3px solid #2563EB;
    color: #E2E6EC;
  }}
  .explorer-item .badge {{
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    padding: 2px 6px;
    border-radius: 4px;
    background: #F7F8FA;
    color: #525D6B;
    border: 1px solid #CFD5DE;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .explorer-item.active .badge {{
    background: #FFFFFF;
    color: #1D4ED8;
    border-color: #93C5FD;
  }}
  [data-theme="dark"] .explorer-item .badge {{
    background: #252B33;
    color: #CBD5E1;
    border-color: #38414D;
  }}
  [data-theme="dark"] .explorer-item.active .badge {{
    background: rgba(37, 99, 235, 0.18);
    color: #E2E6EC;
    border-color: #3B82F6;
  }}
  .explorer-name {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .explorer-detail {{
    min-width: 0;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 6px;
    overflow: hidden;
  }}
  .explorer-detail > .nw-card,
  .explorer-detail > .scl-card {{
    display: none;
    margin: 0;
    border: 0;
    border-radius: 0;
    background: var(--bg-elevated);
  }}
  .explorer-detail > .nw-card.selected,
  .explorer-detail > .scl-card.selected {{
    display: block;
  }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .highlight-banner {{
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 8px 12px;
    margin-bottom: 12px;
    border: 1px solid var(--accent-active);
    background: var(--accent-active-bg);
    border-radius: 4px;
    font-size: 13px;
    font-weight: 600;
  }}
  .highlight-banner.visible {{ display: flex; }}
  .card {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 4px;
    margin-bottom: 14px;
    overflow: hidden;
  }}
  .card.pad {{ padding: 14px 16px; }}
  #tab-hw > .card {{ padding: 0; overflow: hidden; }}
  .hw-toolbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 12px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  .hw-toolbar input.search {{ min-width: 260px; }}
  .hw-toolbar .btn {{ border-radius: 4px; font-size: 12px; font-weight: 600; padding: 4px 10px; }}
  .hw-subhdr {{
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 8px 12px;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    border-bottom: 1px solid var(--border);
  }}
  .hw-subhdr.sub-next {{ border-top: 1px solid var(--border); }}
  #tab-xref > .card, #tab-lint > .card {{ padding: 0; }}
  #tab-xref > .card > .nw-head,
  #tab-lint > .card > .nw-head {{
    padding: 8px 12px;
    min-height: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  #tab-xref > .card > .nw-head .btn,
  #tab-lint > .card > .nw-head .btn {{
    border-radius: 4px;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
  }}
  .nw-card.highlighted {{ border: 2px solid var(--accent-active); box-shadow: 0 0 0 2px var(--accent-active-bg); }}
  .nw-head {{
    padding: 8px 14px;
    min-height: 44px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    margin: 0;
  }}
  .nw-title-row {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .nw-id, .code-title {{ font-family: inherit; font-weight: 700; font-size: 14px; color: var(--ink-primary); }}
  .nw-nid, .nw-lang, .meta-pill {{
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--ink-secondary);
  }}
  .nw-chips {{ display: flex; gap: 4px; flex-wrap: wrap; align-items: center; width: 100%; }}
  .nw-actions {{ display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }}
  .view-toggle {{ display: inline-flex; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; background: var(--bg-elevated); }}
  .view-toggle-btn {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 3px 8px;
    border: none;
    border-right: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--ink-primary);
    cursor: pointer;
  }}
  .nw-head .view-toggle-btn {{
    padding: 4px 9px;
  }}
  .view-toggle-btn:last-child {{ border-right: none; }}
  .view-toggle-btn.active {{ background: #2563EB; color: #FFFFFF; }}
  .view-toggle-btn:hover:not(.active) {{ background: var(--accent-active-bg); color: var(--ink-primary); }}
  .view-pane {{ display: none; }}
  .view-pane.active {{ display: block; }}
  .code-block {{ margin: 0; }}
  .sym-chip {{
    font-family: Consolas, monospace;
    font-size: 11px;
    padding: 2px 6px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 3px;
    cursor: pointer;
  }}
  .sym-chip.active, .sym-chip:hover {{ border-color: var(--accent-active); background: var(--accent-active-bg); }}
  .nw-svg-wrap {{ padding: 8px 10px; overflow-x: auto; background: var(--bg-elevated); }}
  .nw-svg-wrap svg .svg-hdr {{ display: none; }}
  .svg-slot svg {{ max-width: 100%; height: auto; display: block; }}
  .svg-slot svg.lad-svg {{ display: block; width: 100%; height: auto; }}
  .svg-slot svg.lad-svg.wide-svg {{ display: block; width: auto; min-width: 100%; max-width: none; height: auto; }}
  .svg-slot svg.fbd-svg {{ display: block; max-width: 100%; height: auto; }}
  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    font-weight: 600;
    line-height: 1.3;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid #CFD5DE;
    white-space: nowrap;
  }}
  .badge-neutral {{ background: #F7F8FA; border-color: #CFD5DE; color: #525D6B; }}
  [data-theme="dark"] .badge-neutral {{ background: #252B33; border-color: #38414D; color: #CBD5E1; }}
  .sev-error {{ background: #FEE2E2; border-color: #DC2626; color: #B91C1C; }}
  [data-theme="dark"] .sev-error {{ background: rgba(220, 38, 38, 0.22); border-color: #EF4444; color: #FCA5A5; }}
  .sev-warn {{ background: #FEF3C7; border-color: #D97706; color: #B45309; }}
  [data-theme="dark"] .sev-warn {{ background: rgba(217, 119, 6, 0.22); border-color: #F59E0B; color: #FCD34D; }}
  .sev-info {{ background: #E0F2FE; border-color: #0369A1; color: #0369A1; }}
  [data-theme="dark"] .sev-info {{ background: rgba(3, 105, 161, 0.24); border-color: #38BDF8; color: #93C5FD; }}
  table {{ width: 100%; border-collapse: collapse; background: var(--bg-elevated); font-size: 13px; }}
  th {{
    padding: 7px 10px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    vertical-align: top;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-weight: 700;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }}
  td {{
    padding: 7px 10px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    vertical-align: top;
    font-size: 13px;
    font-weight: 400;
  }}
  tbody tr:hover td {{ background: #F7F8FA; }}
  [data-theme="dark"] tbody tr:hover td {{ background: #333C48; }}
  td.num, th.num {{ text-align: right; font-family: var(--font-mono); font-variant-numeric: tabular-nums; }}
  .mono {{ font-family: var(--font-mono); }}
  .small {{ font-size: 12px; }}
  .muted {{ color: var(--ink-secondary); font-size: 12px; }}
  .empty {{ padding: 18px; color: var(--ink-secondary); text-align: center; }}
  .sym-link, .nw-jump, table a {{
    background: none;
    border: none;
    padding: 0;
    color: #1D4ED8;
    font-family: var(--font-mono);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
  }}
  .sym-link:hover, .nw-jump:hover, table a:hover {{ text-decoration: underline; }}
  [data-theme="dark"] .sym-link,
  [data-theme="dark"] .nw-jump,
  [data-theme="dark"] table a {{ color: #93C5FD; }}
  .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .subtabs {{ display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 10px; }}
  .subtab-btn {{
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    font-family: Consolas, monospace;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
  }}
  .subtab-btn.active,
  [data-theme="dark"] .subtab-btn.active {{ border-color: #2563EB; color: #FFFFFF; background: #2563EB; }}
  .subtab-panel {{ display: none; }}
  .subtab-panel.active {{ display: block; }}
  .code-toolbar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 14px;
    min-height: 44px;
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
    border-radius: 6px 6px 0 0;
    margin: 0;
  }}
  .code-toolbar .btn, .nw-actions .btn, .copy-png-btn, .copy-active-png-btn {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.2;
    padding: 5px 10px;
    border-radius: 4px;
    background: #FFFFFF;
    color: #1E242B;
    border: 1px solid #CFD5DE;
  }}
  [data-theme="dark"] .code-toolbar .btn, [data-theme="dark"] .nw-actions .btn {{
    background: #2D3540;
    color: #E2E6EC;
    border-color: #38414D;
  }}
  .code-toolbar .btn-primary,
  .nw-actions .btn-primary,
  [data-theme="dark"] .code-toolbar .btn-primary,
  [data-theme="dark"] .nw-actions .btn-primary {{
    background: #2563EB;
    color: #FFFFFF;
    border-color: #2563EB;
  }}
  pre.code-box {{
    margin: 0;
    padding: 12px 14px;
    background: #F1F3F6;
    color: #1E242B;
    border: 1px solid var(--border);
    border-radius: 0 0 4px 4px;
    overflow: auto;
    max-height: 620px;
    font-family: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    font-size: 13px;
    line-height: 1.5;
  }}
  [data-theme="dark"] pre.code-box {{
    background: #161A20;
    color: #E2E6EC;
  }}
  .hl-kw {{ color: #0550AE; font-weight: 600; }}
  .hl-cmt {{ color: #6B7280; font-style: italic; }}
  .hl-num {{ color: #9A3412; }}
  .hl-str {{ color: #116329; }}
  .hl-op {{ color: #953800; }}
  [data-theme="dark"] .hl-kw {{ color: #79C0FF; font-weight: 600; }}
  [data-theme="dark"] .hl-cmt {{ color: #8B949E; font-style: italic; }}
  [data-theme="dark"] .hl-num {{ color: #FDBA74; }}
  [data-theme="dark"] .hl-str {{ color: #7EE787; }}
  [data-theme="dark"] .hl-op {{ color: #FFA657; }}
  .hidden {{ display: none !important; }}
  html.embedded #lang-toggle, html.embedded #theme-toggle {{ display: none; }}
  html.embedded .compact-theme-btn {{ display: none; }}
  footer {{
    padding: 12px 18px;
    color: var(--ink-secondary);
    font-size: 12px;
    border-top: 1px solid var(--border);
    margin-top: 16px;
  }}
  .in-iframe footer {{ display: none; }}
  .svg-slot text {{ cursor: pointer; }}

  /* Compact Sidebar Layout Mode (docs/design_guidelines.md Section 2) */
  .compact-shell {{ display: none; }}
  [data-layout="compact"] body > header,
  [data-layout="compact"] body > nav.tabs,
  [data-layout="compact"] body > main {{ display: none !important; }}
  [data-layout="compact"] .compact-shell {{
    display: grid;
    grid-template-columns: 220px minmax(0, 1fr);
    min-height: 100vh;
    width: 100%;
    background: var(--bg-canvas);
  }}
  .compact-sidebar {{
    background: var(--bg-surface);
    border-right: 1px solid var(--border);
    padding: 16px 14px;
    position: sticky;
    top: 0;
    height: 100vh;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}
  .compact-brand-title {{ font-weight: 700; font-size: 16px; color: var(--ink-primary); }}
  .compact-brand-sub {{ font-size: 12px; color: var(--ink-secondary); }}
  .compact-nav {{ display: flex; flex-direction: column; gap: 2px; }}
  .compact-nav a {{
    color: var(--ink-primary);
    text-decoration: none;
    padding: 6px 10px;
    border-radius: 5px;
    font-size: 13px;
    font-weight: 500;
  }}
  .compact-nav a:hover {{ background: var(--bg-canvas); color: var(--accent-active); }}
  .compact-main {{
    padding: 20px 24px 40px;
    max-width: none;
    width: 100%;
    min-width: 0;
  }}
  .compact-overview-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
  }}
  .compact-overview-head h1 {{ margin: 0; font-size: 20px; font-weight: 700; color: var(--ink-primary); }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
    gap: 10px;
    margin-bottom: 22px;
  }}
  .kpi-card {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 10px 12px;
  }}
  .kpi-card-label {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-secondary);
  }}
  .kpi-card-value {{
    font-size: 16px;
    font-weight: 700;
    margin-top: 3px;
    color: var(--ink-primary);
    font-variant-numeric: tabular-nums;
    word-break: break-word;
  }}
  .compact-section {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 16px 18px;
    margin-bottom: 18px;
  }}
  .compact-section h2 {{
    margin: 0 0 12px;
    font-size: 16px;
    font-weight: 700;
    color: var(--ink-primary);
    border-bottom: 1px solid var(--border);
    padding-bottom: 8px;
  }}
  [data-layout="compact"] .explorer-layout {{
    display: block;
    min-height: 0;
    background: transparent;
  }}
  [data-layout="compact"] .explorer-sidebar {{ display: none; }}
  [data-layout="compact"] .explorer-detail {{
    border: 0;
    background: transparent;
    border-radius: 0;
  }}
  [data-layout="compact"] .explorer-detail > .nw-card,
  [data-layout="compact"] .explorer-detail > .scl-card {{
    display: block;
    margin-bottom: 14px;
    border: 1px solid var(--border);
    border-radius: 5px;
    background: var(--bg-elevated);
  }}
</style>
</head>
<body>
<script>try {{
  if (window.self !== window.top) document.documentElement.classList.add('in-iframe');
  var _pl = (window.parent && window.parent !== window) ? window.parent.document.documentElement.getAttribute('data-layout') : null;
  var _sl = _pl || localStorage.getItem('open_zap_layout');
  if (_sl === 'compact' || _sl === 'classic') document.documentElement.setAttribute('data-layout', _sl);
}} catch (_) {{}}</script>
<header class="topbar">
  <div class="brand">
    <h1>{_esc(proj_name)}</h1>
    <div class="meta"><span data-i18n="subtitle">open-zap ISA-101 Dossier</span> &middot; TIA {_esc(tia_ver)}</div>
  </div>
  <div class="kpis">
    <span class="kpi" data-i18n="kpi_networks" data-count="{len(lad_networks)}">{len(lad_networks)} Networks</span>
    <span class="kpi" data-i18n="kpi_scl" data-count="{len(scl_blocks)}">{len(scl_blocks)} SCL Blocks</span>
    <span class="kpi" data-i18n="kpi_symbols" data-count="{xref.get("total_symbols", 0)}">{xref.get("total_symbols", 0)} Symbols</span>
    <span class="kpi sev-error" data-i18n="kpi_errors" data-prefix="!" data-count="{err_count}">! {err_count} Errors</span>
    <span class="kpi sev-warn" data-i18n="kpi_warnings" data-prefix="▲" data-count="{warn_count}">▲ {warn_count} Warnings</span>
    <span class="kpi sev-info" data-i18n="kpi_info" data-prefix="◆" data-count="{info_count}">◆ {info_count} Info</span>
  </div>
  <div class="controls">
    <input type="search" id="global-search" class="search" placeholder="Filter networks, tags, rules..." data-i18n-placeholder="search_placeholder">
    <button type="button" id="lang-toggle" class="btn">EN / ES</button>
    <button type="button" id="theme-toggle" class="btn" data-i18n="toggle_theme">Toggle Theme</button>
  </div>
</header>

<nav class="tabs" role="tablist">
  <button type="button" class="tab-btn{lad_active}" data-tab="tab-ladder" data-i18n="tab_ladder" data-parens-count="{len(lad_networks)}">Ladder ({len(lad_networks)})</button>
  {fbd_tab_btn}
  <button type="button" class="tab-btn" data-tab="tab-scl" data-i18n="tab_scl" data-parens-count="{len(scl_blocks)}">SCL Blocks ({len(scl_blocks)})</button>
  {graph_tab_btn}
  <button type="button" class="tab-btn" data-tab="tab-xref" data-i18n="tab_xref" data-parens-count="{xref.get("total_symbols", 0)}">Cross-Reference ({xref.get("total_symbols", 0)})</button>
  <button type="button" class="tab-btn" data-tab="tab-lint" data-i18n="tab_lint" data-parens-count="{len(findings)}">Lint ({len(findings)})</button>
  <button type="button" class="tab-btn" data-tab="tab-hw" data-i18n="tab_hw">Hardware &amp; TOs</button>
  <button type="button" class="tab-btn" data-tab="tab-sysmac" data-i18n="tab_sysmac">Sysmac Migration</button>
  <button type="button" class="tab-btn" data-tab="tab-plcopen" data-i18n="tab_plcopen">PLCopen XML</button>
  <div class="tabs-right">{bulk_view_toggle_html}</div>
</nav>

<main>
  <div id="highlight-banner" class="highlight-banner">
    <span id="highlight-text"></span>
    <button type="button" id="clear-highlight" class="btn" data-i18n="clear_filter">Clear filter</button>
  </div>

  <section id="tab-ladder" class="tab-panel{lad_active}">
    {ladder_section_html}
  </section>

  <section id="tab-scl" class="tab-panel">
    {scl_section_html}
  </section>

  {graph_tab_section}
  {fbd_tab_section}

  <section id="tab-xref" class="tab-panel">
    <div class="card">
      <div class="nw-head">
        <span class="small muted">
          <span data-i18n="xref_internal">Internal</span>: <strong>{xref.get("internal_count", 0)}</strong> &middot;
          <span data-i18n="xref_write_only">Write-only</span>: <strong>{xref.get("write_only_count", 0)}</strong> &middot;
          <span data-i18n="xref_read_only">Read-only</span>: <strong>{xref.get("read_only_count", 0)}</strong>
        </span>
        <select id="xref-class-filter" class="btn" aria-label="Filter classification">
          <option value="all" data-i18n="all_classes">All classes</option>
          <option value="internal" data-i18n="class_internal">internal</option>
          <option value="write_only" data-i18n="class_write_only">write_only</option>
          <option value="read_only" data-i18n="class_read_only">read_only</option>
        </select>
      </div>
      <table>
        <thead>
          <tr><th data-i18n="th_symbol">Symbol</th><th data-i18n="th_class">Class</th><th class="num" data-i18n="th_reads">Reads</th><th class="num" data-i18n="th_writes">Writes</th><th data-i18n="th_locations">Locations</th></tr>
        </thead>
        <tbody>{"".join(xref_rows)}</tbody>
      </table>
    </div>
  </section>

  <section id="tab-lint" class="tab-panel">
    <div class="card">
      <table>
        <thead>
          <tr><th data-i18n="th_severity">Severity</th><th data-i18n="th_rule">Rule</th><th data-i18n="th_network">Network</th><th data-i18n="th_symbol">Symbol</th><th data-i18n="th_message">Message</th></tr>
        </thead>
        <tbody>{"".join(lint_rows)}</tbody>
      </table>
    </div>
  </section>

  <section id="tab-hw" class="tab-panel">
    {hmi_wireframe_section}
    <div class="card">
      <div class="hw-toolbar">
        <input type="search" class="search" id="hw-filter-input" data-i18n-placeholder="hw_search_placeholder" placeholder="Filter devices, MLFBs, categories..." />
        {hw_dl_btn}
      </div>
      <textarea id="hw-csv-raw" hidden>{_esc(hw_csv_text)}</textarea>
      {hw_cpu_section}
      <div class="hw-subhdr" data-i18n="hw_sec_devices">DEVICES &amp; MODULES</div>
      <div style="overflow-x:auto">
        <table class="data-table">
          <thead>
            <tr>
              <th data-i18n="hw_col_station">Name / Station</th>
              <th data-i18n="hw_col_model">Model / MLFB</th>
              <th data-i18n="hw_col_category">Category</th>
              <th class="num" data-i18n="hw_col_location">Rack / Slot / Address</th>
              <th data-i18n="hw_col_fw_details">Firmware / Details</th>
            </tr>
          </thead>
          <tbody>{hw_html}</tbody>
        </table>
      </div>
      {hw_to_section}
      {hw_hmi_section}
    </div>
    {f'<div class="card pad">{hmi_widgets_section}{hmi_btn_captions_section}{hmi_captions_section}{hmi_tags_section}{hmi_plc_links_section}</div>' if (hmi_widgets_section or hmi_btn_captions_section or hmi_captions_section or hmi_tags_section or hmi_plc_links_section) else ''}
    {db_section_html}
  </section>

  <section id="tab-sysmac" class="tab-panel">
    <div class="subtabs">{"".join(sysmac_btns)}</div>
    {"".join(sysmac_panels)}
  </section>

  <section id="tab-plcopen" class="tab-panel">
    <div class="code-toolbar">
      <div class="nw-title-row">
        <strong class="mono">plcopen.xml</strong>
        <span class="badge badge-neutral">TC6 XML (tc6_0201)</span>
      </div>
      <div style="display:flex;gap:6px">
        <button type="button" class="btn copy-btn" data-copy-target="plcopen-code" data-i18n="copy">Copy</button>
        <button type="button" class="btn btn-primary dl-btn" data-dl-target="plcopen-code" data-dl-name="plcopen.xml" data-dl-mime="application/xml;charset=utf-8" data-i18n="download">Download</button>
      </div>
    </div>
    <pre class="code-box" id="plcopen-code">{_esc(plcopen_xml)}</pre>
  </section>
</main>

<div class="compact-shell" id="compact-shell">
  <aside class="compact-sidebar">
    <div>
      <div class="compact-brand-title">open-zap</div>
      <div class="compact-brand-sub" data-i18n="compact_sub">Offline TIA Portal Inspector</div>
    </div>
    <nav class="compact-nav" id="compact-nav">
      <a href="#compact-overview" data-i18n="nav_overview">Overview</a>
      <a href="#compact-ladder" data-i18n="tab_ladder">Ladder</a>
      <a href="#compact-scl" data-i18n="tab_scl">SCL Blocks</a>
      {compact_fbd_nav}
      {compact_graph_nav}
      {compact_hmi_nav}
      {compact_db_nav}
      <a href="#compact-xref" data-i18n="tab_xref">Cross-Reference</a>
      <a href="#compact-lint" data-i18n="tab_lint">Lint</a>
      <a href="#compact-hw" data-i18n="tab_hw">Hardware &amp; TOs</a>
      <a href="#compact-sysmac" data-i18n="tab_sysmac">Sysmac Migration</a>
      <a href="#compact-plcopen" data-i18n="tab_plcopen">PLCopen XML</a>
    </nav>
    <button type="button" class="btn compact-theme-btn" id="compact-theme-toggle" data-i18n="toggle_theme">Toggle Theme</button>
  </aside>
  <div class="compact-main">
    <section id="compact-overview" class="compact-section">
      <div class="compact-overview-head">
        <h1>{_esc(proj_name)}</h1>
        <span class="badge badge-neutral"><span data-i18n="subtitle">open-zap ISA-101 Dossier</span> &middot; TIA {_esc(tia_ver)}</span>
      </div>
      <div class="kpi-grid" id="compact-kpi-grid">{compact_kpi_cards}</div>
    </section>
    <section id="compact-ladder" class="compact-section">
      <h2 data-i18n="tab_ladder">Ladder</h2>
      <div id="compact-ladder-body"></div>
    </section>
    <section id="compact-scl" class="compact-section">
      <h2 data-i18n="tab_scl">SCL Blocks</h2>
      <div id="compact-scl-body"></div>
    </section>
    {compact_fbd_section}
    {compact_graph_section}
    <section id="compact-xref" class="compact-section">
      <h2 data-i18n="tab_xref">Cross-Reference</h2>
      <div id="compact-xref-body" style="overflow-x:auto"></div>
    </section>
    <section id="compact-lint" class="compact-section">
      <h2 data-i18n="tab_lint">Lint</h2>
      <div id="compact-lint-body" style="overflow-x:auto"></div>
    </section>
    <section id="compact-hw" class="compact-section">
      <h2 data-i18n="tab_hw">Hardware &amp; TOs</h2>
      <div id="compact-hw-body"></div>
    </section>
    <section id="compact-sysmac" class="compact-section">
      <h2 data-i18n="tab_sysmac">Sysmac Migration</h2>
      <div id="compact-sysmac-body"></div>
    </section>
    <section id="compact-plcopen" class="compact-section">
      <h2 data-i18n="tab_plcopen">PLCopen XML</h2>
      <div id="compact-plcopen-body"></div>
    </section>
  </div>
</div>

<footer data-i18n="footer"></footer>

<script>
(function() {{
  if (window.self !== window.top) {{
    document.documentElement.classList.add('embedded');
  }}
  const KNOWN_SYMBOLS = new Set({known_symbols_json});
  const INITIAL_LANG = '{initial_lang}';
  const I18N = {{
    en: {{
      subtitle: 'open-zap ISA-101 Dossier',
      compact_sub: 'Offline TIA Portal Inspector',
      nav_overview: 'Overview',
      nav_hmi: 'WinCC HMI',
      nav_db_data: 'DB Data',
      kpi_networks: 'Networks',
      kpi_scl: 'SCL Blocks',
      kpi_symbols: 'Symbols',
      kpi_errors: 'Errors',
      kpi_warnings: 'Warnings',
      kpi_info: 'Info',
      search_placeholder: 'Filter networks, tags, rules...',
      toggle_theme: 'Toggle Theme',
      tab_ladder: 'Ladder',
      tab_fbd: 'FBD',
      tab_scl: 'SCL Blocks',
      tab_graph: 'GRAPH SFC',
      graph_steps: 'Steps',
      graph_transitions: 'Transitions',
      graph_branches: 'Branches',
      th_step: 'Step',
      th_init: 'Init',
      th_actions: 'Actions',
      th_transition: 'Transition',
      th_condition: 'Condition',
      th_operands: 'Operands',
      tab_xref: 'Cross-Reference',
      tab_lint: 'Lint',
      tab_hw: 'Hardware & TOs',
      tab_sysmac: 'Sysmac Migration',
      tab_plcopen: 'PLCopen XML',
      clear_filter: 'Clear filter',
      xref_internal: 'Internal',
      xref_write_only: 'Write-only',
      xref_read_only: 'Read-only',
      all_classes: 'All classes',
      class_internal: 'internal',
      class_write_only: 'write_only',
      class_read_only: 'read_only',
      th_symbol: 'Symbol',
      th_class: 'Class',
      th_reads: 'Reads',
      th_writes: 'Writes',
      th_locations: 'Locations',
      th_severity: 'Severity',
      th_rule: 'Rule',
      th_network: 'Network',
      th_message: 'Message',
      hw_mlfbs: 'Hardware MLFBs',
      hw_sec_cpu_stations: 'DETECTED CPU STATIONS',
      hw_col_cpu_station: 'Station',
      hw_col_cpu_mlfb: 'MLFB',
      hw_col_cpu_family: 'Family',
      hw_sec_devices: 'DEVICES & MODULES',
      hw_sec_drives: 'DRIVES, AXES & TECHNOLOGY OBJECTS',
      hw_sec_hmi: 'HMI INVENTORY',
      hw_col_station: 'Name / Station',
      hw_col_model: 'Model / MLFB',
      hw_col_category: 'Category',
      hw_col_location: 'Rack / Slot / Address',
      hw_col_fw_details: 'Firmware / Details',
      hw_col_name: 'Name',
      hw_col_type_model: 'Type / Model',
      hw_col_bus_addr: 'Bus / Address',
      hw_col_details: 'Details / Parameters',
      hw_col_screen: 'Name / Screen',
      hw_col_type: 'Type',
      hw_search_placeholder: 'Filter devices, MLFBs, categories...',
      hw_dl_csv: 'Download hardware.csv',
      hw_empty_note: 'Hardware inventory requires a full TIA Portal archive (.zap/.ap); source-only inputs do not contain station configuration.',
      hw_tos: 'Technology Objects',
      hw_to_types: 'TO Types',
      hw_hmi: 'HMI Inventory',
      hw_wireframe_title: 'HMI Screen Wireframe Preview',
      hw_wireframe_sub: '(ISA-101 layout from extracted widget bounds)',
      hw_screens: 'screens',
      hw_widgets: 'widgets',
      hw_popup_screens: 'Popup screens',
      hw_widgets_label: 'Widgets',
      hw_col_widget: 'Widget',
      hw_col_class: 'Class',
      hw_col_caption: 'Caption',
      hw_col_bounds: 'Bounds (L, T, W×H)',
      hw_btn_captions: 'Button Captions',
      hw_captions: 'Screen Captions',
      hw_hmi_tags: 'HMI Tags',
      hw_hmi_plc_links: 'HMI ↔ PLC Tag Cross-Reference',
      hw_col_hmi_tag: 'HMI Tag',
      hw_col_plc_nws: 'PLC Networks',
      hw_db_title: 'Data Blocks & Start Values',
      hw_db_note: 'Online snapshots and actual values are not stored offline in PEData.plf.',
      hw_db_inv: 'DB Inventory',
      hw_db_start_vals: 'Interface Start Values',
      hw_db_col_block: 'Block',
      hw_db_col_kind: 'Kind',
      hw_db_col_parent: 'Parent',
      hw_db_col_refs: 'Refs',
      hw_db_col_section: 'Section',
      hw_db_col_member: 'Member',
      hw_db_col_type: 'Type',
      hw_db_col_offset: 'Offset',
      hw_db_col_rem: 'Remanence',
      hw_db_col_start: 'Start Value',
      none_detected: 'None detected',
      empty_lad: 'No LAD networks extracted.',
      empty_scl: 'No SCL blocks extracted.',
      empty_xref: 'No non-literal symbols extracted.',
      empty_lint: '0 lint findings.',
      copy: 'Copy',
      copied: 'Copied',
      copy_svg: 'Copy SVG',
      copy_png: 'Copy PNG',
      download: 'Download',
      view_lad_title: 'Ladder Diagram (LAD)',
      view_fbd_title: 'Function Block Diagram (FBD)',
      view_st_title: 'Structured Text (ST)',
      bulk_view_default: 'Default',
      bulk_view_lad: 'All LAD',
      bulk_view_fbd: 'All FBD',
      bulk_view_st: 'All ST',
      bulk_view_default_title: 'Restore authored view for all networks',
      bulk_view_lad_title: 'Show all networks as LAD',
      bulk_view_fbd_title: 'Show all networks as FBD',
      bulk_view_st_title: 'Show all networks as ST',
      block_explorer: 'Block Explorer',
      highlighting_prefix: 'Highlighting tag "',
      highlighting_mid: '" (',
      highlighting_suffix: ' network(s))',
      footer: 'Generated locally by open-zap. Not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen.'
    }},
    es: {{
      subtitle: 'Dossier ISA-101 open-zap',
      compact_sub: 'Inspector TIA Portal Sin Conexión',
      nav_overview: 'Resumen',
      nav_hmi: 'WinCC HMI',
      nav_db_data: 'Datos DB',
      kpi_networks: 'Redes',
      kpi_scl: 'Bloques SCL',
      kpi_symbols: 'Etiquetas',
      kpi_errors: 'Errores',
      kpi_warnings: 'Alertas',
      kpi_info: 'Info',
      search_placeholder: 'Filtrar redes, etiquetas, reglas...',
      toggle_theme: 'Cambiar Tema',
      tab_ladder: 'Escalera',
      tab_fbd: 'FBD',
      tab_scl: 'Bloques SCL',
      tab_graph: 'Secuencias GRAPH',
      graph_steps: 'Pasos',
      graph_transitions: 'Transiciones',
      graph_branches: 'Ramas',
      th_step: 'Paso',
      th_init: 'Inicial',
      th_actions: 'Acciones',
      th_transition: 'Transición',
      th_condition: 'Condición',
      th_operands: 'Operandos',
      tab_xref: 'Referencias Cruzadas',
      tab_lint: 'Análisis Estático',
      tab_hw: 'Hardware y TOs',
      tab_sysmac: 'Migración Sysmac',
      tab_plcopen: 'PLCopen XML',
      clear_filter: 'Limpiar filtro',
      xref_internal: 'Internas',
      xref_write_only: 'Solo escritura',
      xref_read_only: 'Solo lectura',
      all_classes: 'Todas las clases',
      class_internal: 'interna',
      class_write_only: 'solo_escritura',
      class_read_only: 'solo_lectura',
      th_symbol: 'Etiqueta',
      th_class: 'Clase',
      th_reads: 'Lecturas',
      th_writes: 'Escrituras',
      th_locations: 'Ubicaciones',
      th_severity: 'Severidad',
      th_rule: 'Regla',
      th_network: 'Red / Bloque',
      th_message: 'Mensaje',
      hw_mlfbs: 'MLFBs de Hardware',
      hw_sec_cpu_stations: 'ESTACIONES CPU DETECTADAS',
      hw_col_cpu_station: 'Estación',
      hw_col_cpu_mlfb: 'MLFB',
      hw_col_cpu_family: 'Familia',
      hw_sec_devices: 'DISPOSITIVOS Y MÓDULOS',
      hw_sec_drives: 'VARIADORES, EJES Y OBJETOS TECNOLÓGICOS',
      hw_sec_hmi: 'INVENTARIO HMI',
      hw_col_station: 'Nombre / Estación',
      hw_col_model: 'Modelo / MLFB',
      hw_col_category: 'Categoría',
      hw_col_location: 'Rack / Slot / Dirección',
      hw_col_fw_details: 'Firmware / Detalles',
      hw_col_name: 'Nombre',
      hw_col_type_model: 'Tipo / Modelo',
      hw_col_bus_addr: 'Bus / Dirección',
      hw_col_details: 'Detalles / Parámetros',
      hw_col_screen: 'Nombre / Pantalla',
      hw_col_type: 'Tipo',
      hw_search_placeholder: 'Filtrar dispositivos, MLFBs, categorías...',
      hw_dl_csv: 'Descargar hardware.csv',
      hw_empty_note: 'El inventario de hardware requiere un archivo completo de TIA Portal (.zap/.ap); las fuentes sueltas no contienen configuración de estación.',
      hw_tos: 'Technology Objects',
      hw_to_types: 'Tipos TO',
      hw_hmi: 'Inventario HMI',
      hw_wireframe_title: 'Vista Previa Wireframe de Pantalla HMI',
      hw_wireframe_sub: '(Diseño ISA-101 a partir de coordenadas extraídas)',
      hw_screens: 'pantallas',
      hw_widgets: 'widgets',
      hw_popup_screens: 'Pantallas emergentes',
      hw_widgets_label: 'Widgets',
      hw_col_widget: 'Widget',
      hw_col_class: 'Clase',
      hw_col_caption: 'Texto',
      hw_col_bounds: 'Coordenadas (I, S, A×Al)',
      hw_btn_captions: 'Textos de Botones',
      hw_captions: 'Textos de Pantalla',
      hw_hmi_tags: 'Etiquetas HMI',
      hw_hmi_plc_links: 'Referencia Cruzada HMI ↔ PLC',
      hw_col_hmi_tag: 'Etiqueta HMI',
      hw_col_plc_nws: 'Redes PLC',
      hw_db_title: 'Bloques de Datos y Valores Iniciales',
      hw_db_note: 'Las instantáneas y valores actuales en línea no se almacenan sin conexión en PEData.plf.',
      hw_db_inv: 'Inventario DB',
      hw_db_start_vals: 'Valores Iniciales de Interfaz',
      hw_db_col_block: 'Bloque',
      hw_db_col_kind: 'Tipo',
      hw_db_col_parent: 'Padre',
      hw_db_col_refs: 'Refs',
      hw_db_col_section: 'Sección',
      hw_db_col_member: 'Miembro',
      hw_db_col_type: 'Tipo',
      hw_db_col_offset: 'Desplazamiento',
      hw_db_col_rem: 'Remanencia',
      hw_db_col_start: 'Valor Inicial',
      none_detected: 'Ninguno detectado',
      empty_lad: 'No se extrajeron redes LAD.',
      empty_scl: 'No se extrajeron bloques SCL.',
      empty_xref: 'No se extrajeron etiquetas no literales.',
      empty_lint: '0 hallazgos de lint.',
      copy: 'Copiar',
      copied: 'Copiado',
      copy_svg: 'Copiar SVG',
      copy_png: 'Copiar PNG',
      download: 'Descargar',
      view_lad_title: 'Diagrama Escalera (LAD)',
      view_fbd_title: 'Diagrama de Bloques de Función (FBD)',
      view_st_title: 'Texto Estructurado (ST)',
      bulk_view_default: 'Defecto',
      bulk_view_lad: 'Todo LAD',
      bulk_view_fbd: 'Todo FBD',
      bulk_view_st: 'Todo ST',
      bulk_view_default_title: 'Restaurar la vista original de todas las redes',
      bulk_view_lad_title: 'Mostrar todas las redes como LAD',
      bulk_view_fbd_title: 'Mostrar todas las redes como FBD',
      bulk_view_st_title: 'Mostrar todas las redes como ST',
      block_explorer: 'Explorador de Bloques',
      highlighting_prefix: 'Resaltando etiqueta "',
      highlighting_mid: '" (',
      highlighting_suffix: ' red(es))',
      footer: 'Generado localmente por open-zap. No afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen.'
    }}
  }};

  let currentLang = (INITIAL_LANG === 'es') ? 'es' : ((() => {{ try {{ return localStorage.getItem('open_zap_lang'); }} catch (e) {{ return null; }} }})() || INITIAL_LANG);
  let activeSymbol = null;

  if ('{initial_theme}' === 'light') {{
    try {{
      const savedTheme = localStorage.getItem('open_zap_theme');
      if (savedTheme === 'dark' || savedTheme === 'light') {{
        document.documentElement.dataset.theme = savedTheme;
      }}
    }} catch (e) {{}}
  }}

  function applyLang(lang, persist) {{
    currentLang = (lang === 'es') ? 'es' : 'en';
    document.documentElement.lang = currentLang;
    const dict = I18N[currentLang];
    document.querySelectorAll('[data-i18n]').forEach(el => {{
      const k = el.dataset.i18n;
      if (dict[k] === undefined) return;
      if (el.dataset.parensCount !== undefined) {{
        el.textContent = dict[k] + ' (' + el.dataset.parensCount + ')';
      }} else if (el.dataset.count !== undefined) {{
        const pfx = el.dataset.prefix ? (el.dataset.prefix + ' ') : '';
        el.textContent = pfx + el.dataset.count + ' ' + dict[k];
      }} else {{
        el.textContent = dict[k];
      }}
    }});
    document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {{
      const k = el.dataset.i18nPlaceholder;
      if (dict[k] !== undefined) el.placeholder = dict[k];
    }});
    document.querySelectorAll('[data-i18n-title]').forEach(el => {{
      const k = el.dataset.i18nTitle;
      if (dict[k] !== undefined) el.title = dict[k];
    }});
    const lt = document.getElementById('lang-toggle');
    if (lt) lt.textContent = currentLang === 'es' ? 'ES / EN' : 'EN / ES';
    if (activeSymbol) {{
      const matches = Array.from(document.querySelectorAll('.nw-card')).filter(card => {{
        try {{ return JSON.parse(card.dataset.symbols || '[]').includes(activeSymbol); }} catch (e) {{ return false; }}
      }}).length;
      document.getElementById('highlight-text').textContent = dict.highlighting_prefix + activeSymbol + dict.highlighting_mid + matches + dict.highlighting_suffix;
    }}
    if (persist) {{
      try {{ localStorage.setItem('open_zap_lang', currentLang); }} catch (e) {{}}
    }}
  }}

  document.getElementById('lang-toggle').addEventListener('click', () => {{
    applyLang(currentLang === 'en' ? 'es' : 'en', true);
  }});

  const COMPACT_SECTIONS = [
    ['tab-ladder', 'compact-ladder-body'],
    ['tab-scl', 'compact-scl-body'],
    ['tab-fbd', 'compact-fbd-body'],
    ['tab-graph', 'compact-graph-body'],
    ['tab-xref', 'compact-xref-body'],
    ['tab-lint', 'compact-lint-body'],
    ['tab-hw', 'compact-hw-body'],
    ['tab-sysmac', 'compact-sysmac-body'],
    ['tab-plcopen', 'compact-plcopen-body']
  ];

  function syncCompactLayout(layout) {{
    const next = (layout === 'compact') ? 'compact' : 'classic';
    document.documentElement.setAttribute('data-layout', next);
    COMPACT_SECTIONS.forEach(([srcId, dstId]) => {{
      const src = document.getElementById(srcId);
      const dst = document.getElementById(dstId);
      if (!src || !dst) return;
      if (next === 'compact') {{
        while (src.firstChild) dst.appendChild(src.firstChild);
      }} else {{
        while (dst.firstChild) src.appendChild(dst.firstChild);
      }}
    }});
  }}

  window.addEventListener('message', (ev) => {{
    if (!ev || !ev.data) return;
    if (ev.data.type === 'open-zap-lang' && (ev.data.lang === 'en' || ev.data.lang === 'es')) {{
      applyLang(ev.data.lang, true);
    }} else if (ev.data.type === 'open-zap-theme' && (ev.data.theme === 'light' || ev.data.theme === 'dark')) {{
      document.documentElement.dataset.theme = ev.data.theme;
    }} else if (ev.data.type === 'open-zap-layout' && (ev.data.layout === 'compact' || ev.data.layout === 'classic')) {{
      syncCompactLayout(ev.data.layout);
    }}
  }});

  const compactThemeBtn = document.getElementById('compact-theme-toggle');
  if (compactThemeBtn) {{
    compactThemeBtn.addEventListener('click', () => {{
      const root = document.documentElement;
      const nextTheme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      root.dataset.theme = nextTheme;
      try {{ localStorage.setItem('open_zap_theme', nextTheme); }} catch (e) {{}}
    }});
  }}

  if (document.documentElement.getAttribute('data-layout') === 'compact') {{
    syncCompactLayout('compact');
  }}

  if (window.self !== window.top) {{
    try {{ window.parent.postMessage({{ type: 'open-zap-ready' }}, '*'); }} catch (e) {{}}
  }}

  applyLang(currentLang, false);

  function selectExplorerItem(group, targetId) {{
    document.querySelectorAll('.explorer-item[data-explorer-group="' + group + '"]').forEach(item => {{
      item.classList.toggle('active', item.dataset.targetCard === targetId);
    }});
    const container = document.querySelector('.explorer-layout[data-explorer="' + group + '"] .explorer-detail');
    if (container) {{
      container.querySelectorAll('.nw-card, .scl-card').forEach(card => {{
        card.classList.toggle('selected', card.id === targetId);
      }});
    }}
  }}

  document.querySelectorAll('.explorer-item').forEach(item => {{
    item.addEventListener('click', () => {{
      selectExplorerItem(item.dataset.explorerGroup, item.dataset.targetCard);
    }});
  }});

  function switchTab(tabId) {{
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === tabId));
    const bulkWrap = document.querySelector('.tabs-right');
    if (bulkWrap) {{
      bulkWrap.style.display = (tabId === 'tab-ladder' || tabId === 'tab-fbd') ? 'inline-flex' : 'none';
    }}
  }}

  const initialActiveTab = document.querySelector('.tab-btn.active');
  if (initialActiveTab) switchTab(initialActiveTab.dataset.tab);

  document.querySelectorAll('.tab-btn').forEach(btn => {{
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  }});

  document.querySelectorAll('.subtab-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const target = btn.dataset.subtab;
      document.querySelectorAll('.subtab-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.subtab-panel').forEach(p => p.classList.toggle('active', p.id === target));
    }});
  }});

  document.getElementById('theme-toggle').addEventListener('click', () => {{
    const root = document.documentElement;
    const nextTheme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = nextTheme;
    try {{ localStorage.setItem('open_zap_theme', nextTheme); }} catch (e) {{}}
  }});

  function applyFilters() {{
    const q = (document.getElementById('global-search').value || '').trim().toLowerCase();
    const clsFilter = (document.getElementById('xref-class-filter').value || 'all');

    document.querySelectorAll('.nw-card').forEach(card => {{
      const hay = card.dataset.search || '';
      let show = !q || hay.includes(q);
      if (activeSymbol) {{
        let syms = [];
        try {{ syms = JSON.parse(card.dataset.symbols || '[]'); }} catch (e) {{}}
        const hit = syms.includes(activeSymbol);
        card.classList.toggle('highlighted', hit);
        show = show && hit;
      }} else {{
        card.classList.remove('highlighted');
      }}
      card.classList.toggle('hidden', !show);
    }});

    ['ladder', 'scl'].forEach(group => {{
      const items = Array.from(document.querySelectorAll('.explorer-item[data-explorer-group="' + group + '"]'));
      if (!items.length) return;
      let firstVisible = null;
      let activeVisible = false;
      items.forEach(item => {{
        const hay = item.dataset.search || '';
        let show = !q || hay.includes(q);
        if (group === 'ladder' && activeSymbol) {{
          let syms = [];
          try {{ syms = JSON.parse(item.dataset.symbols || '[]'); }} catch (e) {{}}
          show = show && syms.includes(activeSymbol);
        }}
        item.classList.toggle('hidden', !show);
        const card = document.getElementById(item.dataset.targetCard);
        if (group === 'scl' && card) card.classList.toggle('hidden', !show);
        if (show && !firstVisible) firstVisible = item.dataset.targetCard;
        if (show && item.classList.contains('active')) activeVisible = true;
      }});
      if (!activeVisible && firstVisible) {{
        selectExplorerItem(group, firstVisible);
      }}
    }});

    document.querySelectorAll('.sym-chip').forEach(chip => {{
      chip.classList.toggle('active', !!activeSymbol && chip.dataset.sym === activeSymbol);
    }});

    document.querySelectorAll('.xref-row').forEach(row => {{
      const hay = row.dataset.search || '';
      const clsOk = clsFilter === 'all' || row.dataset.class === clsFilter;
      row.classList.toggle('hidden', !(clsOk && (!q || hay.includes(q))));
    }});

    document.querySelectorAll('.lint-row').forEach(row => {{
      const hay = row.dataset.search || '';
      row.classList.toggle('hidden', !!q && !hay.includes(q));
    }});
  }}

  function highlightSymbol(sym) {{
    if (!sym) return;
    activeSymbol = sym;
    const banner = document.getElementById('highlight-banner');
    const matches = Array.from(document.querySelectorAll('.nw-card')).filter(card => {{
      try {{ return JSON.parse(card.dataset.symbols || '[]').includes(sym); }} catch (e) {{ return false; }}
    }}).length;
    const dict = I18N[currentLang] || I18N.en;
    document.getElementById('highlight-text').textContent = dict.highlighting_prefix + sym + dict.highlighting_mid + matches + dict.highlighting_suffix;
    banner.classList.add('visible');
    switchTab('tab-ladder');
    applyFilters();
  }}

  function clearHighlight() {{
    activeSymbol = null;
    document.getElementById('highlight-banner').classList.remove('visible');
    applyFilters();
  }}

  document.getElementById('clear-highlight').addEventListener('click', clearHighlight);
  document.getElementById('global-search').addEventListener('input', applyFilters);
  document.getElementById('xref-class-filter').addEventListener('change', applyFilters);

  document.querySelectorAll('.sym-link, .sym-chip').forEach(el => {{
    el.addEventListener('click', () => highlightSymbol(el.dataset.sym));
  }});

  document.querySelectorAll('.nw-jump').forEach(el => {{
    el.addEventListener('click', () => {{
      clearHighlight();
      switchTab('tab-ladder');
      const cardId = 'nw-' + el.dataset.nw;
      selectExplorerItem('ladder', cardId);
      const card = document.getElementById(cardId);
      if (card) card.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
    }});
  }});

  document.querySelectorAll('.scl-jump').forEach(el => {{
    el.addEventListener('click', () => {{
      clearHighlight();
      switchTab('tab-scl');
      const cardId = 'scl-block-' + el.dataset.sclBlock;
      selectExplorerItem('scl', cardId);
      const card = document.getElementById(cardId);
      if (card) card.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
    }});
  }});

  document.querySelectorAll('.svg-slot svg text').forEach(t => {{
    t.addEventListener('click', () => {{
      const txt = (t.textContent || '').trim();
      if (KNOWN_SYMBOLS.has(txt)) highlightSymbol(txt);
    }});
  }});

  document.querySelectorAll('.hmi-screen-tab').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const idx = btn.dataset.hmiScreenIdx;
      const rawId = btn.dataset.hmiRawId;
      const dlName = btn.dataset.hmiDlName;
      document.querySelectorAll('.hmi-screen-tab').forEach(b => {{
        const active = b === btn;
        b.classList.toggle('active', active);
        b.setAttribute('aria-selected', active ? 'true' : 'false');
      }});
      document.querySelectorAll('.hmi-screen-panel').forEach(p => {{
        p.classList.toggle('active', p.dataset.hmiScreenIdx === idx);
      }});
      const copyBtn = document.getElementById('hmi-wireframe-copy-btn');
      const dlBtn = document.getElementById('hmi-wireframe-dl-btn');
      if (copyBtn && rawId) copyBtn.dataset.copyTarget = rawId;
      if (dlBtn && rawId) {{
        dlBtn.dataset.dlTarget = rawId;
        if (dlName) dlBtn.dataset.dlName = dlName;
      }}
    }});
  }});

  document.querySelectorAll('.copy-btn').forEach(btn => {{
    btn.addEventListener('click', async () => {{
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      try {{
        await navigator.clipboard.writeText(target.textContent);
        const dict = I18N[currentLang] || I18N.en;
        btn.textContent = dict.copied;
        setTimeout(() => btn.textContent = (I18N[currentLang] || I18N.en).copy, 1200);
      }} catch (e) {{
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }}
    }});
  }});

  function readRawScriptText(el) {{
    if (!el) return '';
    return el.tagName === 'SCRIPT'
      ? el.textContent.replace(/<\\\\\\//g, '</')
      : el.textContent;
  }}

  function copySvgAsPng(svgStr, btn, filename, idleLabel, copiedLabel) {{
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const bgFill = isDark ? '#2D3540' : '#FFFFFF';
    const rootStyle = getComputedStyle(document.documentElement);
    const resolved = String(svgStr || '').replace(/var\\((--svg-[a-z-]+)\\s*,\\s*([^)]+)\\)/g, (_, name, fb) => {{
      const val = rootStyle.getPropertyValue(name).trim();
      return val || fb.trim();
    }});
    const parser = new DOMParser();
    const doc = parser.parseFromString(resolved, 'image/svg+xml');
    const svgEl = doc.documentElement;
    if (!svgEl || svgEl.tagName.toLowerCase() !== 'svg') return;
    const origVbAttr = svgEl.getAttribute('data-orig-viewbox');
    if (origVbAttr) svgEl.setAttribute('viewBox', origVbAttr);
    const origHAttr = svgEl.getAttribute('data-orig-height');
    if (origHAttr) svgEl.setAttribute('height', origHAttr);
    const vb = (svgEl.getAttribute('viewBox') || '').split(/\\s+/).map(Number);
    const w = Number(svgEl.getAttribute('width')) || (vb.length === 4 ? vb[2] : 960);
    const h = Number(origHAttr || svgEl.getAttribute('height')) || (vb.length === 4 ? vb[3] : 200);
    svgEl.setAttribute('width', String(w));
    svgEl.setAttribute('height', String(h));
    svgEl.querySelectorAll('.svg-hdr').forEach(g => g.removeAttribute('style'));
    const serialized = new XMLSerializer().serializeToString(svgEl);
    const blob = new Blob([serialized], {{ type: 'image/svg+xml;charset=utf-8' }});
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {{
      const scale = 2;
      const canvas = document.createElement('canvas');
      canvas.width = Math.ceil(w * scale);
      canvas.height = Math.ceil(h * scale);
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = bgFill;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      canvas.toBlob(async (pngBlob) => {{
        if (!pngBlob) return;
        try {{
          if (navigator.clipboard && window.ClipboardItem) {{
            await navigator.clipboard.write([new ClipboardItem({{ 'image/png': pngBlob }})]);
            btn.textContent = copiedLabel;
            setTimeout(() => {{ btn.textContent = idleLabel; }}, 1200);
            return;
          }}
        }} catch (e) {{}}
        const a = document.createElement('a');
        a.href = URL.createObjectURL(pngBlob);
        a.download = filename || 'diagram.png';
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      }}, 'image/png');
    }};
    img.onerror = () => URL.revokeObjectURL(url);
    img.src = url;
  }}

  function setCardView(card, view) {{
    if (!card || !view) return;
    card.dataset.activeView = view;
    card.querySelectorAll('.view-toggle-btn[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === view));
    card.querySelectorAll('.view-pane').forEach(p => p.classList.toggle('active', p.dataset.view === view));
    const isCode = (view === 'st');
    const pngBtn = card.querySelector('.copy-active-png-btn');
    const copyBtn = card.querySelector('.copy-active-btn');
    const dlBtn = card.querySelector('.dl-active-btn');
    if (pngBtn) pngBtn.classList.toggle('hidden', isCode);
    if (copyBtn) copyBtn.classList.toggle('hidden', !isCode);
    if (dlBtn) dlBtn.classList.toggle('hidden', !isCode);
  }}

  document.querySelectorAll('.nw-svg-wrap svg').forEach(svg => {{
    if (!svg.querySelector('.svg-hdr')) return;
    const origVb = svg.getAttribute('viewBox') || '';
    const vb = origVb.split(/\\s+/).map(Number);
    if (vb.length === 4 && vb[1] === 0 && vb[3] > 60) {{
      const origH = svg.getAttribute('height') || String(vb[3]);
      svg.dataset.origViewbox = origVb;
      svg.dataset.origHeight = origH;
      const croppedH = String(vb[3] - 44);
      svg.setAttribute('viewBox', '0 44 ' + vb[2] + ' ' + croppedH);
      svg.setAttribute('height', croppedH);
    }}
  }});

  document.querySelectorAll('.copy-active-png-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const cardId = btn.dataset.card;
      const card = document.getElementById(cardId);
      if (!card) return;
      const view = card.dataset.activeView || 'lad';
      const target = document.getElementById(cardId + '-raw-' + view);
      if (!target) return;
      const dict = I18N[currentLang] || I18N.en;
      copySvgAsPng(readRawScriptText(target), btn, (btn.dataset.dlStem || cardId) + '_' + view + '.png', dict.copy_png, dict.copied);
    }});
  }});

  document.querySelectorAll('.copy-png-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const target = document.getElementById(btn.dataset.copyPng);
      if (!target) return;
      const dict = I18N[currentLang] || I18N.en;
      copySvgAsPng(readRawScriptText(target), btn, btn.dataset.pngName || 'diagram.png', dict.copy_png, dict.copied);
    }});
  }});

  document.querySelectorAll('.bulk-view-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const mode = btn.dataset.bulkView || 'default';
      document.querySelectorAll('.bulk-view-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.nw-card[data-default-view]').forEach(card => {{
        const targetView = mode === 'default' ? (card.dataset.defaultView || 'lad') : mode;
        setCardView(card, targetView);
      }});
    }});
  }});

  document.querySelectorAll('.view-toggle-btn[data-view]').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const cardId = btn.dataset.card;
      const view = btn.dataset.view;
      const card = document.getElementById(cardId);
      if (!card || !view) return;
      setCardView(card, view);
      document.querySelectorAll('.bulk-view-btn').forEach(b => b.classList.remove('active'));
    }});
  }});

  document.querySelectorAll('.copy-active-btn').forEach(btn => {{
    btn.addEventListener('click', async () => {{
      const cardId = btn.dataset.card;
      const card = document.getElementById(cardId);
      if (!card) return;
      const view = card.dataset.activeView || 'lad';
      const target = document.getElementById(cardId + '-raw-' + view);
      if (!target) return;
      try {{
        await navigator.clipboard.writeText(readRawScriptText(target));
        const dict = I18N[currentLang] || I18N.en;
        btn.textContent = dict.copied;
        setTimeout(() => btn.textContent = (I18N[currentLang] || I18N.en).copy, 1200);
      }} catch (e) {{}}
    }});
  }});

  document.querySelectorAll('.dl-active-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const cardId = btn.dataset.card;
      const card = document.getElementById(cardId);
      if (!card) return;
      const view = card.dataset.activeView || 'lad';
      const target = document.getElementById(cardId + '-raw-' + view);
      if (!target) return;
      const stem = btn.dataset.dlStem || cardId;
      const filename = view === 'st' ? (stem + '.st') : (stem + '_' + view + '.svg');
      const mime = view === 'st' ? 'text/plain;charset=utf-8' : 'image/svg+xml;charset=utf-8';
      const blob = new Blob([readRawScriptText(target)], {{ type: mime }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }});
  }});

  document.querySelectorAll('.copy-svg-btn').forEach(btn => {{
    btn.addEventListener('click', async () => {{
      const target = document.getElementById(btn.dataset.copySvg);
      if (!target) return;
      const rawText = target.tagName === 'SCRIPT'
        ? target.textContent.replace(/<\\\\\\//g, '</')
        : target.textContent;
      try {{
        await navigator.clipboard.writeText(rawText);
        const dict = I18N[currentLang] || I18N.en;
        btn.textContent = dict.copied;
        setTimeout(() => btn.textContent = (I18N[currentLang] || I18N.en).copy_svg, 1200);
      }} catch (e) {{}}
    }});
  }});

  const hwFilterEl = document.getElementById('hw-filter-input');
  if (hwFilterEl) {{
    hwFilterEl.addEventListener('input', () => {{
      const q = hwFilterEl.value.trim().toLowerCase();
      document.querySelectorAll('.hw-filter-row').forEach(tr => {{
        const hay = tr.dataset.hwSearch || '';
        tr.style.display = (!q || hay.includes(q)) ? '' : 'none';
      }});
    }});
  }}
  document.querySelectorAll('.dl-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const target = document.getElementById(btn.dataset.dlTarget);
      if (!target) return;
      const rawText = target.tagName === 'SCRIPT'
        ? target.textContent.replace(/<\\\\\\//g, '</')
        : target.textContent;
      const blob = new Blob([rawText], {{ type: btn.dataset.dlMime || 'text/plain;charset=utf-8' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = btn.dataset.dlName || 'download.txt';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }});
  }});
}})();
</script>
</body>
</html>
"""


def write_html_dossier(project: dict[str, Any], out_path: Path, *, theme: str = "light", lang: str = "en") -> Path:
    """Write the self-contained ISA-101 interactive HTML dossier to `out_path`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html_dossier(project, theme=theme, lang=lang), encoding="utf-8")
    return out_path
