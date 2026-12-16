"""End-to-end smoke test for the Phase 1 CLI runner."""

from __future__ import annotations

from pathlib import Path
from typer.testing import CliRunner

from aura.cli.run_phase1 import app


def test_cli_phase1_smoke(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "--config",
            "config/default_network.yaml",
            "--duration",
            "30",
            "--window",
            "10",
            "--no-plot",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "bio_samples.csv").exists()
    assert (tmp_path / "fused_telemetry.jsonl").exists()
