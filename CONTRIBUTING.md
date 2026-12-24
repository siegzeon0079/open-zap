# Contributing to open-zap

Thank you for contributing to `open-zap`! This project is an independent, clean-room, zero-dependency Python 3.10+ (CI-verified on Python 3.11+) toolkit.

## Local Development Setup

```bash
git clone https://github.com/siegzeon0079/open-zap.git
cd open-zap
pip install -e ".[dev]"
```

## Verification Checks

Before opening a pull request, run:

```bash
# Run the test suite
python -m pytest

# Verify Python 3.11+ syntax compatibility (do not use PEP 701 backslashes inside f-string expressions)
python -m compileall -q src scripts tests

# Build the static GitHub Pages Pyodide bundle (optional, remove _site/ afterwards)
python scripts/build_pages.py --out _site
```

Runtime code under `src/open_zap/` must remain **zero-dependency** (Python 3.10+ standard library only, compatible with Python 3.11+ CI and Pyodide WebAssembly). Avoid PEP 701 f-string syntax features (e.g., backslashes inside `{...}` expressions) so Python 3.11 parses all modules cleanly.

## Clean-Room & Privacy Rules

Every contribution **must** follow these rules:

1. **Never commit proprietary or vendor data:** Do not commit `.zap*`, `.ap*`, `PEData.plf`, `Samples/`, `tia_offline_exports/`, `_site/`, Siemens DLLs, or customer-identifying strings.
2. **No hardcoded local paths:** Keep tests, scripts, and documentation free of absolute user/machine paths.
3. **Synthetic fixtures only:** Use minimal synthetic SimaticML XML or JSON fixtures when adding tests for `<FlgNet>`, `<SCLSource>`, `<GraphStructure>`, PLCopen export, or linter rules.
4. **No proprietary vendor code:** Document and implement behaviors from clean-room observation and public standards (IEC 61131-3, PLCopen TC6, ISA-101, SARIF 2.1.0) only.

## Keeping Documentation in Sync

When adding features, CLI flags, linter rules (`OZ001`–`OZ008`+), or changing export outputs:

- Update both `README.md` (English) and `README.es.md` (Spanish).
- Add an entry to `CHANGELOG.md`.
- Update `docs/ARCHITECTURE.md` if module boundaries, SVG output layout, or XML recovery logic change.

## Pull Request Checklist

- [ ] `python -m pytest` passes.
- [ ] Python 3.11 compatible (no PEP 701 f-string backslashes).
- [ ] Zero new runtime dependencies added to `src/open_zap/`.
- [ ] No proprietary TIA Portal archives, `Samples/`, `tia_offline_exports/`, `_site/`, or Siemens DLLs included.
- [ ] `README.md`, `README.es.md`, and `CHANGELOG.md` updated when user-facing behavior changes.
