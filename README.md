# open-zap

> **Early Development (0.x):** This project is in early development; interfaces and behavior may change between releases.

**English** | [Español](README.es.md) · [Changelog](CHANGELOG.md)

[![CI](https://github.com/siegzeon0079/open-zap/actions/workflows/ci.yml/badge.svg)](https://github.com/siegzeon0079/open-zap/actions/workflows/ci.yml)
[![Pages](https://github.com/siegzeon0079/open-zap/actions/workflows/pages.yml/badge.svg)](https://github.com/siegzeon0079/open-zap/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python >=3.11](https://img.shields.io/badge/Python-%3E%3D3.11-blue.svg)](pyproject.toml)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-2563EB.svg)](pyproject.toml)
[![Live Web App](https://img.shields.io/badge/Live%20Web%20App-Pyodide%20WASM-2563EB.svg)](https://siegzeon0079.github.io/open-zap/)

Zero-dependency, offline Siemens TIA Portal & SimaticML project inspector, LAD/SCL/FBD/GRAPH SFC extractor, PLCopen TC6 XML 2.01 exporter, IEC SVG ladder renderer, static PLC linter (`OZ001`–`OZ008` + SARIF 2.1.0), tag cross-reference engine, semantic diff tool, Omron Sysmac Studio migration generator, and ISA-101 interactive HTML dossier.

> **Live Browser Demo (Zero Uploads):** Try **`open-zap`** instantly at **[https://siegzeon0079.github.io/open-zap/](https://siegzeon0079.github.io/open-zap/)** via the unified `v0.10.0` outer GitHub Pages shell (`Demos` dropdown, centered drop zone, reset-on-change `Export` dropdown) with **5 built-in clean-room synthetic instant demos** (**`Servo (LAD)`**, **`Conveyor (SCL/LAD)`**, **`GRAPH (SFC)`**, **`Packaging Cell (HMI + HW)`**, and **`Process PID (SCL + FB)`**) plus a 100% client-side WebAssembly (Pyodide) inspector. Your `.zap*`, `.zip`, and `.xml` files **never leave your device**.

---

## Screenshots & Visual Preview

| ISA-101 LAD Dossier (`servo_station.html`) | Mixed LAD + SCL Dossier (`conveyor_scl_lad.html`) |
| --- | --- |
| ![ISA-101 LAD Dossier](docs/assets/isa101_web_ui.png) | ![ISA-101 Mixed LAD and SCL Dossier](docs/assets/isa101_scl_dossier.png) |

**ISA-101 TIA Portal GRAPH SFC Dossier (`graph_sfc_demo.html`):**

![ISA-101 GRAPH SFC Dossier](docs/assets/isa101_graph_sfc.png)

**Standalone IEC SVG Ladder Rendering (`examples/3_servos/ladder_all.svg`):**

![3-Servo Ladder SVG Example](examples/3_servos/ladder_all.svg)

---

## Supported Formats & Scope

- **Inputs:**
  - `.zap15`–`.zap21` TIA Portal archives
  - `.zip` project archives and nested `.zip`-of-`.zap*` bundles
  - Unzipped TIA Portal project folders (containing `*.ap*` and `System/PEData.plf`)
  - Direct `System/PEData.plf` files and standalone HMI runtime backups (`RtData.plf` / `RtData.idx` without `PEData.plf`)
  - **SimaticML / TIA Openness / VCI `.xml`** files and folders (both LAD `<FlgNet>` and SCL `<StructuredText>`)
- **Scope:**
  - Strictly **Siemens TIA Portal** (LAD `<FlgNet>`, FBD `<FlgNet Lang="FBD_CLASSIC">`, SCL `<SCLSource>`, and GRAPH SFC logic: verified offline across **V13 SP1–V21**; hardware MLFB order numbers: **V10.5–V21**).
  - TIA STL, Safety (`F_LAD` / `F_FBD`), Cause & Effect Matrix (`CEM`), and legacy S7-200 STEP 7-Micro/WIN `.mwp` files are **out of scope** (planned only if verified sample fixtures are added).

---

## Features

- **100% Offline LAD (`<FlgNet>`) & SCL (`<SCLSource>`) Extraction:** Reconstructs LAD networks with full `<Wire>` topology and `(RID, UID, NID)` operand resolution — including **TIA V13 SP1 `PEData.plf` binary Ident fallback resolution** for `<LRef>`/`<CRef>` block calls and accurate `OpenCon` vs. dangling `<OCon>` `Ref#` accounting — plus verbatim SCL source blocks (`scl/block_XX.scl`) with comments, indentation, operators, keywords, symbols, and call sites.
- **SimaticML / VCI XML Ingestion:** Load single `.xml` block exports or entire directories of TIA Openness / VCI exports through the exact same pipeline.
- **Native IEC SVG Ladder, FBD & GRAPH Renderer (`--svg`):** Crisp light and dark palettes with cleanly separated outputs: pure LAD (`svg/network_XX.svg` + `svg/ladder_all.svg`), native IEC 61131-3 FBD (`svg/fbd/fbd_XX.svg`), GRAPH SFC (`svg/graph/graph_<slug>.svg` + `svg/graph/graph_all.svg`) with `<GraphStructure>` root metadata (`Version`, `AddInfoNetId`), companion `<AddInfos>` XML parsing, and `IdentXmlPart` source hints, and `TrCoil` (`---( # )---`) transition rungs (`svg/graph_transitions/transition_XX.svg`).
- **PLCopen TC6 XML 2.01 Export (`--plcopen`):** IEC 61131-10 export (`plcopen.xml`) including `<LD>` (LAD), `<FBD>` (FBD), `<ST>` (SCL), and `<SFC>` (GRAPH) POUs.
- **Tag Cross-Reference (`xref` / `--xref`):** Unified Read/Write tracking across LAD networks (contacts, coils, `Move`, `SEL`, FB/FC pins) and SCL blocks (assignments, `FOR` loops, FB/FC calls, expressions); classifies `internal`, `write_only` (outputs / dead coils), and `read_only` (inputs / HMI / DB).
- **Semantic Diff (`open-zap diff`):** Compares hardware MLFBs, Technology Objects, HMI screens, LAD networks (negation flips, pin changes, instance changes), and SCL blocks (unified diff).
- **Static PLC Linter (`open-zap lint` / `--lint`):** Detects `OZ001`–`OZ008` across both LAD and SCL with text, JSON, and **SARIF 2.1.0** output for GitHub Code Scanning.
- **Omron Sysmac Studio Migration Pack (`open-zap sysmac` / `--sysmac`):** Generates `sysmac_program.st`, `local_variables.csv`, `global_variables.csv`, `sysmac_ladder_guide.md`, and `migration_checklist.md` — including native IEC ST translation for LAD/FBD math (`Add`/`Sub`/`Mul`/`Div`/`Mod`), `PBox`/`NBox` edge boxes, `Convert`, `LIMIT`, `ResetIECTimerCoil`, inline `Not`, and FBD timer/counter/`Call` blocks.
- **TIA Portal DB Inventory & Start Values:** Inventories offline DB objects from `<AufDBBlock>`/`<DepDBBlock>` records in `<IdentXmlPart>` and decodes `<Root>` interface `<Member>` declarations with `<Values><V p="..." v="..."/></Values>` start values, including nested structs, array paths, `StdO`/`Offsets`, `Remanence`, `Accessibility`, and `RID` type mapping. Online snapshots/actual values are not stored offline in `PEData.plf`. The HTML dossier and Markdown report include **Data Blocks & Start Values** sections; Sysmac bundles can include optional `db_values.csv`.
- **ISA-101.01 Interactive HTML Dossier (`--html`) & Localhost Browser UI (`open-zap ui`):** Self-contained bilingual (`EN`/`ES`) single-file HTML viewer (zero external URLs) with Light/Dark palettes, Classic/Compact layouts, standardized Section 3e data tables & Dark-mode inline badges, IEC 61131-3:2013 (Ed. 3) schematic geometry (sharp `rx="0"` logic boxes & SFC steps, uppercase `EN`/`ENO`, attached Table 42 action blocks), global **`Default | All LAD | All FBD | All ST`** toolbar switcher, per-network **`LAD | FBD | ST`** view switchers with single-action **`Copy PNG`** (`2×` HiDPI) + **`export.zip`** full SVG bundles, SCL Blocks, GRAPH SFC, Cross-Reference, Lint, **Hardware & TOs** (Section 3g / IEC 62714 AutomationML hierarchy + MLFB badges + `hardware.csv` export), **Sysmac Migration** (`#2563EB` active switcher & `Download`), and **PLCopen XML** (`TC6 XML (tc6_0201)` badge & `Download`) tabs, plus a `127.0.0.1` drag-and-drop web shell with 2-file Semantic Diff and CLI `--version` / `-V` parity.
- **Hardware, Technology Objects & HMI Inventory:** Extracts MLFB order numbers, metadata-only multi-CPU `devices[]` station inventory (rendered in the **Detected CPU Stations** table in the Hardware tab), TO types/instances (`PositioningAxis`, `PID_Compact`, etc.), watch-table tag addresses, and structured WinCC HMI data — custom/non-English `ScreenView!` screen names (including variant-B `after[32:]`), popup screen counts, typed widget classes (`Button`, `TextField`, `IOField`, etc.) with pixel-exact `left`/`top`/`width`/`height` geometry (`PEData.plf` + `RtData.plf`), deterministic per-screen `screen_layouts` (compiled `RtData.plf` `SCREEN`/`VIEW_*` relational tables with exact panel dimensions + `PEData.plf` `05 10 cb 00` parent-screen handles), 1-to-1 `TextFieldText` / `FormattedText01` widget captions joined to `PEData.plf` widget OIDs, multi-page `RtData.plf` `\x05Start` text streams, `RtData.plf` `GeneratorHmiTag` tags, HMI ↔ PLC tag cross-referencing (`plc_tag_links`), and an **interactive multi-screen ISA-101 SVG HMI screen wireframe preview** (`render_hmi_screen_wireframes()`) with captions on widgets and `<title>` tooltips inside the HTML dossier. Markdown and HTML dossier outputs include the corresponding widget `Caption` text.

---

## Quickstart & Installation

Requires **Python 3.11+** (standard library only — zero external runtime dependencies). Works on Windows, Linux, and macOS.

```bash
# Editable install (exposes `open-zap` CLI)
pip install -e .

# Or run directly without installing
python -m open_zap --help
```

### Common CLI Commands

```bash
# Print version and exit
python3 -m open_zap --version

# Full offline extraction with PLCopen XML, SVG, HTML dossier, XRef, Lint, and Sysmac pack
open-zap project.zap18 --out ./offline_exports --plcopen --svg --html --xref --lint --sysmac

# SimaticML / TIA Openness / VCI XML file or folder
open-zap ./openness_export_dir --out ./offline_exports --svg --html --xref

# TIA Portal GRAPH (SFC) reconstruction (Markdown, JSON, or ISA-101 SVG)
open-zap graph project.zap18 --format svg -o sequence.svg

# Tag Cross-Reference (Markdown, filtered, or JSON)
open-zap xref project.zap18 --symbol Axis --output xref.md
open-zap xref project.zap18 --json

# Semantic Diff between two revisions (exit code 1 on changes)
open-zap diff v1.zap18 v2.zap18 --output diff.md --exit-code

# Static PLC Lint (text, JSON, or SARIF 2.1.0)
open-zap lint project.zap18 --strict
open-zap lint project.zap18 --format sarif -o open-zap.sarif

# Sysmac Studio (Omron NJ/NX) migration pack
open-zap sysmac project.zap18 --output ./sysmac_migration

# Localhost ISA-101 drag-and-drop browser UI
open-zap ui project.zap18 --port 8765
```

### Static PLC Lint Rules (`OZ001`–`OZ008`)

| Rule | Severity | Description |
| --- | --- | --- |
| `OZ001` | `ERROR` | Duplicate standard `Coil` writing to the same tag in 2+ locations (`SCoil`/`RCoil` pairs allowed). |
| `OZ002` | `WARNING` | Set/Reset imbalance (`SCoil` without `RCoil`, or `RCoil` without `SCoil` for a tag). |
| `OZ003` | `WARNING` | Unguarded motion command (`MC_MOVE*`, `MC_HOME`) with missing or constant `TRUE`/`1` `Execute`. |
| `OZ004` | `WARNING` | Duplicate FB instance DB name reused across 2+ FB call sites. |
| `OZ005` | `INFO` | Unresolved symbol reference (`Ref#...`) remaining in any contact, coil, or pin operand. |
| `OZ006` | `WARNING` | SCL `CASE ... OF` statement missing an `ELSE` branch. |
| `OZ007` | `WARNING` | SCL unbounded loop (`WHILE TRUE DO` / `REPEAT ... UNTIL FALSE`) without `EXIT` or `RETURN`. |
| `OZ008` | `INFO` | Empty SCL `IF` / `ELSIF` / `ELSE` branch containing only whitespace or comments. |

### GitHub Actions Code Scanning (SARIF 2.1.0)

```yaml
- name: Run open-zap PLC linter
  run: open-zap lint path/to/project.zap18 --format sarif -o open-zap.sarif
  continue-on-error: true

- name: Upload SARIF to GitHub Code Scanning
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: open-zap.sarif
```

---

## Curated Examples

- [`examples/1_servo/`](examples/1_servo/) — [`ladder_all.svg`](examples/1_servo/ladder_all.svg), [`plcopen.xml`](examples/1_servo/plcopen.xml), [`report.md`](examples/1_servo/report.md)
- [`examples/3_servos/`](examples/3_servos/) — [`ladder_all.svg`](examples/3_servos/ladder_all.svg), [`plcopen.xml`](examples/3_servos/plcopen.xml), [`report.md`](examples/3_servos/report.md)

---

## Optional Online Windows TIA V18 Openness USB Exporter

For full SimaticML XML exports directly from an installed copy of TIA Portal V18 (read-only; never modifies or downloads to a PLC/HMI), this repository also includes [`tia_v18_inspect_export.ps1`](tia_v18_inspect_export.ps1) and [`run_tia_export.bat`](run_tia_export.bat).

- Requires Windows PowerShell 5.1, TIA Portal V18 + Openness V18, and membership in the `Siemens TIA Openness` Windows group.
- Drop `.zap18` archives or `<folder>\*.ap18` folders next to `run_tia_export.bat` and double-click.

---

## Disclaimers & Notices

### Trademark & Non-Affiliation Disclaimer

`open-zap` is an independent, clean-room open-source project and is **not affiliated with, endorsed by, or sponsored by Siemens AG, OMRON Corporation, or PLCopen**.

Siemens, SIMATIC, STEP 7, TIA Portal, and SINAMICS are trademarks of Siemens AG. OMRON and Sysmac Studio are trademarks of OMRON Corporation. PLCopen is a trademark of PLCopen.

### Engineering & Industrial Safety Disclaimer

`open-zap` is a read-only offline inspection, documentation, linting, and migration-assistance tool provided **"as is"** under the [MIT License](LICENSE). It is **not safety-rated**; any exported PLCopen XML, Omron Sysmac Studio ST/CSV/ladder migration guides, hardware parameters, or lint/cross-reference outputs **must be thoroughly reviewed, compiled, simulated, and safety-validated in official vendor engineering software** before downloading to or commissioning on live industrial machinery.

### Clean-Room & Privacy Notice

`open-zap` is MIT clean-room software with zero telemetry, zero external Python runtime dependencies, and no vendor binaries, DLLs, or proprietary archives committed. When using the GitHub Pages web app, all archive parsing runs 100% client-side in your browser via WebAssembly (Pyodide). Both the Pages shell and standalone HTML dossiers include a bilingual EN/ES Siemens/OMRON/PLCopen disclaimer footer (automatically deduplicated inside the Pages iframe).

### AI-Assisted Development

`open-zap` was designed, implemented, tested, and documented with the assistance of AI-assisted software engineering tools under human direction, review, and verification.

---

## Documentation & Contributing

- Parallel local sample corpus testing: `python scripts/test_samples.py` (with `-j`/`--workers`; `Samples/` is local-only and gitignored).

- **Prepared release:** `v0.12.2` (strict SemVer 2.0.0, pure Python 3.11+ stdlib).
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — pipeline architecture, `PEData.plf` / `<FlgNet>` recovery, GRAPH SFC + `TrCoil` linking, SVG layout, and Pyodide WASM deployment.
- [docs/ZAP_FORMAT.md](docs/ZAP_FORMAT.md) — clean-room `.zap*`/`.ap*`/SimaticML/`PEData.plf`/`RtData.plf` container, `limits.py`, `<FlgNet>`, and `<SCLSource>` reference.
- [docs/ZAP_PROGRAMMING_GUIDE.md](docs/ZAP_PROGRAMMING_GUIDE.md) — `LAD`/`FBD`/`SCL` rendering, `PLCopen TC6 XML 2.01`, `xref`, `OZ001`–`OZ008` lint (SARIF 2.1.0), and Sysmac migration.
- [CONTRIBUTING.md](CONTRIBUTING.md) — local setup, verification checks, Python 3.11 compatibility, and clean-room rules.
- [SECURITY.md](SECURITY.md) — offline threat model and private vulnerability reporting.

## Sibling Ecosystem

| Repository | Target Platform | Formats |
| :--- | :--- | :--- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | Siemens STEP 7 (Classic) | `.s7p`, `.zip` |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | **Siemens TIA Portal** | **`.zap*`, `.ap*`** |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley (Studio 5000, RSLogix 500, CCW, PanelView, PowerFlex) | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |
