/* Naturals · Digital Governance — SPA logic (vanilla, no deps) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtTime = (ts) => (ts || "").slice(11, 19);

let OVERVIEW = null, OUTLETS = [], TASKS = [], TASK_FILTER = "all";
let CITY_FILTER = "", RUNNING = false;

/* ───────────────────────── helpers ───────────────────────── */
function toast(msg, kind = "ok") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function scoreColor(v) {
  if (v >= 85) return "var(--green)";
  if (v >= 70) return "var(--blue)";
  if (v >= 55) return "var(--amber)";
  if (v >= 40) return "var(--maj)";
  return "var(--red)";
}

function gaugeSVG(score, grade) {
  const r = 46, c = 2 * Math.PI * r, off = c * (1 - score / 100);
  return `<div class="gauge">
    <svg width="112" height="112">
      <circle cx="56" cy="56" r="${r}" fill="none" stroke="#0a1120" stroke-width="11"/>
      <circle cx="56" cy="56" r="${r}" fill="none" stroke="${scoreColor(score)}"
        stroke-width="11" stroke-linecap="round"
        stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/>
    </svg>
    <div class="txt"><div><b>${score}</b><span>GRADE ${grade}</span></div></div>
  </div>`;
}

/* ───────────────────────── tabs ───────────────────────── */
$$("#tabs .tab-btn").forEach(b => b.addEventListener("click", () => {
  $$("#tabs .tab-btn").forEach(x => x.classList.remove("active"));
  $$("main .tab").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  $(`#tab-${b.dataset.tab}`).classList.add("active");
}));

/* ───────────────────────── overview ───────────────────────── */
async function loadOverview() {
  const gov = await (await fetch("/api/overview")).json();
  OVERVIEW = gov;
  const m = gov.mother || {};
  $("#mother-line").textContent =
    `${m.name || "—"} HQ · ${m.total_outlets || "?"}+ outlets · ` +
    `${gov.outlets_analysed || 0} onboarded · ${gov.outlet_count || ""} in pilot`;
  $("#backend-chip").textContent =
    gov.backend ? `backend: ${gov.backend}` : "backend: —";

  const h = gov.health || {}, k = gov.kpis || {};
  $("#kpis").innerHTML = [
    card("g", `${h.average ?? "—"}/100`, "Network health",
      `median ${h.median ?? "—"} · best ${h.best ?? "—"} · worst ${h.worst ?? "—"}`),
    card("r", k.at_risk_outlets ?? "—", "At-risk outlets",
      `policy: score < ${(m.governance_policies || {}).min_health_score ?? 60}`),
    card("r", k.critical_gaps ?? "—", "Critical gaps", "network-wide open findings"),
    card("v", k.avg_ai_visibility ?? "—", "AI visibility",
      "avg index across outlets"),
    card("a", `${k.avg_share_of_voice ?? "—"}%`, "Paid share of voice",
      "your slice of local ad demand"),
    card("", k.recoverable_points ?? "—", "Points recoverable",
      `${k.systemic_issues ?? 0} systemic issues`),
  ].join("");

  // network root causes
  const rcs = gov.root_causes_network || [];
  $("#net-rootcauses").innerHTML = rcs.length ? rcs.slice(0, 6).map(r => `
    <div class="rc-item">
      <div class="h"><span>${esc(r.title)}</span>
        <span class="pct">${r.outlets} outlets · ${r.pct}%</span></div>
      <div class="pctbar"><i style="width:${r.pct}%"></i></div>
    </div>`).join("") : `<div class="empty">run the network audit to see causal chains</div>`;

  // systemic
  const sys = gov.systemic_issues || [];
  $("#systemic").innerHTML = sys.length ? sys.slice(0, 8).map(s => `
    <div class="sys-item"><span>${esc(s.title)}</span>
      <span class="n">${s.affected}/${gov.outlets_analysed} · ${s.pct}%</span></div>
  `).join("") : `<div class="empty">no network-wide patterns yet</div>`;

  // distribution
  const d = h.distribution || { A: 0, B: 0, C: 0, D: 0, E: 0, F: 0 };
  const max = Math.max(1, ...Object.values(d));
  $("#dist").innerHTML = Object.entries(d).map(([g, n]) => `
    <div class="col">
      <div class="bar" style="height:${(n / max) * 74}px;
        background:linear-gradient(180deg,${scoreColor({ A: 95, B: 85, C: 75, D: 65, E: 52, F: 20 }[g])},#123)"></div>
      <div class="g">${g}</div><div class="c">${n}</div>
    </div>`).join("");

  // automation
  $("#rules").innerHTML = (gov.automation_rules || []).map(r => `
    <div class="rule ${r.status}">
      <div class="h"><b>${esc(r.id)}. ${esc(r.name)}</b>
        <span class="rtype ${r.type}">${r.type}</span></div>
      <div class="cond">${esc(r.condition || r.cadence || "—")}</div>
      <p>${esc(r.action)}</p>
      <div class="meta">
        <span class="st ${r.status}">${r.status}${r.matches ? ` · ${r.matches} outlets` : ""}</span>
        <span>next: ${esc(r.next_run || "—")}</span>
      </div>
    </div>`).join("");

  // policies
  const pol = m.governance_policies || {};
  $("#policies").innerHTML = Object.entries(pol).map(([k2, v]) => `
    <div class="pol"><div class="k">${esc(k2.replace(/_/g, " "))}</div>
      <div class="v">${Array.isArray(v) ? v.join(", ") : esc(String(v))}</div></div>
  `).join("");

  // runs + store
  const log = gov.run_log || {};
  renderRuns(log.runs || []);
  renderStore(log.stats || {});

  // summon outlet selector
  const sel = $("#summon-outlet");
  const keep = sel.value;
  sel.innerHTML = OUTLETS.map(o =>
    `<option value="${o.id}">${esc(o.name)}</option>`).join("") || "";
  if (keep) sel.value = keep;
}

function card(cls, val, lbl, foot) {
  return `<div class="kpi ${cls}"><div class="val">${val}</div>
    <div class="lbl">${esc(lbl)}</div><div class="foot">${esc(foot || "")}</div></div>`;
}

function renderRuns(runs) {
  $("#runs").innerHTML = runs.length ? runs.map(r => `
    <div class="run">
      <span class="st ${r.status}">${r.status}</span>
      <div class="id">${esc(r.run_id)}</div>
      <div class="meta">${esc(r.backend)} · ${esc(r.kind)} · ${fmtTime(r.started_at)}
        ${r.detail ? "· " + esc(r.detail) : ""}</div>
    </div>`).join("") : `<div class="empty">no runs yet</div>`;
}

function renderStore(stats) {
  const t = stats.tasks || {}, r = stats.runs || {};
  const n = (o) => Object.values(o).reduce((a, b) => a + b, 0);
  $("#store-stats").innerHTML = `
    <div><b>${n(t)}</b><span>task events</span></div>
    <div><b>${n(r)}</b><span>runs</span></div>
    <div><b style="color:var(--green)">${t.done || 0}</b><span>done</span></div>
    <div><b style="color:var(--red)">${t.failed || 0}</b><span>failed</span></div>`;
}

/* ───────────────────────── outlets ───────────────────────── */
async function loadOutlets() {
  OUTLETS = await (await fetch("/api/outlets")).json();
  const cities = [...new Set(OUTLETS.map(o => o.city))].sort();
  $("#city-filters").innerHTML =
    [`<button class="chip ${CITY_FILTER ? "" : "active"}" data-city="">all</button>`]
      .concat(cities.map(c =>
        `<button class="chip ${CITY_FILTER === c ? "active" : ""}"
          data-city="${esc(c)}">${esc(c)}</button>`)).join("");
  $$("#city-filters .chip").forEach(b => b.addEventListener("click", () => {
    CITY_FILTER = b.dataset.city; loadOutlets();
  }));
  renderOutlets();
}

function renderOutlets() {
  const list = OUTLETS.filter(o => !CITY_FILTER || o.city === CITY_FILTER);
  $("#outlet-grid").innerHTML = list.map(o => {
    const s = o.health;
    const grade = o.grade || "–";
    const rc = o.root_causes ?? 0, sp = o.specialists ?? 0;
    return `<div class="outlet" data-id="${o.id}">
      <div class="top">
        <div>
          <div class="nm">${esc(o.name)}</div>
          <div class="meta">${esc(o.code)} · ${esc(o.area)}, ${esc(o.city)}
            ${o.manager ? "· " + esc(o.manager) : ""}</div>
        </div>
        <div class="grade ${grade}">${grade}</div>
      </div>
      <div class="row">
        <div class="score" style="color:${s != null ? scoreColor(s) : "var(--dim)"}">
          ${s != null ? s : "—"}<small>/100</small></div>
        <div class="tags">
          ${o.status !== "active" ? `<span class="tag">${esc(o.status)}</span>` : ""}
          ${rc ? `<span class="tag rc">${rc} root cause${rc > 1 ? "s" : ""}</span>` : ""}
          ${sp ? `<span class="tag sp">${sp}× specialist</span>` : ""}
        </div>
      </div>
      <div class="mini-bar"><i style="width:${s ?? 0}%;
        background:${scoreColor(s ?? 0)}"></i></div>
    </div>`;
  }).join("") || `<div class="empty">no outlets</div>`;
  $$("#outlet-grid .outlet").forEach(el =>
    el.addEventListener("click", () => openDrawer(el.dataset.id)));
}

/* ───────────────────────── task stream ───────────────────────── */
function agentClass(agent) {
  if ((agent || "").startsWith("specialist")) return "specialist";
  if (["governance", "pipeline", "supervisor", "root_cause"].includes(agent))
    return "governance";
  return "core";
}

function taskMatches(t) {
  if (TASK_FILTER === "all") return true;
  if (TASK_FILTER === "failed") return t.status === "failed";
  if (TASK_FILTER === "specialist") return agentClass(t.agent) === "specialist";
  if (TASK_FILTER === "governance") return agentClass(t.agent) === "governance";
  if (TASK_FILTER === "core") return agentClass(t.agent) === "core";
  return true;
}

function renderStream() {
  const list = TASKS.filter(taskMatches).slice(-260).reverse();
  $("#stream").innerHTML = list.map(t => `
    <div class="task ${t.status}">
      <span class="t">${fmtTime(t.ts)}</span>
      <span class="dot"></span>
      <span class="agent">${esc(t.agent.replace(/^specialist\./, "⚙ "))}
        ${t.salon_id ? `<span class="salon">· ${esc(t.salon_id)}</span>` : ""}</span>
      <span class="st ${t.status}">${t.status}</span>
      ${t.detail ? `<span class="detail">${esc(t.detail)}</span>` : ""}
    </div>`).join("") || `<div class="empty">waiting for events…</div>`;
}

function pushTask(t) {
  if (TASKS.length && t.id <= TASKS[TASKS.length - 1].id) return;
  TASKS.push(t);
  if (TASKS.length > 1500) TASKS = TASKS.slice(-1000);
  renderStream();
  if (t.agent === "governance" && t.status === "done") {
    toast(`Network audit complete — ${t.detail || ""}`);
    setRunning(false);
    loadOverview(); loadOutlets();
    if (t.detail.includes("at risk")) $("#ops-badge").textContent = "";
  }
  if (t.status === "failed") {
    toast(`failed: ${t.agent} — ${t.detail}`, "err");
    $("#ops-badge").textContent = ($("#ops-badge").textContent | 0) + 1;
  }
  const openId = $("#drawer-back").dataset.open;
  if (openId && t.salon_id === openId && (t.status === "done" || t.status === "failed")) {
    // refresh drawer task list cheaply
    refreshDrawerTasks(openId);
  }
}

function connectSSE() {
  const es = new EventSource("/api/stream?after=" +
    (TASKS.length ? TASKS[TASKS.length - 1].id : 0));
  es.onmessage = (e) => { try { pushTask(JSON.parse(e.data)); } catch (_) {} };
  es.onerror = () => { $("#live-dot").style.opacity = ".3"; };
  es.onopen = () => { $("#live-dot").style.opacity = "1"; };
}

$$("#task-filters .chip").forEach(b => b.addEventListener("click", () => {
  $$("#task-filters .chip").forEach(x => x.classList.remove("active"));
  b.classList.add("active"); TASK_FILTER = b.dataset.f; renderStream();
}));

/* ───────────────────────── sub-agents tab ───────────────────────── */
async function loadAgents() {
  const [core, specs] = await Promise.all([
    fetch("/api/core_agents").then(r => r.json()),
    fetch("/api/specialists").then(r => r.json()),
  ]);
  $("#core-agents").innerHTML = core.map(a => `
    <div class="pcard"><span class="ph">PHASE ${a.phase}</span>
      <div class="ic">${a.icon}</div><h3>${esc(a.name)}</h3>
      <p>${esc(a.description)}</p></div>`).join("");
  $("#specialists").innerHTML = specs.map(s => `
    <div class="spec" data-key="${s.key}">
      <div class="h"><span class="ic">${s.icon}</span><b>${esc(s.label)}</b></div>
      <p>${esc(s.description)}</p>
      <div class="trig">⚖ ${esc(s.triggers)}</div>
      <div class="act">
        <select class="spec-outlet">${OUTLETS.map(o =>
          `<option value="${o.id}">${esc(o.name)}</option>`).join("")}</select>
        <button class="btn sm primary summon-btn">Summon</button>
      </div>
    </div>`).join("");
  $$(".summon-btn").forEach(b => b.addEventListener("click", async () => {
    const card = b.closest(".spec");
    const outlet = card.querySelector(".spec-outlet").value ||
      $("#summon-outlet").value;
    const spec = card.dataset.key;
    b.disabled = true; b.textContent = "Summoning…";
    try {
      const r = await fetch("/api/summon", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ salon_id: outlet, specialist: spec }),
      });
      const j = await r.json();
      if (j.error) toast(j.error, "err");
      else {
        toast(`⚙ ${spec} specialist summoned → ${outlet}`);
        setTimeout(() => { loadOverview(); loadOutlets();
          if ($("#drawer-back").dataset.open === outlet) openDrawer(outlet); },
          2500);
      }
    } catch (e) { toast(String(e), "err"); }
    b.disabled = false; b.textContent = "Summon";
  }));
}

/* ───────────────────────── drawer ───────────────────────── */
async function openDrawer(id) {
  const back = $("#drawer-back");
  back.hidden = false; back.dataset.open = id;
  $("#drawer-body").innerHTML = `<div class="empty">loading ${esc(id)}…</div>`;
  try {
    const d = await (await fetch(`/api/outlet/${id}`)).json();
    if (back.dataset.open !== id) return;
    $("#drawer-body").innerHTML = renderDrawer(d);
    wireDrawer(d);
  } catch (e) {
    $("#drawer-body").innerHTML = `<div class="err">${esc(e)}</div>`;
  }
}

async function refreshDrawerTasks(id) {
  // lightweight: only refresh if user still has this drawer open
  if ($("#drawer-back").dataset.open !== id) return;
}

function renderDrawer(d) {
  const r = d.report, o = d.outlet || {};
  if (!r) return `<div class="err">No report yet for ${esc(o.id || "")} — summon an
    agent or run the network audit first.</div>`;
  const h = r.health, sal = r.salon;
  const ai = (r.agents.seo_aeo_geo || {}).findings?.ai_visibility || {};
  const hyp = (r.agents.seo_aeo_geo || {}).findings?.hyperlocal || {};
  const ads = r.ads?.findings || r.agents.hyperlocal_ads?.findings || {};
  const growth = (r.agents.growth_strategy || {}).findings || {};

  const sevIcon = { critical: "🔴", major: "🟠", minor: "🟡", info: "🔵" };

  // gaps merged
  const gaps = [], seen = new Set();
  Object.values(r.agents || {}).forEach(a => (a.gaps || []).forEach(g => {
    if (seen.has(g.id)) return; seen.add(g.id); gaps.push(g);
  }));
  const order = { critical: 0, major: 1, minor: 2, info: 3 };
  gaps.sort((a, b) => order[a.severity] - order[b.severity] ||
    (b.score_impact || 0) - (a.score_impact || 0));

  // battlecards
  const spec = r.agents["specialist.competitor"];
  const cards = spec?.findings?.battlecards || [];

  // rankings
  const ranks = hyp.rankings || [];

  // plan buckets
  const plan = growth.action_plan || {};

  return `
  <div class="d-head">
    ${gaugeSVG(h.overall, h.grade)}
    <div class="d-title">
      <h1>${esc(sal.name)}</h1>
      <div class="meta">${esc(o.outlet_code || "")} · ${esc(sal.area)}, ${esc(sal.city)}
        · manager ${esc(o.manager || "—")} · ${esc(r.generated_at)}</div>
      <div class="d-kpis">
        <span class="k">Band <b>${esc(h.band)}</b></span>
        <span class="k">Urgency <b style="color:var(--red)">${r.overall_priority_score}</b></span>
        <span class="k">AI visibility <b>${ai.index ?? "—"}${ai.grade ? " · " + esc(ai.grade) : ""}</b></span>
        <span class="k">Hyperlocal top-10 <b>${hyp.top10_count ?? 0}/${hyp.keywords_tracked ?? 0}</b></span>
        <span class="k">Ad readiness <b>${ads.ad_readiness?.score ?? "—"}${ads.ad_readiness?.grade ? " · " + esc(ads.ad_readiness.grade) : ""}</b></span>
        <span class="k">SOV <b>${ads.share_of_voice_pct ?? 0}%</b></span>
      </div>
    </div>
  </div>

  ${r.executive_summary ? `<div class="d-sec"><h2>📋 Executive summary</h2>
    <div class="why" style="border-color:rgba(76,194,255,.35);
      background:rgba(76,194,255,.05)">
      <div style="color:#cfdcf2;font-size:13.4px">${esc(r.executive_summary)}</div>
    </div></div>` : ""}

  <div class="d-sec"><h2>🔍 Why is it underperforming?
    <span class="hint">${(r.root_causes || []).length} causal chains</span></h2>
    ${(r.root_causes || []).map(rc => `
      <div class="why">
        <div class="h"><span>${sevIcon[rc.severity] || ""} ${esc(rc.title)}</span>
          <span class="st ${rc.severity === "critical" ? "failed" :
            rc.severity === "major" ? "summoned" : "running"}">
            ${esc(rc.category)} · ${esc(rc.severity)}</span></div>
        <ol>${(rc.chain || []).map(step => `<li>${esc(step)}</li>`).join("")}</ol>
        <div class="ev">${(rc.evidence || []).map(e =>
          `<span>${esc(e)}</span>`).join("")}</div>
        <div class="impact">💼 ${esc(rc.business_impact)}
          ${rc.fixes?.length ? `· fixes: ${rc.fixes.slice(0, 4).map(esc).join(", ")}` : ""}</div>
      </div>`).join("") || `<div class="empty">no root causes flagged</div>`}
  </div>

  <div class="d-sec"><h2>🩺 Health score breakdown</h2>
    <div class="dims">${(h.dimensions || []).map(dm => `
      <div class="dim"><span>${esc(dm.label)}</span>
        <span class="track"><i style="width:${dm.score}%;
          background:${scoreColor(dm.score)}"></i></span>
        <span class="v">${dm.score}/100</span></div>`).join("")}</div>
  </div>

  <div class="d-sec"><h2>🧩 Gaps <span class="hint">${gaps.length} unique findings</span></h2>
    ${gaps.slice(0, 40).map(g => `
      <div class="gap ${g.severity}">
        <div class="h">${sevIcon[g.severity] || ""} ${esc(g.title)}
          <span class="chip">${esc(g.channel)}</span>
          <span class="chip">${esc(g.effort)} effort</span>
          <span class="mg">P${g.priority ?? "·"} · +${g.score_impact || 0} pts</span></div>
        <p>${esc(g.description)}</p>
        <div class="fix"><b>Fix →</b> ${esc(g.recommendation)}</div>
      </div>`).join("")}
  </div>

  <div class="d-sec"><h2>📡 Hyperlocal rankings
    <span class="hint">${esc(hyp.provider || "")} · ${esc(hyp.note || "")}</span></h2>
    <table><tr><th>Keyword</th><th class="num">Position</th></tr>
    ${ranks.map(rk => `<tr><td>${esc(rk.keyword)}</td>
      <td class="num"><span class="pos ${
        rk.position && rk.position <= 10 ? "top" :
        rk.position ? "mid" : "none"}">${
        rk.position ? "▲ " + rk.position : "not found"}</span></td></tr>`).join("")}
    </table>
  </div>

  <div class="d-sec"><h2>📣 Hyperlocal ads</h2>
    ${ads.ad_readiness ? `
    <div class="ad-grid">
      <div class="ad-card"><b>${ads.ad_readiness.score}</b>
        <span>ad readiness · ${esc(ads.ad_readiness.grade || "")}</span></div>
      <div class="ad-card"><b>${ads.share_of_voice_pct ?? 0}%</b>
        <span>share of voice</span></div>
      <div class="ad-card"><b>${esc(ads.our_spend_band || "—")}</b>
        <span>our est. spend band</span></div>
      <div class="ad-card"><b>${ads.gbp_offer_posts_30d ?? 0}</b>
        <span>GBP offers (30d)</span></div>
    </div>
    <h3 style="margin-bottom:8px">SOV war table</h3>
    ${(ads.sov_breakdown || []).map(s => `
      <div class="sov-row ${s.name === sal.name ? "you" : ""}">
        <span>${esc(s.name)}${s.name === sal.name ? " (you)" : ""}</span>
        <span class="track"><i style="width:${s.share_pct}%"></i></span>
        <span class="v">${s.share_pct}%</span></div>`).join("") || ""}
    <h3 style="margin:12px 0 7px">Tracking tags</h3>
    <div class="tags">${Object.entries(ads.tracking_tags || {}).map(([k, v]) =>
      `<span class="tag" style="${v ? "color:var(--green);border-color:rgba(46,229,157,.4)"
        : "color:var(--crit);border-color:rgba(255,93,115,.4)"}">
        ${v ? "✓" : "✗"} ${esc(k.replace(/_/g, " "))}</span>`).join("")}</div>
    ` : `<div class="empty">no ads intelligence</div>`}
  </div>

  <div class="d-sec"><h2>🏁 Competitor battlecards</h2>
    ${cards.length ? `<table>
      <tr><th>Rival</th><th class="num">Score</th><th>Threat</th>
        <th>Strengths</th><th>How to beat</th></tr>
      ${cards.map(c => `<tr>
        <td><b>${esc(c.name)}</b><div class="hint">${esc(c.website || "")}</div></td>
        <td class="num">${c.digital_score ?? c.health_score ?? "—"}</td>
        <td><span class="st ${c.threat_level === "high" ? "failed" :
          c.threat_level === "medium" ? "summoned" : "done"}">
          ${esc(c.threat_level || "—")}</span></td>
        <td>${esc((c.strengths || []).slice(0, 3).join(", ") || "—")}</td>
        <td>${esc((c.how_to_beat || [])[0] || c.weaknesses?.join(", ") || "—")}</td>
      </tr>`).join("")}</table>` : `<div class="empty">no battlecards — summon
        the Competitor specialist</div>`}
  </div>

  <div class="d-sec"><h2>🚀 Action plan
    <span class="hint">urgency ${r.overall_priority_score}/100 ·
    +${growth.estimated_points_recoverable ?? 0} pts recoverable</span></h2>
    <div class="plan-cols">
      ${[["now", "🚀 Do now"], ["30_days", "📅 30 days"],
         ["60_days", "📆 60 days"], ["90_days", "🗓️ 90 days"]].map(([k, lbl]) => {
        const items = plan[k] || [];
        if (!items.length) return "";
        return `<div class="plan-col"><h3>${lbl} · ${items.length}</h3>
          <ul>${items.slice(0, 7).map(a => `<li>
            <b>${esc(a.title)}</b>
            <span class="m">P${a.priority_score} · ${esc(a.effort)} ·
              ${esc(a.channel)}${a.expected_impact ? " · " + esc(a.expected_impact) : ""}</span>
            <div class="m" style="margin-top:3px">${esc(a.how)}</div>
          </li>`).join("")}</ul></div>`;
      }).join("")}
    </div>
  </div>

  <div class="d-sec"><h2>🤖 Summon log
    <span class="hint">specialists summoned mid-pipeline</span></h2>
    <div class="summon-log">
      ${(r.summon_log || []).map(s => `
        <div class="s"><b>${esc(s.agent)}</b>
          <span class="st summoned" style="float:right">${esc(s.triggered_by)}</span>
          <span class="why">reason: ${esc(s.reason)}</span>
          <span class="why">yield: ${esc(s.summary || "—")}</span>
        </div>`).join("") || `<div class="empty">no summons for this outlet</div>`}
    </div>
    <div style="margin-top:12px;display:flex;gap:9px;align-items:center">
      <span class="hint">summon another:</span>
      <select id="drawer-summon-spec">
        <option value="ads">📣 Ads War</option>
        <option value="competitor">🏁 Battlecards</option>
        <option value="reputation">⭐ Reputation</option>
        <option value="technical">🛠️ Technical</option>
        <option value="content">✍️ Content</option>
      </select>
      <button class="btn sm primary" id="drawer-summon-btn">Summon</button>
    </div>
  </div>

  ${(r.agents.hyperlocal_ads?.errors || []).length ||
    (r.agents.digital_audit?.errors || []).length ? `
    <div class="d-sec"><h2>⚠️ Agent notes</h2>
      ${[...(r.agents.hyperlocal_ads?.errors || []),
          ...(r.agents.digital_audit?.errors || [])].map(e =>
        `<div class="err">${esc(e)}</div>`).join("")}</div>` : ""}
  `;
}

function wireDrawer(d) {
  const btn = $("#drawer-summon-btn");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    const spec = $("#drawer-summon-spec").value;
    const id = $("#drawer-back").dataset.open;
    btn.disabled = true; btn.textContent = "Summoning…";
    try {
      const r = await fetch("/api/summon", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ salon_id: id, specialist: spec }),
      });
      const j = await r.json();
      if (j.error) toast(j.error, "err");
      else {
        toast(`⚙ ${spec} summoned → ${id}`);
        setTimeout(() => openDrawer(id), 2600);
        loadOverview(); loadOutlets();
      }
    } catch (e) { toast(String(e), "err"); }
    btn.disabled = false; btn.textContent = "Summon";
  });
}

$("#drawer-close").addEventListener("click", () => {
  $("#drawer-back").hidden = true;
  delete $("#drawer-back").dataset.open;
});
$("#drawer-back").addEventListener("click", (e) => {
  if (e.target.id === "drawer-back") $("#drawer-close").click();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#drawer-back").hidden) $("#drawer-close").click();
});

/* ───────────────────────── run button ───────────────────────── */
function setRunning(v) {
  RUNNING = v;
  const b = $("#run-btn");
  b.disabled = v;
  b.textContent = v ? "⏳ running network audit…" : "▶ Run network audit";
}

$("#run-btn").addEventListener("click", async () => {
  if (RUNNING) return;
  try {
    const r = await fetch("/api/run", { method: "POST" });
    const j = await r.json();
    if (j.error) { toast(j.error, "err"); return; }
    setRunning(true);
    toast("network audit started — watch the Operations tab");
    $$('#tabs .tab-btn').find(b => b.dataset.tab === "ops")?.click();
  } catch (e) { toast(String(e), "err"); }
});

/* ───────────────────────── boot ───────────────────────── */
(async function boot() {
  await loadOutlets();
  await loadOverview();
  await loadAgents();
  connectSSE();
  // hydrate recent history
  try {
    const recent = await (await fetch("/api/tasks?after=0")).json();
    recent.forEach(pushTask);
  } catch (_) {}
})();
