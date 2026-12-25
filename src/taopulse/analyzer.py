"""Consensus, decentralization, and health analytics for Bittensor subnets."""

from __future__ import annotations

import math
from typing import Mapping, Sequence

from taopulse.models import (
    AnomalyAlert,
    HealthBreakdown,
    NeuronSummary,
    SubnetAnalysis,
    WeightSimilarityPair,
)


def compute_gini(values: Sequence[float]) -> float:
    """Compute the Gini coefficient in [0.0, 1.0] for non-negative values."""
    clean = [max(0.0, float(v)) for v in values]
    n = len(clean)
    if n == 0:
        return 0.0
    total = sum(clean)
    if total <= 0.0:
        return 0.0
    clean.sort()
    weighted_sum = sum((2 * (i + 1) - n - 1) * val for i, val in enumerate(clean))
    return max(0.0, min(1.0, weighted_sum / (n * total)))


def compute_nakamoto(values: Sequence[float], threshold: float = 0.51) -> int:
    """Minimum number of top entities required to control >= threshold of total."""
    clean = sorted((max(0.0, float(v)) for v in values), reverse=True)
    total = sum(clean)
    if total <= 0.0:
        return 0
    target = total * threshold
    acc = 0.0
    for idx, val in enumerate(clean, start=1):
        acc += val
        if acc >= target:
            return idx
    return len(clean)


def compute_top_k_share(values: Sequence[float], k: int) -> float:
    """Fraction of total value held by the top k entries."""
    if k <= 0 or not values:
        return 0.0
    clean = sorted((max(0.0, float(v)) for v in values), reverse=True)
    total = sum(clean)
    if total <= 0.0:
        return 0.0
    return min(1.0, sum(clean[:k]) / total)


def cosine_similarity_sparse(
    vec_a: Mapping[int, float], vec_b: Mapping[int, float]
) -> tuple[float, int]:
    """Compute cosine similarity and count of shared positive targets for two sparse vectors."""
    if not vec_a or not vec_b:
        return 0.0, 0
    norm_a = math.sqrt(sum(v * v for v in vec_a.values() if v > 0.0))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values() if v > 0.0))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0, 0
    # Iterate over smaller dict for speed
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    dot = 0.0
    shared = 0
    for k, va in vec_a.items():
        if va <= 0.0:
            continue
        vb = vec_b.get(k, 0.0)
        if vb > 0.0:
            dot += va * vb
            shared += 1
    sim = max(0.0, min(1.0, dot / (norm_a * norm_b)))
    return sim, shared


def analyze_weight_similarity(
    weights: Mapping[int, Mapping[int, float]],
    high_similarity_threshold: float = 0.95,
    min_shared_targets: int = 2,
    top_n_pairs: int = 10,
) -> tuple[float | None, int, list[WeightSimilarityPair]]:
    """Analyze pairwise cosine similarity across validator weight vectors."""
    valid_uids = [
        uid
        for uid, vec in sorted(weights.items())
        if vec and any(v > 0.0 for v in vec.values())
    ]
    if len(valid_uids) < 2:
        return None, 0, []

    sims: list[float] = []
    high_pairs: list[WeightSimilarityPair] = []
    for i in range(len(valid_uids)):
        uid_a = valid_uids[i]
        vec_a = weights[uid_a]
        for j in range(i + 1, len(valid_uids)):
            uid_b = valid_uids[j]
            vec_b = weights[uid_b]
            sim, shared = cosine_similarity_sparse(vec_a, vec_b)
            sims.append(sim)
            if sim >= high_similarity_threshold and shared >= min_shared_targets:
                high_pairs.append(
                    WeightSimilarityPair(
                        uid_a=uid_a,
                        uid_b=uid_b,
                        cosine_similarity=round(sim, 4),
                        shared_targets=shared,
                    )
                )

    high_pairs.sort(key=lambda p: (p.cosine_similarity, p.shared_targets), reverse=True)
    mean_sim = sum(sims) / len(sims) if sims else None
    return (
        round(mean_sim, 4) if mean_sim is not None else None,
        len(high_pairs),
        high_pairs[:top_n_pairs],
    )


def score_to_grade(score: float) -> str:
    if score >= 80.0:
        return "A"
    if score >= 65.0:
        return "B"
    if score >= 50.0:
        return "C"
    if score >= 35.0:
        return "D"
    return "F"


def compute_health_breakdown(
    *,
    nakamoto_coefficient: int,
    stake_gini: float,
    top5_emission_share: float,
    validator_count: int,
    stale_validator_ratio: float,
    inactive_neuron_ratio: float,
    weights_available: bool,
    weight_vectors_count: int,
    mean_pairwise_cosine: float | None,
    high_similarity_pairs_count: int,
    trust_consensus_divergence: float,
) -> HealthBreakdown:
    """Compute transparent 0-100 health score with 5 auditable components."""
    # 1. Decentralization (0-30): Nakamoto (15) + 1 - Gini (15)
    # A single-validator subnet has zero decentralization regardless of Gini([x]) == 0.
    nakamoto_pts = min(nakamoto_coefficient / 10.0, 1.0) * 15.0
    gini_pts = 0.0 if validator_count <= 1 else max(0.0, 1.0 - stake_gini) * 15.0
    decentralization = round(nakamoto_pts + gini_pts, 2)

    # 2. Emission Fairness (0-20): penalize top-5 concentration
    emission_fairness = round(max(0.0, 1.0 - top5_emission_share) * 20.0, 2)

    # 3. Validator Liveness (0-20)
    if validator_count <= 0:
        validator_liveness = 0.0
    else:
        validator_liveness = round(max(0.0, 1.0 - stale_validator_ratio) * 20.0, 2)

    # 4. Neuron Activity (0-15)
    neuron_activity = round(max(0.0, 1.0 - inactive_neuron_ratio) * 15.0, 2)

    # 5. Consensus Diversity (0-15)
    if weights_available and weight_vectors_count >= 2 and mean_pairwise_cosine is not None:
        total_pairs = weight_vectors_count * (weight_vectors_count - 1) / 2
        high_pair_ratio = min(1.0, high_similarity_pairs_count / max(total_pairs, 1.0))
        consensus_diversity = round(
            max(0.0, 1.0 - high_pair_ratio) * 10.0
            + max(0.0, 1.0 - mean_pairwise_cosine) * 5.0,
            2,
        )
    else:
        # Honest fallback when weights are hidden (e.g., commit-reveal / timelocked)
        consensus_diversity = round(max(0.0, 1.0 - trust_consensus_divergence) * 15.0, 2)

    total = round(
        decentralization
        + emission_fairness
        + validator_liveness
        + neuron_activity
        + consensus_diversity,
        2,
    )
    return HealthBreakdown(
        decentralization_score=decentralization,
        emission_fairness_score=emission_fairness,
        validator_liveness_score=validator_liveness,
        neuron_activity_score=neuron_activity,
        consensus_diversity_score=consensus_diversity,
        total_score=total,
        grade=score_to_grade(total),
    )


def analyze_subnet(
    *,
    netuid: int,
    name: str,
    symbol: str,
    block: int,
    tempo: int,
    burn_tao: float,
    price_tao: float,
    moving_price_tao: float,
    owner_coldkey: str,
    max_uids: int,
    neurons: Sequence[NeuronSummary],
    weights: Mapping[int, Mapping[int, float]] | None = None,
    stale_threshold_blocks: int | None = None,
    high_similarity_threshold: float = 0.95,
) -> SubnetAnalysis:
    """Run full health and consensus anomaly analysis on a subnet snapshot."""
    num_uids = len(neurons)
    threshold_blocks = (
        stale_threshold_blocks
        if stale_threshold_blocks is not None
        else max(tempo * 3, 1000)
    )

    validators = [n for n in neurons if n.validator_permit]
    miners = [n for n in neurons if not n.validator_permit]
    validator_count = len(validators)

    active_count = sum(1 for n in neurons if n.active)
    inactive_ratio = (num_uids - active_count) / num_uids if num_uids > 0 else 1.0

    incentive_pool = miners if miners else list(neurons)
    zero_incentive_count = sum(1 for n in incentive_pool if n.incentive <= 0.0)
    zero_incentive_ratio = (
        zero_incentive_count / len(incentive_pool) if incentive_pool else 1.0
    )

    stale_validators = [
        v for v in validators if v.blocks_since_update > threshold_blocks
    ]
    stale_count = len(stale_validators)
    stale_ratio = stale_count / validator_count if validator_count > 0 else 0.0

    validator_stakes = [v.total_stake for v in validators] if validators else [n.total_stake for n in neurons]
    total_stake = sum(n.total_stake for n in neurons)
    emissions = [n.emission for n in neurons]
    total_emission = sum(emissions)

    nakamoto = compute_nakamoto(validator_stakes, threshold=0.51)
    stake_gini = round(compute_gini(validator_stakes), 4)
    top5_share = round(compute_top_k_share(emissions, 5), 4)
    top10_share = round(compute_top_k_share(emissions, 10), 4)

    # Trust-consensus divergence across active neurons
    active_neurons = [n for n in neurons if n.active]
    if active_neurons:
        trust_consensus_div = round(
            sum(abs(n.trust - n.consensus) for n in active_neurons)
            / len(active_neurons),
            4,
        )
    else:
        trust_consensus_div = 0.0

    weights_dict = weights or {}
    valid_vec_count = sum(
        1 for vec in weights_dict.values() if vec and any(v > 0.0 for v in vec.values())
    )
    weights_available = valid_vec_count >= 2
    mean_cosine, high_sim_count, top_pairs = analyze_weight_similarity(
        weights_dict,
        high_similarity_threshold=high_similarity_threshold,
    )

    health = compute_health_breakdown(
        nakamoto_coefficient=nakamoto,
        stake_gini=stake_gini,
        top5_emission_share=top5_share,
        validator_count=validator_count,
        stale_validator_ratio=stale_ratio,
        inactive_neuron_ratio=inactive_ratio,
        weights_available=weights_available,
        weight_vectors_count=valid_vec_count,
        mean_pairwise_cosine=mean_cosine,
        high_similarity_pairs_count=high_sim_count,
        trust_consensus_divergence=trust_consensus_div,
    )

    # Generate actionable anomaly alerts
    alerts: list[AnomalyAlert] = []
    if nakamoto <= 2 and validator_count > 0:
        alerts.append(
            AnomalyAlert(
                code="HIGH_STAKE_CONCENTRATION",
                severity="critical" if nakamoto == 1 else "warning",
                title=f"Low Nakamoto Coefficient ({nakamoto})",
                detail=f"Top {nakamoto} validator(s) control >=51% of validator stake (Gini={stake_gini:.2f}).",
            )
        )
    if stale_count > 0:
        alerts.append(
            AnomalyAlert(
                code="STALE_VALIDATORS",
                severity="critical" if stale_ratio >= 0.3 else "warning",
                title=f"{stale_count}/{validator_count} Stale Validator(s)",
                detail=f"{stale_count} validators have not updated weights in >{threshold_blocks} blocks.",
            )
        )
    if high_sim_count > 0:
        alerts.append(
            AnomalyAlert(
                code="WEIGHT_COPYING_RISK",
                severity="warning" if high_sim_count < 5 else "critical",
                title=f"{high_sim_count} High-Similarity Validator Pair(s)",
                detail=f"{high_sim_count} validator pairs share cosine similarity >={high_similarity_threshold:.2f} on >=2 targets (mean={mean_cosine:.3f}).",
            )
        )
    if not weights_available:
        alerts.append(
            AnomalyAlert(
                code="WEIGHTS_NOT_EXPOSED",
                severity="info",
                title="Public Weight Vectors Unavailable / Commit-Reveal",
                detail=f"Only {valid_vec_count} live weight vector(s) exposed; consensus score uses trust-consensus divergence ({trust_consensus_div:.3f}).",
            )
        )
    if zero_incentive_ratio >= 0.5 and len(incentive_pool) >= 5:
        alerts.append(
            AnomalyAlert(
                code="HIGH_ZERO_INCENTIVE",
                severity="warning",
                title=f"{zero_incentive_ratio*100:.1f}% Zero-Incentive Miners",
                detail=f"{zero_incentive_count}/{len(incentive_pool)} miners currently receive zero incentive.",
            )
        )

    top_validators = sorted(validators, key=lambda n: n.total_stake, reverse=True)[:10]
    top_miners = sorted(miners, key=lambda n: n.incentive, reverse=True)[:10]

    utilization = round(num_uids / max_uids, 4) if max_uids > 0 else 0.0

    return SubnetAnalysis(
        netuid=netuid,
        name=name,
        symbol=symbol,
        block=block,
        tempo=tempo,
        burn_tao=round(burn_tao, 6),
        price_tao=round(price_tao, 6),
        moving_price_tao=round(moving_price_tao, 6),
        owner_coldkey=owner_coldkey,
        num_uids=num_uids,
        max_uids=max_uids,
        utilization_ratio=utilization,
        validator_count=validator_count,
        active_neuron_count=active_count,
        inactive_neuron_ratio=round(inactive_ratio, 4),
        zero_incentive_ratio=round(zero_incentive_ratio, 4),
        stale_validator_count=stale_count,
        stale_validator_ratio=round(stale_ratio, 4),
        stale_threshold_blocks=threshold_blocks,
        total_stake=round(total_stake, 4),
        total_emission=round(total_emission, 6),
        nakamoto_coefficient=nakamoto,
        stake_gini=stake_gini,
        top5_emission_share=top5_share,
        top10_emission_share=top10_share,
        weights_available=weights_available,
        weight_vectors_count=valid_vec_count,
        mean_pairwise_cosine=mean_cosine,
        high_similarity_pairs_count=high_sim_count,
        high_similarity_threshold=high_similarity_threshold,
        top_similarity_pairs=top_pairs,
        trust_consensus_divergence=trust_consensus_div,
        health=health,
        alerts=alerts,
        top_validators=top_validators,
        top_miners=top_miners,
    )
