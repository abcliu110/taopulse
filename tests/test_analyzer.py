"""Unit tests for TaoPulse consensus, decentralization, and health analytics."""

from __future__ import annotations

import math
import pytest

from taopulse.analyzer import (
    analyze_subnet,
    analyze_weight_similarity,
    compute_gini,
    compute_nakamoto,
    compute_top_k_share,
    cosine_similarity_sparse,
    score_to_grade,
)
from taopulse.models import NeuronSummary


def _make_neuron(
    uid: int,
    *,
    stake: float = 100.0,
    emission: float = 1.0,
    incentive: float = 0.1,
    trust: float = 0.8,
    consensus: float = 0.8,
    last_update: int = 9950,
    block: int = 10000,
    active: bool = True,
    validator_permit: bool = False,
) -> NeuronSummary:
    return NeuronSummary(
        uid=uid,
        hotkey=f"5Hot{uid:04d}",
        coldkey=f"5Cold{uid:04d}",
        total_stake=stake,
        tao_stake=stake * 0.5,
        alpha_stake=stake * 0.5,
        emission=emission,
        incentive=incentive,
        dividends=0.05 if validator_permit else 0.0,
        trust=trust,
        consensus=consensus,
        rank=0.1,
        last_update=last_update,
        blocks_since_update=max(0, block - last_update),
        active=active,
        validator_permit=validator_permit,
    )


def test_gini_edge_cases():
    assert compute_gini([]) == 0.0
    assert compute_gini([0.0, 0.0, 0.0]) == 0.0
    assert compute_gini([10.0, 10.0, 10.0, 10.0]) == pytest.approx(0.0, abs=1e-9)
    # Single entity holds everything -> (n-1)/n
    assert compute_gini([0.0, 0.0, 0.0, 100.0]) == pytest.approx(0.75, abs=1e-9)


def test_nakamoto_coefficient():
    assert compute_nakamoto([]) == 0
    assert compute_nakamoto([0.0, 0.0]) == 0
    # 60% held by one validator -> Nakamoto = 1
    assert compute_nakamoto([60.0, 20.0, 10.0, 10.0]) == 1
    # Equal 10 validators -> 6 needed for >= 51%
    assert compute_nakamoto([10.0] * 10) == 6
    # 2 equal validators -> 2 needed for >= 51%
    assert compute_nakamoto([50.0, 50.0]) == 2


def test_top_k_share():
    assert compute_top_k_share([], 5) == 0.0
    assert compute_top_k_share([0.0, 0.0], 2) == 0.0
    assert compute_top_k_share([50.0, 30.0, 10.0, 10.0], 2) == pytest.approx(0.8)
    assert compute_top_k_share([10.0, 10.0], 5) == pytest.approx(1.0)


def test_cosine_similarity_sparse():
    sim, shared = cosine_similarity_sparse({1: 0.5, 2: 0.5}, {1: 0.5, 2: 0.5})
    assert sim == pytest.approx(1.0)
    assert shared == 2

    sim_orth, shared_orth = cosine_similarity_sparse({1: 1.0}, {2: 1.0})
    assert sim_orth == pytest.approx(0.0)
    assert shared_orth == 0

    sim_45, shared_45 = cosine_similarity_sparse({1: 1.0, 2: 0.0}, {1: 1.0, 2: 1.0})
    assert sim_45 == pytest.approx(1.0 / math.sqrt(2.0), abs=1e-6)
    assert shared_45 == 1


def test_analyze_weight_similarity_detects_copying():
    weights = {
        0: {10: 0.6, 11: 0.4},
        1: {10: 0.6, 11: 0.4},  # exact copy of 0
        2: {12: 0.7, 13: 0.3},  # orthogonal
    }
    mean_sim, high_count, pairs = analyze_weight_similarity(weights, high_similarity_threshold=0.95)
    assert mean_sim == pytest.approx(1.0 / 3.0, abs=1e-3)
    assert high_count == 1
    assert len(pairs) == 1
    assert pairs[0].uid_a == 0
    assert pairs[0].uid_b == 1
    assert pairs[0].cosine_similarity == pytest.approx(1.0)


def test_score_to_grade():
    assert score_to_grade(85.0) == "A"
    assert score_to_grade(70.0) == "B"
    assert score_to_grade(55.0) == "C"
    assert score_to_grade(40.0) == "D"
    assert score_to_grade(20.0) == "F"


def test_analyze_subnet_healthy_vs_unhealthy():
    # Healthy decentralized subnet: 10 equal active validators, diverse weights, active miners
    healthy_neurons = [
        _make_neuron(i, stake=1000.0, emission=1.0, last_update=9980, validator_permit=True)
        for i in range(10)
    ] + [
        _make_neuron(10 + i, stake=10.0, emission=1.0, incentive=0.2, last_update=9990, validator_permit=False)
        for i in range(20)
    ]
    diverse_weights = {
        i: {10 + i: 0.7, 10 + ((i + 1) % 20): 0.3} for i in range(10)
    }
    healthy = analyze_subnet(
        netuid=1,
        name="HealthyNet",
        symbol="α",
        block=10000,
        tempo=360,
        burn_tao=0.001,
        price_tao=0.01,
        moving_price_tao=0.01,
        owner_coldkey="5Owner",
        max_uids=256,
        neurons=healthy_neurons,
        weights=diverse_weights,
    )
    assert healthy.health is not None
    assert healthy.health.total_score >= 80.0
    assert healthy.health.grade == "A"
    assert healthy.nakamoto_coefficient == 6
    assert healthy.stale_validator_count == 0
    assert healthy.high_similarity_pairs_count == 0

    # Unhealthy subnet: 1 whale validator (stale!), copied weights, inactive zero-incentive miners
    bad_neurons = [
        _make_neuron(0, stake=9000.0, emission=80.0, last_update=5000, validator_permit=True),
        _make_neuron(1, stake=100.0, emission=5.0, last_update=5000, validator_permit=True),
    ] + [
        _make_neuron(2 + i, stake=0.0, emission=0.0, incentive=0.0, active=False, last_update=5000, validator_permit=False)
        for i in range(8)
    ]
    copied_weights = {
        0: {2: 0.5, 3: 0.5},
        1: {2: 0.5, 3: 0.5},
    }
    unhealthy = analyze_subnet(
        netuid=99,
        name="CentralizedNet",
        symbol="α",
        block=10000,
        tempo=360,
        burn_tao=0.1,
        price_tao=0.001,
        moving_price_tao=0.001,
        owner_coldkey="5Owner",
        max_uids=256,
        neurons=bad_neurons,
        weights=copied_weights,
    )
    assert unhealthy.health is not None
    assert unhealthy.health.total_score < 35.0
    assert unhealthy.health.grade == "F"
    assert unhealthy.nakamoto_coefficient == 1
    assert unhealthy.stale_validator_count == 2
    assert unhealthy.high_similarity_pairs_count == 1
    alert_codes = {a.code for a in unhealthy.alerts}
    assert "HIGH_STAKE_CONCENTRATION" in alert_codes
    assert "STALE_VALIDATORS" in alert_codes
    assert "WEIGHT_COPYING_RISK" in alert_codes
    assert "HIGH_ZERO_INCENTIVE" in alert_codes


def test_single_validator_gets_no_gini_bonus():
    neurons = [
        _make_neuron(0, stake=5000.0, emission=10.0, last_update=9990, validator_permit=True),
        _make_neuron(1, stake=0.0, emission=1.0, incentive=0.5, last_update=9990, validator_permit=False),
    ]
    res = analyze_subnet(
        netuid=3,
        name="SingleVal",
        symbol="α",
        block=10000,
        tempo=360,
        burn_tao=0.001,
        price_tao=0.01,
        moving_price_tao=0.01,
        owner_coldkey="5Own",
        max_uids=256,
        neurons=neurons,
    )
    assert res.health is not None
    assert res.health.decentralization_score <= 2.0
