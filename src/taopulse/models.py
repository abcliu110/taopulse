"""Data models for TaoPulse snapshots and analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class EvmRpcStatus:
    network: str
    endpoint: str
    ok: bool
    chain_id: int | None = None
    block_number: int | None = None
    latency_ms: float | None = None
    error: str | None = None


@dataclass
class SubnetOverview:
    netuid: int
    name: str
    neuron_count: int
    tempo: int
    burn_tao: float
    state: str
    pool_emission_enabled: bool


@dataclass
class NeuronSummary:
    uid: int
    hotkey: str
    coldkey: str
    total_stake: float
    tao_stake: float
    alpha_stake: float
    emission: float
    incentive: float
    dividends: float
    trust: float
    consensus: float
    rank: float
    last_update: int
    blocks_since_update: int
    active: bool
    validator_permit: bool


@dataclass
class WeightSimilarityPair:
    uid_a: int
    uid_b: int
    cosine_similarity: float
    shared_targets: int


@dataclass
class AnomalyAlert:
    code: str
    severity: str  # "info" | "warning" | "critical"
    title: str
    detail: str


@dataclass
class HealthBreakdown:
    decentralization_score: float      # max 30
    emission_fairness_score: float     # max 20
    validator_liveness_score: float    # max 20
    neuron_activity_score: float       # max 15
    consensus_diversity_score: float   # max 15
    total_score: float                 # 0-100
    grade: str                         # A / B / C / D / F


@dataclass
class SubnetAnalysis:
    netuid: int
    name: str
    symbol: str
    block: int
    tempo: int
    burn_tao: float
    price_tao: float
    moving_price_tao: float
    owner_coldkey: str
    num_uids: int
    max_uids: int
    utilization_ratio: float
    validator_count: int
    active_neuron_count: int
    inactive_neuron_ratio: float
    zero_incentive_ratio: float
    stale_validator_count: int
    stale_validator_ratio: float
    stale_threshold_blocks: int
    total_stake: float
    total_emission: float
    nakamoto_coefficient: int
    stake_gini: float
    top5_emission_share: float
    top10_emission_share: float
    weights_available: bool
    weight_vectors_count: int
    mean_pairwise_cosine: float | None
    high_similarity_pairs_count: int
    high_similarity_threshold: float
    top_similarity_pairs: list[WeightSimilarityPair] = field(default_factory=list)
    trust_consensus_divergence: float = 0.0
    health: HealthBreakdown | None = None
    alerts: list[AnomalyAlert] = field(default_factory=list)
    top_validators: list[NeuronSummary] = field(default_factory=list)
    top_miners: list[NeuronSummary] = field(default_factory=list)


@dataclass
class TaoPulseSnapshot:
    schema_version: str
    generated_at_utc: str
    mainnet_endpoint: str
    mainnet_block: int
    mainnet_subnet_reg_cost_tao: float
    mainnet_total_subnets: int
    mainnet_subnets_overview: list[SubnetOverview]
    mainnet_analyzed_subnets: list[SubnetAnalysis]
    testnet_endpoint: str
    testnet_block: int
    testnet_subnet_reg_cost_tao: float
    testnet_total_subnets: int
    testnet_subnets_overview: list[SubnetOverview]
    evm_rpc: list[EvmRpcStatus]
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
