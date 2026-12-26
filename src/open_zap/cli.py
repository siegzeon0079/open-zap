"""Command-line interface for open-zap."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .diff import diff_projects, format_diff_markdown
from .extractor import process_project
from .graph import graph_sequence_from_dict
from .html_dossier import write_html_dossier
from .linter import format_lint_report, format_lint_sarif, lint_project
from .sysmac_migration import write_sysmac_migration
from .web_ui import serve_ui
from .xref import build_xref, format_xref_markdown


def _run_diff(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap diff",
        description="Semantic diff between two TIA Portal archives, folders, or PEData.plf files.",
    )
    parser.add_argument("old_archive", help="Baseline .zap*, .zip, project folder, or PEData.plf.")
    parser.add_argument("new_archive", help="Updated .zap*, .zip, project folder, or PEData.plf.")
    parser.add_argument("--json", action="store_true", help="Output diff as JSON.")
    parser.add_argument("--output", "-o", help="Write diff output to a file path.")
    parser.add_argument(
        "--exit-code",
        action="store_true",
        help="Return exit code 1 if semantic changes are detected, 0 otherwise.",
    )
    args = parser.parse_args(argv)

    old_items = process_project(Path(args.old_archive), None)
    new_items = process_project(Path(args.new_archive), None)
    result = diff_projects(old_items[0], new_items[0])

    rendered = (
        json.dumps(result, indent=2, ensure_ascii=False)
        if args.json
        else format_diff_markdown(result)
    )
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    if args.exit_code and result["has_changes"]:
        return 1
    return 0


def _run_graph(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap graph",
        description="Reconstruct TIA Portal GRAPH (SFC) sequences from .zap*, .ap*, .zip, or SimaticML .xml.",
    )
    parser.add_argument(
        "archive",
        help="TIA Portal .zap*, .ap*, .zip, project folder, PEData.plf, or SimaticML .xml.",
    )
    parser.add_argument(
        "--format",
        choices=("md", "json", "svg"),
        default="md",
        help="Output format: md (default), json, or svg.",
    )
    parser.add_argument("--output", "-o", help="Write output to a file path.")
    args = parser.parse_args(argv)

    items = process_project(Path(args.archive), None)
    graph_dicts: list[dict[str, Any]] = []
    for data in items:
        graph_dicts.extend(data.get("graph_blocks") or [])

    if args.format == "json":
        rendered = json.dumps(graph_dicts, indent=2, ensure_ascii=False)
    elif args.format == "svg":
        if not graph_dicts:
            rendered = "<!-- No GRAPH sequences found -->"
        elif len(graph_dicts) == 1:
            rendered = graph_sequence_from_dict(graph_dicts[0]).to_svg()
        else:
            rendered = "\n".join(graph_sequence_from_dict(g).to_svg() for g in graph_dicts)
    else:
        if not graph_dicts:
            rendered = "# GRAPH Sequences\n\n*(No GRAPH sequences found.)*\n"
        else:
            rendered = "\n\n---\n\n".join(
                graph_sequence_from_dict(g).to_markdown() for g in graph_dicts
            )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    return 0


def _run_lint(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap lint",
        description="Static PLC LAD/SCL linter (OZ001-OZ008).",
    )
    parser.add_argument(
        "archive",
        help="TIA Portal .zap*, .zip, project folder, PEData.plf, or SimaticML .xml.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default=None,
        help="Output format: text (default), json, or sarif (SARIF 2.1.0).",
    )
    parser.add_argument("--json", action="store_true", help="Output lint findings as JSON (alias for --format json).")
    parser.add_argument("--output", "-o", help="Write lint output to a file path.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 on any WARNING or ERROR (default: ERROR only).",
    )
    args = parser.parse_args(argv)

    fmt = args.format or ("json" if args.json else "text")
    items = process_project(Path(args.archive), None)
    all_findings: list[dict[str, Any]] = []
    for data in items:
        all_findings.extend(lint_project(data))

    if fmt == "sarif":
        sarif_obj = format_lint_sarif(all_findings, source_uri=Path(args.archive).name)
        rendered = json.dumps(sarif_obj, indent=2, ensure_ascii=False)
    elif fmt == "json":
        rendered = json.dumps(all_findings, indent=2, ensure_ascii=False)
    else:
        rendered = format_lint_report(all_findings)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    has_error = any(f.get("severity") == "ERROR" for f in all_findings)
    has_warn = any(f.get("severity") == "WARNING" for f in all_findings)
    if has_error or (args.strict and has_warn):
        return 1
    return 0


def _run_sysmac(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap sysmac",
        description="Generate Sysmac Studio (Omron NJ/NX) migration pack from a TIA Portal archive.",
    )
    parser.add_argument("archive", help="TIA Portal .zap*, .zip, project folder, or PEData.plf.")
    parser.add_argument(
        "--output",
        "-o",
        default="./sysmac_migration",
        help="Output directory for sysmac_program.st, global_variables.csv, and migration_checklist.md.",
    )
    args = parser.parse_args(argv)

    items = process_project(Path(args.archive), None)
    out_base = Path(args.output)
    for data in items:
        target_dir = out_base / Path(data["out_slug"]) if len(items) > 1 else out_base
        written = write_sysmac_migration(data, target_dir)
        print(f"Sysmac Migration Pack written to: {target_dir}")
        for name, fpath in written.items():
            print(f"  - {name}: {fpath}")
    return 0


def _run_xref(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap xref",
        description="Build offline tag cross-reference with Read/Write and dead-coil classification.",
    )
    parser.add_argument("archive", help="TIA Portal .zap*, .zip, project folder, or PEData.plf.")
    parser.add_argument(
        "--symbol",
        default=None,
        help="Optional case-insensitive substring filter for symbol names.",
    )
    parser.add_argument("--json", action="store_true", help="Output cross-reference as JSON.")
    parser.add_argument("--output", "-o", help="Write cross-reference output to a file path.")
    args = parser.parse_args(argv)

    items = process_project(Path(args.archive), None)
    xrefs = [build_xref(data) for data in items]
    if args.json:
        payload: Any = xrefs[0] if len(xrefs) == 1 else xrefs
        if args.symbol:
            needle = args.symbol.lower()
            for x in xrefs:
                x["symbols"] = {k: v for k, v in x["symbols"].items() if needle in k.lower()}
        rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    else:
        rendered = "\n\n---\n\n".join(format_xref_markdown(x, symbol_filter=args.symbol) for x in xrefs)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


def _run_ui(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap ui",
        description="Launch the localhost ISA-101 drag-and-drop browser GUI.",
    )
    parser.add_argument(
        "archive",
        nargs="?",
        default=None,
        help="Optional TIA Portal .zap*, .zip, project folder, or PEData.plf to pre-load.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Localhost port to bind (default: 8765).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the web browser on startup.",
    )
    args = parser.parse_args(argv)
    init_path = Path(args.archive) if args.archive else None
    serve_ui(init_path, port=args.port, open_browser=not args.no_browser)
    return 0


def _run_extract(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap",
        description="Offline Siemens TIA Portal (.zap15-.zap21 / .ap* / PEData.plf) extractor.",
        epilog="Subcommands: 'open-zap diff <old> <new>', 'open-zap lint <archive>', 'open-zap xref <archive>', 'open-zap sysmac <archive>', and 'open-zap ui [archive]'.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Print version and exit.",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="One or more .zap* archives, .zip project archives, project folders, or PEData.plf files.",
    )
    parser.add_argument(
        "--out",
        default="./tia_offline_exports",
        help="Output directory for report.md, project_extract.json, flgnets/*.xml, and plcopen.xml (default: ./tia_offline_exports).",
    )
    parser.add_argument(
        "--plcopen",
        action="store_true",
        help="Export extracted LAD networks as PLCopen TC6 XML 2.01 (<out>/<project>/plcopen.xml).",
    )
    parser.add_argument(
        "--svg",
        action="store_true",
        help="Render extracted LAD networks as SVG (<out>/<project>/svg/network_XX.svg and ladder_all.svg).",
    )
    parser.add_argument(
        "--svg-theme",
        choices=("light", "dark"),
        default="light",
        help="Color theme for rendered SVG ladder diagrams (default: light).",
    )
    parser.add_argument(
        "--lint",
        action="store_true",
        help="Run static PLC lint rules (OZ001-OZ008) and print/save lint_report.txt.",
    )
    parser.add_argument(
        "--xref",
        action="store_true",
        help="Build tag cross-reference and save xref.md and xref.json.",
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Generate self-contained ISA-101 interactive HTML dossier (<out>/<project>/dossier.html).",
    )
    parser.add_argument(
        "--sysmac",
        action="store_true",
        help="Generate Sysmac Studio migration pack (<out>/<project>/sysmac/).",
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
    if args.version:
        print(f"open-zap {__version__}")
        return 0
    if not args.inputs:
        parser.error("the following arguments are required: inputs")

    out_root = None if args.no_write else Path(args.out)
    results: list[dict[str, Any]] = []

    for raw_inp in args.inputs:
        p = Path(raw_inp)
        try:
            items = process_project(
                p,
                out_root,
                export_plcopen=args.plcopen,
                export_svg=args.svg,
                svg_theme=args.svg_theme,
                export_sysmac=args.sysmac,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[SKIP] {p}: {exc}", file=sys.stderr)
            continue
        for data in items:
            findings = lint_project(data) if args.lint else []
            if args.lint:
                data["lint_findings"] = findings
            xref_data = build_xref(data) if args.xref else None
            if args.xref and xref_data is not None:
                data["xref"] = xref_data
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
                    proj_dir = out_root / Path(data["out_slug"])
                    print(f"  Written to: {proj_dir}")
                    if args.plcopen:
                        print(f"  PLCopen XML: {proj_dir / 'plcopen.xml'}")
                    if args.svg:
                        print(f"  SVG Ladder: {proj_dir / 'svg' / 'ladder_all.svg'}")
                    if args.sysmac:
                        print(f"  Sysmac Pack: {proj_dir / 'sysmac'}")
                    if args.lint:
                        lint_txt = format_lint_report(findings)
                        (proj_dir / "lint_report.txt").write_text(lint_txt + "\n", encoding="utf-8")
                        print(f"  {lint_txt}")
                    if args.xref and xref_data is not None:
                        (proj_dir / "xref.md").write_text(format_xref_markdown(xref_data) + "\n", encoding="utf-8")
                        (proj_dir / "xref.json").write_text(
                            json.dumps(xref_data, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8",
                        )
                        print(
                            f"  XRef: {xref_data['total_symbols']} symbols "
                            f"({xref_data['internal_count']} internal, {xref_data['write_only_count']} write-only, "
                            f"{xref_data['read_only_count']} read-only) -> {proj_dir / 'xref.md'}"
                        )
                    if args.html:
                        dossier_path = write_html_dossier(data, proj_dir / "dossier.html", theme=args.svg_theme)
                        print(f"  HTML Dossier: {dossier_path}")
                elif args.lint:
                    print(f"  {format_lint_report(findings)}")

    if args.json and results:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))

    return 0


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "diff":
        return _run_diff(args_list[1:])
    if args_list and args_list[0] == "graph":
        return _run_graph(args_list[1:])
    if args_list and args_list[0] == "lint":
        return _run_lint(args_list[1:])
    if args_list and args_list[0] == "xref":
        return _run_xref(args_list[1:])
    if args_list and args_list[0] == "sysmac":
        return _run_sysmac(args_list[1:])
    if args_list and args_list[0] == "ui":
        return _run_ui(args_list[1:])
    return _run_extract(args_list)


if __name__ == "__main__":
    raise SystemExit(main())
