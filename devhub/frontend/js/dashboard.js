DevHubAPI.requireAuth();

const SOURCE_LABEL = { github: "GitHub", slack: "Slack", jira: "Jira", confluence: "Confluence" };
const TOOL_COLOR = { github: "#e9ecf3", slack: "#ecb22e", jira: "#4c9aff", confluence: "#57c2e5" };
const SAMPLE_LIMIT = 200; // events pulled once to derive sparklines/charts/repo counts client-side

let currentFilter = "";
let eventSample = [];       // last SAMPLE_LIMIT events, all sources (for stats/charts/repos)
let integrationsCache = null;

// =====================================================
// ICONS
// =====================================================
const ICON = {
  github: `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 .5C5.65.5.5 5.65.5 12c0 5.09 3.29 9.4 7.86 10.93.58.1.79-.25.79-.56 0-.27-.01-1.16-.02-2.11-3.2.7-3.87-1.36-3.87-1.36-.53-1.33-1.29-1.69-1.29-1.69-1.05-.72.08-.7.08-.7 1.17.08 1.78 1.2 1.78 1.2 1.03 1.77 2.71 1.26 3.37.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.68 0-1.25.45-2.28 1.18-3.08-.12-.29-.51-1.46.11-3.04 0 0 .96-.31 3.16 1.18a10.9 10.9 0 0 1 5.75 0c2.2-1.49 3.16-1.18 3.16-1.18.62 1.58.23 2.75.11 3.04.74.8 1.18 1.83 1.18 3.08 0 4.41-2.69 5.38-5.25 5.67.41.36.78 1.07.78 2.15 0 1.56-.01 2.81-.01 3.19 0 .31.21.67.8.56A10.52 10.52 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5z"/></svg>`,
  slack: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="4" width="16" height="16" rx="4"/><path d="M9 9h.01M15 9h.01M8 14c.6 1 1.8 2 4 2s3.4-1 4-2"/></svg>`,
  jira: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M8.5 7.5l7 9"/></svg>`,
  confluence: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 17c4-7 8-7 12 0M20 7c-4 7-8 7-12 0"/></svg>`,
};

// =====================================================
// USER HEADER
// =====================================================
function decodeJwt(token) {
  try {
    const b64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(b64));
  } catch (e) {
    return null;
  }
}

function getUser() {
  let user = JSON.parse(localStorage.getItem("devhub_user") || "null");
  if (!user || !user.email) {
    const payload = decodeJwt(DevHubAPI.token() || "");
    if (payload && payload.email) {
      user = { name: payload.email.split("@")[0], email: payload.email };
      localStorage.setItem("devhub_user", JSON.stringify(user));
    }
  }
  return user || { name: "there", email: "" };
}

function initUserHeader() {
  const user = getUser();
  const initials = (user.name || user.email || "?").trim().substring(0, 2).toUpperCase();

  document.getElementById("userAvatar").textContent = initials;
  document.getElementById("userName").textContent = user.name || user.email || "Signed in";
  document.getElementById("userEmail").textContent = user.email || "";

  const hour = new Date().getHours();
  const part = hour < 12 ? "Morning" : hour < 18 ? "Afternoon" : "Evening";
  const firstName = (user.name || user.email || "there").split(" ")[0].split("@")[0];
  document.getElementById("greetingText").textContent = `Good ${part}, ${firstName} 👋`;

  document.getElementById("dateChipText").textContent = new Date().toLocaleDateString(undefined, {
    year: "numeric", month: "long", day: "numeric",
  });
}

// =====================================================
// USER DROPDOWN + LOGOUT
// =====================================================
const userTrigger = document.getElementById("userTrigger");
const userDropdown = document.getElementById("userDropdown");
userTrigger.addEventListener("click", (e) => {
  e.stopPropagation();
  userDropdown.classList.toggle("is-open");
});
document.addEventListener("click", () => userDropdown.classList.remove("is-open"));

function doLogout() {
  if (!confirm("Sign out of DevHub?")) return;
  localStorage.removeItem("devhub_token");
  localStorage.removeItem("devhub_user");
  window.location.href = "login.html";
}
document.getElementById("logoutBtn").addEventListener("click", doLogout);

// =====================================================
// SIDEBAR COLLAPSE + MOBILE TOGGLE
// =====================================================
document.getElementById("collapseBtn").addEventListener("click", () => {
  document.body.classList.toggle("sidebar-collapsed");
});
document.getElementById("menuToggle").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("is-open");
});

// =====================================================
// SIDEBAR NAV (view switching + source filter)
// =====================================================
function setActiveNav(el) {
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("is-active"));
  if (el) el.classList.add("is-active");
}

document.getElementById("sidebarNav").addEventListener("click", (e) => {
  const btn = e.target.closest(".nav-item");
  if (!btn) return;
  setActiveNav(btn);

  if (btn.dataset.source !== undefined) {
    currentFilter = btn.dataset.source;
    syncFilterPills(currentFilter);
    loadTimeline(currentFilter);
    document.getElementById("activitySection").scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }

  if (btn.dataset.view === "assistant") {
    const chatInput = document.getElementById("chatInput");
    document.getElementById("chat").scrollIntoView({ behavior: "smooth" });
    chatInput?.focus();
    return;
  }

  if (btn.dataset.view === "settings") {
    document.getElementById("settingsSection").scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }

  // dashboard
  window.scrollTo({ top: 0, behavior: "smooth" });
});

function syncFilterPills(source) {
  document.querySelectorAll(".filter-pill").forEach((p) => {
    p.classList.toggle("is-active", p.dataset.source === source);
  });
  const navMatch = document.querySelector(`.nav-item[data-source="${source}"]`);
  setActiveNav(navMatch || document.querySelector('.nav-item[data-view="dashboard"]'));
}

document.getElementById("filterPills").addEventListener("click", (e) => {
  const btn = e.target.closest(".filter-pill");
  if (!btn) return;
  currentFilter = btn.dataset.source;
  syncFilterPills(currentFilter);
  loadTimeline(currentFilter);
});

// =====================================================
// SEARCH (client-side filter over the rendered feed)
// =====================================================
const searchInput = document.getElementById("searchInput");
searchInput.addEventListener("input", () => {
  const q = searchInput.value.trim().toLowerCase();
  document.querySelectorAll("#timeline .timeline-entry").forEach((entry) => {
    const match = !q || (entry.dataset.search || "").includes(q);
    entry.classList.toggle("is-hidden", !match);
  });
});
window.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "/") {
    e.preventDefault();
    searchInput.focus();
  }
});

// =====================================================
// NOTIFICATIONS
// =====================================================
let unseenCount = 0;
function refreshNotifBadge() {
  const badge = document.getElementById("notifCount");
  if (unseenCount > 0) {
    badge.style.display = "flex";
    badge.textContent = unseenCount > 99 ? "99+" : String(unseenCount);
  } else {
    badge.style.display = "none";
  }
}
document.getElementById("notifBtn").addEventListener("click", () => {
  unseenCount = 0;
  localStorage.setItem("devhub_last_seen", new Date().toISOString());
  refreshNotifBadge();
  document.getElementById("activitySection").scrollIntoView({ behavior: "smooth" });
});

// =====================================================
// INTEGRATIONS (sidebar list + tool cards)
// =====================================================
function connectUrl(provider) {
  const token = encodeURIComponent(DevHubAPI.token());
  const base = window.DEVHUB_CONFIG.API_BASE;
  if (provider === "github") return `${base}/api/auth/github/connect?token=${token}`;
  if (provider === "slack") return `${base}/api/auth/slack/connect?token=${token}`;
  return `${base}/api/jira/connect?token=${token}`; // jira + confluence share the Atlassian OAuth app
}

function renderSidebarIntegrations(integrations) {
  const el = document.getElementById("sidebarIntegrations");
  const eyebrow = `<div class="eyebrow">Integrations</div>`;
  const rows = ["github", "slack", "jira", "confluence"].map((p) => {
    const connected = integrations[p]?.connected;
    return `
      <div class="sidebar-integration-row ${connected ? "is-connected" : ""}">
        <span class="label">${SOURCE_LABEL[p]}</span>
        <span class="status-dot"></span>
      </div>`;
  }).join("");
  el.innerHTML = eyebrow + rows;
}

function toolMeta(provider, info) {
  if (!info.connected) return "Not connected yet.";
  const meta = info.meta || {};
  if (provider === "github") return meta.login ? `@${meta.login}` : "Connected";
  if (provider === "slack") return meta.team_name ? `Workspace: ${meta.team_name}` : "Connected";
  if (provider === "jira" || provider === "confluence") return meta.site_url ? meta.site_url.replace(/^https?:\/\//, "") : "Connected";
  return "Connected";
}

const SYNCABLE = { github: "syncGithubRepos", jira: "syncJira", slack: "syncSlack", confluence: "syncConfluence" };

function renderToolsGrid(integrations) {
  const grid = document.getElementById("toolsGrid");
  grid.innerHTML = ["github", "slack", "jira", "confluence"].map((p) => {
    const info = integrations[p] || { connected: false };
    const canSync = info.connected && SYNCABLE[p];
    return `
      <div class="card tool-card">
        <div class="tool-card-head">
          <span class="stat-icon stat-icon--${p}">${ICON[p]}</span>
          <span class="tool-card-name">${SOURCE_LABEL[p]}</span>
        </div>
        <span class="tool-card-status ${info.connected ? "is-connected" : ""}">${info.connected ? "Connected" : "Not connected"}</span>
        <div class="tool-card-meta">${toolMeta(p, info)}${p === "confluence" && info.connected ? "<br/>Sync pulls recent pages; a webhook can push updates live too." : ""}</div>
        <div style="display:flex;gap:8px;">
          ${info.connected
            ? `<button class="btn btn--sm btn--danger-ghost" data-disconnect="${p}" style="flex:1;">Disconnect</button>`
            : `<a class="btn btn--sm btn--accent" href="${connectUrl(p)}" style="flex:1;">Connect</a>`}
          ${canSync ? `<button class="btn btn--sm btn--ghost" data-sync="${p}">Sync</button>` : ""}
        </div>
      </div>`;
  }).join("");

  grid.querySelectorAll("[data-disconnect]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const provider = btn.dataset.disconnect;
      if (!confirm(`Disconnect ${SOURCE_LABEL[provider]}?`)) return;
      try {
        await DevHubAPI.disconnectIntegration(provider);
        await loadIntegrations();
      } catch (err) {
        console.error(err);
        alert("Unable to disconnect.");
      }
    });
  });

  grid.querySelectorAll("[data-sync]").forEach((btn) => {
    btn.addEventListener("click", () => runSync(btn.dataset.sync, btn));
  });
}

async function runSync(provider, btn) {
  const original = btn ? btn.textContent : null;
  if (btn) { btn.textContent = "…"; btn.disabled = true; }
  try {
    await DevHubAPI[SYNCABLE[provider]]();
    await Promise.all([loadStatsAndCharts(), loadTimeline(currentFilter), loadRepos()]);
    loadDocs();
  } catch (err) {
    console.error(err);
    alert(`${SOURCE_LABEL[provider]} sync failed. Check that the connection is still valid.`);
  } finally {
    if (btn) { btn.textContent = original; btn.disabled = false; }
  }
}

async function loadIntegrations() {
  try {
    const integrations = await DevHubAPI.getIntegrations();
    if (!integrations) return;
    integrationsCache = integrations;
    renderSidebarIntegrations(integrations);
    renderToolsGrid(integrations);
    renderChatSources(integrations);
    loadRepos(); // repo card behaviour depends on github connection state
    loadDocs();  // confluence panel behaviour depends on atlassian connection state
  } catch (err) {
    console.error(err);
  }
}

function renderChatSources(integrations) {
  const el = document.getElementById("chatSources");
  const connected = ["github", "slack", "jira", "confluence"].filter((p) => integrations[p]?.connected);
  if (!connected.length) {
    el.innerHTML = `<span>No tools connected yet — connect one below to let the assistant search it.</span>`;
    return;
  }
  el.innerHTML = `<span style="margin-right:2px;">Can search:</span>` + connected.map((p) => `
    <span class="chip"><span class="dot dot--${p}"></span>${SOURCE_LABEL[p]}</span>
  `).join("");
}

// =====================================================
// CHARTS — sparklines + project overview (built from the
// same real event sample, bucketed by day)
// =====================================================
function last7DayBuckets() {
  const days = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    days.push(d.toISOString().slice(0, 10));
  }
  return days;
}

function bucketCountsBySource(events, days) {
  const buckets = { github: {}, slack: {}, jira: {}, confluence: {} };
  days.forEach((d) => { buckets.github[d] = 0; buckets.slack[d] = 0; buckets.jira[d] = 0; buckets.confluence[d] = 0; });
  events.forEach((e) => {
    const day = (e.created_at || "").slice(0, 10);
    if (buckets[e.source] && day in buckets[e.source]) buckets[e.source][day]++;
  });
  const series = {};
  Object.keys(buckets).forEach((src) => { series[src] = days.map((d) => buckets[src][d]); });
  return series;
}

function buildSparkline(counts) {
  const w = 100, h = 34, pad = 2;
  const max = Math.max(...counts, 1);
  const step = counts.length > 1 ? (w - pad * 2) / (counts.length - 1) : 0;
  const pts = counts.map((c, i) => {
    const x = pad + i * step;
    const y = h - pad - (c / max) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  const area = `${pad},${h - pad} ${pts} ${w - pad},${h - pad}`;
  return `<svg class="stat-spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <polyline points="${area}" fill="rgba(94,234,212,0.12)" stroke="none"/>
    <polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
  </svg>`;
}

function trendFor(counts) {
  const prev = counts.slice(0, 3).reduce((a, b) => a + b, 0);
  const recent = counts.slice(-3).reduce((a, b) => a + b, 0);
  if (prev === 0 && recent === 0) return { pct: 0, dir: "flat" };
  if (prev === 0) return { pct: 100, dir: "up" };
  const pct = Math.round(((recent - prev) / prev) * 100);
  return { pct, dir: pct > 0 ? "up" : pct < 0 ? "down" : "flat" };
}

function typeBreakdown(events, source) {
  const counts = {};
  events.filter((e) => e.source === source).forEach((e) => {
    counts[e.event_type] = (counts[e.event_type] || 0) + 1;
  });
  const parts = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 2)
    .map(([type, n]) => `${n} ${type.replace(/_/g, " ")}`);
  return parts.length ? parts.join(" · ") : "No recent activity";
}

async function loadStatsAndCharts() {
  try {
    const [stats, sample] = await Promise.all([
      DevHubAPI.getStats(),
      DevHubAPI.getEvents("", SAMPLE_LIMIT),
    ]);
    if (sample?.events) eventSample = sample.events;

    const days = last7DayBuckets();
    const series = bucketCountsBySource(eventSample, days);

    renderStatGrid(stats, series);
    renderProjectChart(series, days);
    updateUnseenFromSample();
  } catch (err) {
    console.error(err);
  }
}

function renderStatGrid(stats, series) {
  const grid = document.getElementById("statGrid");
  grid.innerHTML = ["github", "jira", "slack", "confluence"].map((src) => {
    const counts = series[src];
    const trend = trendFor(counts);
    const arrow = trend.dir === "up" ? "↑" : trend.dir === "down" ? "↓" : "•";
    const total = stats?.[src] ?? 0;
    return `
      <div class="card stat-card">
        <div class="stat-head">
          <span class="stat-icon stat-icon--${src}">${ICON[src]}</span>
          <span class="stat-label">${SOURCE_LABEL[src]}</span>
        </div>
        <div class="stat-value">${total}</div>
        <div class="stat-sub">${typeBreakdown(eventSample, src)}</div>
        <div class="stat-trend is-${trend.dir}">${arrow} ${Math.abs(trend.pct)}% <span style="color:var(--text-muted);font-weight:400;">vs prev 3d</span></div>
        ${buildSparkline(counts)}
      </div>`;
  }).join("");
}

function renderProjectChart(series, days) {
  const container = document.getElementById("chartContainer");
  const legend = document.getElementById("chartLegend");
  const totalEvents = Object.values(series).reduce((a, s) => a + s.reduce((x, y) => x + y, 0), 0);

  if (totalEvents === 0) {
    container.innerHTML = `<div class="chart-empty">No activity yet this week — connect a tool and sync to see trends here.</div>`;
    legend.innerHTML = "";
    return;
  }

  const w = 480, h = 190, padL = 26, padR = 8, padT = 10, padB = 24;
  const innerW = w - padL - padR, innerH = h - padT - padB;
  const max = Math.max(1, ...Object.values(series).flat());
  const n = days.length;
  const stepX = n > 1 ? innerW / (n - 1) : 0;

  function pathFor(vals) {
    return vals.map((v, i) => {
      const x = padL + i * stepX;
      const y = padT + innerH - (v / max) * innerH;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
  }

  let gridLines = "";
  for (let g = 0; g <= 3; g++) {
    const y = padT + (innerH / 3) * g;
    gridLines += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}" stroke="var(--border-soft)" stroke-width="1"/>`;
  }

  let dayLabels = "";
  days.forEach((d, i) => {
    const x = padL + i * stepX;
    const label = new Date(d + "T00:00:00").toLocaleDateString(undefined, { weekday: "short" });
    dayLabels += `<text x="${x.toFixed(1)}" y="${h - 6}" font-size="9.5" fill="var(--text-muted)" font-family="var(--font-mono)" text-anchor="middle">${label}</text>`;
  });

  const lines = Object.entries(series).map(([src, vals]) => {
    const d = pathFor(vals);
    return `<path d="${d}" fill="none" stroke="${TOOL_COLOR[src]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
  }).join("");

  container.innerHTML = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;">${gridLines}${lines}${dayLabels}</svg>`;

  legend.innerHTML = Object.keys(series).map((src) => `
    <span class="chart-legend-item"><span class="swatch" style="background:${TOOL_COLOR[src]}"></span>${SOURCE_LABEL[src]}</span>
  `).join("");
}

// =====================================================
// TOP REPOSITORIES
// =====================================================
async function loadRepos() {
  const el = document.getElementById("reposList");
  if (!integrationsCache?.github?.connected) {
    el.innerHTML = `<div class="repos-empty">Connect GitHub to see your repositories here.</div>`;
    return;
  }
  try {
    const repos = await DevHubAPI.getGithubRepos();
    if (!repos || !repos.length) {
      el.innerHTML = `<div class="repos-empty">No repositories synced yet — click <strong>Sync</strong> above to pull them in.</div>`;
      return;
    }
    el.innerHTML = repos.slice(0, 6).map((repo) => {
      const activity = eventSample.filter((e) => e.source === "github" && e.repository === repo.full_name).length;
      return `
        <div class="repo-row">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 4v13a3 3 0 0 0 3 3h13"/><path d="M4 4h11a3 3 0 0 1 3 3v13"/></svg>
          <span class="repo-name">${repo.full_name}</span>
          <span class="repo-visibility">${repo.private ? "Private" : "Public"}</span>
          <span class="repo-count">${activity}</span>
        </div>`;
    }).join("");
  } catch (err) {
    console.error(err);
    el.innerHTML = `<div class="repos-empty">Couldn't load repositories.</div>`;
  }
}

document.getElementById("syncReposBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  const original = btn.textContent;
  btn.textContent = "Syncing…";
  btn.disabled = true;
  try {
    await DevHubAPI.syncGithubRepos();
    await Promise.all([loadRepos(), loadStatsAndCharts(), loadTimeline(currentFilter)]);
  } catch (err) {
    console.error(err);
    alert("Sync failed. Make sure GitHub is connected.");
  } finally {
    btn.textContent = original;
    btn.disabled = false;
  }
});

// =====================================================
// RECENT CONFLUENCE ACTIVITY
// =====================================================
function loadDocs() {
  const el = document.getElementById("docsList");
  const connected = integrationsCache?.confluence?.connected;
  const confluenceEvents = eventSample.filter((e) => e.source === "confluence").slice(0, 5);

  if (!connected) {
    el.innerHTML = `<div class="docs-empty">Connect Confluence to see recent page activity here.</div>`;
    return;
  }
  if (!confluenceEvents.length) {
    el.innerHTML = `<div class="docs-empty">No Confluence activity yet. Updates will appear here once your Confluence webhook starts sending events.</div>`;
    return;
  }
  el.innerHTML = confluenceEvents.map((e) => `
    <div class="doc-row">
      <span class="doc-icon">${ICON.confluence}</span>
      <div class="doc-meta">
        <div class="doc-title" title="${e.title}">${e.title}</div>
        <div class="doc-sub">${timeAgo(e.created_at)}</div>
      </div>
    </div>
  `).join("");
}

// =====================================================
// TIME AGO / TEXT HELPERS
// =====================================================
function timeAgo(date) {
  const diff = (Date.now() - new Date(date).getTime()) / 1000;
  if (diff < 60) return "Just now";
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} hr ago`;
  return `${Math.floor(diff / 86400)} day ago`;
}

function stripActor(title, actor) {
  if (!title) return "";
  if (title.startsWith(actor)) return title.slice(actor.length);
  return title;
}

function updateUnseenFromSample() {
  const lastSeen = localStorage.getItem("devhub_last_seen");
  if (!lastSeen) { refreshNotifBadge(); return; }
  const seenTs = new Date(lastSeen).getTime();
  unseenCount = eventSample.filter((e) => new Date(e.created_at).getTime() > seenTs).length;
  refreshNotifBadge();
}

// =====================================================
// RENDER SINGLE EVENT
// =====================================================
function renderEvent(event) {
  const div = document.createElement("div");
  div.className = "timeline-entry";
  div.dataset.search = `${event.actor} ${event.title}`.toLowerCase();

  const title = event.url
    ? `<a href="${event.url}" target="_blank"><span class="timeline-actor">${event.actor}</span>${stripActor(event.title, event.actor)}</a>`
    : `<span class="timeline-actor">${event.actor}</span>${stripActor(event.title, event.actor)}`;

  div.innerHTML = `
    <div class="timeline-node">
      <div class="timeline-node-ring"><span class="dot dot--${event.source}"></span></div>
    </div>
    <div class="timeline-body">
      <div class="timeline-meta">
        <span class="timeline-source-tag">${SOURCE_LABEL[event.source] || event.source}</span>
        <span>•</span>
        <span>${timeAgo(event.created_at)}</span>
      </div>
      <div class="timeline-title">${title}</div>
    </div>
  `;
  return div;
}

// =====================================================
// TIMELINE
// =====================================================
async function loadTimeline(source = "") {
  const container = document.getElementById("timeline");
  try {
    const response = await DevHubAPI.getEvents(source);
    if (!response) return;
    container.innerHTML = "";
    if (response.events.length === 0) {
      container.innerHTML = `<div class="timeline-empty">No activity available.</div>`;
      return;
    }
    response.events.forEach((event) => container.appendChild(renderEvent(event)));
    if (searchInput.value.trim()) searchInput.dispatchEvent(new Event("input"));
  } catch (err) {
    console.error(err);
    container.innerHTML = `<div class="timeline-empty">Unable to load timeline.</div>`;
  }
}

// =====================================================
// LIVE WEBSOCKET
// =====================================================
function connectLiveFeed() {
  try {
    const ws = new WebSocket(DevHubAPI.wsURL());

    ws.onmessage = (msg) => {
      const event = JSON.parse(msg.data);

      eventSample.unshift(event);
      if (eventSample.length > SAMPLE_LIMIT) eventSample.pop();
      unseenCount += 1;
      refreshNotifBadge();

      if (currentFilter && event.source !== currentFilter) return;

      const timeline = document.getElementById("timeline");
      const empty = timeline.querySelector(".timeline-empty");
      if (empty) empty.remove();
      timeline.prepend(renderEvent(event));

      loadStatsAndCharts();
    };

    ws.onerror = (err) => console.error(err);
    ws.onclose = () => setTimeout(connectLiveFeed, 5000);
  } catch (err) {
    console.error(err);
  }
}

// =====================================================
// INITIALIZE
// =====================================================
async function initializeDashboard() {
  initUserHeader();
  await loadIntegrations();
  await Promise.all([loadStatsAndCharts(), loadTimeline()]);
  connectLiveFeed();
}

initializeDashboard();

// Refresh after returning from an OAuth connect flow, and auto-sync so
// data shows up immediately instead of requiring a manual click.
const params = new URLSearchParams(window.location.search);
const justConnected = ["jira", "github", "slack", "confluence"].find((p) => params.get(p) === "connected");
if (justConnected) {
  history.replaceState({}, "", window.location.pathname);
  initializeDashboard().then(() => {
    if (SYNCABLE[justConnected]) runSync(justConnected);
  });
}

setInterval(() => {
  loadStatsAndCharts();
  loadTimeline(currentFilter);
}, 60000);
