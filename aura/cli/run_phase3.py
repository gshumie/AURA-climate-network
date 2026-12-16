"""Phase 3 CLI: Spatial Graph & Core FastAPI/WebSocket Server."""

from __future__ import annotations

from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer
import uvicorn

from aura.api.app import create_app

app = typer.Typer(help="AURA Phase 3: Spatial Graph & Core API Server CLI")
console = Console()


@app.command()
def main(
    config: Path = typer.Option(
        Path("config/default_network.yaml"),
        "--config",
        "-c",
        help="Path to AURA network YAML configuration.",
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host address."),
    port: int = typer.Option(8000, "--port", "-p", help="Bind port."),
    window: float = typer.Option(10.0, "--window", "-w", help="Telemetry window in seconds."),
    headless_verify: bool = typer.Option(
        False,
        "--headless-verify",
        help="Verify spatial graph & contagion analytics and exit without starting HTTP server.",
    ),
) -> None:
    """Launch the AURA Phase 3 FastAPI + WebSocket server or run headless graph verification."""
    api_app = create_app(config_path=config, window_seconds=window)
    engine = api_app.state.engine

    # Advance to late-stage window to inspect stress contagion in headless summary
    if headless_verify and engine.total_steps > 1:
        engine.step(steps=engine.total_steps - 1, loop=False)

    graph, contagion = engine.get_graph_snapshot()

    console.print(
        Panel.fit(
            f"[bold cyan]AURA Phase 3: Spatial Graph & Core API[/bold cyan]\n"
            f"Network: [white]{graph.network_name}[/white] | Biome: [green]{graph.biome}[/green]\n"
            f"Nodes: {len(graph.nodes)} | Edges: {len(graph.edges)} | "
            f"Resilience Index: [bold]{contagion.network_resilience_index:.2%}[/bold]\n"
            f"REST: http://{host}:{port}/docs | WS: ws://{host}:{port}/ws/telemetry",
            border_style="cyan",
        )
    )

    if headless_verify:
        table = Table(title="Spatial Graph & Mycorrhizal Contagion Summary", show_lines=True)
        table.add_column("Node ID", style="bold cyan")
        table.add_column("Hub/Mother", justify="center")
        table.add_column("Centrality", justify="right")
        table.add_column("Stress", style="bold")
        table.add_column("EWS", justify="right")
        table.add_column("Contagion Risk", justify="right")

        for nid in sorted(graph.nodes):
            n = graph.nodes[nid]
            color = "green" if n.predicted_stress.value == "healthy" else "bold red"
            table.add_row(
                nid,
                "★ MOTHER" if n.is_mother_tree else "—",
                f"{n.centrality_score:.2f}",
                f"[{color}]{n.predicted_stress.value.upper()}[/{color}]",
                f"{n.early_warning_score:.2f}",
                f"{n.contagion_risk:.2f}",
            )
        console.print(table)
        return

    uvicorn.run(api_app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    app()
