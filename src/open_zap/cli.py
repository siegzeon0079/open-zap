"""Command-line interface for open-zap."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .extractor import process_project


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="open-zap",
        description="Offline Siemens TIA Portal (.zap15-.zap21 / .ap* / PEData.plf) extractor.",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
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
            )
        except Exception as exc:
            print(f"[SKIP] {p}: {exc}", file=sys.stderr)
            continue
        for data in items:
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

    if args.json and results:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
