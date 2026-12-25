# TaoPulse — Bittensor Subnet Health, Consensus & Testnet Monitor

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](pyproject.toml)
[![Bittensor SDK v11](https://img.shields.io/badge/Bittensor-v11_dTAO-emerald.svg)](https://docs.bittensor.com)

**TaoPulse** is an open-source developer tool, CLI, and live web dashboard for monitoring **Bittensor subnet decentralization, validator liveness, weight-copying anomalies, and Testnet / EVM RPC health** — powered 100% by live on-chain queries against public Bittensor mainnet (`finney`), testnet (`test`), and EVM JSON-RPC endpoints (Testnet Chain ID `945`, Mainnet Chain ID `964`).

Built for the **2026 Bittensor Global Hackathon — Track 2 (Developer Tools & Infrastructure)**.

- **Live Dashboard & Testnet Explorer:** https://abcliu110.github.io/taopulse/
- **Live JSON Snapshot API:** https://abcliu110.github.io/taopulse/data/snapshot.json
- **Narrated Demo Video (1080p MP4):** https://github.com/abcliu110/taopulse/releases/tag/v0.1.0
- **Go-to-Market Plan:** [GTM.md](GTM.md)

---

## Why TaoPulse?

Under Bittensor's Dynamic TAO (dTAO) architecture, subnet owners, validators, miners, and delegators need verifiable, programmatic visibility into:
1. **Stake Centralization:** How many validators actually control ≥51% of stake (Nakamoto coefficient & stake Gini)?
2. **Weight-Copying & Consensus Clustering:** Which validator pairs submit near-identical weight vectors (sparse pairwise cosine similarity ≥ 0.95 across ≥2 shared targets)?
3. **Validator Staleness:** Which validators with active `validator_permit` have stopped updating weights beyond `max(3 × tempo, 1000)` blocks?
4. **Testnet & EVM Readiness:** Live Substrate testnet subnet directory (780+ subnets, burn costs in testTAO) alongside Testnet EVM RPC (Chain ID `945`) latency and block sync status.

---

## Architecture

```text
┌────────────────────────────────────────────────────────────────────┐
│                    Public Bittensor Endpoints                      │
│  Finney Mainnet (WS)  ·  Testnet (WS)  ·  EVM RPC (ID 945 & 964)   │
└───────────────────────────────┬────────────────────────────────────┘
                                │ bittensor SDK v11 + JSON-RPC
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                taopulse Python Package (src/taopulse/)             │
│  collector.py  ──►  analyzer.py (Gini, Nakamoto, Cosine, Score)    │
│                         │                                          │
│                         ▼                                          │
│                     cli.py (Rich tables + JSON export)             │
└───────────────┬────────────────────────────────┬───────────────────┘
                │                                │
                ▼                                ▼
     Developer Terminal / CI          web/data/snapshot.json
    (taopulse scan / subnet /       (Auto-refreshed via GitHub Actions)
     testnet-explorer / export)                  │
                                                 ▼
                                    GitHub Pages SPA Dashboard
                                   (Health Explorer, Deep-Dive
                                    Inspector, Testnet Explorer)
```

---

## Installation

```bash
git clone https://github.com/abcliu110/taopulse.git
cd taopulse
pip install -e ".[dev]"
```

## CLI Usage

```bash
# 1. Scan all live mainnet subnets sorted by neuron count
taopulse scan --network finney --limit 20

# 2. Deep-dive health, stake decentralization, and weight-copying audit for a subnet
taopulse subnet 1 --network finney

# 3. Inspect Bittensor Testnet subnets + Testnet EVM RPC (Chain ID 945)
taopulse testnet-explorer --limit 20

# 4. Export full live mainnet + testnet + EVM RPC JSON snapshot
taopulse export --out web/data/snapshot.json --netuids 1,3,4,8,9,13,18,19,51,64
```

Every command supports `--json-out` for piping into CI/CD pipelines, Prometheus exporters, or Discord/Telegram bots.

---

## Transparent Health Score Methodology (0–100)

| Component | Max Points | Formula / Basis |
|---|---:|---|
| **Decentralization** | 30 | `min(nakamoto / 10, 1) * 15` + `(1 - stake_gini) * 15` (Gini bonus = `0` when `validator_count <= 1`) |
| **Emission Fairness** | 20 | `(1 - top5_emission_share) * 20` |
| **Validator Liveness** | 20 | `(1 - stale_validator_ratio) * 20` where stale means `blocks_since_update > max(3 * tempo, 1000)` |
| **Neuron Activity** | 15 | `(1 - inactive_neuron_ratio) * 15` |
| **Consensus Diversity** | 15 | When ≥2 weight vectors are exposed: `(1 - high_sim_pair_ratio) * 10 + (1 - mean_cosine) * 5`; otherwise transparent fallback to `(1 - mean(|trust - consensus|)) * 15` |

Grades: **A** (≥80), **B** (65–79.9), **C** (50–64.9), **D** (35–49.9), **F** (<35).

---

## Testing

```bash
pytest -v
```

The test suite (`tests/`) verifies Gini, Nakamoto, top-K emission share, sparse cosine similarity, weight-copying detection, single-validator centralization edge cases, CLI commands, and live `snapshot.json` schema integrity.

---

## Roadmap

- **v0.1 (Hackathon Prototype):** Live Finney + Testnet + EVM RPC collector, 5-component health score, weight-copying cosine detector, Rich CLI, GitHub Pages SPA dashboard, GitHub Actions auto-refresh.
- **v0.2 (Historical Drift & Alerts):** Time-series tracking of Nakamoto/Gini drift and webhook alerts (Discord / Telegram / Slack) for subnet owners and validators.
- **v0.3 (EVM Precompile & Subtensor SDK Integration):** Staking precompile inspection on Bittensor EVM (Chain IDs 945 & 964) and PyPI package release.

## License

MIT License — see [LICENSE](LICENSE).
