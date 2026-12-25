"""Live Bittensor mainnet, testnet, and EVM RPC data collector."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Sequence

import bittensor as bt
import requests

from taopulse.analyzer import analyze_subnet
from taopulse.models import (
    EvmRpcStatus,
    NeuronSummary,
    SubnetAnalysis,
    SubnetOverview,
    TaoPulseSnapshot,
)

DEFAULT_MAINNET_NETUIDS = [1, 3, 4, 8, 9, 13, 18, 19, 51, 64]
DEFAULT_EVM_ENDPOINTS = [
    ("testnet", "https://test.chain.opentensor.ai"),
    ("mainnet", "https://lite.chain.opentensor.ai"),
]


def _bal_float(val: Any) -> float:
    """Safely convert Bittensor Balance (TAO or subnet Alpha) to float."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    if hasattr(val, "amount"):
        return float(val.amount)
    if hasattr(val, "rao"):
        return float(val.rao) / 1e9
    return float(val)


def probe_evm_rpc(network: str, endpoint: str, timeout: float = 10.0) -> EvmRpcStatus:
    """Query EVM JSON-RPC eth_chainId and eth_blockNumber."""
    t0 = time.perf_counter()
    try:
        r_chain = requests.post(
            endpoint,
            json={"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
            timeout=timeout,
        )
        r_chain.raise_for_status()
        chain_hex = r_chain.json().get("result")

        r_blk = requests.post(
            endpoint,
            json={"jsonrpc": "2.0", "method": "eth_blockNumber", "params": [], "id": 2},
            timeout=timeout,
        )
        r_blk.raise_for_status()
        blk_hex = r_blk.json().get("result")
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        return EvmRpcStatus(
            network=network,
            endpoint=endpoint,
            ok=bool(chain_hex and blk_hex),
            chain_id=int(chain_hex, 16) if chain_hex else None,
            block_number=int(blk_hex, 16) if blk_hex else None,
            latency_ms=latency_ms,
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return EvmRpcStatus(
            network=network,
            endpoint=endpoint,
            ok=False,
            latency_ms=latency_ms,
            error=str(exc)[:200],
        )


async def fetch_network_overviews(
    network: str = "finney",
) -> tuple[str, int, float, list[SubnetOverview]]:
    """Fetch block height, subnet registration cost, and all subnet overviews."""
    async with bt.Subtensor(network) as client:
        endpoint = str(getattr(client, "endpoint", network))
        block = int(await client.block())
        reg_cost = _bal_float(await client.subnets.subnet_registration_cost())
        raw_subnets = await client.subnets.all()
        try:
            raw_names = await client.subnets.subnet_names()
            names_map: dict[int, str] = (
                {int(k): str(v) for k, v in raw_names.items()}
                if isinstance(raw_names, dict)
                else {}
            )
        except Exception:
            names_map = {}

        overviews: list[SubnetOverview] = []
        for s in sorted(raw_subnets, key=lambda x: x.netuid):
            netuid = int(s.netuid)
            state_val = (
                s.state.value if hasattr(s.state, "value") else str(s.state)
            )
            overviews.append(
                SubnetOverview(
                    netuid=netuid,
                    name=names_map.get(netuid, f"Subnet {netuid}") or f"Subnet {netuid}",
                    neuron_count=int(s.neuron_count),
                    tempo=int(s.tempo),
                    burn_tao=round(_bal_float(s.burn), 6),
                    state=state_val,
                    pool_emission_enabled=bool(s.pool_emission_enabled),
                )
            )
        return endpoint, block, round(reg_cost, 6), overviews


async def fetch_and_analyze_subnet(
    netuid: int,
    network: str = "finney",
    *,
    client: Any | None = None,
    overview_map: dict[int, SubnetOverview] | None = None,
    stale_threshold_blocks: int | None = None,
) -> SubnetAnalysis:
    """Fetch live metagraph + weight vectors for a single subnet and analyze it."""
    if client is None:
        async with bt.Subtensor(network) as own_client:
            return await fetch_and_analyze_subnet(
                netuid,
                network=network,
                client=own_client,
                overview_map=overview_map,
                stale_threshold_blocks=stale_threshold_blocks,
            )

    mg = await client.subnets.metagraph(netuid=netuid)
    block = int(mg.block)

    weights: dict[int, dict[int, float]] = {}
    try:
        raw_w = await client.weights.weights(netuid=netuid)
        if isinstance(raw_w, dict):
            weights = {
                int(uid): {int(k): float(v) for k, v in vec.items()}
                for uid, vec in raw_w.items()
                if isinstance(vec, dict)
            }
    except Exception:
        weights = {}

    ov = overview_map.get(netuid) if overview_map else None
    burn_tao = ov.burn_tao if ov else 0.0
    if ov is None:
        try:
            all_s = await client.subnets.all()
            for s in all_s:
                if int(s.netuid) == netuid:
                    burn_tao = _bal_float(s.burn)
                    break
        except Exception:
            pass

    neurons: list[NeuronSummary] = []
    for n in mg.neurons:
        last_upd = int(n.last_update)
        neurons.append(
            NeuronSummary(
                uid=int(n.uid),
                hotkey=str(n.hotkey),
                coldkey=str(n.coldkey),
                total_stake=round(_bal_float(n.total_stake), 4),
                tao_stake=round(_bal_float(n.tao_stake), 4),
                alpha_stake=round(_bal_float(n.alpha_stake), 4),
                emission=round(_bal_float(n.emission), 6),
                incentive=round(float(n.incentive), 6),
                dividends=round(float(n.dividends), 6),
                trust=round(float(n.trust), 6),
                consensus=round(float(n.consensus), 6),
                rank=round(float(n.rank), 6),
                last_update=last_upd,
                blocks_since_update=max(0, block - last_upd),
                active=bool(n.active),
                validator_permit=bool(n.validator_permit),
            )
        )

    name = str(mg.name or (ov.name if ov else f"Subnet {netuid}")).strip() or f"Subnet {netuid}"
    symbol = str(getattr(mg, "symbol", "α") or "α")
    price_tao = float(getattr(mg, "price", 0.0) or 0.0)
    moving_price_tao = float(getattr(mg, "moving_price", 0.0) or 0.0)
    owner_coldkey = str(getattr(mg, "owner_coldkey", "") or "")
    max_uids = int(getattr(mg, "max_uids", len(neurons)) or len(neurons))
    tempo = int(getattr(mg, "tempo", ov.tempo if ov else 360) or 360)

    return analyze_subnet(
        netuid=netuid,
        name=name,
        symbol=symbol,
        block=block,
        tempo=tempo,
        burn_tao=burn_tao,
        price_tao=price_tao,
        moving_price_tao=moving_price_tao,
        owner_coldkey=owner_coldkey,
        max_uids=max_uids,
        neurons=neurons,
        weights=weights,
        stale_threshold_blocks=stale_threshold_blocks,
    )


async def collect_full_snapshot(
    netuids: Sequence[int] | None = None,
    mainnet: str = "finney",
    testnet: str = "test",
) -> TaoPulseSnapshot:
    """Collect a full live mainnet + testnet + EVM RPC snapshot."""
    target_netuids = list(netuids) if netuids else list(DEFAULT_MAINNET_NETUIDS)

    # Fetch mainnet overview + analyzed subnets
    async with bt.Subtensor(mainnet) as m_client:
        m_endpoint = str(getattr(m_client, "endpoint", mainnet))
        m_block = int(await m_client.block())
        m_reg_cost = round(_bal_float(await m_client.subnets.subnet_registration_cost()), 6)
        raw_m = await m_client.subnets.all()
        try:
            raw_m_names = await m_client.subnets.subnet_names()
            m_names = {int(k): str(v) for k, v in raw_m_names.items()} if isinstance(raw_m_names, dict) else {}
        except Exception:
            m_names = {}

        m_overviews = [
            SubnetOverview(
                netuid=int(s.netuid),
                name=m_names.get(int(s.netuid), f"Subnet {s.netuid}") or f"Subnet {s.netuid}",
                neuron_count=int(s.neuron_count),
                tempo=int(s.tempo),
                burn_tao=round(_bal_float(s.burn), 6),
                state=s.state.value if hasattr(s.state, "value") else str(s.state),
                pool_emission_enabled=bool(s.pool_emission_enabled),
            )
            for s in sorted(raw_m, key=lambda x: x.netuid)
        ]
        m_ov_map = {o.netuid: o for o in m_overviews}

        # Only analyze netuids that exist on mainnet
        valid_targets = [nid for nid in target_netuids if nid in m_ov_map]
        analyzed: list[SubnetAnalysis] = []
        for nid in valid_targets:
            try:
                analysis = await fetch_and_analyze_subnet(
                    nid,
                    network=mainnet,
                    client=m_client,
                    overview_map=m_ov_map,
                )
                analyzed.append(analysis)
            except Exception:
                # Skip any subnet that times out or errors on public RPC
                continue

    # Fetch testnet overview
    t_endpoint, t_block, t_reg_cost, t_overviews = await fetch_network_overviews(testnet)

    # Probe EVM RPCs
    evm_results = [
        probe_evm_rpc(net, url) for net, url in DEFAULT_EVM_ENDPOINTS
    ]

    scores = [a.health.total_score for a in analyzed if a.health is not None]
    avg_health = round(sum(scores) / len(scores), 2) if scores else 0.0
    total_alerts = sum(len(a.alerts) for a in analyzed)
    critical_alerts = sum(
        1 for a in analyzed for al in a.alerts if al.severity == "critical"
    )
    weight_copy_pairs = sum(a.high_similarity_pairs_count for a in analyzed)
    stale_validators_total = sum(a.stale_validator_count for a in analyzed)

    summary = {
        "analyzed_subnet_count": len(analyzed),
        "avg_health_score": avg_health,
        "total_alerts": total_alerts,
        "critical_alerts": critical_alerts,
        "total_high_similarity_pairs": weight_copy_pairs,
        "total_stale_validators": stale_validators_total,
        "mainnet_total_neurons": sum(o.neuron_count for o in m_overviews),
        "testnet_total_neurons": sum(o.neuron_count for o in t_overviews),
    }

    return TaoPulseSnapshot(
        schema_version="1.0.0",
        generated_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        mainnet_endpoint=m_endpoint,
        mainnet_block=m_block,
        mainnet_subnet_reg_cost_tao=m_reg_cost,
        mainnet_total_subnets=len(m_overviews),
        mainnet_subnets_overview=m_overviews,
        mainnet_analyzed_subnets=analyzed,
        testnet_endpoint=t_endpoint,
        testnet_block=t_block,
        testnet_subnet_reg_cost_tao=t_reg_cost,
        testnet_total_subnets=len(t_overviews),
        testnet_subnets_overview=t_overviews,
        evm_rpc=evm_results,
        summary=summary,
    )
