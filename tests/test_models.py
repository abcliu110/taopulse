"""Tests for TaoPulse snapshot serialization and schema integrity."""

from __future__ import annotations

import json
from pathlib import Path

from taopulse.models import (
    EvmRpcStatus,
    SubnetOverview,
    TaoPulseSnapshot,
)


def test_snapshot_to_dict_roundtrip():
    snap = TaoPulseSnapshot(
        schema_version="1.0.0",
        generated_at_utc="2026-12-25T10:00:00Z",
        mainnet_endpoint="wss://entrypoint-finney.opentensor.ai:443",
        mainnet_block=9799000,
        mainnet_subnet_reg_cost_tao=100.0,
        mainnet_total_subnets=144,
        mainnet_subnets_overview=[
            SubnetOverview(1, "Apex", 256, 99, 0.0005, "started", True)
        ],
        mainnet_analyzed_subnets=[],
        testnet_endpoint="wss://test.finney.opentensor.ai:443",
        testnet_block=8737000,
        testnet_subnet_reg_cost_tao=100.0,
        testnet_total_subnets=782,
        testnet_subnets_overview=[
            SubnetOverview(1, "Test1", 64, 360, 0.0005, "started", True)
        ],
        evm_rpc=[
            EvmRpcStatus("testnet", "https://test.chain.opentensor.ai", True, 945, 8737000, 120.5)
        ],
        summary={"analyzed_subnet_count": 0, "avg_health_score": 0.0},
    )
    data = snap.to_dict()
    encoded = json.dumps(data)
    decoded = json.loads(encoded)
    assert decoded["schema_version"] == "1.0.0"
    assert decoded["evm_rpc"][0]["chain_id"] == 945
    assert decoded["mainnet_total_subnets"] == 144


def test_live_snapshot_schema_if_present():
    snap_path = Path("web/data/snapshot.json")
    if not snap_path.exists():
        return
    data = json.loads(snap_path.read_text(encoding="utf-8"))
    for key in [
        "schema_version",
        "generated_at_utc",
        "mainnet_block",
        "mainnet_total_subnets",
        "mainnet_analyzed_subnets",
        "testnet_block",
        "testnet_total_subnets",
        "evm_rpc",
        "summary",
    ]:
        assert key in data, f"Missing key {key} in snapshot.json"
    assert data["mainnet_block"] > 0
    assert data["testnet_block"] > 0
    assert len(data["mainnet_analyzed_subnets"]) >= 5
    for s in data["mainnet_analyzed_subnets"]:
        assert 0.0 <= s["health"]["total_score"] <= 100.0
