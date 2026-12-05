"""The read-only dashboard.

Deliberately a single self-contained HTML document with no build step and no
external assets: the target host has no internet guarantee for CDNs, and the
panel has no business pulling 300 kB of JavaScript to show six numbers.

There is no control in this page by design (``R07``): the only interactive
element is the manual refresh button.
"""

from __future__ import annotations

PANEL_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>mihomo-pilot</title>
<style>
  :root { --bg:#0f1115; --card:#171a21; --line:#262b36; --fg:#e6e9ef; --dim:#8b93a5;
          --ok:#3ddc97; --warn:#ffb454; --bad:#ff6b6b; --accent:#59a5ff; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font:14px/1.5 -apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"PingFang SC","Microsoft YaHei",sans-serif; }
  header { display:flex; flex-wrap:wrap; gap:12px; align-items:center;
           padding:14px 20px; border-bottom:1px solid var(--line); background:#12151b;
           position:sticky; top:0; z-index:2; }
  h1 { font-size:16px; margin:0; letter-spacing:.3px; }
  .pill { padding:2px 9px; border-radius:999px; font-size:12px; border:1px solid var(--line); color:var(--dim); }
  .pill.ok { color:var(--ok); border-color:#1f5c44; }
  .pill.bad { color:var(--bad); border-color:#5c1f1f; }
  .pill.warn { color:var(--warn); border-color:#5c451f; }
  .meta { margin-left:auto; color:var(--dim); font-size:12px; display:flex; gap:14px; flex-wrap:wrap; }
  main { padding:18px 20px 40px; display:grid; gap:16px; max-width:1180px; }
  .grid { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); }
  section.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  section.card h2 { font-size:13px; margin:0 0 10px; color:var(--dim); font-weight:600; letter-spacing:.4px; text-transform:uppercase; }
  table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); font-size:13px; }
  th { color:var(--dim); font-weight:500; }
  tr:last-child td { border-bottom:none; }
  .mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
  .num { text-align:right; }
  .good { color:var(--ok); } .bad { color:var(--bad); } .dim { color:var(--dim); }
  .kv { display:grid; grid-template-columns:auto 1fr; gap:4px 12px; font-size:13px; }
  .kv dt { color:var(--dim); } .kv dd { margin:0; }
  .empty { color:var(--dim); padding:8px 0; }
  button { background:#1d2230; color:var(--fg); border:1px solid var(--line); border-radius:7px;
           padding:5px 11px; font-size:12px; cursor:pointer; }
  button:hover { border-color:var(--accent); }
  code { background:#1d2230; padding:1px 5px; border-radius:4px; font-size:12px; }
  .banner { padding:8px 12px; border-radius:8px; font-size:13px; }
  .banner.bad { background:#2a1518; border:1px solid #5c1f1f; color:var(--bad); }
</style>
</head>
<body>
<header>
  <h1>mihomo-pilot</h1>
  <span id="status" class="pill">connecting</span>
  <span id="dry" class="pill"></span>
  <div class="meta">
    <span id="m-version"></span>
    <span id="m-interval"></span>
    <span id="m-next"></span>
    <span id="m-uptime"></span>
    <button id="refresh">刷新</button>
  </div>
</header>
<main>
  <div id="error-box"></div>
  <section class="card">
    <h2>托管组</h2>
    <div id="groups" class="grid"></div>
  </section>
  <section class="card">
    <h2>本轮候选排名（端到端首字节）</h2>
    <div id="nodes"></div>
  </section>
  <section class="card">
    <h2>切换记录</h2>
    <div id="history"></div>
  </section>
</main>
<script>
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v, unit="") => (v === null || v === undefined || Number.isNaN(v)) ? '<span class="dim">—</span>'
  : `<span class="mono">${Number(v).toFixed(0)}</span><span class="dim">${unit}</span>`;

const REASONS = {
  no_measurement: "本轮无测量", current_unknown: "当前节点未知", current_unmeasured: "当前节点未测到",
  current_is_best: "当前已最优", below_margin: "提升不足", cooldown: "冷却期",
  hourly_cap: "小时上限", awaiting_confirmation: "等待确认", confirmed_better: "判定更优"
};

function fmtUptime(s) {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return (h ? h + "h " : "") + (h || m ? m + "m " : "") + sec + "s";
}

function render(s) {
  const ok = s.status === "ok";
  const st = $("status");
  st.textContent = ok ? "运行中" : s.status;
  st.className = "pill " + (ok ? "ok" : (s.status === "controller_down" ? "bad" : "warn"));

  const dry = $("dry");
  dry.textContent = s.dry_run ? "DRY-RUN（不写）" : "已启用真实切换";
  dry.className = "pill " + (s.dry_run ? "warn" : "ok");

  $("m-version").textContent = s.controller_version ? "mihomo " + s.controller_version : "";
  $("m-interval").textContent = "周期 " + (s.interval_s ?? "?") + "s";
  $("m-next").textContent = s.next_run_at ? "下次 " + new Date(s.next_run_at * 1000).toLocaleTimeString() : "";
  $("m-uptime").textContent = "已运行 " + fmtUptime(s.uptime_s || 0);

  $("error-box").innerHTML = (!ok && s.error)
    ? `<div class="banner bad">${esc(s.status)}: ${esc(s.error)}</div>` : "";

  const round = s.round || {};
  if (round.restore_errors && round.restore_errors.length) {
    $("error-box").innerHTML += round.restore_errors
      .map((e) => `<div class="banner bad">还原失败：${esc(e)}</div>`).join("");
  }
  const groups = Object.entries(round.groups || {}).filter(([k]) => !k.startsWith("_"));
  $("groups").innerHTML = groups.length ? groups.map(([name, g]) => {
    if (g.error) return `<div class="card"><h2>${esc(name)}</h2><div class="bad">${esc(g.error)}</div></div>`;
    const d = g.decision || {};
    const pending = (s.policy?.pending || {})[name];
    return `<div class="card">
      <h2>${esc(name)}</h2>
      <dl class="kv">
        <dt>当前节点</dt><dd class="mono">${esc(g.current ?? g.now ?? "—")}</dd>
        <dt>当前首字节</dt><dd>${num(g.current_e2e_ms, " ms")}</dd>
        <dt>本轮最优</dt><dd class="mono">${esc(g.best ?? "—")}</dd>
        <dt>最优首字节</dt><dd>${num(g.best_e2e_ms, " ms")}</dd>
        <dt>决策</dt><dd>${esc(REASONS[d.reason] || d.reason || "—")}${pending ? `<span class="dim"> (${pending.count}/${s.thresholds?.confirmations ?? "?"})</span>` : ""}</dd>
        <dt>提升</dt><dd>${num(d.improvement_ms, " ms")}</dd>
      </dl>
      ${g.switch ? `<div class="banner ${g.switch.result === 'failed' ? 'bad' : ''}" style="margin-top:10px">
         ${esc(g.switch.result)} → ${esc(g.switch.to)} @ ${esc(g.switch.at_human)}</div>` : ""}
    </div>`;
  }).join("") : '<div class="empty">尚无评估结果（等待首轮完成）</div>';

  const m = round.groups?._measurements || {};
  const rows = Object.entries(m);
  $("nodes").innerHTML = rows.length ? `<table><thead><tr>
      <th>节点</th><th class="num">API 延迟</th><th class="num">端到端</th><th class="num">样本</th><th class="num">失败</th>
    </tr></thead><tbody>${rows.map(([name, v]) => `<tr>
      <td class="mono">${esc(name)}</td>
      <td class="num">${num(v.api_delay_ms, " ms")}</td>
      <td class="num ${v.e2e_ms !== null && v.e2e_ms < 300 ? 'good' : (v.e2e_ms > 600 ? 'bad' : '')}">${num(v.e2e_ms, " ms")}</td>
      <td class="num dim">${(v.samples || []).map(x => Number(x).toFixed(0)).join(" / ")}</td>
      <td class="num ${v.failures ? 'bad' : 'dim'}">${v.failures}</td>
    </tr>`).join("")}</tbody></table>`
    : '<div class="empty">尚无测量</div>';

  const h = s.history || [];
  $("history").innerHTML = h.length ? `<table><thead><tr>
      <th>时间</th><th>组</th><th>从</th><th>到</th><th class="num">提升</th><th>结果</th>
    </tr></thead><tbody>${h.map(r => `<tr>
      <td class="mono dim">${esc(r.at_human)}</td>
      <td>${esc(r.group)}</td>
      <td class="mono dim">${esc(r.from ?? "—")}</td>
      <td class="mono">${esc(r.to)}</td>
      <td class="num">${num(r.improvement_ms, " ms")}</td>
      <td class="${r.result === 'failed' ? 'bad' : (r.result === 'applied' ? 'good' : 'dim')}">${esc(r.result)}</td>
    </tr>`).join("")}</tbody></table>` : '<div class="empty">尚无切换记录</div>';
}

async function tick() {
  try {
    const r = await fetch("./api/status", { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    render(await r.json());
  } catch (e) {
    $("status").textContent = "连接失败";
    $("status").className = "pill bad";
    $("error-box").innerHTML = `<div class="banner bad">无法读取 /api/status: ${esc(e.message)}</div>`;
  }
}
$("refresh").addEventListener("click", tick);
tick();
setInterval(tick, 5000);
</script>
</body>
</html>
"""
