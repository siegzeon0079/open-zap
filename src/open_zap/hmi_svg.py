"""Clean-room, zero-dependency ISA-101 SVG wireframe renderer for HMI widgets."""

from __future__ import annotations

import html
from typing import Any


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _truncate_label(text: str, width: float) -> str:
    max_chars = max(3, int((width - 10) / 6.5))
    if len(text) <= max_chars:
        return text
    if max_chars <= 4:
        return text[:max_chars]
    return text[: max_chars - 1] + "…"


def _collect_positioned_widgets(raw_details: list[Any]) -> list[dict[str, Any]]:
    positioned: list[dict[str, Any]] = []
    for wd in raw_details:
        if not isinstance(wd, dict):
            continue
        left = wd.get("left")
        top = wd.get("top")
        width = wd.get("width")
        height = wd.get("height")
        if (
            isinstance(left, (int, float))
            and not isinstance(left, bool)
            and isinstance(top, (int, float))
            and not isinstance(top, bool)
            and isinstance(width, (int, float))
            and not isinstance(width, bool)
            and isinstance(height, (int, float))
            and not isinstance(height, bool)
            and width > 0
            and height > 0
        ):
            item: dict[str, Any] = {
                "name": str(wd.get("name") or "Widget"),
                "class": str(wd.get("class") or "Widget"),
                "left": float(left),
                "top": float(top),
                "width": float(width),
                "height": float(height),
            }
            cap_raw = wd.get("caption")
            if isinstance(cap_raw, str) and cap_raw.strip():
                item["caption"] = cap_raw.strip()
            positioned.append(item)
    return positioned


def _render_single_wireframe_svg(
    screen_label: str,
    positioned: list[dict[str, Any]],
    *,
    panel_width: int | None = None,
    panel_height: int | None = None,
) -> str:
    header_h = 34.0
    pad = 24.0
    max_right = max(w["left"] + w["width"] for w in positioned)
    max_bottom = max(w["top"] + w["height"] for w in positioned)
    inner_w = max_right
    inner_h = max_bottom
    if isinstance(panel_width, (int, float)) and not isinstance(panel_width, bool) and panel_width > 0:
        inner_w = max(float(panel_width), max_right)
    if isinstance(panel_height, (int, float)) and not isinstance(panel_height, bool) and panel_height > 0:
        inner_h = max(float(panel_height), max_bottom)
    canvas_w = round(min(max(inner_w + pad * 2, 400.0), 4096.0))
    canvas_h = round(min(max(inner_h + header_h + pad * 2, 240.0), 4096.0))

    if (
        isinstance(panel_width, (int, float))
        and not isinstance(panel_width, bool)
        and panel_width > 0
        and isinstance(panel_height, (int, float))
        and not isinstance(panel_height, bool)
        and panel_height > 0
    ):
        header_text = f"{screen_label} ({int(panel_width)}×{int(panel_height)}) — {len(positioned)} positioned widget(s)"
    else:
        header_text = f"{screen_label} — {len(positioned)} positioned widget(s)"

    lines: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
            f'viewBox="0 0 {canvas_w} {canvas_h}" style="max-width:100%;height:auto" '
            f'role="img" aria-label="{_esc(header_text)}">'
        ),
        "<style>",
        "  .oz-hmi-bg { fill: var(--bg-canvas, #f1f5f9); }",
        "  .oz-hmi-hdr { fill: var(--bg-surface, #e2e8f0); stroke: var(--border, #cbd5e1); stroke-width: 1; }",
        "  .oz-hmi-title { font-family: 'Segoe UI', Arial, sans-serif; font-size: 12px; font-weight: 600; fill: var(--ink-primary, #0f172a); }",
        "  .oz-hmi-frame { fill: var(--bg-surface, #ffffff); stroke: var(--border, #94a3b8); stroke-width: 1; }",
        "  .oz-hmi-btn { fill: var(--bg-elevated, #e2e8f0); stroke: var(--accent-active, #2563eb); stroke-width: 1.5; }",
        "  .oz-hmi-circle { fill: var(--bg-elevated, #e2e8f0); stroke: var(--accent-active, #2563eb); stroke-width: 1.5; }",
        "  .oz-hmi-text { fill: var(--bg-canvas, #f8fafc); stroke: var(--border, #94a3b8); stroke-width: 1; stroke-dasharray: 4 3; }",
        "  .oz-hmi-io { fill: var(--bg-canvas, #f8fafc); stroke: var(--ink-secondary, #475569); stroke-width: 1.2; }",
        "  .oz-hmi-other { fill: var(--bg-elevated, #f1f5f9); stroke: var(--border, #64748b); stroke-width: 1; }",
        "  .oz-hmi-lbl { font-family: 'Segoe UI', Arial, sans-serif; font-size: 11px; fill: var(--ink-primary, #0f172a); }",
        "  .oz-hmi-cls { font-family: ui-monospace, Consolas, monospace; font-size: 9px; fill: var(--ink-secondary, #475569); }",
        "</style>",
        f'<rect class="oz-hmi-bg" x="0" y="0" width="{canvas_w}" height="{canvas_h}" rx="4"/>',
        f'<rect class="oz-hmi-hdr" x="0" y="0" width="{canvas_w}" height="{int(header_h)}" rx="4"/>',
        f'<text class="oz-hmi-title" x="12" y="21">{_esc(header_text)}</text>',
        f'<rect class="oz-hmi-frame" x="{pad:.1f}" y="{header_h + pad:.1f}" '
        + f'width="{max(canvas_w - pad * 2, 100.0):.1f}" height="{max(canvas_h - header_h - pad * 2, 80.0):.1f}" rx="2"/>',
    ]

    for w in positioned:
        name = w["name"]
        cls = w["class"]
        caption = str(w.get("caption") or "").strip()
        x = w["left"] + pad
        y = w["top"] + header_h + pad
        bw = w["width"]
        bh = w["height"]
        cx = x + bw / 2.0
        cy = y + bh / 2.0
        coords_str = f"{round(w['left'])},{round(w['top'])} {round(bw)}×{round(bh)}"
        if caption:
            tip = f'"{caption}" — {name} ({cls}) — {coords_str}'
        else:
            tip = f"{name} ({cls}) — {coords_str}"
        display_label = caption if caption else name
        short_label = _truncate_label(display_label, bw)

        lines.append("<g>")
        lines.append(f"  <title>{_esc(tip)}</title>")
        if cls == "Button":
            lines.append(
                f'  <rect class="oz-hmi-btn" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6"/>'
            )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_label)}</text>'
            )
        elif cls in ("Circle", "Ellipse"):
            rx = bw / 2.0
            ry = bh / 2.0
            lines.append(
                f'  <ellipse class="oz-hmi-circle" cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}"/>'
            )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_label)}</text>'
            )
        elif cls in ("TextField", "IOField", "SymbolicIOField"):
            rect_cls = "oz-hmi-io" if cls in ("IOField", "SymbolicIOField") else "oz-hmi-text"
            lines.append(
                f'  <rect class="{rect_cls}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3"/>'
            )
            if cls in ("IOField", "SymbolicIOField") and bw >= 34 and bh >= 20:
                badge = "IO" if cls == "IOField" else "SYM"
                lines.append(
                    f'  <text class="oz-hmi-cls" x="{x + 5:.1f}" y="{y + 11:.1f}">{badge}</text>'
                )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_label)}</text>'
            )
        else:
            lines.append(
                f'  <rect class="oz-hmi-other" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3"/>'
            )
            if bh >= 30 and bw >= 48:
                lines.append(
                    f'  <text class="oz-hmi-cls" x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle">{_esc(_truncate_label(cls, bw))}</text>'
                )
                lines.append(
                    f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 10:.1f}" text-anchor="middle">{_esc(short_label)}</text>'
                )
            else:
                lines.append(
                    f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_label)}</text>'
                )
        lines.append("</g>")

    lines.append("</svg>")
    return "\n".join(lines)


def _flat_screen_label(hmi_inventory: dict[str, Any]) -> str:
    screens = [str(s) for s in ((hmi_inventory or {}).get("screens") or []) if s]
    screen_label = ", ".join(screens[:4]) if screens else "HMI Screen"
    if len(screens) > 4:
        screen_label += f" (+{len(screens) - 4})"
    return screen_label


def render_hmi_screen_wireframes(hmi_inventory: dict[str, Any]) -> list[dict[str, Any]]:
    """Render one clean ISA-101 SVG wireframe per screen from ``screen_layouts``.

    Falls back to a single combined wireframe from flat ``widget_details`` when
    ``screen_layouts`` is absent or empty.
    """
    raw_layouts = list((hmi_inventory or {}).get("screen_layouts") or [])
    out: list[dict[str, Any]] = []
    for lay in raw_layouts:
        if not isinstance(lay, dict):
            continue
        positioned = _collect_positioned_widgets(list(lay.get("widgets") or []))
        if not positioned:
            continue
        name = str(lay.get("name") or "HMI Screen")
        pw = lay.get("width")
        ph = lay.get("height")
        width_int = int(pw) if isinstance(pw, (int, float)) and not isinstance(pw, bool) and pw > 0 else None
        height_int = int(ph) if isinstance(ph, (int, float)) and not isinstance(ph, bool) and ph > 0 else None
        svg = _render_single_wireframe_svg(
            name,
            positioned,
            panel_width=width_int,
            panel_height=height_int,
        )
        out.append(
            {
                "name": name,
                "width": width_int,
                "height": height_int,
                "widget_count": len(positioned),
                "svg": svg,
            }
        )
    if out:
        return out

    flat_positioned = _collect_positioned_widgets(list((hmi_inventory or {}).get("widget_details") or []))
    if not flat_positioned:
        return []
    screen_label = _flat_screen_label(hmi_inventory)
    svg = _render_single_wireframe_svg(screen_label, flat_positioned)
    return [
        {
            "name": screen_label,
            "width": None,
            "height": None,
            "widget_count": len(flat_positioned),
            "svg": svg,
        }
    ]


def render_hmi_wireframe_svg(hmi_inventory: dict[str, Any]) -> str | None:
    """Render an ISA-101 SVG screen wireframe from positioned HMI widget_details.

    When ``screen_layouts`` contains a single screen with positioned widgets,
    its panel bounds are used. Otherwise falls back to flat ``widget_details``.
    Returns ``None`` when no widgets carry numeric ``left``, ``top``, ``width``,
    and ``height`` bounds.
    """
    raw_layouts = [
        lay
        for lay in ((hmi_inventory or {}).get("screen_layouts") or [])
        if isinstance(lay, dict) and _collect_positioned_widgets(list(lay.get("widgets") or []))
    ]
    if len(raw_layouts) == 1:
        lay = raw_layouts[0]
        positioned = _collect_positioned_widgets(list(lay.get("widgets") or []))
        pw = lay.get("width")
        ph = lay.get("height")
        width_int = int(pw) if isinstance(pw, (int, float)) and not isinstance(pw, bool) and pw > 0 else None
        height_int = int(ph) if isinstance(ph, (int, float)) and not isinstance(ph, bool) and ph > 0 else None
        return _render_single_wireframe_svg(
            str(lay.get("name") or "HMI Screen"),
            positioned,
            panel_width=width_int,
            panel_height=height_int,
        )

    positioned = _collect_positioned_widgets(list((hmi_inventory or {}).get("widget_details") or []))
    if not positioned:
        return None
    return _render_single_wireframe_svg(_flat_screen_label(hmi_inventory), positioned)
