let SNAPSHOT = null;
let SELECTED_NETUID = null;

const fmtInt = (n) => (n == null ? "—" : Number(n).toLocaleString("en-US"));
const fmtNum = (n, d = 2) => (n == null ? "—" : Number(n).toFixed(d));
const esc = (s) =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

function gradeClass(g) {
  return "grade-" + (g || "F");
}

function switchTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === "tab-" + tabId);
  });
}

function renderKPIs(data) {
  document.getElementById("snapshot-time").textContent = "UTC " + data.generated_at_utc.replace("T", " ").replace("Z", "");
  document.getElementById("kpi-mblock").textContent = "#" + fmtInt(data.mainnet_block);
  document.getElementById("kpi-msubnets").textContent =
    fmtInt(data.mainnet_total_subnets) + " subnets · " + fmtInt(data.summary.mainnet_total_neurons) + " neurons · Lock " + fmtNum(data.mainnet_subnet_reg_cost_tao, 1) + " τ";

  document.getElementById("kpi-tblock").textContent = "#" + fmtInt(data.testnet_block);
  document.getElementById("kpi-tsubnets").textContent =
    fmtInt(data.testnet_total_subnets) + " subnets · " + fmtInt(data.summary.testnet_total_neurons) + " neurons";

  const testEvm = (data.evm_rpc || []).find((e) => e.network === "testnet");
  if (testEvm && testEvm.ok) {
    document.getElementById("kpi-evm").textContent = "ONLINE";
    document.getElementById("kpi-evm").style.color = "#34d399";
    document.getElementById("kpi-evm-sub").textContent =
      "Block #" + fmtInt(testEvm.block_number) + " · " + fmtNum(testEvm.latency_ms, 0) + "ms";
  } else {
    document.getElementById("kpi-evm").textContent = "OFFLINE";
    document.getElementById("kpi-evm").style.color = "#fb7185";
  }

  document.getElementById("kpi-health").textContent = fmtNum(data.summary.avg_health_score, 1) + " / 100";
  document.getElementById("kpi-health-sub").textContent =
    data.summary.analyzed_subnet_count + " deep-dive mainnet subnets";

  document.getElementById("kpi-alerts").textContent = fmtInt(data.summary.total_alerts);
  document.getElementById("kpi-alerts-sub").textContent =
    data.summary.critical_alerts + " critical · " + data.summary.total_high_similarity_pairs + " high-sim weight pairs";
}

function renderAnalyzedTable() {
  if (!SNAPSHOT) return;
  const q = document.getElementById("mainnet-search").value.trim().toLowerCase();
  const sortKey = document.getElementById("mainnet-sort").value;

  let rows = [...SNAPSHOT.mainnet_analyzed_subnets];
  if (q) {
    rows = rows.filter(
      (s) =>
        String(s.netuid).includes(q) ||
        ("sn" + s.netuid).includes(q) ||
        s.name.toLowerCase().includes(q)
    );
  }

  const sorters = {
    score_desc: (a, b) => b.health.total_score - a.health.total_score,
    score_asc: (a, b) => a.health.total_score - b.health.total_score,
    netuid_asc: (a, b) => a.netuid - b.netuid,
    gini_desc: (a, b) => b.stake_gini - a.stake_gini,
    sim_desc: (a, b) => b.high_similarity_pairs_count - a.high_similarity_pairs_count,
    stale_desc: (a, b) => b.stale_validator_count - a.stale_validator_count,
  };
  rows.sort(sorters[sortKey] || sorters.score_desc);

  const tbody = document.getElementById("analyzed-tbody");
  tbody.innerHTML = rows
    .map((s) => {
      const h = s.health;
      const stalePill =
        s.stale_validator_count === 0
          ? '<span class="pill-ok">0 / ' + s.validator_count + "</span>"
          : '<span class="' + (s.stale_validator_ratio >= 0.3 ? "pill-crit" : "pill-warn") + '">' + s.stale_validator_count + " / " + s.validator_count + "</span>";
      const simPill =
        s.high_similarity_pairs_count === 0
          ? '<span class="pill-ok">0</span>'
          : '<span class="' + (s.high_similarity_pairs_count >= 5 ? "pill-crit" : "pill-warn") + '">' + s.high_similarity_pairs_count + "</span>";
      return (
        '<tr class="clickable-row" data-netuid="' + s.netuid + '">' +
        '<td class="name-cell">SN' + s.netuid + " · " + esc(s.name) + "</td>" +
        '<td><span class="badge ' + gradeClass(h.grade) + '">' + fmtNum(h.total_score, 1) + " (" + h.grade + ")</span></td>" +
        "<td>" + fmtNum(s.price_tao, 5) + " τ</td>" +
        "<td>" + fmtNum(s.burn_tao, 5) + "</td>" +
        "<td>" + s.validator_count + "</td>" +
        "<td>" + s.nakamoto_coefficient + "</td>" +
        "<td>" + fmtNum(s.stake_gini, 3) + "</td>" +
        "<td>" + stalePill + "</td>" +
        "<td>" + simPill + "</td>" +
        "<td>" + s.alerts.length + "</td>" +
        "</tr>"
      );
    })
    .join("");

  tbody.querySelectorAll("tr.clickable-row").forEach((tr) => {
    tr.addEventListener("click", () => {
      openInspector(Number(tr.dataset.netuid));
    });
  });
}

function renderHealthChart(subnets) {
  const sorted = [...subnets].sort((a, b) => b.health.total_score - a.health.total_score);
  const rowH = 34;
  const padL = 175;
  const padR = 70;
  const barMaxW = 640;
  const width = padL + barMaxW + padR;
  const height = sorted.length * rowH + 46;

  const colors = [
    { key: "decentralization_score", label: "Decentralization (30)", color: "#22d3ee" },
    { key: "emission_fairness_score", label: "Emission (20)", color: "#818cf8" },
    { key: "validator_liveness_score", label: "Liveness (20)", color: "#34d399" },
    { key: "neuron_activity_score", label: "Activity (15)", color: "#fbbf24" },
    { key: "consensus_diversity_score", label: "Diversity (15)", color: "#f472b6" },
  ];

  let svg = '<svg viewBox="0 0 ' + width + " " + height + '" width="100%" style="max-width:' + width + 'px;display:block;">';
  // Legend
  let lx = padL;
  colors.forEach((c) => {
    svg += '<rect x="' + lx + '" y="6" width="10" height="10" rx="2" fill="' + c.color + '"/>';
    svg += '<text x="' + (lx + 15) + '" y="15" fill="#8ea0b8" font-size="11" font-family="sans-serif">' + c.label + "</text>";
    lx += c.label.length * 6.4 + 26;
  });

  sorted.forEach((s, idx) => {
    const y = 34 + idx * rowH;
    const h = s.health;
    svg += '<text x="' + (padL - 10) + '" y="' + (y + 15) + '" text-anchor="end" fill="#e5edf8" font-size="12" font-family="monospace">SN' + s.netuid + " " + esc(s.name.slice(0, 14)) + "</text>";
    svg += '<rect x="' + padL + '" y="' + y + '" width="' + barMaxW + '" height="20" rx="4" fill="#1b263b"/>';

    let cx = padL;
    colors.forEach((c) => {
      const val = h[c.key] || 0;
      const w = (val / 100) * barMaxW;
      if (w > 0.5) {
        svg += '<rect x="' + cx.toFixed(1) + '" y="' + y + '" width="' + w.toFixed(1) + '" height="20" fill="' + c.color + '"><title>' + c.label + ": " + val + "</title></rect>";
        cx += w;
      }
    });
    svg += '<text x="' + (padL + barMaxW + 10) + '" y="' + (y + 15) + '" fill="#fff" font-size="12" font-weight="700" font-family="monospace">' + fmtNum(h.total_score, 1) + " (" + h.grade + ")</text>";
  });

  svg += "</svg>";
  document.getElementById("health-chart").innerHTML = svg;
}

function renderAllMainnetDirectory() {
  if (!SNAPSHOT) return;
  const q = document.getElementById("all-mainnet-search").value.trim().toLowerCase();
  let rows = SNAPSHOT.mainnet_subnets_overview;
  if (q) {
    rows = rows.filter((o) => String(o.netuid).includes(q) || o.name.toLowerCase().includes(q));
  }
  document.getElementById("all-mainnet-count").textContent = String(rows.length);
  document.getElementById("all-mainnet-tbody").innerHTML = rows
    .map(
      (o) =>
        "<tr><td>" + o.netuid + "</td><td class='name-cell'>" + esc(o.name) + "</td><td>" +
        fmtInt(o.neuron_count) + "</td><td>" + o.tempo + "</td><td>" + fmtNum(o.burn_tao, 6) +
        "</td><td><span class='pill-ok'>" + esc(o.state) + "</span></td></tr>"
    )
    .join("");
}

function openInspector(netuid) {
  SELECTED_NETUID = netuid;
  const select = document.getElementById("insp-select");
  select.value = String(netuid);
  renderInspector(netuid);
  switchTab("inspector");
}

function renderInspector(netuid) {
  if (!SNAPSHOT) return;
  const s = SNAPSHOT.mainnet_analyzed_subnets.find((x) => x.netuid === netuid) || SNAPSHOT.mainnet_analyzed_subnets[0];
  if (!s) return;

  document.getElementById("insp-title").textContent = "SN" + s.netuid + " — " + s.name + " (" + s.symbol + ")";
  document.getElementById("insp-meta").textContent =
    "Block #" + fmtInt(s.block) + " · Tempo " + s.tempo + " · Price " + fmtNum(s.price_tao, 6) + " τ · Burn " + fmtNum(s.burn_tao, 6) + " τ · UIDs " + s.num_uids + "/" + s.max_uids + " (" + fmtNum(s.utilization_ratio * 100, 1) + "%)";

  const h = s.health;
  document.getElementById("insp-score-hero").innerHTML =
    '<span class="score-big">' + fmtNum(h.total_score, 1) + '</span><span class="badge ' + gradeClass(h.grade) + '">Grade ' + h.grade + '</span><span class="muted">Nakamoto: ' + s.nakamoto_coefficient + " · Gini: " + fmtNum(s.stake_gini, 3) + "</span>";

  const bars = [
    { label: "Decentralization", val: h.decentralization_score, max: 30, color: "#22d3ee" },
    { label: "Emission Fairness", val: h.emission_fairness_score, max: 20, color: "#818cf8" },
    { label: "Validator Liveness", val: h.validator_liveness_score, max: 20, color: "#34d399" },
    { label: "Neuron Activity", val: h.neuron_activity_score, max: 15, color: "#fbbf24" },
    { label: "Consensus Diversity", val: h.consensus_diversity_score, max: 15, color: "#f472b6" },
  ];
  document.getElementById("insp-breakdown-chart").innerHTML = bars
    .map((b) => {
      const pct = Math.min(100, (b.val / b.max) * 100);
      return (
        '<div style="margin-bottom:10px;">' +
        '<div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;"><span>' + b.label + '</span><span style="font-family:monospace;">' + fmtNum(b.val, 1) + " / " + b.max + "</span></div>" +
        '<div style="height:8px;background:#0b0f17;border-radius:999px;overflow:hidden;"><div style="height:100%;width:' + pct.toFixed(1) + "%;background:" + b.color + ';"></div></div>' +
        "</div>"
      );
    })
    .join("");

  document.getElementById("insp-alerts").innerHTML =
    s.alerts.length === 0
      ? '<div class="alert-item info"><div class="alert-title">No Anomaly Alerts</div><div class="alert-detail">All health checks within threshold.</div></div>'
      : s.alerts
          .map(
            (a) =>
              '<div class="alert-item ' + esc(a.severity) + '"><div class="alert-title">[' + esc(a.severity.toUpperCase()) + "] " + esc(a.title) + '</div><div class="alert-detail">' + esc(a.detail) + "</div></div>"
          )
          .join("");

  document.getElementById("insp-validators-tbody").innerHTML = s.top_validators
    .map((v) => {
      const stale = v.blocks_since_update > s.stale_threshold_blocks;
      return (
        "<tr><td>" + v.uid + "</td><td>" + fmtInt(Math.round(v.total_stake)) + "</td><td>" +
        fmtNum(v.dividends, 4) + "</td><td>" + fmtNum(v.trust, 4) + "</td><td>" +
        '<span class="' + (stale ? "pill-crit" : "pill-ok") + '">' + fmtInt(v.blocks_since_update) + " blk</span></td></tr>"
      );
    })
    .join("");

  document.getElementById("insp-miners-tbody").innerHTML = s.top_miners
    .map(
      (m) =>
        "<tr><td>" + m.uid + "</td><td>" + fmtNum(m.incentive, 4) + "</td><td>" +
        fmtNum(m.consensus, 4) + "</td><td>" + fmtNum(m.trust, 4) + "</td><td>" +
        fmtNum(m.emission, 4) + "</td></tr>"
    )
    .join("");

  document.getElementById("insp-sim-meta").textContent = s.weights_available
    ? s.weight_vectors_count + " public validator weight vectors analyzed · Mean pairwise cosine: " + fmtNum(s.mean_pairwise_cosine, 4) + " · " + s.high_similarity_pairs_count + " pairs ≥ " + s.high_similarity_threshold
    : "Only " + s.weight_vectors_count + " weight vector(s) publicly exposed (commit-reveal / timelocked). Trust-consensus divergence: " + fmtNum(s.trust_consensus_divergence, 4);

  document.getElementById("insp-sim-tbody").innerHTML =
    s.top_similarity_pairs.length === 0
      ? '<tr><td colspan="4" class="muted">No high-similarity pairs detected above threshold.</td></tr>'
      : s.top_similarity_pairs
          .map(
            (p) =>
              "<tr><td>UID " + p.uid_a + "</td><td>UID " + p.uid_b + "</td><td>" +
              '<span class="pill-crit">' + fmtNum(p.cosine_similarity, 4) + "</span></td><td>" +
              p.shared_targets + "</td></tr>"
          )
          .join("");
}

function renderTestnet() {
  if (!SNAPSHOT) return;
  document.getElementById("evm-cards").innerHTML = (SNAPSHOT.evm_rpc || [])
    .map(
      (e) =>
        '<div class="evm-card"><div class="evm-head"><strong>' + esc(e.network.toUpperCase()) + " EVM RPC</strong>" +
        '<span class="' + (e.ok ? "pill-ok" : "pill-crit") + '">' + (e.ok ? "ONLINE" : "ERROR") + "</span></div>" +
        '<div class="evm-url">' + esc(e.endpoint) + "</div>" +
        '<div class="evm-stats"><span>Chain ID: <strong>' + (e.chain_id ?? "—") + "</strong></span><span>Block: <strong>#" + fmtInt(e.block_number) + "</strong></span><span>Latency: <strong>" + fmtNum(e.latency_ms, 0) + "ms</strong></span></div></div>"
    )
    .join("");

  const q = document.getElementById("testnet-search").value.trim().toLowerCase();
  const sortKey = document.getElementById("testnet-sort").value;
  let rows = [...SNAPSHOT.testnet_subnets_overview];
  if (q) {
    rows = rows.filter((o) => String(o.netuid).includes(q) || o.name.toLowerCase().includes(q));
  }
  if (sortKey === "neurons_desc") rows.sort((a, b) => b.neuron_count - a.neuron_count);
  else if (sortKey === "burn_desc") rows.sort((a, b) => b.burn_tao - a.burn_tao);
  else rows.sort((a, b) => a.netuid - b.netuid);

  document.getElementById("testnet-count").textContent = String(rows.length);
  document.getElementById("testnet-tbody").innerHTML = rows
    .slice(0, 200)
    .map(
      (o) =>
        "<tr><td>" + o.netuid + "</td><td class='name-cell'>" + esc(o.name) + "</td><td>" +
        fmtInt(o.neuron_count) + "</td><td>" + o.tempo + "</td><td>" + fmtNum(o.burn_tao, 6) +
        "</td><td><span class='pill-ok'>" + esc(o.state) + "</span></td></tr>"
    )
    .join("");
}

async function init() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      navigator.clipboard?.writeText(btn.dataset.copy || "");
      btn.textContent = "Copied!";
      setTimeout(() => (btn.textContent = "Copy"), 1200);
    });
  });

  const resp = await fetch("./data/snapshot.json");
  SNAPSHOT = await resp.json();

  renderKPIs(SNAPSHOT);
  renderAnalyzedTable();
  renderHealthChart(SNAPSHOT.mainnet_analyzed_subnets);
  renderAllMainnetDirectory();

  const sel = document.getElementById("insp-select");
  sel.innerHTML = SNAPSHOT.mainnet_analyzed_subnets
    .map((s) => '<option value="' + s.netuid + '">SN' + s.netuid + " — " + esc(s.name) + " (" + fmtNum(s.health.total_score, 1) + ")</option>")
    .join("");
  sel.addEventListener("change", () => renderInspector(Number(sel.value)));
  const params = new URLSearchParams(window.location.search);
  const qNetuid = Number(params.get("netuid"));
  const qTab = params.get("tab");
  if (SNAPSHOT.mainnet_analyzed_subnets.length > 0) {
    const initialNetuid = SNAPSHOT.mainnet_analyzed_subnets.some((s) => s.netuid === qNetuid)
      ? qNetuid
      : SNAPSHOT.mainnet_analyzed_subnets[0].netuid;
    sel.value = String(initialNetuid);
    renderInspector(initialNetuid);
  }
  if (qTab && ["mainnet", "inspector", "testnet", "cli"].includes(qTab)) {
    switchTab(qTab);
  }

  renderTestnet();

  document.getElementById("mainnet-search").addEventListener("input", renderAnalyzedTable);
  document.getElementById("mainnet-sort").addEventListener("change", renderAnalyzedTable);
  document.getElementById("all-mainnet-search").addEventListener("input", renderAllMainnetDirectory);
  document.getElementById("testnet-search").addEventListener("input", renderTestnet);
  document.getElementById("testnet-sort").addEventListener("change", renderTestnet);
}

init().catch((err) => {
  console.error("Failed to load snapshot:", err);
  document.getElementById("snapshot-time").textContent = "Snapshot load error";
});
