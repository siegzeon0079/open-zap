"""CLI --version parity tests for open-zap."""

from __future__ import annotations

import open_zap
from open_zap import cli


def test_cli_version_flag(capsys) -> None:
    for flag in ("--version", "-V"):
        code = cli.main([flag])
        captured = capsys.readouterr()
        assert code == 0
        assert captured.out.strip() == f"open-zap {open_zap.__version__}"
