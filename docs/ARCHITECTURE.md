# open-zap Architecture

`open-zap` is a clean-room, zero-dependency Python 3.10+ (CI-verified on Python 3.11+) toolkit for offline inspection and documentation of Siemens TIA Portal archives (`.zap*`, `.ap*`, `.zip`, `PEData.plf`) and SimaticML `.xml` exports. It extracts LAD (`<FlgNet>`), FBD (`<FlgNet Lang="FBD_CLASSIC">`), SCL (`<StructuredText>` / `<SCLSource>`), and GRAPH SFC (`<GraphStructure>`) logic into IEC 61131-3 SVGs, PLCopen TC6 XML 2.01, static lint reports (`OZ001`–`OZ008` + SARIF 2.1.0), tag cross-references, semantic diffs, Omron Sysmac Studio migration artifacts, and standalone interactive ISA-101 HTML dossiers.

> **Supported Languages Scope:** LAD, FBD (`FBD_CLASSIC`), SCL, and GRAPH SFC are implemented and verified offline across TIA Portal **V13 SP1–V21**. TIA STL, Safety (`F_LAD` / `F_FBD`), and Cause & Effect Matrix (`CEM`) are currently out of scope / deferred pending verified sample fixtures.

## High-Level Pipeline

```mermaid
flowchart LR
    IN[".zap* / .ap* / .zip / PEData.plf / SimaticML .xml"] --> EXT["extractor.py<br/>PEData.plf & FlgNet"]
    IN --> SML["simaticml.py<br/>SimaticML .xml loader"]
    EXT & SML --> GR["graph.py<br/>GRAPH SFC + TrCoil"]
    EXT & SML --> SCL["scl.py<br/>SCL decoding"]
    EXT & SML & GR & SCL --> SVG["svg_renderer.py<br/>IEC 61131-3 SVGs"]
    EXT & SML & GR & SCL --> PLC["plcopen.py<br/>PLCopen TC6 XML 2.01"]
    EXT & SML & GR & SCL --> XREF["xref.py<br/>Tag cross-reference"]
    EXT & SML & GR & SCL --> DIFF["diff.py<br/>Semantic diff"]
    EXT & SML & GR & SCL --> LINT["linter.py<br/>OZ001-OZ008 + SARIF"]
    EXT & SML & GR & SCL --> SYS["sysmac_migration.py<br/>Omron Sysmac export"]
    SVG & PLC & XREF & DIFF & LINT & SYS --> DOS["html_dossier.py<br/>ISA-101 HTML dossier"]
    DOS --> UI["web_ui.py (open-zap ui)<br/>& scripts/build_pages.py (Pyodide)"]
```

## Module Breakdown (`src/open_zap/`)

| Module | Responsibility |
| --- | --- |
| `extractor.py` | Opens `.zap*`, `.zip` (including nested `.zap*` bundles), unzipped TIA Portal project folders, direct `System/PEData.plf` paths, and standalone `RtData.plf` HMI runtime backups (`hmi_only=True`). Recovers UTF-8 / `\x00`-padded XML blobs, parses `<FlgNet>` networks with `(RID, UID, NID)` operand and `<Wire>` topology resolution (including TIA V13 SP1 binary Ident fallback parsing via `parse_v13_binary_idents()`, `OpenCon` handling for empty `<ORef/>` placeholders, and accurate dangling `<OCon>` `Ref#` accounting), extracts `<SCLSource>` blocks, and builds structured WinCC HMI inventories (`ScreenView!` variant-A/B custom screens with author-header validation, typed `<Class>!` widgets with pixel-exact `PEData.plf`/`RtData.plf` bounds, deterministic per-screen `screen_layouts` via compiled `RtData.plf` `SCREEN`/`VIEW_*` tables with exact panel dimensions and `PEData.plf` `05 10 cb 00` parent-screen handles, `TextFieldText` + `FormattedText01` button captions, popup counts, `RtData.plf` `GeneratorHmiTag` tags, and HMI ↔ PLC `plc_tag_links`). |
| `hmi_svg.py` | Clean-room ISA-101 SVG wireframe renderer (`render_hmi_screen_wireframes()` & `render_hmi_wireframe_svg()`) drawing per-screen positioned HMI widgets (`Button`, `Circle`/`Ellipse`, `TextField`/`IOField`/`SymbolicIOField`, fallback classes) with real panel `viewBox` dimensions when known, `<title>` tooltips, and theme-adaptive CSS custom properties. |
| `simaticml.py` | Zero-dependency SimaticML / TIA Openness / VCI `.xml` loader supporting `SW.Blocks.OB`/`FB`/`FC`/`GlobalDB`/`InstanceDB`, `<FlgNet>`, `<StructuredText>`, and `<Graph>` exports. |
| `scl.py` | Parses and summarizes Structured Control Language (SCL) source blocks extracted from `<SCLSource>` or `<StructuredText>`. |
| `graph.py` | Clean-room TIA Portal GRAPH (SFC) parser and ISA-101 SVG/Markdown renderer. Handles both offline `PEData.plf` `<GraphStructure>` XML blobs (BOM + `\x00`-padded) and SimaticML `<Graph>` XML exports, linking `G7_StepPlus` steps/actions and `TrCoil` (`---( # )---`) transition networks. |
| `svg_renderer.py` | Renders IEC 61131-3 schematic ladder SVGs (`svg/network_XX.svg`, `svg/ladder_all.svg`), rail-free FBD SVGs (`svg/fbd/fbd_XX.svg`), and `TrCoil` transition rung SVGs (`svg/graph_transitions/transition_XX.svg`). Supports `force_mode` (`"lad"` / `"fbd"`) on `render_network_svg()` for cross-rendering. |
| `plcopen.py` | Exports extracted logic to PLCopen TC6 XML 2.01 (IEC 61131-10) covering `<LD>`, `<FBD>`, `<ST>`, and `<SFC>` representations. |
| `xref.py` | Builds tag cross-reference tables (reads/writes across LAD, SCL, and GRAPH SFC) in Markdown and JSON. |
| `diff.py` | Computes semantic diffs between two extracted projects or dossiers. |
| `linter.py` | Runs static PLC analysis rules (`OZ001`–`OZ008`) with Markdown, JSON, and SARIF 2.1.0 output. |
| `sysmac_migration.py` | Generates Omron Sysmac Studio migration artifacts (ST/CSV/ladder guides) and exposes `render_network_st()` for single-network IEC 61131-3 ST translation covering LAD/FBD math (`Add`/`Sub`/`Mul`/`Div`/`Mod`), `PBox`/`NBox`, `Convert`, `LIMIT`, `ResetIECTimerCoil`, inline `Not`, and FBD timer/counter/`Call` blocks. |
| `html_dossier.py` | Builds the standalone, offline, ISA-101 interactive HTML dossier with embedded SVGs, global `Default | All LAD | All FBD | All ST` toolbar switcher, per-network `LAD | FBD | ST` view switchers (dynamic Copy/Download), search, Ladder, FBD, SCL, GRAPH SFC, xref, lint views, Hardware/HMI tab with interactive **HMI Screen Wireframe Preview** and multi-screen selector tabs (per-screen Copy/Download `<screen>_wireframe.svg`), theme persistence (`open_zap_theme`), and a bilingual EN/ES Siemens/OMRON/PLCopen disclaimer footer (hidden via `.in-iframe footer` when embedded inside Pages). |
| `web_ui.py` | Zero-dependency localhost HTTP inspector server (`open-zap ui`). |
| `cli.py` / `__main__.py` | CLI entrypoint for inspection, extraction, linting, diffing, cross-referencing, PLCopen/Sysmac export, HTML dossier generation, and `open-zap ui`. |

## Offline `PEData.plf` & SimaticML Recovery

- **`PEData.plf` XML extraction (`extractor.py`):** Scans binary blobs in `System/PEData.plf` (using backwards LEB128 varint length matching and zlib decompression where applicable) to recover embedded UTF-8 XML payloads that may carry leading BOMs and trailing `\x00` padding.
- **`<FlgNet>` topology resolution:** Resolves operand names and references via `(RID, UID, NID)` attributes inside `<Parts>` and `<Access>` (falling back to `parse_v13_binary_idents()` when TIA V13 SP1 archives omit `<IdentXmlPart>` XML), emits `OpenCon` for empty `<ORef/>` placeholders while counting genuinely dangling `<OCon>` references in `total_refs`, and preserves exact `<Wire>` connections across power rails, contacts, coils, and multi-pin function blocks.
- **`<SCLSource>` decoding:** Unescapes TIA XML sequences (e.g., `_x000D_`, `_x000A_`, `_xXXXX_`) to restore clean Structured Control Language text.
- **GRAPH SFC & `TrCoil` linking (`graph.py`):** Parses `<GraphStructure>` XML blobs, resolves `G7_StepPlus` step/transition metadata from `IdentXmlPart`, and links `<FlgNet RefId="...">` transition rungs containing `TrCoil` (`---( # )---`) coils back to their owning transitions.

## SVG Separation & PLCopen Export

To keep ladder, sequence, and transition views cleanly separated:

- **Pure LAD networks:** `svg/network_XX.svg` (individual rungs) and `svg/ladder_all.svg` (combined ladder overview).
- **FBD / `FBD_CLASSIC` diagrams:** `svg/fbd/fbd_XX.svg` (rail-free IEC 61131-3 gate/coil networks with inversion bubbles and topological routing).
- **GRAPH SFC diagrams:** `svg/graph/graph_*.svg` (per-sequence SFC) and `svg/graph/graph_all.svg` (combined SFC sheet).
- **GRAPH `TrCoil` transition rungs:** `svg/graph_transitions/transition_XX.svg`.
- **PLCopen TC6 XML 2.01 (`plcopen.py`):** Emits standards-aligned `tc6_0201` XML containing `<LD>` networks, `<FBD>` diagrams, `<ST>` bodies for SCL, and `<SFC>` structures for GRAPH sequences.

## Styling & Runtime Constraints

- **Visual separation:** Individual ladder and transition SVGs follow crisp **IEC 61131-3 schematic styling**, while the interactive HTML dossier shell and GRAPH overview follow **ISA-101** industrial visual conventions (neutral surfaces, clear status hierarchy, and high legibility).
- **Zero runtime dependencies:** `src/open_zap/` uses only the Python 3.10+ standard library (CI-verified on Python 3.11+; avoid PEP 701 f-string backslashes for Python 3.11 compatibility).
- **100% client-side Pyodide WASM (`scripts/build_pages.py`):** Packages `src/open_zap/` into a content-hashed archive (`open_zap.zip?v=<sha256>`) alongside pre-built clean-room LAD, SCL, and GRAPH SFC demos. Uploaded `.zap*`, `.zip`, and `.xml` files are parsed strictly in browser memory and never leave the user's device.
