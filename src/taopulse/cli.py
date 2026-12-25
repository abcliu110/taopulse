"""Command-line interface for TaoPulse."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from taopulse import __version__
from taopulse.collector import (
    DEFAULT_EVM_ENDPOINTS,
    DEFAULT_MAINNET_NETUIDS,
    collect_full_snapshot,
    fetch_and_analyze_subnet,
    fetch_network_overviews,
    probe_evm_rpc,
)

console = Console()


def _parse_netuids(raw: str | None) -> list[int]:
    if not raw:
        return list(DEFAULT_MAINNET_NETUIDS)
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


@click.group()
@click.version_option(version=__version__, prog_name="taopulse")
def main() -> None:
    """TaoPulse — Bittensor Subnet Health, Consensus & Testnet Monitor."""


@main.command()
@click.option("--network", default="finney", show_default=True, help="Bittensor network (finney or test).")
@click.option("--limit", default=20, show_default=True, help="Max subnets to display.")
@click.option("--sort-by", type=click.Choice(["netuid", "neurons", "burn"]), default="neurons", show_default=True)
@click.option("--json-out", "as_json", is_flag=True, help="Print raw JSON output.")
def scan(network: str, limit: int, sort_by: str, as_json: bool) -> None:
    """Scan live Bittensor subnets for neuron counts, tempo, and registration burn."""
    endpoint, block, reg_cost, overviews = asyncio.run(fetch_network_overviews(network))
    if sort_by == "neurons":
        rows = sorted(overviews, key=lambda o: o.neuron_count, reverse=True)[:limit]
    elif sort_by == "burn":
        rows = sorted(overviews, key=lambda o: o.burn_tao, reverse=True)[:limit]
    else:
        rows = overviews[:limit]

    if as_json:
        payload = {
            "network": network,
            "endpoint": endpoint,
            "block": block,
            "subnet_registration_cost_tao": reg_cost,
            "total_subnets": len(overviews),
            "subnets": [r.__dict__ for r in rows],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(
        Panel.fit(
            f"[bold cyan]TaoPulse Network Scan[/bold cyan]  |  "
            f"Network: [bold]{network}[/bold]  |  Block: [green]{block:,}[/green]  |  "
            f"Subnets: [bold]{len(overviews)}[/bold]  |  New Subnet Lock Cost: [yellow]{reg_cost:,.2f} TAO[/yellow]"
        )
    )
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("NetUID", justify="right")
    table.add_column("Name")
    table.add_column("Neurons", justify="right")
    table.add_column("Tempo", justify="right")
    table.add_column("Burn (TAO)", justify="right")
    table.add_column("State")

    for r in rows:
        table.add_row(
            str(r.netuid),
            r.name,
            str(r.neuron_count),
            str(r.tempo),
            f"{r.burn_tao:.6f}",
            r.state,
        )
    console.print(table)


@main.command()
@click.argument("netuid", type=int)
@click.option("--network", default="finney", show_default=True, help="Bittensor network (finney or test).")
@click.option("--stale-blocks", type=int, default=None, help="Override stale validator block threshold.")
@click.option("--json-out", "as_json", is_flag=True, help="Print raw JSON output.")
def subnet(netuid: int, network: str, stale_blocks: int | None, as_json: bool) -> None:
    """Deep-dive health, stake decentralization, and weight-copying audit for a subnet."""
    analysis = asyncio.run(
        fetch_and_analyze_subnet(
            netuid,
            network=network,
            stale_threshold_blocks=stale_blocks,
        )
    )
    if as_json:
        click.echo(json.dumps(asdict(analysis), indent=2))
        return

    h = analysis.health
    score_str = f"{h.total_score:.1f}/100 (Grade {h.grade})" if h else "N/A"
    lines = [
        f"[bold cyan]SN{analysis.netuid} — {analysis.name}[/bold cyan] ({analysis.symbol})",
        f"Block: [green]{analysis.block:,}[/green]  |  Health Score: [bold yellow]{score_str}[/bold yellow]  |  Price: {analysis.price_tao:.6f} TAO",
        f"UIDs: {analysis.num_uids}/{analysis.max_uids}  |  Validators: {analysis.validator_count}  |  Nakamoto: {analysis.nakamoto_coefficient}  |  Stake Gini: {analysis.stake_gini:.3f}",
        f"Top-5 Emission Share: {analysis.top5_emission_share*100:.1f}%  |  Stale Validators: {analysis.stale_validator_count}/{analysis.validator_count}  |  High-Sim Weight Pairs: {analysis.high_similarity_pairs_count}",
    ]
    console.print(Panel.fit("\n".join(lines)))

    if analysis.alerts:
        alert_table = Table(title="Anomaly Alerts", header_style="bold red")
        alert_table.add_column("Severity")
        alert_table.add_column("Code")
        alert_table.add_column("Detail")
        for al in analysis.alerts:
            alert_table.add_row(al.severity.upper(), al.code, al.detail)
        console.print(alert_table)

    if analysis.top_validators:
        v_table = Table(title="Top Validators by Stake", header_style="bold cyan")
        v_table.add_column("UID", justify="right")
        v_table.add_column("Stake", justify="right")
        v_table.add_column("Dividends", justify="right")
        v_table.add_column("Trust", justify="right")
        v_table.add_column("Blocks Since Update", justify="right")
        for v in analysis.top_validators[:8]:
            v_table.add_row(
                str(v.uid),
                f"{v.total_stake:,.2f}",
                f"{v.dividends:.4f}",
                f"{v.trust:.4f}",
                str(v.blocks_since_update),
            )
        console.print(v_table)


@main.command("testnet-explorer")
@click.option("--limit", default=20, show_default=True, help="Max testnet subnets to display.")
@click.option("--json-out", "as_json", is_flag=True, help="Print raw JSON output.")
def testnet_explorer(limit: int, as_json: bool) -> None:
    """Inspect Bittensor Testnet subnets, burn costs, and EVM RPC (Chain ID 945) status."""
    endpoint, block, reg_cost, overviews = asyncio.run(fetch_network_overviews("test"))
    evm_test = probe_evm_rpc("testnet", DEFAULT_EVM_ENDPOINTS[0][1])
    rows = sorted(overviews, key=lambda o: o.neuron_count, reverse=True)[:limit]

    if as_json:
        payload = {
            "testnet_endpoint": endpoint,
            "testnet_block": block,
            "subnet_registration_cost_tao": reg_cost,
            "total_subnets": len(overviews),
            "evm_rpc": evm_test.__dict__,
            "top_subnets": [r.__dict__ for r in rows],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    evm_status = (
        f"[green]OK[/green] (Chain ID {evm_test.chain_id}, Block {evm_test.block_number:,}, {evm_test.latency_ms}ms)"
        if evm_test.ok
        else f"[red]ERROR[/red] ({evm_test.error})"
    )
    lines = [
        "[bold cyan]TaoPulse Testnet Explorer[/bold cyan]",
        f"Substrate Testnet Block: [green]{block:,}[/green]  |  Subnets: [bold]{len(overviews)}[/bold]  |  Reg Cost: [yellow]{reg_cost:,.2f} testTAO[/yellow]",
        f"Testnet EVM RPC ({evm_test.endpoint}): {evm_status}",
    ]
    console.print(Panel.fit("\n".join(lines)))
    table = Table(show_header=True, header_style="bold green")
    table.add_column("NetUID", justify="right")
    table.add_column("Name")
    table.add_column("Neurons", justify="right")
    table.add_column("Tempo", justify="right")
    table.add_column("Burn (testTAO)", justify="right")
    table.add_column("State")
    for r in rows:
        table.add_row(
            str(r.netuid),
            r.name,
            str(r.neuron_count),
            str(r.tempo),
            f"{r.burn_tao:.6f}",
            r.state,
        )
    console.print(table)


@main.command()
@click.option("--out", "out_path", default="web/data/snapshot.json", show_default=True, help="Output JSON path.")
@click.option(
    "--netuids",
    default=",".join(str(x) for x in DEFAULT_MAINNET_NETUIDS),
    show_default=True,
    help="Comma-separated mainnet netuids for deep-dive analysis.",
)
def export(out_path: str, netuids: str) -> None:
    """Collect a live mainnet + testnet + EVM RPC snapshot and write JSON."""
    parsed = _parse_netuids(netuids)
    console.print(f"[cyan]Collecting live Bittensor mainnet + testnet snapshot for netuids {parsed}...[/cyan]")
    snapshot = asyncio.run(collect_full_snapshot(netuids=parsed))
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(snapshot.to_dict(), indent=2), encoding="utf-8")
    console.print(
        f"[bold green]Saved snapshot[/bold green] to {dest}  "
        f"(Mainnet block {snapshot.mainnet_block:,}, {snapshot.mainnet_total_subnets} subnets, "
        f"{len(snapshot.mainnet_analyzed_subnets)} analyzed; "
        f"Testnet block {snapshot.testnet_block:,}, {snapshot.testnet_total_subnets} subnets)"
    )


if __name__ == "__main__":
    main()
