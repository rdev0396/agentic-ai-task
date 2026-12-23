const state = {
  user: null,
  dashboard: null,
  catalog: [],
  activeTab: "dashboard",
  pollTimer: null,
  lastReviewSig: "",
};

const $ = (id) => document.getElementById(id);

function showToast(msg, isError = false) {
  const el = $("toast");
  el.textContent = msg;
  el.style.borderColor = isError ? "#ef4444" : "#8b5cf6";
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 4000);
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(url, opts = {}) {
  const res = await fetch(url, { credentials: "same-origin", ...opts });
  if (res.status === 401 && !url.includes("/api/auth/login")) {
    showLogin();
    throw new Error("Please sign in");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

function showLogin() {
  state.user = null;
  stopPolling();
  $("app-view").classList.add("hidden");
  $("login-view").classList.remove("hidden");
}

function showApp(user) {
  state.user = user;
  state.lastReviewSig = "";
  document.documentElement.style.setProperty("--accent", user.accent_color || "#8b5cf6");
  $("brand-badge").textContent = user.brand_name;
  $("user-email").textContent = user.email;
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  refreshAll();
}

function isBatchActive(d) {
  return Boolean(d && d.batch && ["pending", "running"].includes(d.batch.status));
}

function syncPolling(d) {
  if (isBatchActive(d)) {
    if (!state.pollTimer) startPolling();
  } else {
    stopPolling();
  }
}

function startPolling() {
  stopPolling();
  state.pollTimer = setInterval(async () => {
    if (!state.user) {
      stopPolling();
      return;
    }
    await loadDashboard();
    if (state.activeTab === "audit") await loadAudit();
  }, 2500);
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function loadDemoAccounts() {
  try {
    const accounts = await api("/api/auth/demo-accounts");
    $("demo-account-list").innerHTML = accounts
      .map(
        (a) => `
      <button type="button" class="demo-chip" data-email="${esc(a.email)}" data-pass="${esc(a.password)}">
        <strong style="color:${esc(a.accent_color)}">${esc(a.brand_name)}</strong>
        <small>${esc(a.email)}</small>
      </button>`
      )
      .join("");
    document.querySelectorAll(".demo-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("login-email").value = btn.dataset.email;
        $("login-password").value = btn.dataset.pass;
        $("login-form").requestSubmit();
      });
    });
  } catch (e) {
    console.error(e);
  }
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  const titles = {
    dashboard: "Live Dashboard",
    catalog: "Catalog & Planner Picks",
    review: "Review Queue",
    audit: "AI Audit & Budget Ledger",
  };
  $("page-title").textContent = titles[tab] || "Autopilot";
  if (tab === "catalog") loadCatalog();
  if (tab === "audit") loadAudit();
}

async function refreshAll() {
  await Promise.all([loadDashboard(), loadCatalog(), loadAudit()]);
}

async function loadDashboard() {
  try {
    const d = await api("/api/dashboard");
    state.dashboard = d;
    renderDashboard(d);
    renderReviewQueue(d);
    renderPicks(d);
    syncPolling(d);
  } catch (e) {
    console.error(e);
  }
}

async function loadCatalog() {
  try {
    const d = await api("/api/catalog");
    state.catalog = d.products || [];
    $("catalog-count-badge").textContent = `${state.catalog.length} items`;
    $("catalog-grid").innerHTML = state.catalog.length
      ? state.catalog
          .map(
            (p) => `
      <div class="prod-card">
        <img src="${p.has_local_image ? `/api/media/product/${esc(p.id)}` : esc(p.image_url)}" alt="${esc(p.title)}" onerror="this.style.opacity=0.2" />
        <div class="prod-body">
          <div class="prod-title">${esc(p.title)}</div>
          <div class="muted xs">${esc(p.currency)} ${Number(p.price).toFixed(2)}</div>
          <div class="xs muted" style="margin-top:4px">${(p.tags || []).slice(0, 3).map(esc).join(" · ")}</div>
        </div>
      </div>`
          )
          .join("")
      : `<div class="empty-state">No products imported yet. Click "Import from mock.shop" above.</div>`;
  } catch (e) {
    console.error(e);
  }
}

async function loadAudit() {
  try {
    const data = await api("/api/audit/ai-calls?limit=80");
    $("audit-tbody").innerHTML = data.calls.length
      ? data.calls
          .map(
            (c) => `
      <tr>
        <td class="xs muted">${esc((c.created_at || "").slice(11, 19))}</td>
        <td><strong>${esc(c.agent)}</strong></td>
        <td class="xs">${esc(c.provider)}<br/><span class="muted">${esc(c.model)}</span></td>
        <td class="xs">${esc(c.operation)}</td>
        <td class="xs">${esc(c.units)} ${esc(c.unit_type)}</td>
        <td class="xs">${c.latency_ms}ms</td>
        <td class="xs">$${Number(c.cost_usd || 0).toFixed(4)}</td>
        <td><span class="badge ${c.status === "ok" ? "badge-green" : c.status === "drift_detected" ? "badge-amber" : "badge-red"}">${esc(c.status)}</span></td>
      </tr>`
          )
          .join("")
      : `<tr><td colspan="8" class="muted">No AI calls logged yet.</td></tr>`;

    const ledger = (state.dashboard && state.dashboard.budget_ledger) || [];
    $("ledger-tbody").innerHTML = ledger.length
      ? ledger
          .map(
            (l) => `
      <tr>
        <td class="xs muted">${esc((l.created_at || "").slice(11, 19))}</td>
        <td><span class="badge ${l.action === "COMMIT" ? "badge-green" : l.action === "RESERVE" ? "badge-purple" : "badge-amber"}">${esc(l.action)}</span></td>
        <td>${Number(l.video_seconds).toFixed(1)}s</td>
        <td>${esc(l.video_credits)}</td>
        <td class="xs">${esc(l.reason)}</td>
      </tr>`
          )
          .join("")
      : `<tr><td colspan="5" class="muted">No budget transactions recorded yet.</td></tr>`;
  } catch (e) {
    console.error(e);
  }
}

function statusBadge(s) {
  if (["ready", "completed", "approved", "pass", "done"].includes(s)) return "badge-green";
  if (["running", "rendering", "assembling", "budgeted", "directed"].includes(s)) return "badge-purple";
  if (["needs_person", "retry", "drift_detected"].includes(s)) return "badge-amber";
  if (["failed", "rejected"].includes(s)) return "badge-red";
  return "badge-neutral";
}

function renderDashboard(d) {
  $("kpi-products").textContent = d.product_count ?? 0;
  const b = d.batch;
  if (b) {
    $("kpi-budget-sec").textContent = `${Number(b.used_video_seconds).toFixed(1)} / ${Number(b.max_video_seconds).toFixed(1)}s`;
    $("kpi-budget-cred").textContent = `${b.used_video_credits} / ${b.max_video_credits}`;
    $("kpi-reserved").textContent = `Reserved in-flight: ${Number(b.reserved_video_seconds).toFixed(1)}s / ${b.reserved_video_credits} cr`;
    $("bar-budget-sec").style.width = `${Math.min(100, (b.used_video_seconds / Math.max(0.1, b.max_video_seconds)) * 100)}%`;
    $("bar-budget-cred").style.width = `${Math.min(100, (b.used_video_credits / Math.max(1, b.max_video_credits)) * 100)}%`;
    $("batch-pill").textContent = b.status;
    $("batch-pill").className = `badge ${statusBadge(b.status)}`;
    $("batch-status-line").textContent = `Batch ${b.id.slice(0, 8)} • ${b.status.toUpperCase()} • ${d.reels.length}/${b.target_count} reels`;
  } else {
    $("batch-pill").textContent = "No active batch";
    $("batch-pill").className = "badge badge-neutral";
    $("batch-status-line").textContent = `${d.product_count} products ready — click Generate 5 Reels to start.`;
  }

  const ai = d.ai_summary || {};
  $("kpi-ai-calls").textContent = ai.total_calls ?? 0;
  $("kpi-ai-cost").textContent = `$${Number(ai.total_cost_usd || 0).toFixed(4)} spent • ${ai.rate_limited_calls || 0} 429s • ${ai.drift_flags || 0} drift flags`;

  const stepsOrder = ["planned", "directed", "budgeted", "rendering", "ready"];
  $("pipeline-list").innerHTML = d.reels.length
    ? d.reels
        .map((r) => {
          const idx = r.status === "needs_person" ? 4 : stepsOrder.indexOf(r.status);
          const chips = ["Planned", "Directed", "Budgeted", "Rendered", r.status === "needs_person" ? "Needs Person" : "Ready"]
            .map((label, i) => {
              let cls = "step-chip";
              if (r.status === "needs_person" && i === 4) cls += " warn";
              else if (i <= idx || (r.status === "ready" && i <= 4)) cls += " done";
              else if (i === idx + 1 && ["running", "rendering", "assembling"].includes(r.status)) cls += " active";
              return `<span class="${cls}">${label}</span>`;
            })
            .join("");
          return `
        <div class="pipeline-row">
          <img src="${esc(r.image_thumb_url)}" alt="${esc(r.title)}" onerror="this.style.opacity=0.2" />
          <div>
            <strong>#${r.pick_rank} ${esc(r.title)}</strong>
            <div class="xs muted">${esc(r.pick_reason)}</div>
          </div>
          <div class="step-chips">${chips}</div>
          <div style="text-align:right">
            <span class="badge ${statusBadge(r.status)}">${esc(r.status)}</span>
            <div class="xs muted" style="margin-top:4px">${r.used_i2v ? "Real I2V" : "Cheap motion"} • ${Number(r.duration_sec || 0).toFixed(1)}s</div>
            ${r.has_video ? `<button class="btn btn-ghost btn-sm" style="margin-top:6px" onclick="jumpToReel('${esc(r.id)}')">▶ Watch Reel</button>` : ""}
          </div>
        </div>`;
        })
        .join("")
    : `<div class="empty-state">Import a catalog from <strong>mock.shop</strong> or upload a CSV, then click <strong>Generate 5 Reels</strong>.</div>`;

  $("quota-grid").innerHTML = (d.quotas || [])
    .map((q) => {
      const rem = Math.max(0, Number(q.limit_value) - Number(q.used_value));
      const pct = Math.min(100, (rem / Math.max(1, Number(q.limit_value))) * 100);
      return `
      <div class="quota-card">
        <div class="quota-title">${esc(q.provider)} • ${esc(q.quota_name)}</div>
        <div class="quota-nums">${rem.toFixed(q.unit === "sec" ? 1 : 0)} <span class="xs muted">/ ${Number(q.limit_value).toFixed(0)} ${esc(q.unit)} left</span></div>
        <div class="progress"><div class="progress-bar" style="width:${pct}%"></div></div>
        <div class="xs muted" style="margin-top:6px">Resets: ${esc(q.resets_at)}</div>
      </div>`;
    })
    .join("");
}

function renderPicks(d) {
  $("picks-list").innerHTML = d.reels.length
    ? d.reels
        .map(
          (r) => `
      <div class="pick-card">
        <div class="pick-head">
          <img src="${esc(r.image_thumb_url)}" alt="" onerror="this.style.opacity=0.2" />
          <div>
            <span class="badge badge-purple">Pick #${r.pick_rank}</span>
            <div style="font-weight:700;margin-top:3px">${esc(r.title)}</div>
          </div>
        </div>
        <p class="xs muted" style="margin:6px 0">${esc(r.pick_reason)}</p>
        <div class="xs muted">${Object.entries(r.score_breakdown || {})
          .map(([k, v]) => `${esc(k)}: <strong>${v}</strong>`)
          .join(" · ")}</div>
      </div>`
        )
        .join("")
    : `<div class="empty-state">Run a batch to see the Planner Agent's 5 selected products.</div>`;
}

function computeReviewSignature(reels) {
  return JSON.stringify(
    reels.map((r) => [
      r.id,
      r.status,
      r.review_status,
      r.updated_at,
      r.has_video,
      r.critic_summary,
      (r.shots || []).map((s) => [s.id, s.status, s.motion_mode, s.critic_status, s.user_comment, s.updated_at, s.error]),
    ])
  );
}

window.jumpToReel = (reelId) => {
  switchTab("review");
  setTimeout(() => {
    const card = document.getElementById(`review-card-${reelId}`);
    if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }, 50);
};

function renderReviewQueue(d) {
  const el = $("review-list");
  if (!d.reels.length) {
    state.lastReviewSig = "";
    el.innerHTML = `<div class="empty-state card">No reels generated yet. Start a batch from the top bar.</div>`;
    return;
  }

  // Only re-render when reel/shot state actually changed (never reload playing videos!)
  const sig = computeReviewSignature(d.reels);
  if (sig === state.lastReviewSig) return;

  // Also avoid interrupting active typing or an actively playing video
  const active = document.activeElement;
  if (active && active.classList.contains("shot-comment-input")) return;
  const playingVideo = Array.from(el.querySelectorAll("video")).some((v) => !v.paused && !v.ended);
  if (playingVideo) return;

  state.lastReviewSig = sig;

  el.innerHTML = d.reels
    .map((r) => {
      const videoBlock = r.has_video
        ? `<video controls playsinline preload="metadata" src="${esc(r.video_url)}?v=${encodeURIComponent(r.updated_at)}"></video>`
        : `<div class="muted xs" style="padding:18px;text-align:center">Rendering video...<br/>(${esc(r.status)})</div>`;

      const shotsHtml = (r.shots || [])
        .map(
          (s) => `
        <div class="shot-card">
          <div class="shot-top">
            <div>
              <strong>Shot ${s.shot_index + 1}: ${esc(s.role.replace("_", " ").toUpperCase())}</strong>
              <span class="muted xs">(${Number(s.duration_sec).toFixed(1)}s)</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <span class="badge ${s.motion_mode === "i2v_video" ? "badge-purple" : "badge-neutral"}">${s.motion_mode === "i2v_video" ? "REAL I2V VIDEO" : esc(s.motion_mode.replace("_", " ").toUpperCase())}</span>
              <span class="badge ${statusBadge(s.critic_status)}">Critic: ${esc(s.critic_status)}</span>
              ${s.critic_image_url ? `<button class="btn btn-ghost btn-sm" onclick="openCriticModal('${esc(s.id)}')">View Diff</button>` : ""}
            </div>
          </div>
          <div class="budget-why"><strong>Budget Agent:</strong> ${esc(s.budget_reason || "Pending allocation")}</div>
          <div class="xs muted"><strong>On-screen:</strong> "${esc(s.on_screen_text)}" &nbsp;|&nbsp; <strong>VO:</strong> "${esc(s.voiceover_line)}"</div>
          ${s.error ? `<div class="xs" style="color:#fcd34d;margin-top:5px">⚠ ${esc(s.error)}</div>` : ""}
          <div class="redo-row">
            <input type="text" class="shot-comment-input" id="comment-${esc(r.id)}-${s.shot_index}" placeholder="Comment to redo ONLY Shot ${s.shot_index + 1} (e.g. 'Make hook punchier: DROP TODAY')" value="${esc(s.user_comment || "")}" />
            <button class="btn btn-secondary btn-sm" onclick="redoShot('${esc(r.id)}', ${s.shot_index})">Redo Shot</button>
          </div>
        </div>`
        )
        .join("");

      return `
      <div class="review-card" id="review-card-${esc(r.id)}">
        <div>
          <div class="phone-frame">${videoBlock}</div>
          ${
            r.has_video
              ? `<a class="btn btn-secondary btn-sm full" style="margin-top:10px" href="${esc(r.video_url)}?download=1">⬇ Download MP4 (${Number(r.duration_sec).toFixed(1)}s)</a>`
              : ""
          }
        </div>
        <div>
          <div class="card-head" style="margin-bottom:6px">
            <div>
              <h3 style="margin:0">#${r.pick_rank} ${esc(r.title)}</h3>
              <div class="xs muted">${esc(r.pick_reason)}</div>
            </div>
            <span class="badge ${statusBadge(r.review_status)}">Review: ${esc(r.review_status)}</span>
          </div>
          <div class="xs muted"><strong>Critic summary:</strong> ${esc(r.critic_summary || "Pending verification")}</div>
          <div class="shot-list">${shotsHtml}</div>
          <div class="review-actions">
            <button class="btn btn-success btn-sm" onclick="submitReview('${esc(r.id)}','approved')">✓ Approve Reel</button>
            <button class="btn btn-danger btn-sm" onclick="submitReview('${esc(r.id)}','rejected')">✕ Reject Reel</button>
            <button class="btn btn-ghost btn-sm" onclick="submitReview('${esc(r.id)}','pending')">Reset</button>
          </div>
        </div>
      </div>`;
    })
    .join("");
}

window.submitReview = async (reelId, status) => {
  try {
    await api(`/api/reels/${reelId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_status: status }),
    });
    showToast(`Reel marked ${status}`);
    await loadDashboard();
  } catch (e) {
    showToast(e.message, true);
  }
};

window.redoShot = async (reelId, shotIndex) => {
  const input = $(`comment-${reelId}-${shotIndex}`);
  const comment = (input && input.value.trim()) || "";
  if (!comment) {
    showToast("Add a comment describing how to redo this shot.", true);
    return;
  }
  try {
    showToast(`Redoing ONLY Shot ${shotIndex + 1}... (other 2 shots stay untouched)`);
    await api(`/api/reels/${reelId}/shots/${shotIndex}/redo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comment }),
    });
    showToast(`Shot ${shotIndex + 1} updated and reel re-assembled!`);
    await loadDashboard();
  } catch (e) {
    showToast(e.message, true);
  }
};

window.openCriticModal = (shotId) => {
  const reels = (state.dashboard && state.dashboard.reels) || [];
  let shot = null;
  for (const r of reels) {
    for (const s of r.shots || []) {
      if (s.id === shotId) shot = s;
    }
  }
  if (!shot) return;
  const rep = shot.critic_report || {};
  $("critic-modal-body").innerHTML = `
    <p class="sm">${esc(rep.explanation || "No report available.")}</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px">
      <span class="badge ${rep.color_ok ? "badge-green" : "badge-red"}">Color: ${Number(rep.color_corr ?? 0).toFixed(2)}</span>
      <span class="badge ${rep.shape_ok ? "badge-green" : "badge-red"}">Shape: ${Number(rep.edge_overlap ?? 0).toFixed(2)}</span>
      <span class="badge ${rep.logo_text_ok ? "badge-green" : "badge-red"}">Hash/Logo: ${Number(rep.phash_similarity ?? 0).toFixed(2)}</span>
      <span class="badge badge-purple">Checked by: ${esc(rep.checked_by || "cv_critic")}</span>
    </div>
    ${shot.critic_image_url ? `<img src="${esc(shot.critic_image_url)}" alt="Critic comparison sheet" />` : ""}
  `;
  $("critic-modal").classList.remove("hidden");
};

async function importMockShop() {
  try {
    const sel = $("import-limit-select");
    const limit = sel && sel.value ? Number(sel.value) : null;
    showToast(limit ? `Importing ${limit} products from mock.shop...` : "Importing all products from mock.shop...");
    const res = await api("/api/catalog/import/mock-shop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ limit }),
    });
    showToast(`Imported ${res.imported} products from mock.shop!`);
    await refreshAll();
  } catch (e) {
    showToast(e.message, true);
  }
}

async function uploadCsv() {
  const file = $("csv-file-input").files[0];
  if (!file) {
    showToast("Pick a CSV file first.", true);
    return;
  }
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await api("/api/catalog/import/csv", { method: "POST", body: fd });
    showToast(`Imported ${res.imported} products from CSV!`);
    await refreshAll();
  } catch (e) {
    showToast(e.message, true);
  }
}

async function triggerBatch() {
  try {
    const res = await api("/api/batches", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_count: 5 }),
    });
    if (res.deduplicated) {
      showToast("Batch already exists (idempotency prevented duplicate jobs/AI calls)!");
    } else {
      showToast("Batch launched! Watch live progress below.");
    }
    startPolling();
    await loadDashboard();
  } catch (e) {
    showToast(e.message, true);
  }
}

function bindEvents() {
  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").classList.add("hidden");
    try {
      const user = await api("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("login-email").value,
          password: $("login-password").value,
        }),
      });
      showApp(user);
    } catch (err) {
      $("login-error").textContent = err.message;
      $("login-error").classList.remove("hidden");
    }
  });

  $("logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    showLogin();
  });

  document.querySelectorAll(".nav-item").forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));
  $("quick-import-btn").addEventListener("click", importMockShop);
  $("import-mock-btn").addEventListener("click", importMockShop);
  $("upload-csv-btn").addEventListener("click", uploadCsv);
  $("run-batch-btn").addEventListener("click", triggerBatch);
  $("refresh-audit-btn").addEventListener("click", loadAudit);
  $("critic-modal-close").addEventListener("click", () => $("critic-modal").classList.add("hidden"));
  $("critic-modal").querySelector(".modal-backdrop").addEventListener("click", () => $("critic-modal").classList.add("hidden"));
}

async function init() {
  bindEvents();
  await loadDemoAccounts();
  try {
    const me = await api("/api/auth/me");
    showApp(me);
  } catch {
    showLogin();
  }
}

init();
