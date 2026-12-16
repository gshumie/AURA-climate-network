"""Phase 5 CLI: Autonomous Remediation Routing & Carbon/Biodiversity Resilience Ledger."""

from __future__ import annotations

from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer

from aura.api.state import AuraRuntimeEngine
from aura.remediation.resilience import export_resilience_report

app = typer.Typer(help="AURA Phase 5: Autonomous Remediation & Resilience CLI")
console = Console()


@app.command()
def main(
    config: Path = typer.Option(
        Path("config/default_network.yaml"),
        "--config",
        "-c",
        help="Path to AURA network YAML configuration.",
    ),
    window: float = typer.Option(10.0, "--window", "-w", help="Window duration in seconds."),
    output_dir: Path = typer.Option(
        Path("data/phase5"),
        "--output-dir",
        "-o",
        help="Directory for Phase 5 JSON and Markdown resilience reports.",
    ),
) -> None:
    """Run an end-to-end remediation dispatch, actuator simulation, and resilience report."""
    engine = AuraRuntimeEngine.from_config_path(str(config), window_seconds=window)

    # Advance to late-stage stress window and dispatch remediation
    if engine.total_steps > 1:
        engine.step(steps=engine.total_steps - 1, loop=False)

    plan = engine.dispatch_remediation()
    # Advance 2 ticks to transition actuators DISPATCHED -> ACTIVE
    engine.step(steps=1, loop=False)
    report = engine.get_latest_report()
    json_path, md_path = export_resilience_report(report, output_dir=output_dir)

    m = report.resilience_metrics
    console.print(
        Panel.fit(
            f"[bold cyan]AURA Phase 5: Autonomous Remediation & Resilience Ledger[/bold cyan]\n"
            f"Network: [white]{report.network_name}[/white] | Report: [green]{report.report_id}[/green]\n"
            f"Biodiversity Resilience Index: [bold emerald]{m.biodiversity_resilience_index:.2%}[/bold emerald] | "
            f"Avoided Carbon Loss: [bold]{m.estimated_avoided_carbon_loss_kg_co2e:.1f} kg CO2e[/bold] "
            f"({m.estimated_avoided_carbon_loss_tco2e:.3f} tCO2e) | ROI: {m.intervention_roi_kg_co2e_per_usd:.2f} kg/USD",
            border_style="cyan",
        )
    )

    table = Table(title="Autonomous Remediation Dispatch Route", show_lines=True)
    table.add_column("Node ID", style="bold cyan")
    table.add_column("Stress", style="bold")
    table.add_column("Protocol")
    table.add_column("Status", style="bold")
    table.add_column("Priority", justify="right")
    table.add_column("Cost", justify="right")
    table.add_column("Lead Time", justify="right")

    for act in report.dispatch_plan.actions:
        table.add_row(
            act.node_id,
            act.stress_kind.value.upper(),
            act.protocol.value,
            act.status.value.upper(),
            f"{act.priority_score:.2f}",
            f"${act.estimated_cost_usd:.0f}",
            f"{act.containment_lead_time_min:.0f}m",
        )
    console.print(table)
    console.print(f"Exported reports → [underline]{json_path}[/underline] & [underline]{md_path}[/underline]")


if __name__ == "__main__":
    app()
