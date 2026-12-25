# TaoPulse — Go-to-Market & Sustainability Plan

## 1. Problem & Target Users

As Bittensor scales past 140+ mainnet subnets and 780+ testnet subnets under Dynamic TAO (dTAO), on-chain telemetry is fragmented across raw Substrate queries and price-only explorers. Builders and participants lack an open-source, auditable consensus health tool.

**Primary Target Segments:**
1. **Subnet Owners & Core Teams:** Need continuous alerts when validator stake centralizes (Nakamoto ≤ 2), validators go stale, or weight-copying clusters emerge.
2. **Validators & Nominators / Delegators:** Need objective, reproducible health scores before allocating TAO/alpha stake or auditing peer validator liveness.
3. **Miners & Hackathon Builders:** Need a zero-setup Testnet Explorer showing live `test.finney.opentensor.ai` burn costs, neuron slots, and Testnet EVM RPC (Chain ID `945`) status.

## 2. Distribution & Growth Channels

- **Open-Source Developer Adoption (Zero CAC):** Publish `taopulse` on GitHub and PyPI with `--json-out` CLI support so subnet repos can drop TaoPulse directly into GitHub Actions health checks.
- **Bittensor Ecosystem Channels:** Share live weekly subnet health & weight-copying digests in Bittensor Discord, subnet-specific Discord/Telegram channels, and X (`@opentensor` / Bittensor builder community).
- **Zero-Cost Public Dashboard:** Host the live auto-refreshing GitHub Pages dashboard + public `snapshot.json` endpoint so anyone can inspect subnets without running local nodes or paying RPC fees.

## 3. Sustainability & Open-Core Model

- **Core CLI, Analyzer & Public Dashboard (100% MIT Open Source):** Forever free to run locally or self-host via GitHub Actions.
- **Hosted Pro / Team Tier (Post-Hackathon):** Managed historical time-series retention (90-day stake/weight drift), sub-minute archive-node indexing, and real-time PagerDuty/Discord/Telegram anomaly webhooks for institutional validators and subnet treasuries.
- **Ecosystem Grants:** Eligible for Opentensor / Bittensor developer tooling grants to expand EVM precompile observability and commit-reveal weight analytics.
