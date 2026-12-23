# TIA Portal Inspection & Export Tools

Two complementary, read-only tools for inspecting Siemens TIA Portal projects.

## 1. Offline Extractor (No TIA Portal Installed)

- **Files:** `tia_offline_extract.py`, `run_offline_extract.bat`
- **Requirements:** Python 3.10+ (standard library only, zero external packages). Works on Windows, Linux, and macOS.
- **Supported Inputs:** `.zap15`–`.zap21` archives, `.zip` project archives, nested `.zip`-of-`.zap*` bundles, unzipped TIA project folders, `System/PEData.plf`, and **SimaticML / TIA Openness / VCI `.xml` files or folders** (both LAD `<FlgNet>` and SCL `<StructuredText>`).
- **What It Extracts:**
  - **100% Offline LAD (`<FlgNet>`) and SCL (`<SCLSource>`) Extraction:**
    - Full LAD `<FlgNet>` networks with exact `(RID, UID, NID)` operand, DB/UDT path, literal, and `MC_*`/FB/FC call resolution (**TIA V14–V21**).
    - Full SCL `<SCLSource>` XML token-tree reconstruction into verbatim Structured Control Language (`scl/block_XX.scl`), including comments, indentation, operators, keywords, symbols, and FB/FC call sites (**TIA V14–V21**).
  - Full `<Wire>` topology preservation (Powerrail links, Part-to-Part `PCon -> PCon` links, negated contacts/pins, and `OCon -> PCon` operand bindings).
  - Optional **PLCopen TC6 XML 2.01 (IEC 61131-10)** export (`plcopen.xml`) via `--plcopen` (`xmlns="http://www.plcopen.org/xml/tc6_0201"`).
  - Optional **SVG Ladder renderer** (`svg/network_01.svg`, ..., plus combined `svg/ladder_all.svg`) via `--svg` (`--svg-theme light|dark`).
  - Hardware MLFB order numbers (CPU, SINAMICS drives, motors, ET 200SP modules, HMI panels — **TIA V10.5–V21**).
  - Technology Object inventory (`PositioningAxis`, `PID_Compact`, `High_Speed_Counter`, etc.).
  - WinCC HMI screen & widget inventory and watch-table tag addresses.
- **Install (editable / CLI):**
  ```bash
  pip install -e .
  ```
- **Usage:**
  - Windows: drop archives next to `run_offline_extract.bat` and double-click (or drag-and-drop files onto it).
  - CLI (`open-zap` or `python -m open_zap` or `python tia_offline_extract.py`):
    - `open-zap project.zap18 --out ./offline_exports --plcopen --svg`
    - `python -m open_zap project.zap18 --out ./offline_exports --plcopen --svg --svg-theme dark`
    - `python tia_offline_extract.py project.zap18 --out ./offline_exports`
  - Flags:
    - `--plcopen`: write `plcopen.xml` (IEC 61131-10 / PLCopen TC6 XML 2.01) inside each project's output folder.
    - `--svg`: write `svg/network_XX.svg` and combined `svg/ladder_all.svg` inside each project's output folder.
    - `--svg-theme {light,dark}`: select light (default) or dark SVG palette.
    - `--lint`: run static PLC lint rules (`OZ001`–`OZ005`) and write `lint_report.txt`.
    - `--xref`: build a Read/Write tag cross-reference and write `xref.md` and `xref.json`.
    - `--html`: generate a self-contained ISA-101 interactive HTML dossier (`dossier.html`) with inline SVG ladder diagrams, cross-highlighting, xref, lint, hardware/TOs, Sysmac migration, and PLCopen XML.
    - `--sysmac`: generate a Sysmac Studio (Omron NJ/NX) migration pack (`sysmac/sysmac_program.st`, `local_variables.csv`, `global_variables.csv`, `sysmac_ladder_guide.md`, `migration_checklist.md`).
    - `--json`: print JSON summary to stdout.
    - `--no-write`: inspect only without writing output files.
  - Semantic Diff, Static Linter, Tag Cross-Reference, Browser UI, & Sysmac Migration:
    - `open-zap diff <old_archive> <new_archive> [--json] [--output diff.md] [--exit-code]`
    - `open-zap lint <archive> [--json] [--strict]`
    - `open-zap xref <archive> [--symbol <query>] [--json] [--output xref.md]`
    - `open-zap ui [archive] [--port <port>] [--no-browser]`
    - `open-zap sysmac <archive> [--output ./sysmac_migration]`

### Static PLC Lint Rules (`OZ001`–`OZ005`)

| Rule | Severity | Description |
| --- | --- | --- |
| `OZ001` | `ERROR` | Duplicate standard `Coil` writing to the same tag in 2+ locations (`SCoil`/`RCoil` pairs allowed). |
| `OZ002` | `WARNING` | Set/Reset imbalance (`SCoil` without `RCoil`, or `RCoil` without `SCoil` for a tag). |
| `OZ003` | `WARNING` | Unguarded motion command (`MC_MOVE*`, `MC_HOME`) with missing or constant `TRUE`/`1` `Execute`. |
| `OZ004` | `WARNING` | Duplicate FB instance DB name reused across 2+ FB call sites. |
| `OZ005` | `INFO` | Unresolved symbol reference (`Ref#...`) remaining in any contact, coil, or pin operand. |
- **Curated Examples:**
  - [`examples/1_servo/`](examples/1_servo/) — [`ladder_all.svg`](examples/1_servo/ladder_all.svg), [`plcopen.xml`](examples/1_servo/plcopen.xml), [`report.md`](examples/1_servo/report.md)
  - [`examples/3_servos/`](examples/3_servos/) — [`ladder_all.svg`](examples/3_servos/ladder_all.svg), [`plcopen.xml`](examples/3_servos/plcopen.xml), [`report.md`](examples/3_servos/report.md)

## 2. Online TIA Portal V18 Openness USB Exporter (Full SimaticML)

- **Files:** `tia_v18_inspect_export.ps1`, `run_tia_export.bat`
- **Requirements:** Windows PC with TIA Portal V18 + TIA Portal Openness V18 installed, Windows PowerShell 5.1 (`powershell.exe`), and the current user in Windows group `Siemens TIA Openness`.
- **Use When You Need:** Complete SimaticML XML for SCL source blocks, full Technology Object parameter values, and WinCC Comfort/Advanced HMI screen events & animations.
- **Usage:**
  - Drop `.zap18` archives or unarchived TIA V18 project folders (`<folder>\*.ap18`) onto the USB drive next to `run_tia_export.bat` and double-click.
  - Approve the TIA Portal Openness firewall prompt if shown.
  - Outputs appear under `exports\<project>\` with `summary.txt`, `export.log`, PLC XMLs (`blocks/`, `tags/`, `udts/`, `tech_objects/`), and WinCC HMI XMLs (`screens/`, `hmi_tags/`, `connections/`, `vb_scripts/`, `text_lists/`).
  - Never saves or modifies source projects, and never downloads to a PLC or HMI.
