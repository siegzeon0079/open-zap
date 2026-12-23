# TIA Portal Inspection & Export Tools

Two complementary, read-only tools for inspecting Siemens TIA Portal projects.

## 1. Offline Extractor (No TIA Portal Installed)

- **Files:** `tia_offline_extract.py`, `run_offline_extract.bat`
- **Requirements:** Python 3.10+ (standard library only, zero external packages). Works on Windows, Linux, and macOS.
- **Supported Inputs:** `.zap15`–`.zap21` archives, `.zip` project archives, nested `.zip`-of-`.zap*` bundles, unzipped TIA project folders, or `System/PEData.plf`.
- **What It Extracts:**
  - Full LAD `<FlgNet>` networks with exact `(RID, UID, NID)` operand, DB/UDT path, literal, and `MC_*`/FB/FC call resolution (**TIA V14–V21**).
  - Hardware MLFB order numbers (CPU, SINAMICS drives, motors, ET 200SP modules, HMI panels — **TIA V10.5–V21**).
  - Technology Object inventory (`PositioningAxis`, `PID_Compact`, `High_Speed_Counter`, etc.).
  - WinCC HMI screen & widget inventory and watch-table tag addresses.
- **Usage:**
  - Windows: drop archives next to `run_offline_extract.bat` and double-click (or drag-and-drop files onto it).
  - CLI: `python tia_offline_extract.py project.zap18 --out ./offline_exports` (add `--json` for stdout JSON or `--no-write` for inspect-only).

## 2. Online TIA Portal V18 Openness USB Exporter (Full SimaticML)

- **Files:** `tia_v18_inspect_export.ps1`, `run_tia_export.bat`
- **Requirements:** Windows PC with TIA Portal V18 + TIA Portal Openness V18 installed, Windows PowerShell 5.1 (`powershell.exe`), and the current user in Windows group `Siemens TIA Openness`.
- **Use When You Need:** Complete SimaticML XML for SCL source blocks, full Technology Object parameter values, and WinCC Comfort/Advanced HMI screen events & animations.
- **Usage:**
  - Drop `.zap18` archives or unarchived TIA V18 project folders (`<folder>\*.ap18`) onto the USB drive next to `run_tia_export.bat` and double-click.
  - Approve the TIA Portal Openness firewall prompt if shown.
  - Outputs appear under `exports\<project>\` with `summary.txt`, `export.log`, PLC XMLs (`blocks/`, `tags/`, `udts/`, `tech_objects/`), and WinCC HMI XMLs (`screens/`, `hmi_tags/`, `connections/`, `vb_scripts/`, `text_lists/`).
  - Never saves or modifies source projects, and never downloads to a PLC or HMI.
