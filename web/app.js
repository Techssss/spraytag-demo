/* SprayTag demo dashboard — no external dependencies. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const RESULT_LABEL = {
    failure: "WRONG PASSWORD",
    success: "SUCCESS",
    mfa_required: "MFA GATE",
    rate_limited: "THROTTLED",
    campaign: "CAMPAIGN",
    session_revoked: "REVOKED",
    mfa_passed: "MFA PASS",
    mfa_failed: "WRONG OTP",
  };
  const MODE_LABEL = { v1: "Legacy graph v1", v2: "SprayTag v2" };

  let data = null;
  let inFlight = false;
  let offline = false;

  const esc = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

  const pad = (n) => String(n).padStart(2, "0");

  function fmtClock(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    return `T+${pad(h)}:${pad(m)}:${pad(s)}`;
  }

  function fmtTtl(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    if (total >= 3600) return `${Math.floor(total / 3600)}h ${pad(Math.floor((total % 3600) / 60))}m`;
    if (total >= 60) return `${Math.floor(total / 60)}m ${pad(total % 60)}s`;
    return `${total}s`;
  }

  function toast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => el.classList.remove("show"), 2200);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      cache: "no-store",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let payload = {};
    try { payload = await response.json(); } catch (_) { /* no body */ }
    if (!response.ok) {
      const message = payload.detail || payload.status || `HTTP ${response.status}`;
      throw new Error(message);
    }
    return payload;
  }

  function origin() {
    if (window.location.protocol === "file:") return "http://127.0.0.1:8000";
    return window.location.origin;
  }

  function renderVerdict(value) {
    const card = $("verdict");
    card.classList.remove("is-idle", "is-bypassed", "is-protected", "is-mfa");
    if (!value) {
      card.classList.add("is-idle");
      $("verdictTitle").textContent = "AWAITING TRAFFIC";
      $("verdictSub").textContent = "Run the red-team console against this lab.";
      $("verdictMeta").textContent = "no login observed";
      return;
    }
    const mode = MODE_LABEL[value.mode] || value.mode;
    if (value.verdict === "BYPASSED") {
      card.classList.add("is-bypassed");
      $("verdictTitle").textContent = "BYPASSED";
      $("verdictSub").textContent = `Session issued for ${value.account} · ${mode}`;
    } else if (value.verdict === "PROTECTED") {
      card.classList.add("is-protected");
      $("verdictTitle").textContent = "BLOCKED — MFA REQUIRED";
      $("verdictSub").textContent = `Step-up forced for ${value.account} · ${mode}`;
    } else if (value.verdict === "MFA_PASSED") {
      card.classList.add("is-mfa");
      $("verdictTitle").textContent = "MFA PASSED";
      $("verdictSub").textContent = `Legitimate second factor completed for ${value.account}`;
    } else {
      card.classList.add("is-idle");
      $("verdictTitle").textContent = String(value.verdict || "UNKNOWN").toUpperCase();
      $("verdictSub").textContent = `${value.account} · ${mode}`;
    }
    const reason = String(value.reason || "");
    const shortReason = reason.length > 64 ? `${reason.slice(0, 63)}…` : reason;
    $("verdictMeta").textContent = `${fmtClock(value.at)} · ${shortReason}`;
    $("verdictMeta").title = reason;
  }

  function renderFeed(events) {
    const rows = events.slice(-70).reverse();
    $("feedCount").textContent = `${events.length} event${events.length === 1 ? "" : "s"}`;
    if (!rows.length) {
      $("feed").innerHTML = '<tr class="empty-row"><td colspan="7">No events yet. Start the red-team console.</td></tr>';
      return;
    }
    $("feed").innerHTML = rows.map((event) => {
      const result = RESULT_LABEL[event.result] || String(event.result || "").toUpperCase();
      const status = Number(event.status) || 0;
      const source = event.source || "-";
      const account = event.account || "-";
      const detail = event.detail ? ` title="${esc(event.detail)}"` : "";
      return `<tr${detail}>
        <td class="mono">${fmtClock(event.at)}</td>
        <td class="src" title="${esc(source)}">${esc(source.length > 24 ? source.slice(0, 24) + "…" : source)}</td>
        <td class="acct" title="${esc(account)}">${esc(account.length > 22 ? account.slice(0, 22) + "…" : account)}</td>
        <td>${esc(event.surface || "-")}</td>
        <td><span class="result result-${esc(event.result)}">${esc(result)}</span></td>
        <td class="status-code ${status ? `status-${status}` : ""}">${status || "—"}</td>
        <td class="ms">${event.latency_ms ? `${Math.round(event.latency_ms)}ms` : "—"}</td>
      </tr>`;
    }).join("");
  }

  function renderCampaigns(campaigns) {
    $("campaignBadge").textContent = String(campaigns.length);
    if (!campaigns.length) {
      $("campaigns").innerHTML = '<div class="empty-state">No active campaign.</div>';
      return;
    }
    $("campaigns").innerHTML = campaigns.map((campaign) => {
      const strong = Number(campaign.risk) >= 90 ? " strong" : "";
      const targets = (campaign.targets || []).map(
        (target) => `<span class="chip-item danger">${esc(target)}</span>`
      ).join("");
      return `<div class="campaign${strong}">
        <div class="campaign-top">
          <span class="campaign-title">${campaign.targets.length} target${campaign.targets.length === 1 ? "" : "s"}</span>
          <span class="campaign-risk">RISK ${esc(campaign.risk)}</span>
        </div>
        <div class="chips">${targets}</div>
        <p class="campaign-reason">${esc(campaign.reason)}</p>
        <div class="campaign-meta">sources ${campaign.sources.length} · pairs ${esc(campaign.linked_pairs)} · surfaces ${esc((campaign.surfaces || []).join(", ") || "-")}</div>
      </div>`;
    }).join("");
  }

  function renderSignals(signals, mode) {
    $("fpArmed").textContent = String(signals.armed_fingerprints || 0);
    $("fpFanout").textContent = String(signals.fanout_fingerprints || 0);
    $("fpTracked").textContent = String(signals.tracked_fingerprints || 0);
    $("fpNote").textContent = mode === "v2"
      ? "Keyed HMAC-SHA256 · no plaintext stored."
      : "Legacy v1 has no credential layer — password telemetry is disabled.";

    const throttled = signals.ip_threshold || [];
    $("throttle").innerHTML = throttled.length
      ? throttled.map((ip) => `<span class="chip-item alert">${esc(ip)}</span>`).join("")
      : '<span class="muted">none</span>';

    const flagged = Object.entries(signals.flagged_accounts || {});
    $("flagged").innerHTML = flagged.length
      ? flagged.map(([name, ttl]) => `<span class="chip-item danger">${esc(name)} · ${fmtTtl(ttl)}</span>`).join("")
      : '<span class="muted">none</span>';

    const risk = Object.entries(signals.account_risk || {}).sort((a, b) => Number(b[1]) - Number(a[1]));
    $("riskList").innerHTML = risk.length
      ? risk.map(([name, value]) => `<span class="chip-item ${Number(value) >= 5 ? "danger" : ""}">${esc(name)} · ${Number(value).toFixed(2)}</span>`).join("")
      : '<span class="muted">none</span>';
  }

  function renderUsers(users) {
    $("users").innerHTML = (users || []).map((user) => {
      const classes = ["user-card"];
      if (user.target) classes.push("target");
      if (user.flagged) classes.push("flagged");
      return `<div class="${classes.join(" ")}">
        <div class="user-name"><span>${esc(user.display_name || user.name)}</span>${user.target ? '<span class="user-target">TARGET</span>' : ""}</div>
        <div class="user-username">${esc(user.name)}</div>
        <div class="user-meta"><span>${esc(user.department || "")}</span><span>sessions ${esc(user.sessions)}</span><span>risk ${Number(user.risk || 0).toFixed(2)}</span></div>
        <div class="user-role">${esc(user.role || "")} · ${esc(user.email || "")}</div>
        ${user.flagged ? `<div class="user-flag">flagged · ${fmtTtl(user.flag_ttl)}</div>` : ""}
      </div>`;
    }).join("");
  }

  function render(next) {
    data = next;
    offline = false;
    const mode = next.mode;
    document.querySelectorAll("[data-mode]").forEach((button) => {
      button.classList.toggle("active", button.dataset.mode === mode);
    });
    $("modeBadge").textContent = next.mode_label || MODE_LABEL[mode] || mode;
    $("modeDesc").textContent = mode === "v1"
      ? "Legacy graph: needs ≥3 IPs, edges only when two IPs share ≥2 accounts, 60 s window. Thresholds are advisory; sessions are never revoked."
      : "SprayTag: keyed HMAC password fingerprints, real-tag binding, retroactive session revocation, decayed identity velocity, success-burst and per-IP 429 throttle.";
    $("scenarioLabel").textContent = next.label || "Ready";
    $("clock").textContent = fmtClock(next.clock);

    const stats = next.stats || {};
    $("mAttempts").textContent = String(stats.attempts || 0);
    $("mFailures").textContent = String(stats.failures || 0);
    $("mMfa").textContent = String(stats.mfa || 0);
    $("mSuccesses").textContent = String(stats.successes || 0);
    $("mThrottled").textContent = String(stats.throttled || 0);
    $("mCampaigns").textContent = String(stats.campaigns || 0);
    $("mArmed").textContent = String((next.signals || {}).armed_fingerprints || 0);
    $("mSessions").textContent = String(stats.sessions || 0);

    renderVerdict(next.last_verdict);
    renderFeed(next.events || []);
    renderCampaigns(next.campaigns || []);
    renderSignals(next.signals || {}, mode);
    renderUsers(next.users || []);
  }

  async function refresh() {
    if (inFlight) return;
    inFlight = true;
    try {
      render(await api("/api/state"));
    } catch (error) {
      if (!offline) {
        offline = true;
        $("modeBadge").textContent = "OFFLINE";
        toast(`Dashboard offline: ${error.message}`);
      }
    } finally {
      inFlight = false;
    }
  }

  async function setMode(mode) {
    try {
      render(await api("/api/mode", { method: "POST", body: JSON.stringify({ mode }) }));
      toast(`Defense switched to ${MODE_LABEL[mode]}`);
    } catch (error) {
      toast(`Mode change failed: ${error.message}`);
    }
  }

  async function advance(seconds) {
    try {
      await api("/api/advance", { method: "POST", body: JSON.stringify({ seconds }) });
      await refresh();
      toast(`Simulated clock advanced ${seconds >= 60 ? `${seconds / 60} min` : `${seconds}s`}`);
    } catch (error) {
      toast(`Advance failed: ${error.message}`);
    }
  }

  async function reset() {
    if (!window.confirm("Reset the lab? All events, campaigns and sessions will be cleared.")) return;
    try {
      render(await api("/api/reset", { method: "POST", body: JSON.stringify({ mode: "v2" }) }));
      toast("Lab reset to SprayTag v2");
    } catch (error) {
      toast(`Reset failed: ${error.message}`);
    }
  }

  async function copyCommand() {
    const text = $("attackCmd").textContent;
    try {
      await navigator.clipboard.writeText(text);
      toast("Attack command copied");
    } catch (_) {
      const area = document.createElement("textarea");
      area.value = text;
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
      toast("Attack command copied");
    }
  }

  function wire() {
    document.querySelectorAll("[data-mode]").forEach((button) => {
      button.addEventListener("click", () => setMode(button.dataset.mode));
    });
    $("advance60").addEventListener("click", () => advance(60));
    $("advance1800").addEventListener("click", () => advance(1800));
    $("resetBtn").addEventListener("click", reset);
    $("copyCmd").addEventListener("click", copyCommand);

    const base = origin();
    $("attackCmd").textContent = `python attack_tool.py --target ${base} --mode chain --present`;
    ["cmdOrigin1", "cmdOrigin2", "cmdOrigin3"].forEach((id) => { $(id).textContent = base; });

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) refresh();
    });
  }

  wire();
  refresh();
  setInterval(refresh, 800);
})();
