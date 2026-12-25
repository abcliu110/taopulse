"""CLI command tests using Click CliRunner and mocked collectors."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

from click.testing import CliRunner

from taopulse.analyzer import analyze_subnet
from taopulse.cli import main
from taopulse.models import EvmRpcStatus, NeuronSummary, SubnetOverview, TaoPulseSnapshot


def test_cli_version():
    runner = CliRunner()
    res = runner.invoke(main, ["--version"])
    assert res.exit_code == 0
    assert "0.1.0" in res.output


def test_cli_scan_json():
    runner = CliRunner()
    mock_overviews = [
        SubnetOverview(1, "Apex", 256, 99, 0.0005, "started", True),
        SubnetOverview(8, "Taoshi", 256, 360, 0.001, "started", True),
    ]
    with patch(
        "taopulse.cli.fetch_network_overviews",
        new=AsyncMock(return_value=("wss://finney", 9800000, 100.0, mock_overviews)),
    ):
        res = runner.invoke(main, ["scan", "--network", "finney", "--limit", "5", "--json-out"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    assert payload["block"] == 9800000
    assert payload["total_subnets"] == 2
    assert len(payload["subnets"]) == 2


def test_cli_subnet_json():
    runner = CliRunner()
    neurons = [
        NeuronSummary(0, "5H0", "5C0", 500.0, 250.0, 250.0, 2.0, 0.0, 0.5, 0.9, 0.9, 0.5, 9990, 10, True, True),
        NeuronSummary(1, "5H1", "5C1", 10.0, 5.0, 5.0, 1.0, 0.8, 0.0, 0.8, 0.8, 0.5, 9995, 5, True, False),
    ]
    analysis = analyze_subnet(
        netuid=1,
        name="Apex",
        symbol="α",
        block=10000,
        tempo=99,
        burn_tao=0.0005,
        price_tao=0.005,
        moving_price_tao=0.005,
        owner_coldkey="5Own",
        max_uids=256,
        neurons=neurons,
    )
    with patch(
        "taopulse.cli.fetch_and_analyze_subnet",
        new=AsyncMock(return_value=analysis),
    ):
        res = runner.invoke(main, ["subnet", "1", "--json-out"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    assert payload["netuid"] == 1
    assert "health" in payload


def test_cli_testnet_explorer_json():
    runner = CliRunner()
    mock_overviews = [SubnetOverview(1, "Test1", 64, 360, 0.0005, "started", True)]
    mock_evm = EvmRpcStatus("testnet", "https://test.chain.opentensor.ai", True, 945, 8737385, 95.0)
    with (
        patch(
            "taopulse.cli.fetch_network_overviews",
            new=AsyncMock(return_value=("wss://test", 8737385, 100.0, mock_overviews)),
        ),
        patch("taopulse.cli.probe_evm_rpc", return_value=mock_evm),
    ):
        res = runner.invoke(main, ["testnet-explorer", "--json-out"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    assert payload["evm_rpc"]["chain_id"] == 945


def test_cli_export_writes_file(tmp_path):
    runner = CliRunner()
    out_file = tmp_path / "snap.json"
    snap = TaoPulseSnapshot(
        schema_version="1.0.0",
        generated_at_utc="2026-12-25T10:00:00Z",
        mainnet_endpoint="wss://finney",
        mainnet_block=9800000,
        mainnet_subnet_reg_cost_tao=100.0,
        mainnet_total_subnets=144,
        mainnet_subnets_overview=[],
        mainnet_analyzed_subnets=[],
        testnet_endpoint="wss://test",
        testnet_block=8737000,
        testnet_subnet_reg_cost_tao=100.0,
        testnet_total_subnets=782,
        testnet_subnets_overview=[],
        evm_rpc=[],
        summary={},
    )
    with patch("taopulse.cli.collect_full_snapshot", new=AsyncMock(return_value=snap)):
        res = runner.invoke(main, ["export", "--out", str(out_file), "--netuids", "1,8"])
    assert res.exit_code == 0
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["mainnet_block"] == 9800000
