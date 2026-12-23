"""
diff.py — Zero-dependency semantic diff for extracted open-zap TIA Portal projects.
"""

from __future__ import annotations

import difflib
from typing import Any


def _index_scl_blocks(project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    seen_counts: dict[str, int] = {}
    for i, blk in enumerate(project.get("scl_blocks") or [], start=1):
        base_key = str(blk.get("name") or blk.get("inferred_name") or f"SCL_Block_{blk.get('index', i):02d}")
        count = seen_counts.get(base_key, 0) + 1
        seen_counts[base_key] = count
        key = base_key if count == 1 else f"{base_key}#{count}"
        indexed[key] = blk
    return indexed


def _collect_network_symbols(project: dict[str, Any]) -> set[str]:
    symbols: set[str] = set()
    for nw in project.get("networks") or []:
        for op in nw.get("operands") or []:
            if op:
                symbols.add(str(op))
        for el in nw.get("elements") or []:
            if el.get("instance"):
                symbols.add(str(el["instance"]))
            for val in (el.get("pins") or {}).values():
                if val:
                    symbols.add(str(val))
    return symbols


def _index_networks(project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    seen_counts: dict[str, int] = {}
    for i, nw in enumerate(project.get("networks") or []):
        nid = nw.get("nid")
        base_key = f"NID:{nid}" if nid else f"IDX:{nw.get('index', i + 1)}"
        count = seen_counts.get(base_key, 0) + 1
        seen_counts[base_key] = count
        key = base_key if count == 1 else f"{base_key}#{count}"
        indexed[key] = nw
    return indexed


def _is_negated(el: dict[str, Any]) -> bool:
    neg_pins = {str(p).strip().lower() for p in (el.get("negated_pins") or [])}
    return bool(el.get("negated")) or ("operand" in neg_pins) or ("in" in neg_pins)


def _diff_single_network(key: str, old_nw: dict[str, Any], new_nw: dict[str, Any]) -> dict[str, Any] | None:
    old_els = {str(el.get("uid", i)): el for i, el in enumerate(old_nw.get("elements") or [])}
    new_els = {str(el.get("uid", i)): el for i, el in enumerate(new_nw.get("elements") or [])}

    added_parts: list[dict[str, Any]] = []
    removed_parts: list[dict[str, Any]] = []
    negation_flips: list[dict[str, Any]] = []
    instance_changes: list[dict[str, Any]] = []
    pin_changes: list[dict[str, Any]] = []

    for uid, nel in new_els.items():
        if uid not in old_els:
            added_parts.append(
                {
                    "uid": uid,
                    "kind": nel.get("kind"),
                    "name": nel.get("name"),
                    "instance": nel.get("instance"),
                    "pins": dict(nel.get("pins") or {}),
                }
            )

    for uid, oel in old_els.items():
        if uid not in new_els:
            removed_parts.append(
                {
                    "uid": uid,
                    "kind": oel.get("kind"),
                    "name": oel.get("name"),
                    "instance": oel.get("instance"),
                    "pins": dict(oel.get("pins") or {}),
                }
            )

    for uid in sorted(set(old_els) & set(new_els)):
        oel = old_els[uid]
        nel = new_els[uid]

        old_neg = _is_negated(oel)
        new_neg = _is_negated(nel)
        old_np = sorted(str(p) for p in (oel.get("negated_pins") or []))
        new_np = sorted(str(p) for p in (nel.get("negated_pins") or []))
        if old_neg != new_neg or old_np != new_np:
            op = (nel.get("pins") or {}).get("operand") or (oel.get("pins") or {}).get("operand") or ""
            negation_flips.append(
                {
                    "uid": uid,
                    "name": nel.get("name") or oel.get("name"),
                    "operand": op,
                    "old_negated": old_neg,
                    "new_negated": new_neg,
                    "old_negated_pins": old_np,
                    "new_negated_pins": new_np,
                }
            )

        old_inst = oel.get("instance")
        new_inst = nel.get("instance")
        if old_inst != new_inst:
            instance_changes.append(
                {
                    "uid": uid,
                    "name": nel.get("name") or oel.get("name"),
                    "old_instance": old_inst,
                    "new_instance": new_inst,
                }
            )

        opins = oel.get("pins") or {}
        npins = nel.get("pins") or {}
        for pin in sorted(set(opins) | set(npins)):
            oval = opins.get(pin)
            nval = npins.get(pin)
            if oval != nval:
                pin_changes.append(
                    {
                        "uid": uid,
                        "name": nel.get("name") or oel.get("name"),
                        "pin": pin,
                        "old_value": oval,
                        "new_value": nval,
                    }
                )

    if not (added_parts or removed_parts or negation_flips or instance_changes or pin_changes):
        return None

    return {
        "key": key,
        "nid": new_nw.get("nid") or old_nw.get("nid"),
        "old_index": old_nw.get("index"),
        "new_index": new_nw.get("index"),
        "added_parts": added_parts,
        "removed_parts": removed_parts,
        "negation_flips": negation_flips,
        "instance_changes": instance_changes,
        "pin_changes": pin_changes,
    }


def diff_projects(old_project: dict[str, Any], new_project: dict[str, Any]) -> dict[str, Any]:
    """Compute a semantic diff between two extracted TIA Portal project dictionaries."""
    old_hw = set(old_project.get("hardware_mlfbs") or [])
    new_hw = set(new_project.get("hardware_mlfbs") or [])

    old_to = set((old_project.get("technology_objects") or {}).get("instances") or [])
    new_to = set((new_project.get("technology_objects") or {}).get("instances") or [])

    old_hmi = set((old_project.get("hmi_inventory") or {}).get("screens") or [])
    new_hmi = set((new_project.get("hmi_inventory") or {}).get("screens") or [])

    old_syms = _collect_network_symbols(old_project)
    new_syms = _collect_network_symbols(new_project)

    old_nws = _index_networks(old_project)
    new_nws = _index_networks(new_project)

    added_networks: list[dict[str, Any]] = []
    removed_networks: list[dict[str, Any]] = []
    modified_networks: list[dict[str, Any]] = []

    for key, nw in new_nws.items():
        if key not in old_nws:
            added_networks.append(
                {
                    "key": key,
                    "index": nw.get("index"),
                    "nid": nw.get("nid"),
                    "element_count": len(nw.get("elements") or []),
                    "operands": list(nw.get("operands") or []),
                }
            )

    for key, nw in old_nws.items():
        if key not in new_nws:
            removed_networks.append(
                {
                    "key": key,
                    "index": nw.get("index"),
                    "nid": nw.get("nid"),
                    "element_count": len(nw.get("elements") or []),
                    "operands": list(nw.get("operands") or []),
                }
            )

    for key in sorted(set(old_nws) & set(new_nws)):
        ndiff = _diff_single_network(key, old_nws[key], new_nws[key])
        if ndiff is not None:
            modified_networks.append(ndiff)

    old_scl = _index_scl_blocks(old_project)
    new_scl = _index_scl_blocks(new_project)
    added_scl: list[dict[str, Any]] = []
    removed_scl: list[dict[str, Any]] = []
    modified_scl: list[dict[str, Any]] = []

    for key, blk in new_scl.items():
        if key not in old_scl:
            added_scl.append({"key": key, "line_count": blk.get("line_count", 0)})
    for key, blk in old_scl.items():
        if key not in new_scl:
            removed_scl.append({"key": key, "line_count": blk.get("line_count", 0)})
    for key in sorted(set(old_scl) & set(new_scl)):
        old_code = str(old_scl[key].get("code") or "")
        new_code = str(new_scl[key].get("code") or "")
        if old_code != new_code:
            udiff = list(
                difflib.unified_diff(
                    old_code.splitlines(),
                    new_code.splitlines(),
                    fromfile=f"{key} (old)",
                    tofile=f"{key} (new)",
                    lineterm="",
                )
            )
            modified_scl.append({"key": key, "diff_lines": udiff})

    hw_added = sorted(new_hw - old_hw)
    hw_removed = sorted(old_hw - new_hw)
    to_added = sorted(new_to - old_to)
    to_removed = sorted(old_to - new_to)
    hmi_added = sorted(new_hmi - old_hmi)
    hmi_removed = sorted(old_hmi - new_hmi)
    sym_added = sorted(new_syms - old_syms)
    sym_removed = sorted(old_syms - new_syms)

    has_changes = bool(
        hw_added
        or hw_removed
        or to_added
        or to_removed
        or hmi_added
        or hmi_removed
        or sym_added
        or sym_removed
        or added_networks
        or removed_networks
        or modified_networks
        or added_scl
        or removed_scl
        or modified_scl
    )

    return {
        "old_project": old_project.get("project_name") or "old",
        "new_project": new_project.get("project_name") or "new",
        "has_changes": has_changes,
        "summary": {
            "hardware_added": len(hw_added),
            "hardware_removed": len(hw_removed),
            "tech_objects_added": len(to_added),
            "tech_objects_removed": len(to_removed),
            "hmi_screens_added": len(hmi_added),
            "hmi_screens_removed": len(hmi_removed),
            "networks_added": len(added_networks),
            "networks_removed": len(removed_networks),
            "networks_modified": len(modified_networks),
            "scl_added": len(added_scl),
            "scl_removed": len(removed_scl),
            "scl_modified": len(modified_scl),
            "symbols_added": len(sym_added),
            "symbols_removed": len(sym_removed),
        },
        "hardware_mlfbs": {"added": hw_added, "removed": hw_removed},
        "technology_objects": {"added": to_added, "removed": to_removed},
        "hmi_screens": {"added": hmi_added, "removed": hmi_removed},
        "networks": {
            "added": added_networks,
            "removed": removed_networks,
            "modified": modified_networks,
        },
        "scl_blocks": {
            "added": added_scl,
            "removed": removed_scl,
            "modified": modified_scl,
        },
        "symbols": {"added": sym_added, "removed": sym_removed},
    }


def format_diff_markdown(diff: dict[str, Any]) -> str:
    """Format a semantic project diff dictionary as a Markdown report."""
    lines: list[str] = []
    lines.append(f"# Semantic Project Diff: `{diff['old_project']}` -> `{diff['new_project']}`")
    lines.append("")
    if not diff.get("has_changes"):
        lines.append("No semantic changes detected.")
        return "\n".join(lines)

    s = diff["summary"]
    lines.append(
        f"- **Summary:** HW +{s['hardware_added']}/-{s['hardware_removed']} | "
        f"TO +{s['tech_objects_added']}/-{s['tech_objects_removed']} | "
        f"HMI +{s['hmi_screens_added']}/-{s['hmi_screens_removed']} | "
        f"Networks +{s['networks_added']}/-{s['networks_removed']}/~{s['networks_modified']} | "
        f"Symbols +{s['symbols_added']}/-{s['symbols_removed']}"
    )
    lines.append("")

    for section_title, key in (
        ("Hardware MLFBs", "hardware_mlfbs"),
        ("Technology Objects", "technology_objects"),
        ("HMI Screens", "hmi_screens"),
        ("Symbols", "symbols"),
    ):
        sec = diff.get(key) or {}
        if sec.get("added") or sec.get("removed"):
            lines.append(f"## {section_title}")
            for item in sec.get("added") or []:
                lines.append(f"- `+` `{item}`")
            for item in sec.get("removed") or []:
                lines.append(f"- `-` `{item}`")
            lines.append("")

    nws = diff.get("networks") or {}
    if nws.get("added") or nws.get("removed") or nws.get("modified"):
        lines.append("## Ladder Networks")
        for nw in nws.get("added") or []:
            lines.append(f"- **Added** `{nw['key']}` ({nw['element_count']} elements)")
        for nw in nws.get("removed") or []:
            lines.append(f"- **Removed** `{nw['key']}` ({nw['element_count']} elements)")
        for nw in nws.get("modified") or []:
            lines.append(f"### Modified `{nw['key']}`")
            for flip in nw.get("negation_flips") or []:
                old_lbl = "NC" if flip["old_negated"] else "NO"
                new_lbl = "NC" if flip["new_negated"] else "NO"
                op = f" (`{flip['operand']}`)" if flip.get("operand") else ""
                lines.append(f"- Negation flip on `{flip['name']}`{op}: `{old_lbl}` -> `{new_lbl}`")
            for ic in nw.get("instance_changes") or []:
                lines.append(f"- Instance DB on `{ic['name']}`: `{ic['old_instance']}` -> `{ic['new_instance']}`")
            for pc in nw.get("pin_changes") or []:
                lines.append(f"- Pin `{pc['name']}.{pc['pin']}`: `{pc['old_value']}` -> `{pc['new_value']}`")
            for ap in nw.get("added_parts") or []:
                lines.append(f"- `+` Part `{ap['name']}` (UId `{ap['uid']}`)")
            for rp in nw.get("removed_parts") or []:
                lines.append(f"- `-` Part `{rp['name']}` (UId `{rp['uid']}`)")
            lines.append("")

    scl = diff.get("scl_blocks") or {}
    if scl.get("added") or scl.get("removed") or scl.get("modified"):
        lines.append("## SCL Blocks")
        for blk in scl.get("added") or []:
            lines.append(f"- **Added** `{blk['key']}` ({blk.get('line_count', 0)} lines)")
        for blk in scl.get("removed") or []:
            lines.append(f"- **Removed** `{blk['key']}` ({blk.get('line_count', 0)} lines)")
        for blk in scl.get("modified") or []:
            lines.append(f"### Modified `{blk['key']}`")
            lines.append("```diff")
            lines.extend(blk.get("diff_lines") or [])
            lines.append("```")
            lines.append("")

    return "\n".join(lines)
