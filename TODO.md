# TODO

## Wave 1 — `open-zap` `v0.6.3` (`Z6.6.1 -> Z6.6.2 -> Z6.7.1 -> Z6.7.2`)
- [x] **Z6.6.1** — Read-only ST audit across local `Samples/` scanning `render_network_st()` output for `TODO`, `Ref#`, `Inst#`, unmapped math/compare/convert blocks (`NORM_X`, `SCALE_X`, `TONR`, `S_ODT`, `ADD`/`SUB`/`MUL`/`DIV`/`MOVE`), and FBD-to-ST edge cases.
- [x] **Z6.6.2** — Update `src/open_zap/sysmac_migration.py` to cleanly translate the top real-world blocks found in `Z6.6.1` + add unit tests in `tests/test_sysmac_migration.py` + update `CHANGELOG.md`.
- [ ] **Z6.7.1** — Add a dossier toolbar segmented control (`Default | All LAD | All FBD | All ST`) in `src/open_zap/html_dossier.py` that switches all cards in the active tab (`tab-ladder` / `tab-fbd`) simultaneously while keeping per-card overrides working, plus bilingual EN/ES labels and tests in `tests/test_html_and_ui.py`.
- [ ] **Z6.7.2** — Sync `README.md`, `README.es.md`, `docs/ARCHITECTURE.md`, and `CHANGELOG.md` (`Z6.6`, `Z6.7`), verify `pytest` and `build_pages.py`, and cut annotated tag `v0.6.3`.
