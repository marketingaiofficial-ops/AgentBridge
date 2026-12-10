// AgentBridge dashboard. Plain JS, no build step.
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = {
  key: null, publicUrl: location.origin, user: null, workspaceName: "AgentBridge", userQuery: "", hookEvents: null,
  appView: localStorage.getItem("ab_appview") || "grid", pgArgs: null, sys: null,
  toolkits: [], accounts: [], logs: [], view: "overview",
  appFilter: "all", appCat: "all", logFilter: "all", integrateTab: "mcp", pgTab: "response", lastRun: null,
  mcpApps: new Set(["weather", "hackernews"]),
  agentConfigured: false, chat: null, agentApps: null, chatBusy: false,
};
const userId = () => ($("#userId").value.trim() || state.user?.email || "default");
const tk = (slug) => state.toolkits.find((t) => t.slug === slug);

// ---------------- icons ----------------
const ICONS = {
  overview: '<path d="M3 13h8V3H3zM13 21h8V11h-8zM3 21h8v-6H3zM13 3v6h8V3z"/>',
  apps: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  accounts: '<circle cx="9" cy="8" r="4"/><path d="M2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1"/><path d="M17 11l2 2 4-4"/>',
  playground: '<polygon points="6 4 20 12 6 20 6 4"/>',
  logs: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  integrate: '<path d="M16 18l6-6-6-6M8 6l-6 6 6 6"/>',
  keys: '<circle cx="8" cy="15" r="4"/><path d="M10.8 12.2 20 3m-3 3 3 3m-6 0 3 3"/>',
  agent: '<path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/><path d="M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
  docs: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
  users: '<circle cx="9" cy="8" r="4"/><path d="M2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1"/><path d="M16 3.5a4 4 0 0 1 0 8M22 21v-1a6 6 0 0 0-4-5.6"/>',
  webhooks: '<path d="M18 16.98h-5.99c-1.1 0-1.95.94-2.48 1.9A4 4 0 0 1 2 17c.01-.7.2-1.4.57-2"/><path d="m6 17 3.13-5.78c.53-.97.1-2.18-.5-3.1a4 4 0 1 1 6.89-4.06"/><path d="m12 6 3.13 5.73C15.66 12.7 16.9 13 18 13a4 4 0 0 1 0 8"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
};
Object.assign(ICONS, {
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  shield: '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 9.5-4-1.2-7-5-7-9.5V6z"/>',
  db: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  link: '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
  alert: '<path d="M12 4 2.5 20h19zM12 10v4M12 17h.01"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  audit: '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 9.5-4-1.2-7-5-7-9.5V6z"/><path d="m9 12 2 2 4-4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
});
const icon = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
const NAV = [
  ["Start here", [["overview", "Home"], ["apps", "Apps"], ["agent", "AI agent"], ["playground", "Playground"]]],
  ["People and activity", [["users", "End users"], ["accounts", "Connected accounts"], ["logs", "Logs"]]],
  ["For developers", [["integrate", "Connect your agent"], ["keys", "API keys"], ["webhooks", "Webhooks"], ["docs", "API reference"]]],
  ["Workspace", [["settings", "Settings"], ["audit", "Audit log"]]],
];
const TITLES = { overview: "Home", apps: "Apps", agent: "AI agent", users: "End users", accounts: "Connected accounts", playground: "Playground", logs: "Logs",
  integrate: "Connect your agent", keys: "API keys", webhooks: "Webhooks", docs: "API reference", settings: "Settings", audit: "Audit log" };

const CATEGORIES = {
  dev: ["Developer", ["github", "linear", "jira"]],
  comms: ["Communication", ["slack", "gmail", "discord", "telegram", "sendgrid", "twilio"]],
  work: ["Productivity", ["googlecalendar", "googledrive", "notion", "asana", "trello", "todoist", "airtable"]],
  biz: ["Sales & commerce", ["stripe", "hubspot", "shopify", "zendesk", "mailchimp"]],
  info: ["Data & research", ["web", "wikipedia", "hackernews", "weather", "currency", "crypto", "holidays", "dictionary", "arxiv", "openlibrary", "nasa", "worldtime", "iplookup"]],
  util: ["Utilities", ["utilities", "qrcode"]],
};
const categoryOf = (slug) => Object.keys(CATEGORIES).find((k) => CATEGORIES[k][1].includes(slug)) || "info";

const appLogo = (t, cls = "") => `<span class="app-logo ${cls}" style="background:${esc(t?.color || "#888")}">${esc((t?.name || "?")[0])}</span>`;

// ---------------- network ----------------
// Every request goes through request(): a time limit, one quiet retry for reads,
// and errors written for people instead of status codes.
class ApiError extends Error {
  constructor(message, status, kind) { super(message); this.status = status; this.kind = kind; }
}
const net = { down: false, timer: null, hide: null };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const SLOW_PATHS = /^\/api\/v1\/(tools\/execute|agent\/)|^\/api\/auth\/database/;
const statusMessage = (s) => s === 429 ? "Too many requests right now. Wait a moment and try again."
  : s === 403 ? "You don't have permission to do that."
  : s === 404 ? "That wasn't found. It may have been removed."
  : s >= 500 ? `The server had a problem (code ${s}). Please try again in a moment.`
  : `Something went wrong (code ${s}). Please try again.`;
async function request(url, opts = {}, headers = {}) {
  const method = opts.method || "GET";
  const limit = opts.timeout || (SLOW_PATHS.test(url) ? 120000 : 25000);
  const tries = method === "GET" ? 2 : 1;
  for (let attempt = 1; ; attempt++) {
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), limit);
    let res, data;
    try {
      res = await fetch(url, {
        method, signal: ctl.signal,
        headers: { ...headers, ...(opts.body ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) },
        body: opts.body ? JSON.stringify(opts.body) : undefined,
      });
      data = await res.json().catch(() => ({}));
    } catch (e) {
      clearTimeout(timer);
      if (attempt < tries) { await sleep(500); continue; }
      if (e.name === "AbortError") throw new ApiError("That took too long, so it was stopped. Please try again.", 0, "timeout");
      setOffline(true);
      throw new ApiError("Can't reach the server. Check your connection and try again.", 0, "network");
    }
    clearTimeout(timer);
    if (net.down) setOffline(false);
    if ([502, 503, 504].includes(res.status) && attempt < tries) { await sleep(600); continue; }
    if (!res.ok) throw new ApiError(data.error || statusMessage(res.status), res.status, "http");
    return data;
  }
}
async function api(path, opts = {}) {
  // The session decides what the signed-in teammate may do. The key is sent too, for servers older than roles.
  const headers = { "x-session": getSession() };
  if (state.key) headers["x-api-key"] = state.key;
  try { return await request("/api/v1/" + path, opts, headers); }
  catch (e) {
    if (e.status !== 401 || opts.retried) throw e;
    // The server no longer accepts the session: check once, then ask to sign in again.
    let renewed;
    try { renewed = await bootstrap(); } catch { throw e; }
    if (renewed) return api(path, { ...opts, retried: true });
    sessionEnded();
    throw new ApiError("Your session ended. Please sign in again.", 401, "session");
  }
}

// Connection banner: appears when a request can't reach the server, and clears itself when it can again.
function setOffline(on) {
  if (net.down === on) return;
  net.down = on;
  let b = $("#netBanner");
  if (!b) { b = document.createElement("div"); b.id = "netBanner"; b.setAttribute("role", "status"); document.body.appendChild(b); }
  clearInterval(net.timer); clearTimeout(net.hide);
  b.hidden = false;
  if (on) {
    b.className = "net-banner";
    b.innerHTML = `${icon("alert")}<span>Connection lost. Trying to reconnect…</span><button type="button" class="btn sm" id="netRetry">Try now</button>`;
    $("#netRetry").onclick = checkConnection;
    net.timer = setInterval(checkConnection, 5000);
  } else {
    b.className = "net-banner back";
    b.innerHTML = `${icon("check")}<span>You're back online</span>`;
    net.hide = setTimeout(() => (b.hidden = true), 2600);
    // A page that failed to load while offline loads itself again.
    if (state.user && !$("#app").hidden && $("#view-" + state.view + " > .load-error")) show(state.view);
  }
}
async function checkConnection() {
  try { if ((await fetch("/api/auth/status", { cache: "no-store" })).ok) setOffline(false); } catch { /* still offline */ }
}
window.addEventListener("offline", () => setOffline(true));
window.addEventListener("online", checkConnection);

let sessionGone = false;
function sessionEnded() {
  if (sessionGone) return;
  sessionGone = true;
  clearSession();
  sessionStorage.setItem("ab_notice", "Your session ended, so we signed you out to keep your workspace safe. Sign in to carry on where you left off.");
  location.reload();
}

function toast(msg, err = false) {
  const t = $("#toast");
  msg = String(msg);
  t.innerHTML = '<span></span><button type="button" class="x" aria-label="Dismiss">×</button>';
  t.firstChild.textContent = msg;
  t.className = "show" + (err ? " err" : "");
  t.setAttribute("role", err ? "alert" : "status");
  clearTimeout(t._h);
  // Errors stay long enough to read; they can also be dismissed.
  t._h = setTimeout(() => (t.className = ""), err ? Math.min(12000, 5000 + msg.length * 45) : 2800);
}
$("#toast").addEventListener("click", (e) => { if (e.target.closest(".x")) { clearTimeout($("#toast")._h); $("#toast").className = ""; } });
const fail = (e) => { if (e?.kind !== "session") toast(e?.message || String(e), true); };
window.addEventListener("unhandledrejection", (e) => {
  if (e.reason?.kind === "session") return e.preventDefault();
  console.error(e.reason);
  toast(e.reason instanceof ApiError ? e.reason.message : "Something went wrong. Please try again.", true);
});

const ago = (ts) => {
  const s = Math.floor(Date.now() / 1000 - ts);
  if (s < 45) return "just now";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return new Date(ts * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
};

function codeBlock(text, cls = "") {
  return `<div class="code-wrap"><button type="button" class="copy-btn" data-copy="${esc(text)}">Copy</button><pre class="code ${cls}">${hl(text)}</pre></div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-copy]");
  if (!b) return;
  navigator.clipboard.writeText(b.dataset.copy).then(() => {
    toast("Copied to clipboard");
    if (b.classList.contains("copy-btn")) { b.textContent = "Copied"; setTimeout(() => (b.textContent = "Copy"), 1500); }
  });
});

// ---------------- dialogs ----------------
function dialog(html, onSubmit, wide) {
  const dlg = $("#dlg");
  dlg.className = wide ? "wide" : "";
  $("#dlgBody").innerHTML = html;
  dlg.showModal();
  return new Promise((resolve) => {
    dlg.onclose = () => resolve(dlg.returnValue === "ok" ? (onSubmit ? onSubmit(new FormData($("#dlgBody"))) : true) : null);
  });
}
const confirmDialog = (title, text, okLabel = "Confirm", danger = true) => dialog(`<h3>${esc(title)}</h3><p>${esc(text)}</p>
  <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn ${danger ? "danger" : "primary"}" value="ok">${esc(okLabel)}</button></div>`);

// ---------------- drawer ----------------
function openDrawer(html) {
  $("#drawer").innerHTML = html;
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
  $("#drawerBg").hidden = false;
}
function closeDrawer() {
  $("#drawer").classList.remove("open");
  $("#drawer").setAttribute("aria-hidden", "true");
  $("#drawerBg").hidden = true;
}
$("#drawerBg").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

// ---------------- data ----------------
async function loadAccounts() {
  state.accounts = (await api("connected_accounts")).items;
}
async function loadLogs(limit = 200) { state.logs = (await api("logs?limit=" + limit)).items; }
async function loadToolkits() { state.toolkits = (await api("toolkits")).items; }
const connectedFor = (slug, uid = userId()) => state.accounts.find((a) => a.toolkit === slug && a.user_id === uid);

function appStatus(t) {
  if (t.auth.type === "none") return { key: "ready", pill: '<span class="pill ok">Ready, no sign-in</span>' };
  if (connectedFor(t.slug)) return { key: "connected", pill: '<span class="pill ok">Connected</span>' };
  if (t.auth.type === "oauth2" && !t.auth.configured) return { key: "setup", pill: '<span class="pill warn">Needs OAuth setup</span>' };
  return { key: "available", pill: '<span class="pill">Not connected</span>' };
}

// ---------------- routing ----------------
const PAGE_DESC = {
  apps: "Each app is a set of tools your agents can call. Connect one for a user, or send them a link to connect it themselves.",
  agent: "Chat with Claude. It uses your connected apps to get things done for the user you're acting as.",
  playground: "Run any tool exactly as an agent would, for the user selected at the top.",
  users: "The people your agents act for. Each has their own connected apps. You are one too: your email is the default.",
  accounts: "Every app a user has connected. Credentials are encrypted and never shown again.",
  logs: "Every tool call from the playground, the API, MCP and the agent. Click a row for details.",
  integrate: "Plug AgentBridge into any agent. MCP is quickest for Claude and Cursor. Use the REST API from your own code.",
  keys: "Your agents send one of these keys with every request. Give each agent its own key, limited to the apps it needs.",
  webhooks: "Tell your own systems what happens here in real time: tool calls, failures and new connections. Every delivery is signed.",
  docs: "Everything the dashboard does is available over HTTP.",
  settings: "Your workspace, team, appearance and the AI agent.",
  audit: "Who did what in this workspace, and when: sign-ins, team changes, keys, connections and settings. The newest 500 events are kept.",
};
const recentErrors = () => state.logs.filter((l) => !l.successful && Date.now() / 1000 - l.ts < 86400);
function navBadge(v) {
  if (v === "accounts" && state.accounts.length) return `<span class="count">${state.accounts.length}</span>`;
  if (v === "logs") { const n = recentErrors().length; if (n) return `<span class="count bad" title="${n} failed call${n > 1 ? "s" : ""} in the last 24 hours">${n}</span>`; }
  if (v === "agent" && !state.agentConfigured) return '<span class="count new">Set up</span>';
  return "";
}
// The sidebar is ThreeUI's <AnimatedTopDock variant="glass" particles={22} thickness={0.115} dispersion={0.050} specular={0.85}
// rim={0.50} drift={1.00} proximity={44} heightGrowth={20} drop={11.0} />. The port is in threeui-dock.js.
const DOCK_PROPS = { variant: "glass", particles: 22, thickness: 0.115, dispersion: 0.05, specular: 0.85, rim: 0.5, drift: 0.25, proximity: 22, heightGrowth: 0, drop: 0, field: false };
// Both docks are flat near-black: they keep the pointer highlight but draw no field.
const SIDE_DOCK_PROPS = DOCK_PROPS;
// The dock measures its links once, so they are built once and then updated in place.
function renderNav() {
  const nav = $("#nav");
  if (!nav.childElementCount) {
    nav.innerHTML = NAV.map(([group, items], gi) => `${gi ? '<div class="nav-sep"></div>' : ""}<div class="nav-group">${group}</div>` +
      items.map(([v, label]) => `<a class="atd-glass__item" data-dock-item href="#${v}" data-view="${v}" title="${label}"><span class="atd-glass__icon" aria-hidden="true">${icon(v)}</span><span>${label}</span></a>`).join("")).join("");
    try { window.ThreeUIDock?.mount($("#sideDock"), SIDE_DOCK_PROPS); } catch (e) { console.error(e); }
    // On a short window the list scrolls: mark which end has more so the stylesheet can fade it.
    const ends = () => { nav.toggleAttribute("data-above", nav.scrollTop > 2); nav.toggleAttribute("data-below", nav.scrollTop + nav.clientHeight < nav.scrollHeight - 2); };
    nav.addEventListener("scroll", ends, { passive: true });
    new ResizeObserver(ends).observe(nav);
  }
  for (const a of $$("a[data-view]", nav)) {
    const v = a.dataset.view, on = state.view === v;
    if (v === "audit") a.hidden = !isAdmin();
    a.classList.toggle("active", on);
    if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    const badge = navBadge(v), old = $(".count", a);
    if ((old?.outerHTML ?? "") !== badge) { old?.remove(); a.insertAdjacentHTML("beforeend", badge); }
  }
  // keep the current page's link in sight when the list is scrolled
  const cur = $('a[aria-current="page"]', nav);
  if (cur && nav.scrollHeight > nav.clientHeight + 2) {
    if (cur.offsetTop < nav.scrollTop) nav.scrollTop = Math.max(0, cur.offsetTop - 30);
    else if (cur.offsetTop + cur.offsetHeight > nav.scrollTop + nav.clientHeight) nav.scrollTop = cur.offsetTop + cur.offsetHeight - nav.clientHeight + 8;
  }
}
async function show(view) {
  if (!TITLES[view]) view = "overview";
  const changed = state.view !== view;
  state.view = view;
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + view));
  $("#pageTitle").textContent = $("#crumb").textContent = TITLES[view];
  $("#pageDesc").textContent = PAGE_DESC[view] || "";
  $(".page-head").classList.toggle("plain", view === "overview");
  $(".sidebar").classList.remove("open");
  closeDrawer(); closeMenus();
  renderNav();
  if (changed) window.scrollTo(0, 0);
  const el = $("#view-" + view);
  if (!el.innerHTML || el.querySelector(":scope > .load-error")) el.innerHTML = '<div class="skeleton"></div>';
  try { await RENDER[view](el); shownAt[view] = Date.now(); }
  catch (e) {
    if (e?.kind !== "session") console.error(e);
    // Nothing on screen yet: explain in place. Otherwise keep what's there and say what happened.
    if (el.querySelector(":scope > .skeleton")) el.innerHTML = loadError(e); else fail(e);
  }
  renderNav();
}
const shownAt = {};
const loadError = (e) => `<div class="card load-error"><div class="ico">${icon("alert")}</div>
  <h3>${e?.kind === "network" ? "We can't reach the server" : "This page didn't load"}</h3>
  <p>${esc(e instanceof ApiError ? e.message : "Something went wrong on our side. Your data is safe.")}</p>
  <div class="row"><button type="button" class="btn primary" data-reload-view>Try again</button>${state.view === "overview" ? "" : '<a class="btn" href="#overview">Go to Home</a>'}</div></div>`;
document.addEventListener("click", (e) => { if (e.target.closest("[data-reload-view]")) show(state.view); });
// Coming back to the tab after a while: bring the summary pages up to date.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || !state.user || $("#app").hidden || document.querySelector("dialog[open]")) return;
  if (["overview", "accounts"].includes(state.view) && Date.now() - (shownAt[state.view] || 0) > 60000) show(state.view);
});
window.addEventListener("hashchange", () => show(location.hash.slice(1)));
$("#menuBtn").addEventListener("click", () => $(".sidebar").classList.toggle("open"));
$("#sideScrim").addEventListener("click", () => $(".sidebar").classList.remove("open"));

// ================= Overview =================
const firstName = () => (state.user?.name || "").trim().split(/\s+/)[0] || "there";
const greeting = () => { const h = new Date().getHours(); return h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"; };
function spark(values) {
  const W = 92, H = 34, max = Math.max(1, ...values), n = values.length;
  const d = values.map((v, i) => (i ? "L" : "M") + ((i / (n - 1)) * W).toFixed(1) + "," + (H - 3 - (v / max) * (H - 8)).toFixed(1)).join("");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path class="a" d="${d}L${W},${H}L0,${H}Z"/><path class="l" d="${d}"/></svg>`;
}
function weekStats(logs) {
  const now = Date.now() / 1000, wk = 7 * 86400;
  const cur = logs.filter((l) => now - l.ts < wk), prev = logs.filter((l) => now - l.ts >= wk && now - l.ts < 2 * wk);
  const rate = (a) => (a.length ? (a.filter((l) => l.successful).length / a.length) * 100 : null);
  const avg = (a) => (a.length ? Math.round(a.reduce((n, l) => n + (l.duration_ms || 0), 0) / a.length) : null);
  const daily = [];
  for (let i = 6; i >= 0; i--) daily.push(cur.filter((l) => l.ts >= now - (i + 1) * 86400 && l.ts < now - i * 86400).length);
  return { cur, prev, rate: rate(cur), prevRate: rate(prev), avg: avg(cur), prevAvg: avg(prev), daily };
}
function deltaPill(diff, unit, goodWhenUp = true) {
  if (diff === null || !isFinite(diff)) return "";
  if (Math.abs(diff) < 0.5) return '<span class="delta">No change</span>';
  const up = diff > 0;
  return `<span class="delta ${up === goodWhenUp ? "up" : "down"}">${up ? "▲" : "▼"} ${Math.abs(Math.round(diff))}${unit}</span>`;
}
function setupSteps() {
  const free = state.toolkits.filter((t) => t.auth.type === "none").length;
  return [
    { done: state.accounts.length > 0, t: "Connect an app", d: `Connect GitHub, Slack, Gmail and more with a token or sign-in. ${free} apps need no sign-in at all.`, go: "apps" },
    { done: state.logs.length > 0, t: "Run your first tool", d: "See exactly what your agent gets back, in the playground.", go: "playground" },
    { done: state.logs.some((l) => l.source === "api" || l.source === "mcp"), t: "Connect your own agent", d: "Call tools from your code with the REST API, or add the MCP URL to Claude or Cursor.", go: "integrate" },
    { done: state.agentConfigured, t: "Turn on the AI agent", d: "Add a Claude API key to chat with an agent that uses your apps.", go: "agent" },
  ];
}
// Home keeps the essentials on screen; charts and workspace health open on request and the choice is remembered.
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-home-more]"); if (!b) return;
  const box = $("#homeMore"), open = box.hidden;
  box.hidden = !open; b.setAttribute("aria-expanded", String(open));
  $("span", b).textContent = `${open ? "Hide" : "Show"} charts and workspace health`;
  localStorage.setItem("ab_home_more", open ? "1" : "0");
  if (open) box.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
});
async function renderOverview(el) {
  const [, , sys] = await Promise.all([loadAccounts(), loadLogs(), api("settings").catch(() => null)]);
  if (sys) state.sys = sys;
  const logs = state.logs, w = weekStats(logs), errs = recentErrors().length;
  const tools = state.toolkits.reduce((n, t) => n + t.tools.length, 0);
  const steps = setupSteps(), doneN = steps.filter((s) => s.done).length;
  const users = new Set(state.accounts.map((a) => a.user_id)).size;
  const callsDelta = w.prev.length ? ((w.cur.length - w.prev.length) / w.prev.length) * 100 : null;
  const quick = ["weather", "hackernews", "wikipedia", "currency"].map(tk).filter(Boolean);
  const ok = (b, yes, no) => (b ? `<span class="pill ok">${yes}</span>` : `<span class="pill warn">${no}</span>`);
  const tryTool = allTools().some((x) => x.slug === "WEATHER_GET_CURRENT") ? "WEATHER_GET_CURRENT" : "";
  const more = localStorage.getItem("ab_home_more") === "1"; // charts and health stay folded away until asked for
  el.innerHTML = `
    <div class="hero"><div><h2>${greeting()}, ${esc(firstName())}</h2>
      <p>${state.toolkits.length} apps and ${tools} tools are ready for your agents.${errs ? ` <a href="#logs">${errs} call${errs > 1 ? "s" : ""} failed in the last 24 hours.</a>` : logs.length ? " Everything is running smoothly." : " Run a tool to see activity here."}</p></div>
      ${heroArt()}</div>
    <div class="sec-title"><h2>What would you like to do?</h2><span>Pick one to get going. Each takes about a minute.</span></div>
    <div class="tasks">
      <a class="task" href="#apps"><span class="ico">${icon("apps")}</span><b>Connect an app</b><p>Link GitHub, Slack, Gmail and more, so your agent can work with them.</p><span class="go">Browse apps${icon("arrow")}</span></a>
      ${tryTool ? `<button type="button" class="task t2" data-home-try="${tryTool}"><span class="ico">${icon("playground")}</span><b>Try a tool</b><p>Run a real tool in seconds. No sign-in and no code needed.</p><span class="go">Run one now${icon("arrow")}</span></button>`
        : `<a class="task t2" href="#playground"><span class="ico">${icon("playground")}</span><b>Try a tool</b><p>Run any tool and see exactly what your agent gets back.</p><span class="go">Open the playground${icon("arrow")}</span></a>`}
      <a class="task t3" href="#agent"><span class="ico">${icon("agent")}</span><b>Ask the AI agent</b><p>Say what you need in plain words. It uses your apps to get it done.</p><span class="go">${state.agentConfigured ? "Start a chat" : "Set it up"}${icon("arrow")}</span></a>
      <a class="task t4" href="#integrate"><span class="ico">${icon("integrate")}</span><b>Use it in your own agent</b><p>Copy a ready-made link or code into Claude, Cursor or your product.</p><span class="go">Get the code${icon("arrow")}</span></a>
    </div>
    ${doneN < steps.length ? `<div class="card setup-strip"><div class="ss-head"><b>Your setup</b><span>${doneN} of ${steps.length} done</span>
        <div class="progress"><i style="width:${(doneN / steps.length) * 100}%"></i></div></div>
      <div class="ss-steps">${steps.map((s, i) => `<a class="ss-step ${s.done ? "done" : ""}" href="#${s.go}" title="${esc(s.d)}"><span class="n">${s.done ? icon("check") : i + 1}</span>${s.t}</a>`).join("")}</div></div>` : ""}
    <div class="sec-title"><h2>This week at a glance</h2><span>Tool calls from the last 7 days</span></div>
    <div class="stats">
      <div class="card stat"><div class="label">${icon("bolt")}Tool calls</div><div class="value">${w.cur.length.toLocaleString()}</div>
        <div class="foot">${deltaPill(callsDelta, "%")}<span>last 7 days</span></div>${w.cur.length ? spark(w.daily) : ""}</div>
      <div class="card stat"><div class="label">${icon("check")}Success rate</div><div class="value">${w.rate === null ? "—" : Math.round(w.rate) + "%"}</div>
        <div class="foot">${w.rate !== null && w.prevRate !== null ? deltaPill(w.rate - w.prevRate, " pts") : ""}<span>${w.rate === null ? "no calls yet" : "last 7 days"}</span></div></div>
      <div class="card stat"><div class="label">${icon("clock")}Average response</div><div class="value">${w.avg === null ? "—" : w.avg.toLocaleString() + '<small style="font-size:15px;font-weight:600;color:var(--muted)"> ms</small>'}</div>
        <div class="foot">${w.avg !== null && w.prevAvg ? deltaPill(((w.avg - w.prevAvg) / w.prevAvg) * 100, "%", false) : ""}<span>${w.avg === null ? "no calls yet" : "last 7 days"}</span></div></div>
      <div class="card stat"><div class="label">${icon("accounts")}Connected accounts</div><div class="value">${state.accounts.length}</div>
        <div class="foot"><span>${users} end user${users === 1 ? "" : "s"} · ${state.toolkits.length} apps available</span></div></div>
    </div>
    <div class="card" style="margin-top:18px"><div class="card-head"><h2>Recent activity</h2><a href="#logs" class="btn sm ghost">View all logs →</a></div>
        ${logs.length ? `<ul class="feed">${logs.slice(0, 5).map((l) => `<li>${appLogo(tk((l.tool || "").split("_")[0].toLowerCase()))}
          <div style="min-width:0"><div class="t">${esc(l.tool)}</div><div class="s">${esc(l.user_id)} · via ${esc(l.source)} · ${l.duration_ms} ms</div></div>
          <div class="r">${l.successful ? '<span class="pill ok">Success</span>' : '<span class="pill bad">Error</span>'}<span title="${new Date(l.ts * 1000).toLocaleString()}">${ago(l.ts)}</span></div></li>`).join("")}</ul>`
          : `<div class="empty"><div class="big">No activity yet</div>Tool calls from the playground, the API, MCP and the agent show up here.<br><a class="btn primary" href="#playground">Run a tool</a></div>`}</div>
    <div class="more-bar"><button type="button" class="btn more-toggle" data-home-more aria-expanded="${more}" aria-controls="homeMore"><span>${more ? "Hide" : "Show"} charts and workspace health</span><svg viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg></button></div>
    <div id="homeMore" class="home-more"${more ? "" : " hidden"}>
      ${analytics(logs)}
      <div class="two-col even" style="margin-top:16px">
        ${sys ? `<div class="card"><div class="card-head"><h2>Workspace health</h2><a href="#settings" class="btn sm ghost">Settings →</a></div><div class="health">
          <div><span>${icon("db")}Storage</span>${storagePill(sys.storage)}</div>
          <div><span>${icon("shield")}Token encryption</span>${ok(sys.encrypted, "On", "Off")}</div>
          <div><span>${icon("agent")}AI agent</span>${sys.agent_configured ? '<span class="pill ok">Ready</span>' : '<a href="#agent" class="pill warn">Needs a key</a>'}</div>
          <div><span>${icon("alert")}Failed calls, 24 h</span>${errs ? `<a href="#logs" class="pill bad">${errs}</a>` : '<span class="pill ok">None</span>'}</div></div></div>` : ""}
        ${quick.length ? `<div class="card"><div class="card-head"><h2>Try a tool now</h2><span class="sub">No sign-in needed</span></div>
          <div class="card-pad" style="padding-top:0;display:grid;gap:8px">${quick.map((t) => `<button class="quick" data-trytool="${t.tools[0].slug}">${appLogo(t)}<span><b>${esc(t.name)}</b><small class="mono">${esc(t.tools[0].slug)}</small></span>${icon("arrow").replace("<svg", '<svg class="go"')}</button>`).join("")}</div></div>` : ""}
      </div>
    </div>`;
  updateSetup();
}
$("#view-overview").addEventListener("click", (e) => {
  const t = e.target.closest("[data-home-try]");
  // Opens the playground with a tool already filled in, ready to run.
  if (t) { state.pgTool = t.dataset.homeTry; state.pgArgs = { city: "Ahmedabad" }; state.pgFocusRun = true; location.hash = "playground"; return; }
  handleAppAction(e);
});

// ================= Apps =================
const favs = () => { try { return new Set(JSON.parse(localStorage.getItem("ab_favs") || "[]")); } catch { return new Set(); } };
function toggleFav(slug) { const f = favs(); if (f.has(slug)) f.delete(slug); else f.add(slug); localStorage.setItem("ab_favs", JSON.stringify([...f])); return f.has(slug); }
const favBtn = (slug, on) => `<button type="button" class="fav ${on ? "on" : ""}" data-fav="${slug}" aria-pressed="${on}" aria-label="${on ? "Remove from favorites" : "Add to favorites"}" title="${on ? "Remove from favorites" : "Add to favorites"}">${icon("star")}</button>`;
async function renderApps(el) {
  await loadAccounts();
  const q = (el.querySelector(".search")?.value || "").toLowerCase(), fav = favs();
  const counts = { all: 0, ready: 0, connected: 0, setup: 0, fav: 0 };
  const rows = state.toolkits.map((t) => ({ t, s: appStatus(t), f: fav.has(t.slug) }));
  rows.forEach(({ s, f }) => { counts.all++; if (s.key === "ready" || s.key === "connected") counts.ready++; if (s.key === "connected") counts.connected++; if (s.key === "setup") counts.setup++; if (f) counts.fav++; });
  const match = ({ t, s, f }) =>
    (state.appCat === "all" || categoryOf(t.slug) === state.appCat) &&
    (state.appFilter === "all" || (state.appFilter === "fav" && f) || (state.appFilter === "ready" && (s.key === "ready" || s.key === "connected")) || s.key === state.appFilter) &&
    (!q || (t.name + " " + t.description + " " + t.tools.map((x) => x.slug).join(" ")).toLowerCase().includes(q));
  const list = rows.filter(match).sort((a, b) => b.f - a.f);
  const catTab = (k, label) => `<button class="${state.appCat === k ? "on" : ""}" data-cat="${k}">${label}<span class="n">${k === "all" ? rows.length : rows.filter(({ t }) => categoryOf(t.slug) === k).length}</span></button>`;
  const chip = (k, label) => `<button class="chip ${state.appFilter === k ? "on" : ""}" data-filter="${k}">${label}<span class="n">${counts[k]}</span></button>`;
  const none = `<div class="card empty" style="grid-column:1/-1"><div class="big">No apps match</div>Try a different search, category or filter.<br><button class="btn" data-filter="all" data-reset>Clear filters</button></div>`;
  const grid = `<div class="app-grid">${list.map(({ t, s, f }) => `
      <div class="card app-card" data-app="${t.slug}" tabindex="0">${favBtn(t.slug, f)}
        <div class="app-head">${appLogo(t)}<div><h3>${esc(t.name)}</h3><div class="meta">${t.tools.length} tools · ${authLabel(t.auth)}</div></div></div>
        <p>${esc(t.description)}</p>
        <div class="app-foot">${s.pill}${actionButton(t, s)}</div>
      </div>`).join("") || none}</div>`;
  const table = list.length ? `<div class="card"><div class="table-wrap"><table><thead><tr><th>App</th><th>Category</th><th>Sign-in</th><th>Tools</th><th>Status</th><th></th></tr></thead><tbody>
      ${list.map(({ t, s, f }) => `<tr class="expandable" data-app="${t.slug}"><td><div class="cell-app">${appLogo(t)}<div><div>${esc(t.name)}</div><div class="hint" style="margin:0;font-weight:400;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(t.description)}</div></div></div></td>
        <td style="white-space:nowrap">${CATEGORIES[categoryOf(t.slug)][0]}</td><td style="white-space:nowrap">${authLabel(t.auth)}</td><td>${t.tools.length}</td><td>${s.pill}</td>
        <td class="right" style="white-space:nowrap">${favBtn(t.slug, f)} ${actionButton(t, s)}</td></tr>`).join("")}</tbody></table></div></div>` : none;
  el.innerHTML = `
    <div class="toolbar">
      <input class="search" placeholder="Search ${rows.length} apps and their tools" value="${esc(q)}" aria-label="Search apps">
      <div class="chips">${chip("all", "All")}${chip("ready", "Ready to use")}${chip("connected", "Connected")}${chip("setup", "Needs setup")}${chip("fav", "★ Favorites")}</div>
      <span class="spacer"></span>
      <div class="seg" role="group" aria-label="View"><button data-appview="grid" class="${state.appView === "grid" ? "on" : ""}" title="Grid view">${icon("apps")}</button><button data-appview="list" class="${state.appView === "list" ? "on" : ""}" title="List view">${icon("list")}</button></div>
    </div>
    <div class="cat-tabs">${catTab("all", "All categories")}${Object.entries(CATEGORIES).map(([k, [label]]) => catTab(k, label)).join("")}</div>
    ${state.appView === "list" ? table : grid}`;
  const search = el.querySelector(".search");
  search.oninput = debounce(() => renderApps(el).then(() => { const s = el.querySelector(".search"); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }), 150);
}
const authLabel = (a) => ({ none: "No sign-in", api_key: "API token", oauth2: "OAuth" }[a.type]);
function actionButton(t, s) {
  if (s.key === "ready" || s.key === "connected") return `<button class="btn sm" data-try="${t.slug}">Try it</button>`;
  if (s.key === "setup") return `<button class="btn sm" data-config="${t.slug}">Set up</button>`;
  return `<button class="btn sm primary" data-connect="${t.slug}">Connect</button>`;
}
function debounce(fn, ms) { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; }

$("#view-apps").addEventListener("click", (e) => {
  const el = $("#view-apps");
  const star = e.target.closest("[data-fav]");
  if (star) { e.stopPropagation(); toast(toggleFav(star.dataset.fav) ? "Added to favorites" : "Removed from favorites"); return renderApps(el); }
  const v = e.target.closest("[data-appview]");
  if (v) { state.appView = v.dataset.appview; localStorage.setItem("ab_appview", state.appView); return renderApps(el); }
  const f = e.target.closest("[data-filter]");
  if (f) { state.appFilter = f.dataset.filter; if (f.hasAttribute("data-reset")) { state.appCat = "all"; el.querySelector(".search").value = ""; } return renderApps(el); }
  const c = e.target.closest("[data-cat]");
  if (c) { state.appCat = c.dataset.cat; return renderApps(el); }
  if (handleAppAction(e)) return;
  const card = e.target.closest("[data-app]");
  if (card) openAppDrawer(card.dataset.app);
});
$("#view-apps").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.dataset.app) openAppDrawer(e.target.dataset.app); });

function handleAppAction(e) {
  const b = e.target.closest("button[data-try],button[data-connect],button[data-config],button[data-disconnect],button[data-link],button[data-trytool]");
  if (!b) return false;
  e.stopPropagation();
  if (b.dataset.try) { state.pgToolkit = b.dataset.try; location.hash = "playground"; }
  if (b.dataset.trytool) { state.pgTool = b.dataset.trytool; location.hash = "playground"; }
  if (b.dataset.connect) connect(b.dataset.connect);
  if (b.dataset.config) configureOAuth(b.dataset.config);
  if (b.dataset.link) shareLink(b.dataset.link, userId());
  if (b.dataset.disconnect) disconnect(b.dataset.disconnect);
  return true;
}
$("#drawer").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) return closeDrawer(); handleAppAction(e); });

function openAppDrawer(slug) {
  const t = tk(slug), s = appStatus(t), conn = connectedFor(slug);
  let authBlock;
  if (t.auth.type === "none") authBlock = `<div class="notice">This app needs no sign-in. Its tools work for every user right away.</div>`;
  else if (conn) authBlock = `<div class="notice">Connected for <b>${esc(conn.user_id)}</b> ${ago(conn.created_at)}. Account id <code>${esc(conn.id)}</code></div>
      <div style="display:flex;gap:8px;margin-top:12px"><button class="btn sm" data-connect="${slug}">Reconnect</button><button class="btn sm danger" data-disconnect="${conn.id}">Disconnect</button></div>`;
  else if (s.key === "setup") authBlock = `<div class="notice warn">Before users can connect ${esc(t.name)}, add your OAuth app's client ID and secret.</div>
      <div style="margin-top:12px"><button class="btn sm primary" data-config="${slug}">Set up OAuth</button></div>`;
  else authBlock = `<p class="muted" style="margin:0 0 12px">Connect it for <b class="mono">${esc(userId())}</b> yourself, or send that user a secure link so they connect it with their own account.</p>
      <div style="display:flex;gap:8px"><button class="btn sm primary" data-connect="${slug}">Connect now</button><button class="btn sm" data-link="${slug}">Get a link for the user</button></div>`;
  openDrawer(`
    <div class="drawer-head">${appLogo(t)}<div><h2>${esc(t.name)}</h2><div class="muted" style="font-size:13px">${authLabel(t.auth)} · ${t.tools.length} tools</div></div>
      <button class="icon-btn" data-close aria-label="Close" title="Close (Esc)">✕</button></div>
    <div class="drawer-body">
      <p style="margin-top:0">${esc(t.description)}</p>
      <h4>Connection</h4>${authBlock}
      ${t.auth.type === "oauth2" && t.auth.configured ? `<div style="margin-top:8px"><button class="btn sm ghost" data-config="${slug}">Edit OAuth app</button></div>` : ""}
      <h4>Tools</h4>
      <div class="tool-list">${t.tools.map((x) => `<div class="tool-item"><div><div class="slug">${esc(x.slug)}</div><div class="desc">${esc(x.description)}</div></div>
        <button class="btn sm" data-trytool="${x.slug}">Try</button></div>`).join("")}</div>
      ${t.docs_url ? `<h4>Reference</h4><a href="${esc(t.docs_url)}" target="_blank" rel="noopener">${esc(t.name)} API docs ↗</a>` : ""}
    </div>`);
}

async function connect(slug) {
  try {
    const link = await api("connect_links", { method: "POST", body: { toolkit: slug, user_id: userId() } });
    const w = window.open(link.url, "ab_connect", "width=520,height=720");
    if (!w) location.href = link.url;
  } catch (e) { fail(e); }
}
async function shareLink(slug, uid) {
  try {
    const link = await api("connect_links", { method: "POST", body: { toolkit: slug, user_id: uid } });
    await dialog(`<h3>Link for ${esc(uid)}</h3><p>Send this to the user. They'll connect their own ${esc(tk(slug).name)} account. The link works once and expires in 15 minutes.</p>
      ${codeBlock(link.url)}<div class="row"><button class="btn primary" value="cancel">Done</button></div>`);
  } catch (e) { fail(e); }
}
async function disconnect(id) {
  if (!(await confirmDialog("Disconnect this account?", "Agents will lose access to this app for this user. They can connect it again later.", "Disconnect"))) return;
  try { await api("connected_accounts/" + id, { method: "DELETE" }); toast("Account disconnected"); show(state.view); } catch (e) { fail(e); }
}
async function configureOAuth(slug) {
  const t = tk(slug);
  const vals = await dialog(`<h3>${esc(t.name)} OAuth app</h3><p>${esc(t.auth.setup_help || "")}</p>
    <label class="field">Redirect URI: add this to your OAuth app</label>${codeBlock(t.auth.redirect_uri)}
    <label class="field">Client ID<span class="req">*</span></label><input name="client_id" required autocomplete="off">
    <label class="field">Client secret<span class="req">*</span></label><input name="client_secret" type="password" required autocomplete="off">
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Save</button></div>`,
    (f) => ({ client_id: f.get("client_id"), client_secret: f.get("client_secret") }));
  if (!vals) return;
  try { await api("auth_configs/" + slug, { method: "POST", body: vals }); await loadToolkits(); toast("Saved. Users can connect now."); show(state.view); } catch (e) { fail(e); }
}
window.addEventListener("message", (e) => {
  if (e.origin === location.origin && e.data === "agentbridge:connected") { toast("Account connected"); show(state.view); }
});

// ================= Accounts =================
async function renderAccounts(el) {
  await loadAccounts();
  const rows = state.accounts;
  el.innerHTML = `
    <div class="toolbar"><span class="spacer"></span>
      <button class="btn primary" id="newLink">Create connect link</button></div>
    <div class="card">${rows.length ? `<div class="table-wrap"><table><thead><tr><th>App</th><th>User</th><th>Account id</th><th>Status</th><th>Connected</th><th></th></tr></thead><tbody>
      ${rows.map((a) => `<tr><td><div class="cell-app">${appLogo(tk(a.toolkit))}${esc(tk(a.toolkit)?.name || a.toolkit)}</div></td>
        <td class="mono">${esc(a.user_id)}</td><td class="mono">${esc(a.id)}</td><td><span class="pill ok">Active</span></td>
        <td>${ago(a.created_at)}</td><td class="right"><button class="btn sm danger" data-disconnect="${a.id}">Disconnect</button></td></tr>`).join("")}
      </tbody></table></div>` : `<div class="empty"><div class="big">No connected accounts yet</div>Connect an app yourself, or create a link for a user.<br><a class="btn primary" href="#apps">Browse apps</a></div>`}</div>`;
  $("#newLink").onclick = async () => {
    const opts = state.toolkits.filter((t) => t.auth.type !== "none").map((t) => `<option value="${t.slug}" ${t.auth.type === "oauth2" && !t.auth.configured ? "disabled" : ""}>${esc(t.name)}${t.auth.type === "oauth2" && !t.auth.configured ? " (needs OAuth setup)" : ""}</option>`).join("");
    const v = await dialog(`<h3>Create a connect link</h3><p>The user opens it and connects their own account. No dashboard access needed.</p>
      <label class="field">App</label><select name="app">${opts}</select>
      <label class="field">User ID<span class="req">*</span></label><input name="uid" value="${esc(userId())}" required>
      <p class="hint">Use the same ID your app uses for this person, e.g. their user id or email.</p>
      <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Create link</button></div>`,
      (f) => ({ app: f.get("app"), uid: f.get("uid").trim() }));
    if (v) shareLink(v.app, v.uid);
  };
}
$("#view-accounts").addEventListener("click", handleAppAction);

// ================= Playground =================
const allTools = () => state.toolkits.flatMap((t) => t.tools);
const storagePill = (kind) => kind === "supabase" ? '<span class="pill ok">Supabase</span>' : kind === "redis" ? '<span class="pill ok">Upstash Redis</span>' : '<span class="pill plain">Local file</span>';
// "WEATHER_GET_CURRENT" -> "Get current", "max_results" -> "Max results"
const plain = (text) => { const w = String(text).replace(/_/g, " ").toLowerCase(); return w.charAt(0).toUpperCase() + w.slice(1); };
const toolLabel = (tool, kit) => { const pre = kit.slug.toUpperCase() + "_"; return plain(tool.slug.startsWith(pre) ? tool.slug.slice(pre.length) : tool.slug.replace(/^[^_]+_/, "")); };
function renderPlayground(el) {
  if (!el.dataset.built) {
    el.dataset.built = "1";
    if (!state.pgTool && !state.pgToolkit) {
      const easy = allTools().find((x) => x.slug === "WEATHER_GET_CURRENT") || allTools().find((x) => tk(x.toolkit).auth.type === "none");
      if (easy) state.pgTool = easy.slug;
    }
    el.innerHTML = `
      
      <div class="pg">
        <div class="card card-pad">
          <div class="recent" id="pgRecent" hidden></div>
          <label class="field" for="pgTool">Tool</label>
          <select id="pgTool">${state.toolkits.map((t) => `<optgroup label="${esc(t.name)}">${t.tools.map((x) => `<option value="${x.slug}">${esc(t.name)} · ${esc(toolLabel(x, t))}</option>`).join("")}</optgroup>`).join("")}</select>
          <p class="tool-desc" id="pgDesc"></p>
          <div id="pgNotice"></div>
          <form id="pgForm" onsubmit="return false"></form>
          <div class="run-row"><button class="btn primary" id="pgRun">Run tool</button><span class="kbd">Ctrl ↵</span></div>
        </div>
        <div class="card">
          <div class="tabs" id="pgTabs">
            <button class="tab" data-tab="response">Response</button><button class="tab" data-tab="curl">cURL</button><button class="tab" data-tab="python">Python</button>
            <span class="right" id="pgMeta"></span>
          </div>
          <div id="pgOut"></div>
        </div>
      </div>`;
    $("#pgTool").onchange = () => { buildForm(); renderPgOut(); };
    $("#pgRun").onclick = runTool;
    $("#pgTabs").onclick = (e) => { const t = e.target.closest("[data-tab]"); if (t) { state.pgTab = t.dataset.tab; renderPgOut(); } };
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) runTool(); });
    el.addEventListener("input", debounce(renderPgOut, 200));
  }
  if (state.pgTool) { $("#pgTool").value = state.pgTool; state.pgTool = null; }
  else if (state.pgToolkit) { const f = allTools().find((x) => x.toolkit === state.pgToolkit); if (f) $("#pgTool").value = f.slug; state.pgToolkit = null; }
  return loadAccounts().then(() => {
    buildForm(); applyPgArgs(); drawRecent(); renderPgOut();
    if (state.pgFocusRun) { state.pgFocusRun = false; $("#pgRun").focus(); }
  });
}
function currentTool() { return allTools().find((x) => x.slug === $("#pgTool").value); }
function buildForm() {
  const tool = currentTool();
  if (!tool) return;
  const t = tk(tool.toolkit);
  $("#pgDesc").innerHTML = `${esc(tool.description)} <code title="The name your agent or code uses for this tool">${esc(tool.slug)}</code>`;
  $("#pgNotice").innerHTML = t.auth.type !== "none" && !connectedFor(t.slug)
    ? `<div class="notice warn" style="margin-top:12px">${esc(t.name)} isn't connected for <b>${esc(userId())}</b>. <a href="#" data-connect-now="${t.slug}">Connect it</a> to run this tool.</div>` : "";
  const props = tool.parameters.properties || {}, req = tool.parameters.required || [];
  $("#pgForm").innerHTML = Object.keys(props).length ? Object.entries(props).map(([k, p]) => {
    const label = `<label class="field" for="f_${k}">${esc(plain(k))}${req.includes(k) ? '<span class="req">*</span>' : ""}</label>`;
    const def = p.default ?? "";
    let input;
    if (p.enum) input = `<select id="f_${k}" name="${k}">${p.enum.map((v) => `<option ${v === def ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
    else if (["body", "content", "text"].includes(k)) input = `<textarea id="f_${k}" name="${k}" placeholder="${esc(p.description)}"></textarea>`;
    else input = `<input id="f_${k}" name="${k}" type="${p.type === "integer" ? "number" : "text"}" value="${esc(def)}" placeholder="${esc(p.description)}">`;
    return label + input;
  }).join("") : `<p class="hint" style="margin-top:14px">This tool takes no inputs.</p>`;
}
$("#view-playground").addEventListener("click", (e) => { const a = e.target.closest("[data-connect-now]"); if (a) { e.preventDefault(); connect(a.dataset.connectNow); } });
function formArgs() {
  const args = {};
  const tool = currentTool();
  for (const [k, v] of new FormData($("#pgForm"))) if (v !== "") args[k] = tool.parameters.properties[k]?.type === "integer" ? Number(v) : v;
  return args;
}
async function runTool() {
  const btn = $("#pgRun");
  if (btn.disabled) return;
  btn.disabled = true; btn.textContent = "Running…";
  state.pgTab = "response";
  const t0 = performance.now();
  try {
    const res = await api("tools/execute", { method: "POST", body: { tool: $("#pgTool").value, user_id: userId(), arguments: formArgs(), source: "playground" } });
    state.lastRun = { res, ms: Math.round(performance.now() - t0), tool: $("#pgTool").value };
    pushRecent($("#pgTool").value);
  } catch (e) { state.lastRun = { res: { successful: false, error: e.message }, ms: 0, tool: $("#pgTool").value }; }
  btn.disabled = false; btn.textContent = "Run tool";
  renderPgOut();
}
function renderPgOut() {
  if (!$("#pgOut")) return;
  $$("#pgTabs .tab").forEach((b) => b.classList.toggle("on", b.dataset.tab === state.pgTab));
  const tool = $("#pgTool").value, args = formArgs();
  const body = JSON.stringify({ tool, user_id: userId(), arguments: args });
  const run = state.lastRun && state.lastRun.tool === tool ? state.lastRun : null;
  $("#pgMeta").innerHTML = run && state.pgTab === "response" ? `${run.res.successful ? '<span class="pill ok">Success</span>' : '<span class="pill bad">Error</span>'}${run.ms ? `<span>${run.ms} ms</span>` : ""}` : "";
  let text;
  if (state.pgTab === "curl") text = `curl -X POST "${state.publicUrl}/api/v1/tools/execute" \\\n  -H "x-api-key: $AGENTBRIDGE_API_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d '${body.replace(/'/g, "'\\''")}'`;
  else if (state.pgTab === "python") text = `import json, os, urllib.request\n\nreq = urllib.request.Request(\n    "${state.publicUrl}/api/v1/tools/execute",\n    data=json.dumps(${JSON.stringify({ tool, user_id: userId(), arguments: args }, null, 4).replace(/\n/g, "\n    ")}).encode(),\n    headers={"x-api-key": os.environ["AGENTBRIDGE_API_KEY"], "Content-Type": "application/json"},\n)\nprint(json.load(urllib.request.urlopen(req)))`;
  else text = run ? JSON.stringify(run.res, null, 2) : "// Fill in the inputs and run the tool.\n// The response your agent receives will appear here.";
  $("#pgOut").innerHTML = codeBlock(text);
}

// ================= Logs =================
function logsTable(items, expandable = true) {
  if (!items.length) return `<div class="empty"><div class="big">No tool calls yet</div>Calls from the playground, the API and MCP show up here.<br><a class="btn" href="#playground">Run a tool</a></div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Time</th><th>Tool</th><th>User</th><th>Source</th><th>Status</th><th class="right">Duration</th></tr></thead><tbody>
    ${items.map((l, i) => `<tr class="${expandable ? "expandable" : ""}" data-i="${i}"><td title="${new Date(l.ts * 1000).toLocaleString()}">${ago(l.ts)}</td>
      <td><div class="cell-app">${appLogo(tk((l.tool || "").split("_")[0].toLowerCase()))}<span class="mono">${esc(l.tool)}</span></div></td>
      <td class="mono">${esc(l.user_id)}</td><td><span class="pill plain">${esc(l.source)}</span></td>
      <td>${l.successful ? '<span class="pill ok">Success</span>' : '<span class="pill bad">Error</span>'}${l.retries ? ` <span class="pill plain" title="The app was busy, so AgentBridge tried again automatically">Retried ${l.retries}×</span>` : ""}</td><td class="right mono">${l.duration_ms} ms</td></tr>`).join("")}
    </tbody></table></div>`;
}
async function renderLogs(el) {
  if (!el.dataset.built) {
    el.dataset.built = "1";
    el.innerHTML = `<div class="toolbar"><input class="search" id="logSearch" placeholder="Filter by tool or user">
      <div class="chips" id="logChips"></div><span class="spacer"></span><button class="btn" id="liveLogs" title="Refresh automatically every 4 seconds">Go live</button><button class="btn" id="exportLogs">Export CSV</button><button class="btn" id="refreshLogs">Refresh</button></div><div class="card" id="logsCard"></div>`;
    $("#logSearch").oninput = debounce(drawLogs, 120);
    $("#refreshLogs").onclick = () => renderLogs(el).then(() => toast("Logs refreshed"));
    $("#exportLogs").onclick = exportLogsCsv;
    $("#liveLogs").onclick = () => setLive(!liveTimer);
    $("#logChips").onclick = (e) => { const c = e.target.closest("[data-f]"); if (c) { state.logFilter = c.dataset.f; drawLogs(); } };
    $("#logsCard").onclick = (e) => {
      const again = e.target.closest("[data-rerun]");
      if (again) { const l = state.filteredLogs[+again.dataset.rerun]; state.pgTool = l.tool; state.pgArgs = l.arguments || {}; location.hash = "playground"; return; }
      const tr = e.target.closest("tr.expandable");
      if (!tr) return;
      if (tr.nextElementSibling?.classList.contains("detail")) return tr.nextElementSibling.remove();
      const l = state.filteredLogs[+tr.dataset.i];
      tr.insertAdjacentHTML("afterend", `<tr class="detail"><td colspan="6">${codeBlock(JSON.stringify({ arguments: l.arguments, error: l.error, retries: l.retries || 0, id: l.id }, null, 2))}
        <div class="detail-actions"><button class="btn sm" data-rerun="${tr.dataset.i}">Run again in playground</button><button class="btn sm ghost" data-copy="${esc(JSON.stringify(l.arguments || {}))}">Copy arguments</button></div></td></tr>`);
    };
  }
  await loadLogs(300);
  drawLogs();
}
function drawLogs() {
  const q = ($("#logSearch")?.value || "").toLowerCase();
  const n = { all: state.logs.length, ok: state.logs.filter((l) => l.successful).length };
  n.err = n.all - n.ok;
  $("#logChips").innerHTML = [["all", "All"], ["ok", "Success"], ["err", "Errors"]].map(([k, lab]) => `<button class="chip ${state.logFilter === k ? "on" : ""}" data-f="${k}">${lab}<span class="n">${n[k]}</span></button>`).join("");
  state.filteredLogs = state.logs.filter((l) => (state.logFilter === "all" || (state.logFilter === "ok") === !!l.successful) && (!q || (l.tool + " " + l.user_id).toLowerCase().includes(q)));
  $("#logsCard").innerHTML = logsTable(state.filteredLogs);
}

// ================= Integrate =================
function renderIntegrate(el) {
  const apps = [...state.mcpApps].join(",");
  const mcpUrl = `${state.publicUrl}/mcp?user_id=${encodeURIComponent(userId())}${apps ? "&toolkits=" + apps : ""}`;
  const tab = (k, l) => `<button class="tab ${state.integrateTab === k ? "on" : ""}" data-itab="${k}">${l}</button>`;
  const keyNote = `<p class="hint">Replace <code>YOUR_API_KEY</code> with a key from <a href="#keys">API keys</a>.</p>`;
  let body;
  if (state.integrateTab === "mcp") {
    const desktop = JSON.stringify({ mcpServers: { agentbridge: { type: "http", url: mcpUrl, headers: { "x-api-key": "YOUR_API_KEY" } } } }, null, 2);
    body = `<div class="steps">
      <div class="step"><div><h3>Choose the apps to expose</h3><p>Only these apps' tools are listed to the agent.</p>
        <div class="chips">${state.toolkits.map((t) => `<button class="chip ${state.mcpApps.has(t.slug) ? "on" : ""}" data-mcp="${t.slug}">${esc(t.name)}</button>`).join("")}</div></div></div>
      <div class="step"><div><h3>Your MCP server URL</h3><p>Tools run as user <code>${esc(userId())}</code>. Change the user at the top of the page.</p>${codeBlock(mcpUrl)}</div></div>
      <div class="step"><div><h3>Add it to Claude Code</h3>${codeBlock(`claude mcp add --transport http agentbridge "${mcpUrl}" --header "x-api-key: YOUR_API_KEY"`)}${keyNote}</div></div>
      <div class="step"><div><h3>Or to Claude Desktop, Cursor and other clients</h3><p>Add this to the client's MCP config file.</p>${codeBlock(desktop)}</div></div></div>`;
  } else if (state.integrateTab === "rest") {
    body = `<div class="steps">
      <div class="step"><div><h3>Fetch tool definitions for your model</h3><p>Use <code>format=anthropic</code>, <code>openai</code>, <code>mcp</code> or <code>raw</code>.</p>
        ${codeBlock(`curl "${state.publicUrl}/api/v1/tools?toolkits=weather,github&format=anthropic" \\\n  -H "x-api-key: YOUR_API_KEY"`)}</div></div>
      <div class="step"><div><h3>When the model calls a tool, run it for your user</h3>
        ${codeBlock(`curl -X POST "${state.publicUrl}/api/v1/tools/execute" \\\n  -H "x-api-key: YOUR_API_KEY" -H "Content-Type: application/json" \\\n  -d '{"tool": "WEATHER_GET_CURRENT", "user_id": "${userId()}", "arguments": {"city": "Mumbai"}}'`)}
        <p>Returns <code>{"successful": true, "data": {...}, "error": null}</code>. Send <code>data</code> or <code>error</code> back to the model.</p></div></div>
      <div class="step"><div><h3>Let users connect their own accounts</h3><p>Create a one-time link and send the user to it.</p>
        ${codeBlock(`curl -X POST "${state.publicUrl}/api/v1/connect_links" \\\n  -H "x-api-key: YOUR_API_KEY" -H "Content-Type: application/json" \\\n  -d '{"toolkit": "github", "user_id": "${userId()}"}'`)}</div></div></div>`;
  } else {
    const py = `import json, os, urllib.request
import anthropic

BASE, KEY, USER = "${state.publicUrl}", os.environ["AGENTBRIDGE_API_KEY"], "${userId()}"

def bridge(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None,
                                 headers={"x-api-key": KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))

tools = bridge("/api/v1/tools?toolkits=weather,hackernews&format=anthropic")["items"]
client = anthropic.Anthropic()
messages = [{"role": "user", "content": "What's the weather in Mumbai?"}]

while True:
    resp = client.messages.create(model="claude-opus-5-5", max_tokens=16000,
                                  tools=tools, messages=messages)
    messages.append({"role": "assistant", "content": resp.content})
    calls = [b for b in resp.content if b.type == "tool_use"]
    if resp.stop_reason != "tool_use" or not calls:
        break
    results = []
    for c in calls:
        out = bridge("/api/v1/tools/execute", {"tool": c.name, "user_id": USER, "arguments": c.input})
        results.append({"type": "tool_result", "tool_use_id": c.id, "is_error": not out["successful"],
                        "content": json.dumps(out["data"] if out["successful"] else out["error"])})
    messages.append({"role": "user", "content": results})

print("".join(b.text for b in resp.content if b.type == "text"))`;
    body = `<div class="steps">
      <div class="step"><div><h3>Install the SDK and sign in</h3>${codeBlock(`pip install anthropic\nant auth login            # or set ANTHROPIC_API_KEY\nset AGENTBRIDGE_API_KEY=YOUR_API_KEY`)}</div></div>
      <div class="step"><div><h3>Run a Claude agent that uses your apps</h3>${codeBlock(py)}</div></div></div>`;
  }
  el.innerHTML = `
    <div class="card"><div class="tabs" id="itabs">${tab("mcp", "MCP")}${tab("rest", "REST API")}${tab("python", "Python + Claude")}</div>
    <div class="card-pad" style="padding:24px">${body}</div></div>`;
}
$("#view-integrate").addEventListener("click", (e) => {
  const t = e.target.closest("[data-itab]"), m = e.target.closest("[data-mcp]");
  if (t) { state.integrateTab = t.dataset.itab; renderIntegrate($("#view-integrate")); }
  if (m) { const s = m.dataset.mcp; state.mcpApps.has(s) ? state.mcpApps.delete(s) : state.mcpApps.add(s); renderIntegrate($("#view-integrate")); }
});

// ================= API keys =================
const isFull = (k) => (!k.toolkits || !k.toolkits.length) && !k.expires_at;
function keyLimits(k) {
  const out = [];
  if (k.rate_limit) out.push(`<span class="pill plain">${k.rate_limit.toLocaleString()}/min</span>`);
  if (k.expires_at) {
    const days = Math.ceil((k.expires_at - Date.now() / 1000) / 86400);
    out.push(days <= 0 ? '<span class="pill bad">Expired</span>' : `<span class="pill ${days <= 7 ? "warn" : "plain"}">Expires in ${days}d</span>`);
  }
  return out.join(" ") || '<span class="muted">None</span>';
}
async function renderKeys(el) {
  const { items } = await api("api_keys");
  const fullCount = items.filter(isFull).length;
  el.innerHTML = `<div class="toolbar"><span class="spacer"></span>
    <button class="btn primary" id="newKey">Create key</button></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Name</th><th>Key</th><th>Access</th><th>Limits</th><th>Usage</th><th>Created</th><th></th></tr></thead><tbody>
    ${items.map((k) => `<tr><td style="font-weight:500">${esc(k.name)}</td><td><span class="mono">${esc(k.key.slice(0, 7))}••••${esc(k.key.slice(-4))}</span>
      <button class="btn sm ghost" data-copy="${esc(k.key)}">Copy</button></td>
      <td>${!k.toolkits || !k.toolkits.length ? '<span class="pill ok">All apps and workspace</span>' : `<div class="chips">${k.toolkits.map((a) => `<span class="pill plain">${esc(tk(a)?.name || a)}</span>`).join("")}</div>`}</td>
      <td>${keyLimits(k)}</td>
      <td><b>${(k.usage?.count || 0).toLocaleString()}</b> <span class="muted">requests</span><div class="hint" style="margin:0">${k.usage?.last_used ? "Last used " + ago(k.usage.last_used) : "Never used"}</div></td>
      <td>${ago(k.created_at)}</td>
      <td class="right"><button class="btn sm danger" data-delkey="${k.id}" ${isFull(k) && fullCount < 2 ? 'disabled title="You need at least one full-access key"' : ""}>Delete</button></td></tr>`).join("")}
    </tbody></table></div></div>
    <p class="hint" style="margin-top:12px">A key limited to some apps can only list and run their tools, create connect links for them, and chat with the agent using them. It can't see logs, users, webhooks or other keys. Requests over a key's rate limit get HTTP 429.</p>`;
  $("#newKey").onclick = createKeyDialog;
}
async function createKeyDialog() {
  const p = dialog(`<h3>Create an API key</h3><label class="field">Name</label><input name="name" placeholder="e.g. Support bot" required maxlength="60">
    <label class="field">Access</label>
    <div class="radio-row"><label><input type="radio" name="access" value="all" checked> All apps</label><label><input type="radio" name="access" value="some"> Only selected apps</label></div>
    <div class="scope-list" id="scopeList" hidden>${state.toolkits.map((t) => `<label><input type="checkbox" name="apps" value="${t.slug}"> ${esc(t.name)}</label>`).join("")}</div>
    <div class="grid-2">
      <div><label class="field">Expires</label><select name="expires"><option value="">Never</option><option value="7">In 7 days</option><option value="30">In 30 days</option><option value="90">In 90 days</option><option value="365">In 1 year</option></select></div>
      <div><label class="field">Rate limit (requests/min)</label><input name="rate" type="number" min="1" max="100000" placeholder="No limit"></div>
    </div>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Create</button></div>`,
    (f) => ({ name: f.get("name"), toolkits: f.get("access") === "some" ? f.getAll("apps") : null,
      expires_in_days: f.get("expires") ? +f.get("expires") : null, rate_limit: f.get("rate") ? +f.get("rate") : null }));
  $$("#dlgBody input[name=access]").forEach((r) => (r.onchange = () => ($("#scopeList").hidden = $("#dlgBody input[name=access]:checked").value !== "some")));
  const v = await p;
  if (!v) return;
  if (v.toolkits && !v.toolkits.length) return toast("Pick at least one app, or choose All apps", true);
  try {
    const k = await api("api_keys", { method: "POST", body: v });
    await dialog(`<h3>Your new key</h3><p>Copy it now and store it somewhere safe.</p>${codeBlock(k.key)}<div class="row"><button class="btn primary" value="cancel">Done</button></div>`);
    if (state.view === "keys") renderKeys($("#view-keys"));
  } catch (e) { fail(e); }
}
$("#view-keys").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-delkey]");
  if (!b) return;
  if (!(await confirmDialog("Delete this key?", "Agents using it will stop working immediately.", "Delete key"))) return;
  try { await api("api_keys/" + b.dataset.delkey, { method: "DELETE" }); toast("Key deleted"); renderKeys($("#view-keys")); } catch (err) { fail(err); }
});

// ================= Analytics =================
const DAY = 86400000;
const dayKey = (d) => d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate();
function niceMax(v) { if (v <= 4) return 4; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p; return v; }
function topRounded(x, y, w, h, r) {
  r = Math.min(r, h, w / 2);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}
function analytics(logs) {
  if (!logs.length) return "";
  const days = [], today = new Date(); today.setHours(0, 0, 0, 0);
  for (let i = 13; i >= 0; i--) { const d = new Date(today.getTime() - i * DAY); days.push({ d, key: dayKey(d), ok: 0, err: 0 }); }
  const byKey = Object.fromEntries(days.map((x) => [x.key, x]));
  const apps = {}, tools = {};
  for (const l of logs) {
    const b = byKey[dayKey(new Date(l.ts * 1000))];
    if (b) { if (l.successful) b.ok++; else b.err++; }
    const app = (l.tool || "").split("_")[0].toLowerCase();
    apps[app] = (apps[app] || 0) + 1;
    const t = (tools[l.tool] ||= { n: 0, ms: 0, err: 0 });
    t.n++; t.ms += l.duration_ms || 0; if (!l.successful) t.err++;
  }
  // Stacked columns: successes on the baseline, errors on top, 2px surface gap between them.
  const W = 640, H = 190, L = 30, B = 22, T = 8, plotW = W - L, plotH = H - B - T;
  const max = niceMax(Math.max(1, ...days.map((x) => x.ok + x.err)));
  const step = plotW / days.length, bw = Math.min(26, step * 0.62);
  const y = (v) => T + plotH - (v / max) * plotH;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tool calls per day for the last 14 days">`;
  for (const g of [0, max / 2, max]) svg += `<line class="${g ? "grid" : "axis"}" x1="${L}" x2="${W}" y1="${y(g)}" y2="${y(g)}"/><text x="${L - 6}" y="${y(g) + 4}" text-anchor="end">${Math.round(g)}</text>`;
  days.forEach((x, i) => {
    const cx = L + step * i + step / 2, x0 = cx - bw / 2;
    const okTop = y(x.ok), errH = (x.err / max) * plotH, gap = x.ok && x.err ? 2 : 0;
    const label = x.d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
    const tip = `<b>${esc(label)}</b><div class="r"><span><i style="background:var(--good)"></i>Success</span><span>${x.ok}</span></div><div class="r"><span><i style="background:var(--critical)"></i>Errors</span><span>${x.err}</span></div>`;
    svg += `<g class="col">`;
    if (x.ok) svg += x.err ? `<rect class="m" fill="var(--good)" x="${x0}" y="${okTop}" width="${bw}" height="${y(0) - okTop}"/>`
      : `<path class="m" fill="var(--good)" d="${topRounded(x0, okTop, bw, y(0) - okTop, 4)}"/>`;
    if (x.err) svg += `<path class="m" fill="var(--critical)" d="${topRounded(x0, okTop - gap - Math.max(errH - gap, 1), bw, Math.max(errH - gap, 1), 4)}"/>`;
    svg += `<rect class="hit" x="${L + step * i}" y="${T}" width="${step}" height="${plotH}" data-tip="${esc(tip)}"/></g>`;
    if (i % 2 === (days.length - 1) % 2) svg += `<text x="${cx}" y="${H - 6}" text-anchor="middle">${esc(label)}</text>`;
  });
  svg += "</svg>";
  const total = logs.length;
  const topApps = Object.entries(apps).sort((a, b) => b[1] - a[1]).slice(0, 6);
  const appMax = topApps[0]?.[1] || 1;
  const slow = Object.entries(tools).map(([k, v]) => ({ tool: k, avg: Math.round(v.ms / v.n), errRate: Math.round((v.err / v.n) * 100) }))
    .sort((a, b) => b.avg - a.avg).slice(0, 5);
  return `<div class="charts">
    <div class="card chart-card"><h2>Tool calls per day</h2><div class="sub">Last 14 days, from the most recent ${total} calls</div>
      <div class="legend"><span><i style="background:var(--good)"></i>Success</span><span><i style="background:var(--critical)"></i>Errors</span></div>
      <div class="chart">${svg}</div></div>
    <div class="card chart-card"><h2>Busiest apps</h2><div class="sub">Recent tool calls per app</div>
      ${topApps.map(([a, n]) => `<div class="hbar" data-tip="${esc(`<b>${esc(tk(a)?.name || a)}</b>${n} calls · ${Math.round((n / total) * 100)}% of recent calls`)}"><span class="name">${esc(tk(a)?.name || a)}</span>
        <span class="track"><span class="fill" style="display:block;width:${(n / appMax) * 100}%"></span></span><span class="num">${n}</span></div>`).join("")}
      <h2 style="margin-top:18px">Slowest tools</h2><div class="sub">Average response time</div>
      <table><tbody>${slow.map((t) => `<tr><td class="mono" style="padding:6px 0">${esc(t.tool)}</td><td class="right mono" style="padding:6px 0">${t.avg} ms</td><td class="right" style="padding:6px 0 6px 10px">${t.errRate ? `<span class="pill bad">${t.errRate}% errors</span>` : '<span class="pill ok">No errors</span>'}</td></tr>`).join("")}</tbody></table>
    </div></div>`;
}
document.addEventListener("mousemove", (e) => {
  const tipEl = $("#chartTip"), t = e.target.closest?.("[data-tip]");
  if (!t) { tipEl.hidden = true; return; }
  tipEl.innerHTML = t.dataset.tip; tipEl.hidden = false;
  const r = tipEl.getBoundingClientRect();
  tipEl.style.left = Math.min(e.clientX + 14, innerWidth - r.width - 8) + "px";
  tipEl.style.top = Math.min(e.clientY + 14, innerHeight - r.height - 8) + "px";
});
const hideTip = () => { $("#chartTip").hidden = true; };
window.addEventListener("hashchange", hideTip);
document.addEventListener("mouseleave", hideTip);
document.addEventListener("click", hideTip, true);

// ================= Logs export =================
function exportLogsCsv() {
  const rows = state.filteredLogs || state.logs;
  const cell = (v) => { const x = String(v ?? ""); return /[",\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x; };
  const csv = [["time", "tool", "user_id", "source", "status", "duration_ms", "error", "arguments"].join(",")]
    .concat(rows.map((l) => [new Date(l.ts * 1000).toISOString(), l.tool, l.user_id, l.source, l.successful ? "success" : "error",
      l.duration_ms, l.error || "", JSON.stringify(l.arguments || {})].map(cell).join(","))).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = `agentbridge-logs-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  toast(`Exported ${rows.length} log rows`);
}

// ================= Markdown (agent replies) =================
function md(src) {
  const blocks = [];
  const t = esc(src || "").replace(/```\w*\n([\s\S]*?)```/g, (_, c) => { blocks.push(`<pre><code>${c}</code></pre>`); return `\u0000${blocks.length - 1}\u0000`; });
  const inline = (x) => x.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  const out = [], lines = t.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i];
    if (/^\s*\|/.test(ln)) {
      const rows = []; while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]); i--;
      const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim()));
      const body = rows.filter((r) => !/^\s*\|?\s*:?-{2,}/.test(r));
      out.push(`<table><thead><tr>${cells(body[0]).map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${body.slice(1).map((r) => `<tr>${cells(r).map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    } else if (/^\s*([-*]|\d+\.)\s+/.test(ln)) {
      const ordered = /^\s*\d+\./.test(ln), items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(inline(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""))); i--;
      out.push(`<${ordered ? "ol" : "ul"}>${items.map((x) => `<li>${x}</li>`).join("")}</${ordered ? "ol" : "ul"}>`);
    } else if (/^#{1,4}\s/.test(ln)) out.push(`<p><b>${inline(ln.replace(/^#+\s/, ""))}</b></p>`);
    else if (/^\u0000\d+\u0000$/.test(ln.trim())) out.push(ln.trim());
    else if (ln.trim()) out.push(`<p>${inline(ln)}</p>`);
  }
  return out.join("").replace(/\u0000(\d+)\u0000/g, (_, n) => blocks[n]);
}

// ================= AI agent =================
const chatKey = () => "ab_chat_" + userId();
const newChat = () => ({ user: userId(), history: [], items: [] });
function loadChat() {
  if (state.chat && state.chat.user === userId()) return state.chat;
  try { state.chat = JSON.parse(sessionStorage.getItem(chatKey())); } catch { state.chat = null; }
  if (!state.chat || state.chat.user !== userId()) state.chat = newChat();
  return state.chat;
}
function saveChat() { try { sessionStorage.setItem(chatKey(), JSON.stringify(state.chat)); } catch { /* storage full: keep it in memory */ } }
const agentAvailable = () => state.toolkits.filter((t) => t.auth.type === "none" || connectedFor(t.slug));
const SUGGESTIONS = [
  "What are the top 5 stories on Hacker News right now? One line each.",
  "What's the weather in Mumbai today, and what is 250 USD in INR?",
  "Find recent arXiv papers about AI agents and list their titles.",
  "Read https://example.com and tell me what the page is about.",
];
async function renderAgent(el) {
  await loadAccounts();
  if (!state.agentConfigured) {
    el.innerHTML = `<div class="card card-pad setup-agent">
      <h2>Turn on the AI agent</h2>
      <p class="muted" style="margin:6px 0 0">The agent chats with Claude and uses your connected apps to get things done. It needs a Claude API key. Usage is billed to your Anthropic account.</p>
      <div class="steps" style="margin-top:20px">
        <div class="step"><div><h3>Get a Claude API key</h3><p>Create one in the <a href="https://platform.claude.com/settings/keys" target="_blank" rel="noopener">Claude Console ↗</a>. It starts with <code>sk-ant-</code>.</p></div></div>
        <div class="step"><div><h3>Paste it here</h3><p>The key is checked with the Claude API, then stored encrypted on the server. It is never shown again.</p>
          ${agentKeyForm("Save and turn on")}
          <p class="hint">Server admins can set the <code>ANTHROPIC_API_KEY</code> environment variable instead. You can change or remove the key later in <a href="#settings">Settings</a>.</p></div></div>
      </div></div>`;
    return;
  }
  const avail = agentAvailable();
  const on = (slug) => !state.agentApps || state.agentApps.has(slug);
  el.innerHTML = `<div class="chat">
    <div class="card chat-main"><div class="chat-log" id="chatLog"></div>
      <form class="composer" id="composer"><textarea id="chatInput" rows="1" placeholder="Ask the agent to do something with your apps…"></textarea>
      <button class="btn primary" id="chatSend">Send</button></form></div>
    <div class="card card-pad">
      <div style="display:flex;justify-content:space-between;align-items:center"><h2>Apps it can use</h2><button class="btn sm ghost" id="newChat">New chat</button></div>
      <p class="hint" style="margin:6px 0 12px">Acting as user <b class="mono">${esc(userId())}</b>. Connect more apps on the <a href="#apps">Apps</a> page.</p>
      <div class="chips" id="agentApps">${avail.map((t) => `<button class="chip ${on(t.slug) ? "on" : ""}" data-aapp="${t.slug}">${esc(t.name)}</button>`).join("")}</div>
      <p class="hint" style="margin-top:14px">The agent asks before sending messages, creating records or deleting anything. Every tool call it makes shows up in Logs.</p>
      <div class="saved-chats" id="savedChats"></div>
    </div></div>`;
  drawChat();
  drawSavedChats(true);
  const input = $("#chatInput");
  input.oninput = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 180) + "px"; };
  input.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); } };
  $("#composer").onsubmit = (e) => { e.preventDefault(); sendChat(); };
  $("#newChat").onclick = () => { state.chat = newChat(); saveChat(); drawChat(); drawSavedChats(); input.focus(); };
  $("#agentApps").onclick = (e) => {
    const c = e.target.closest("[data-aapp]"); if (!c) return;
    if (!state.agentApps) state.agentApps = new Set(avail.map((t) => t.slug));
    if (state.agentApps.has(c.dataset.aapp)) state.agentApps.delete(c.dataset.aapp); else state.agentApps.add(c.dataset.aapp);
    c.classList.toggle("on");
  };
  input.focus();
}
function drawChat() {
  const log = $("#chatLog"); if (!log) return;
  const chat = loadChat();
  if (!chat.items.length && !state.chatBusy) {
    log.innerHTML = `<div class="chat-empty"><h2>What should the agent do?</h2>It can read the web, check prices and weather, search papers, and work in any app you've connected.
      <div class="suggest">${SUGGESTIONS.map((x) => `<button type="button" data-suggest="${esc(x)}">${esc(x)}</button>`).join("")}</div></div>`;
    log.onclick = (e) => { const b = e.target.closest("[data-suggest]"); if (b) { $("#chatInput").value = b.dataset.suggest; sendChat(); } };
    return;
  }
  log.onclick = null;
  log.innerHTML = chat.items.map((m) => {
    if (m.role === "user") return `<div class="msg user">${esc(m.text)}</div>`;
    if (m.role === "error") return `<div class="msg bot error">${esc(m.text)}</div>`;
    const steps = (m.steps || []).map((x) => `<details class="step-chip"><summary>${appLogo(tk(x.toolkit))}<span class="mono">${esc(x.tool)}</span>
      ${x.successful ? '<span class="pill ok" style="margin-left:auto">Done</span>' : '<span class="pill bad" style="margin-left:auto">Error</span>'}</summary>
      <pre>${esc(JSON.stringify(x.input, null, 2))}\n\n→ ${esc(x.successful ? x.preview : x.error)}</pre></details>`).join("");
    const n = (m.steps || []).length;
    return `<div class="msg bot">${steps ? `<div class="steps-list">${steps}</div>` : ""}<div class="body">${md(m.text)}</div>
      <div class="meta">${n ? `${n} tool call${n > 1 ? "s" : ""} · ` : ""}${((m.ms || 0) / 1000).toFixed(1)}s${m.tokens ? " · " + m.tokens.toLocaleString() + " tokens" : ""}</div></div>`;
  }).join("") + (state.chatBusy ? `<div class="msg bot"><span class="typing"><i></i><i></i><i></i></span></div>` : "");
  log.scrollTop = log.scrollHeight;
}
async function sendChat() {
  const input = $("#chatInput"), text = input.value.trim();
  if (!text || state.chatBusy) return;
  const chat = loadChat();
  chat.items.push({ role: "user", text });
  input.value = ""; input.style.height = "auto";
  state.chatBusy = true; $("#chatSend").disabled = true; drawChat();
  try {
    const avail = agentAvailable().map((t) => t.slug);
    const apps = state.agentApps ? avail.filter((a) => state.agentApps.has(a)) : avail;
    const r = await api("agent/chat", { method: "POST", body: { user_id: userId(), messages: chat.history, message: text, toolkits: apps } });
    chat.history = r.messages;
    chat.items.push({ role: "bot", text: r.reply, steps: r.steps, ms: r.duration_ms, tokens: (r.usage?.input_tokens || 0) + (r.usage?.output_tokens || 0) });
    persistChat(chat);   // keep it on the server so it can be reopened later
  } catch (e) {
    chat.items.push({ role: "error", text: e.message });
  }
  state.chatBusy = false; saveChat();
  if ($("#chatSend")) $("#chatSend").disabled = false;
  drawChat();
}

// ================= API reference =================
function renderDocs(el) {
  const B = state.publicUrl;
  const ep = (m, path, what) => `<div class="endpoint"><span class="method ${m}">${m}</span><span class="path">${esc(path)}</span><span class="what">${what}</span></div>`;
  el.innerHTML = `<div id="docsDockSlot"></div><div class="notice" style="margin-bottom:22px">Base URL <code>${esc(B)}</code>. Send your key in the <code>x-api-key</code> header (or <code>Authorization: Bearer</code>). Create keys on the <a href="#keys">API keys</a> page.</div>
    <div class="section-head" id="doc-tools" style="margin-top:0"><h2>Tools</h2></div><div class="card">
      ${ep("GET", "/api/v1/toolkits", "All apps, their sign-in type and tools.")}
      ${ep("GET", "/api/v1/tools?toolkits=github,slack&format=anthropic", "Tool definitions. <code>format</code>: anthropic, openai, mcp or raw. Filter with <code>toolkits</code>, <code>tools</code> or <code>search</code>.")}
      ${ep("GET", "/api/v1/tools/{TOOL}", "One tool definition.")}
      ${ep("POST", "/api/v1/tools/execute", 'Run a tool for a user. Body <code>{"tool", "user_id", "arguments"}</code>. Returns <code>{"successful", "data", "error"}</code>.')}</div>
    <div class="section-head" id="doc-connections"><h2>Users and connections</h2></div><div class="card">
      ${ep("POST", "/api/v1/connect_links", 'One-time link a user opens to connect an app. Body <code>{"toolkit", "user_id", "return_to"?}</code>.')}
      ${ep("POST", "/api/v1/connected_accounts", 'Connect a token app server-to-server. Body <code>{"toolkit", "user_id", "credentials": {...}}</code>.')}
      ${ep("GET", "/api/v1/connected_accounts?user_id=", "List connected accounts.")}
      ${ep("DELETE", "/api/v1/connected_accounts/{id}", "Disconnect an account.")}
      ${ep("POST", "/api/v1/auth_configs/{toolkit}", 'Save the OAuth app for Gmail, Google Calendar or Google Drive. Body <code>{"client_id", "client_secret"}</code>.')}</div>
    <div class="section-head" id="doc-agent"><h2>AI agent</h2></div><div class="card">
      ${ep("GET", "/api/v1/agent/status", "Whether the server has an Anthropic API key, and the model it uses.")}
      ${ep("POST", "/api/v1/agent/chat", 'Send a message. Body <code>{"user_id", "message", "messages", "toolkits"?}</code>. Send back the <code>messages</code> you received to continue the conversation. Returns <code>reply</code>, <code>steps</code> and <code>messages</code>.')}</div>
    <div class="section-head" id="doc-workspace"><h2>Workspace</h2></div><div class="card">
      ${ep("GET", "/api/v1/logs?limit=100", "Recent tool calls.")}
      ${ep("GET", "/api/v1/api_keys", "List keys.")}
      ${ep("POST", "/api/v1/api_keys", 'Create a key. Body <code>{"name", "toolkits"?, "expires_in_days"?, "rate_limit"?}</code>. With <code>toolkits</code>, the key is limited to those apps; <code>rate_limit</code> is requests per minute.')}
      ${ep("DELETE", "/api/v1/api_keys/{id}", "Delete a key.")}</div>
    <div class="section-head" id="doc-users"><h2>End users</h2></div><div class="card">
      ${ep("GET", "/api/v1/users", "Every end user with their connected apps, call counts, error counts and last activity.")}
      ${ep("DELETE", "/api/v1/users/{user_id}", "Disconnect all of one user's apps and delete their stored tokens.")}</div>
    <div class="section-head" id="doc-webhooks"><h2>Webhooks</h2></div><div class="card">
      ${ep("GET", "/api/v1/webhooks", "Endpoints, their signing secrets, and the event types you can subscribe to.")}
      ${ep("POST", "/api/v1/webhooks", 'Add an endpoint. Body <code>{"url", "events": ["tool.failed", ...], "description"?}</code>. Returns the signing secret.')}
      ${ep("POST", "/api/v1/webhooks/{id}", 'Update an endpoint, e.g. <code>{"active": false}</code> to pause it.')}
      ${ep("POST", "/api/v1/webhooks/{id}/test", "Send a test event and return the result.")}
      ${ep("GET", "/api/v1/webhooks/deliveries", "Recent deliveries with status codes and errors.")}
      ${ep("DELETE", "/api/v1/webhooks/{id}", "Delete an endpoint.")}</div>
    <div class="section-head" id="doc-mcp"><h2>MCP</h2></div><div class="card card-pad">
      <p style="margin-top:0">Streamable HTTP endpoint: <code>POST ${esc(B)}/mcp?user_id=USER&amp;toolkits=github,slack</code> with the same <code>x-api-key</code> header. Supports <code>initialize</code>, <code>tools/list</code> and <code>tools/call</code>.</p>
      ${codeBlock(`curl -X POST "${B}/mcp?user_id=default&toolkits=weather" \\\n  -H "x-api-key: YOUR_API_KEY" -H "Content-Type: application/json" \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`)}</div>
    <div class="section-head" id="doc-keys"><h2>Limited keys</h2></div><div class="card card-pad"><p style="margin:0" class="muted">A key created with a list of apps can only see and run those apps' tools (REST, MCP and the agent) and create connect links for them. Logs, accounts, OAuth setup and key management need a full-access key and return 403 otherwise.</p></div>`;
  $("#docsDockSlot", el).replaceWith(docsDock());
  if (!docsDockRelease) try { docsDockRelease = window.ThreeUIDock?.mount(docsDockEl, DOCK_PROPS); } catch (e) { console.error(e); }
}
// The section rail at the top of the API reference: ThreeUI's glass dock again, in its authored structure.
// It is built once and moved back in on every render, so its WebGL context is created once.
const DOC_SECTIONS = [
  ["tools", "Tools", '<path d="M2.4 4.6h5.4M11.2 4.6h2.4M2.4 11.4h2.4M8.2 11.4h5.4"/><circle cx="9.5" cy="4.6" r="1.7"/><circle cx="6.5" cy="11.4" r="1.7"/>'],
  ["connections", "Connections", '<path d="M6.9 9.1a2.5 2.5 0 0 0 3.6 0l2.2-2.2a2.5 2.5 0 0 0-3.6-3.6l-.9.9"/><path d="M9.1 6.9a2.5 2.5 0 0 0-3.6 0L3.3 9.1a2.5 2.5 0 0 0 3.6 3.6l.9-.9"/>'],
  ["agent", "AI agent", '<path d="M8 2 9.6 6.4 14 8l-4.4 1.6L8 14l-1.6-4.4L2 8l4.4-1.6z"/>'],
  ["workspace", "Workspace", '<rect x="2.25" y="2.25" width="4.5" height="4.5" rx=".8"/><rect x="9.25" y="2.25" width="4.5" height="4.5" rx=".8"/><rect x="2.25" y="9.25" width="4.5" height="4.5" rx=".8"/><rect x="9.25" y="9.25" width="4.5" height="4.5" rx=".8"/>'],
  ["users", "End users", '<circle cx="8" cy="5.3" r="2.7"/><path d="M2.7 13.7a5.3 5.3 0 0 1 10.6 0"/>'],
  ["webhooks", "Webhooks", '<path d="M9.2 1.8 3.4 9.2h4.2l-.8 5 5.8-7.4H8.4z"/>'],
  ["mcp", "MCP", '<circle cx="3" cy="8" r="1.5"/><circle cx="12.5" cy="3.5" r="1.5"/><circle cx="12.5" cy="12.5" r="1.5"/><path d="M4.5 7.3 11 4.2M4.5 8.7l6.5 3.1"/>'],
  ["keys", "Limited keys", '<circle cx="5.2" cy="6.2" r="2.7"/><path d="m7.2 8.2 5.9 5.1M10.2 10.8l1.5-1.5M12 12.4l1.4-1.4"/>'],
];
let docsDockEl = null, docsDockRelease = null;
function docsDock() {
  if (docsDockEl) return docsDockEl;
  const el = docsDockEl = document.createElement("div");
  el.className = "animated-top-dock-component atd-glass docs-dock";
  el.setAttribute("data-dock-frame", "");
  el.innerHTML = `<canvas class="atd-glass__field" aria-hidden="true"></canvas>
    <header class="atd-glass__rail">
      <a class="atd-glass__brand" href="#docs" title="Back to the top"><span class="atd-glass__mark" aria-hidden="true">${$("#sideDock .atd-glass__mark").innerHTML}</span>
        <span class="atd-glass__word">API reference</span></a>
      <span class="atd-glass__hairline" aria-hidden="true"></span>
      <nav class="atd-glass__dock" aria-label="On this page" data-dock-state="idle" data-dock-max="0.00">
        ${DOC_SECTIONS.map(([id, label, glyph], i) => `<button class="atd-glass__item" data-dock-item type="button" aria-pressed="${i === 0}" data-doc="${id}" title="${label}">
          <span class="atd-glass__icon" aria-hidden="true"><svg viewBox="0 0 16 16">${glyph}</svg></span><span>${label}</span></button>`).join("")}
      </nav>
      <span class="atd-glass__hairline" aria-hidden="true"></span>
      <button class="atd-glass__cta" type="button" data-doc-try title="Open the playground"><span>Try a call</span>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.4 8h9.2M8.8 4.2 12.6 8l-3.8 3.8"/></svg></button>
    </header>
    <p class="animated-top-dock-component__caption">REST · MCP · WEBHOOKS</p>`;
  el.addEventListener("click", (e) => {
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    const item = e.target.closest("[data-doc]");
    if (item) {
      $$("[data-doc]", el).forEach((b) => b.setAttribute("aria-pressed", String(b === item)));
      $("#doc-" + item.dataset.doc)?.scrollIntoView({ behavior: calm, block: "start" });
    } else if (e.target.closest("[data-doc-try]")) location.hash = "#playground";
    else if (e.target.closest(".atd-glass__brand")) { e.preventDefault(); window.scrollTo({ top: 0, behavior: calm }); }
  });
  return el;
}

// ================= Theme =================
function setTheme(t) { document.documentElement.dataset.theme = t; localStorage.setItem("ab_theme", t); }
const toggleTheme = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
$("#themeBtn").addEventListener("click", toggleTheme);

// ================= Command palette (Ctrl+K) =================
let palItems = [], palIndex = 0;
function paletteEntries() {
  const pages = NAV.flatMap(([, items]) => items).map(([v, label]) => ({ group: "Pages", label, sub: "", icon: `<span class="app-logo" style="background:var(--accent)">${icon(v)}</span>`, run: () => (location.hash = v) }));
  const actions = [
    { group: "Actions", label: "Toggle dark mode", sub: "", run: toggleTheme },
    { group: "Actions", label: "Keyboard shortcuts", sub: "?", run: () => showShortcuts() },
    { group: "Actions", label: "Collapse or expand sidebar", sub: "[", run: () => toggleSidebar() },
    { group: "Actions", label: "Create API key", sub: "", run: () => createKeyDialog() },
    { group: "Actions", label: "Add webhook endpoint", sub: "", run: () => addWebhookDialog() },
    { group: "Actions", label: "Add end user", sub: "", run: () => newEndUser() },
    { group: "Actions", label: "Act as myself", sub: state.user?.email || "", run: () => { setActingUser(state.user.email); show(state.view); } },
    { group: "Actions", label: "Change password", sub: "", run: () => changePassword() },
    { group: "Actions", label: "Sign out", sub: "", run: () => logout() },
    { group: "Actions", label: "New agent chat", sub: "", run: () => { state.chat = newChat(); saveChat(); if (location.hash === "#agent") show("agent"); else location.hash = "agent"; } },
    { group: "Actions", label: "Create connect link", sub: "", run: () => { location.hash = "accounts"; setTimeout(() => $("#newLink")?.click(), 300); } },
  ];
  const apps = state.toolkits.map((t) => ({ group: "Apps", label: t.name, sub: authLabel(t.auth), icon: appLogo(t), run: () => { location.hash = "apps"; setTimeout(() => openAppDrawer(t.slug), 250); } }));
  const tools = state.toolkits.flatMap((t) => t.tools.map((x) => ({ group: "Tools", label: x.slug, sub: x.description, icon: appLogo(t),
    run: () => { state.pgTool = x.slug; if (location.hash === "#playground") show("playground"); else location.hash = "playground"; } })));
  return [...pages, ...actions, ...apps, ...tools];
}
function openPalette() {
  const d = $("#palette");
  if (d.open || $("#app").hidden) return;
  $("#paletteInput").value = ""; drawPalette(); d.showModal(); $("#paletteInput").focus();
}
function drawPalette() {
  const q = $("#paletteInput").value.toLowerCase().trim();
  palItems = paletteEntries().filter((x) => !q || (x.label + " " + x.sub + " " + x.group).toLowerCase().includes(q)).slice(0, q ? 40 : 16);
  palIndex = 0;
  let last = "";
  $("#paletteList").innerHTML = palItems.map((x, i) => {
    const head = x.group !== last ? `<div class="pal-group">${x.group}</div>` : ""; last = x.group;
    return head + `<div class="pal-item ${i === 0 ? "on" : ""}" data-pi="${i}" role="option">${x.icon || ""}<span>${esc(x.label)}</span><span class="sub">${esc((x.sub || "").slice(0, 60))}</span></div>`;
  }).join("") || `<div class="empty" style="padding:24px">No matches</div>`;
}
function movePalette(n) {
  if (!palItems.length) return;
  palIndex = (palIndex + n + palItems.length) % palItems.length;
  $$("#paletteList .pal-item").forEach((el) => el.classList.toggle("on", +el.dataset.pi === palIndex));
  $(`#paletteList [data-pi="${palIndex}"]`)?.scrollIntoView({ block: "nearest" });
}
function runPalette(i) { const it = palItems[i]; $("#palette").close(); if (it) it.run(); }
$("#paletteInput").addEventListener("input", drawPalette);
$("#paletteInput").addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown") { e.preventDefault(); movePalette(1); }
  if (e.key === "ArrowUp") { e.preventDefault(); movePalette(-1); }
  if (e.key === "Enter") { e.preventDefault(); runPalette(palIndex); }
});
$("#paletteList").addEventListener("click", (e) => { const it = e.target.closest("[data-pi]"); if (it) runPalette(+it.dataset.pi); });
$("#palette").addEventListener("click", (e) => { if (e.target.id === "palette") $("#palette").close(); });
$("#paletteBtn").addEventListener("click", openPalette);
document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); } });

// ================= End users =================
const initials = (u) => ((typeof u === "string" ? u : u?.name || u?.email || "?").split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
const hue = (s) => [...String(s)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
const avatarFor = (id) => `<span class="avatar" style="--h:${hue(id)}">${esc(initials(id))}</span>`;
/* Overview illustration: your agent, the bridge, your apps. Decorative only. */
const heroArt = () => `<svg class="hero-art" viewBox="0 0 348 168" aria-hidden="true" focusable="false">
  <g class="ha-wires"><path d="M72 76H132"/><path d="M196 76C226 76 226 28 256 28"/><path d="M196 76H256"/><path d="M196 76C226 76 226 124 256 124"/></g>
  <g class="ha-flow"><path d="M72 76H132"/><path d="M196 76C226 76 226 28 256 28"/><path d="M196 76H256"/><path d="M196 76C226 76 226 124 256 124"/></g>
  <rect class="ha-node" x="24" y="52" width="48" height="48" rx="13"/>
  <path class="ha-glyph" d="M48 64l2.6 6.9 6.9 2.6-6.9 2.6L48 83l-2.6-6.9-6.9-2.6 6.9-2.6z"/>
  <rect class="ha-hub" x="132" y="44" width="64" height="64" rx="17"/>
  <path class="ha-hub-glyph" d="M151 86v-5a13 13 0 0 1 26 0v5M159 86v-5a5 5 0 0 1 10 0v5"/>
  <rect class="ha-app a1" x="256" y="8" width="40" height="40" rx="11"/><rect class="ha-app a2" x="256" y="56" width="40" height="40" rx="11"/><rect class="ha-app a3" x="256" y="104" width="40" height="40" rx="11"/>
  <g class="ha-app-glyph"><path d="M269 28h14M276 21v14"/><path d="M268 71h16M268 77h16M268 83h10"/><circle cx="276" cy="124" r="7"/></g>
  <g class="ha-label"><text x="48" y="118">Your agent</text><text x="164" y="126">${esc(state.workspaceName || "AgentBridge")}</text><text x="276" y="162">Your apps</text></g>
</svg>`;

/* Sign-in page: the ThreeUI chromatic wordmark intro (see threeui-intro.js), with this product's name and mark. */
const BRAND_MARK_SVG = `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="#f5f5f7" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M4 17v-3a8 8 0 0 1 16 0v3M9 17v-3a3 3 0 0 1 6 0v3"/></svg>`;
let stopBrandIntro = null;
function syncBrandIntro() {
  const host = $("#brandIntro");
  if (!host || !window.ThreeUIIntro) return;
  const show = !$("#login").hidden && host.offsetParent !== null;
  if (show && !stopBrandIntro) {
    stopBrandIntro = window.ThreeUIIntro.mount(host, { text: "AgentBridge", logoSvg: BRAND_MARK_SVG, title: "AgentBridge wordmark intro",
      mode: "dark", hue: 0, saturation: 1, brightness: 1 });
  } else if (!show && stopBrandIntro) { stopBrandIntro(); stopBrandIntro = null; }
}
window.addEventListener("resize", () => syncBrandIntro());

const emptyState = (ico, title, text, action = "") => `<div class="card empty-state"><div class="ico">${icon(ico)}</div><h3>${esc(title)}</h3><p>${text}</p>${action}</div>`;

async function renderUsers(el) {
  const [{ items }] = await Promise.all([api("users"), loadAccounts()]);
  const me = state.user?.email;
  el.innerHTML = `<div class="toolbar"><span class="spacer"></span>
    <button class="btn primary" id="newEndUser">Add end user</button></div>
    ${items.length ? `<div class="toolbar"><input id="userSearch" class="search" placeholder="Search users" value="${esc(state.userQuery || "")}"><span class="muted">${items.length} user${items.length > 1 ? "s" : ""}</span></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>User</th><th>Connected apps</th><th>Tool calls</th><th>Error rate</th><th>Last active</th><th></th></tr></thead><tbody id="userRows">
    ${items.map((u) => `<tr data-uid="${esc(u.user_id)}"><td><div class="user-cell">${avatarFor(u.user_id)}<span class="mono">${esc(u.user_id)}</span>${u.user_id === me ? '<span class="pill ok">You</span>' : ""}${u.user_id === userId() ? '<span class="pill plain">Acting as</span>' : ""}</div></td>
      <td>${u.apps.length ? `<div class="mini-apps">${u.apps.map((a) => `<span title="${esc(tk(a)?.name || a)}">${appLogo(tk(a))}</span>`).join("")}</div>` : '<span class="muted">None</span>'}</td>
      <td>${u.calls}</td>
      <td>${u.calls ? `<span class="pill ${u.errors / u.calls > 0.2 ? "bad" : "ok"}">${Math.round((u.errors / u.calls) * 100)}%</span>` : '<span class="muted">—</span>'}</td>
      <td>${u.last_active ? ago(u.last_active) : "—"}</td>
      <td class="right nowrap"><button class="btn sm" data-actas="${esc(u.user_id)}">Act as</button>${rankOf(state.user.role) >= 1 ? `<button class="btn sm" data-portal="${esc(u.user_id)}" title="A private page where this client sees their connected apps and can disconnect them">Portal link</button>` : ""}
        ${u.apps.length ? `<button class="btn sm danger" data-deluser="${esc(u.user_id)}">Remove data</button>` : ""}</td></tr>`).join("")}
    </tbody></table></div></div>` : emptyState("users", "No end users yet", "An end user appears here once they connect an app or a tool runs for them. Use your own email to try things out, or add a user id from your product.", '<button class="btn primary" data-new-user>Add end user</button>')}`;
  const filter = () => {
    const q = ($("#userSearch")?.value || "").toLowerCase();
    state.userQuery = q;
    $$("#userRows tr").forEach((tr) => (tr.hidden = q && !tr.dataset.uid.toLowerCase().includes(q)));
  };
  if ($("#userSearch")) { $("#userSearch").oninput = filter; filter(); }
  $("#newEndUser").onclick = newEndUser;
}
async function portalLink(uid) {
  try {
    const r = await api("portal_links", { method: "POST", body: { user_id: uid } });
    await linkDialog("Client portal link", `Send this link to <b>${esc(uid)}</b>. It opens a page where they see the apps they connected and can disconnect any of them, without making an account. It works for 30 days. Making a new link turns this one off.`, r.url);
  } catch (err) { fail(err); }
}
function setActingUser(uid) {
  $("#userId").value = uid;
  sessionStorage.setItem("ab_actas_" + state.user.id, uid);
  syncActAs();
  toast(`Now acting as ${uid}`);
}
async function newEndUser() {
  const v = await dialog(`<h3>Add an end user</h3><p class="muted">Use the id your product already has for this person, such as their email or user id. Then connect apps for them, or send them a connect link.</p>
    <label class="field">User ID<span class="req">*</span></label><input name="uid" placeholder="customer@example.com or user_123" required maxlength="120">
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Continue to apps</button></div>`, (f) => f.get("uid").trim());
  if (!v) return;
  setActingUser(v);
  location.hash = "apps";
}
$("#view-users").addEventListener("click", async (e) => {
  if (e.target.closest("[data-new-user]")) return newEndUser();
  const a = e.target.closest("[data-actas]");
  if (a) { setActingUser(a.dataset.actas); return renderUsers($("#view-users")); }
  const p = e.target.closest("[data-portal]");
  if (p) return portalLink(p.dataset.portal);
  const d = e.target.closest("[data-deluser]");
  if (!d) return;
  if (!(await confirmDialog(`Remove ${d.dataset.deluser}'s data?`, "This disconnects every app this user connected and deletes their stored tokens. Their past log entries stay. This can't be undone.", "Remove data"))) return;
  try { const r = await api("users/" + encodeURIComponent(d.dataset.deluser), { method: "DELETE" }); toast(`Removed ${r.removed_connections} connected account(s)`); renderUsers($("#view-users")); } catch (err) { fail(err); }
});

// ================= Webhooks =================
const VERIFY_SNIPPET = `import hashlib, hmac, time

def verify(raw_body: bytes, signature_header: str, secret: str) -> bool:
    parts = dict(p.split("=", 1) for p in signature_header.split(","))
    if abs(time.time() - int(parts["t"])) > 300:   # reject old deliveries
        return False
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + raw_body,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])

# verify(request.body, request.headers["X-AgentBridge-Signature"], "whsec_...")`;

async function renderWebhooks(el) {
  const [{ items, events }, { items: dels }] = await Promise.all([api("webhooks"), api("webhooks/deliveries?limit=30")]);
  state.hookEvents = events;
  el.innerHTML = `<div class="toolbar"><span class="spacer"></span>
    <button class="btn primary" id="addHook">Add endpoint</button></div>
    ${items.length ? `<div class="card"><div class="table-wrap"><table><thead><tr><th>Endpoint</th><th>Events</th><th>Status</th><th>Signing secret</th><th></th></tr></thead><tbody>
    ${items.map((h) => `<tr><td><div class="mono" style="word-break:break-all">${esc(h.url)}</div>${h.description ? `<div class="hint" style="margin:0">${esc(h.description)}</div>` : ""}</td>
      <td><div class="chips">${h.events.map((ev) => `<span class="pill plain mono">${esc(ev)}</span>`).join("")}</div></td>
      <td>${h.active ? '<span class="pill ok">Active</span>' : '<span class="pill">Paused</span>'}</td>
      <td><div class="secret-box"><code>${esc(h.secret.slice(0, 10))}••••</code><button class="btn sm ghost" data-copy="${esc(h.secret)}">Copy</button></div></td>
      <td class="right" style="white-space:nowrap"><button class="btn sm" data-hooktest="${h.id}">Send test</button>
        <button class="btn sm" data-hooktoggle="${h.id}" data-active="${h.active}">${h.active ? "Pause" : "Resume"}</button>
        <button class="btn sm danger" data-hookdel="${h.id}">Delete</button></td></tr>`).join("")}
    </tbody></table></div></div>` : emptyState("webhooks", "No endpoints yet", "Add an HTTPS endpoint to receive events such as <code>tool.failed</code> or <code>account.connected</code>. Use it to alert your team, sync a CRM or keep an audit trail.", '<button class="btn primary" data-addhook>Add endpoint</button>')}
    <div class="two-col" style="margin-top:16px">
      <div class="card"><div class="card-pad" style="padding-bottom:8px;display:flex;justify-content:space-between;align-items:center"><h2>Recent deliveries</h2><button class="btn sm ghost" id="refreshDel">Refresh</button></div>
        ${dels.length ? `<div class="table-wrap"><table><thead><tr><th>Time</th><th>Event</th><th>Result</th><th class="right">Duration</th></tr></thead><tbody>
        ${dels.map((d) => `<tr title="${esc(d.url)}"><td>${ago(d.ts)}</td><td class="mono">${esc(d.event)}</td>
          <td>${d.ok ? `<span class="pill ok">${d.status}</span>` : `<span class="pill bad" title="${esc(d.error || "")}">${d.status || "Failed"}</span>`}${!d.ok && d.error ? `<div class="hint" style="margin:2px 0 0">${esc(d.error)}</div>` : ""}</td>
          <td class="right mono">${d.duration_ms} ms</td></tr>`).join("")}</tbody></table></div>` : '<div class="empty" style="padding:28px">No deliveries yet. Send a test to see one here.</div>'}</div>
      <div class="card card-pad"><h2>Verify the signature</h2>
        <p class="muted" style="margin:6px 0 12px">Each request has an <code>X-AgentBridge-Signature</code> header: <code>t=&lt;time&gt;,v1=&lt;HMAC-SHA256&gt;</code> of <code>"&lt;t&gt;.&lt;raw body&gt;"</code> using the endpoint's secret.</p>
        ${codeBlock(VERIFY_SNIPPET)}</div></div>`;
  $("#addHook").onclick = addWebhookDialog;
  $("#refreshDel").onclick = () => renderWebhooks(el);
}
async function addWebhookDialog() {
  const events = state.hookEvents || (await api("webhooks")).events;
  const v = await dialog(`<h3>Add a webhook endpoint</h3>
    <label class="field">Endpoint URL<span class="req">*</span></label><input name="url" type="url" placeholder="https://example.com/agentbridge/webhook" required>
    <label class="field">Description</label><input name="description" placeholder="e.g. Alert the on-call channel" maxlength="120">
    <label class="field">Events to send</label>
    <div class="event-list">${Object.entries(events).map(([k, d]) => `<label><input type="checkbox" name="events" value="${k}" checked><div><b>${k}</b><span>${esc(d)}</span></div></label>`).join("")}</div>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Add endpoint</button></div>`,
    (f) => ({ url: f.get("url").trim(), description: f.get("description"), events: f.getAll("events") }));
  if (!v) return;
  if (!v.events.length) return toast("Pick at least one event", true);
  try {
    const h = await api("webhooks", { method: "POST", body: v });
    await dialog(`<h3>Endpoint added</h3><p>Use this signing secret to verify deliveries. You can copy it again later from the Webhooks page.</p>${codeBlock(h.secret)}
      <div class="row"><button class="btn primary" value="cancel">Done</button></div>`);
    location.hash === "#webhooks" ? renderWebhooks($("#view-webhooks")) : (location.hash = "webhooks");
  } catch (e) { fail(e); }
}
$("#view-webhooks").addEventListener("click", async (e) => {
  const el = $("#view-webhooks");
  if (e.target.closest("[data-addhook]")) return addWebhookDialog();
  const t = e.target.closest("[data-hooktest]"), g = e.target.closest("[data-hooktoggle]"), d = e.target.closest("[data-hookdel]");
  try {
    if (t) {
      t.disabled = true; t.textContent = "Sending…";
      const r = await api(`webhooks/${t.dataset.hooktest}/test`, { method: "POST" });
      r.ok ? toast(`Delivered: HTTP ${r.status} in ${r.duration_ms} ms`) : toast(r.error || "Delivery failed", true);
      return renderWebhooks(el);
    }
    if (g) { await api("webhooks/" + g.dataset.hooktoggle, { method: "POST", body: { active: g.dataset.active !== "true" } }); return renderWebhooks(el); }
    if (d && (await confirmDialog("Delete this endpoint?", "It will stop receiving events immediately.", "Delete endpoint"))) {
      await api("webhooks/" + d.dataset.hookdel, { method: "DELETE" }); toast("Endpoint deleted"); return renderWebhooks(el);
    }
  } catch (err) { fail(err); }
});

// ================= Settings =================
async function renderSettings(el) {
  const admin = isAdmin();
  const [s, { items: members }, ts, { items: invites }, mail] = await Promise.all([api("settings"), authApi("members"),
    authApi("two-step").catch(() => null), admin ? authApi("invites").catch(() => ({ items: [] })) : { items: [] }, admin ? authApi("email").catch(() => null) : null]);
  const me = state.user;
  const yes = (b, t, f) => (b ? `<span class="pill ok">${t}</span>` : `<span class="pill warn">${f}</span>`);
  el.innerHTML = `<div class="settings-grid">
    <div class="card">
      <div class="settings-row"><div><h3>Workspace name</h3><p>Shown in the sidebar and on the sign-in page.</p></div>
        <form class="inline-form" id="wsForm"><input name="name" value="${esc(s.workspace_name)}" maxlength="60" required ${admin ? "" : "disabled"}><button class="btn primary" ${admin ? "" : "disabled"}>Save</button></form></div>
      <div class="settings-row"><div><h3>Your account</h3><p>Signed in with your email.</p></div>
        <div><dl class="kv"><dt>Name</dt><dd>${esc(me.name)}</dd><dt>Email</dt><dd>${esc(me.email)}</dd><dt>Role</dt><dd>${esc(ROLE_LABEL[me.role] || me.role)}</dd></dl>
        <button class="btn" style="margin-top:12px" id="pwBtn">Change password</button></div></div>
      ${twoStepRow(ts)}
    </div>
    ${teamCard(members, invites)}
    ${emailCard(mail)}
    ${appearanceCard()}
    ${agentCard(s)}
    <div class="card card-pad"><h2>System</h2>
      <dl class="kv" style="margin-top:12px">
        <dt>Version</dt><dd>${esc(s.version)}</dd>
        <dt>Apps</dt><dd>${s.apps} apps, ${s.tools} tools</dd>
        <dt>Storage</dt><dd>${storagePill(s.storage)}</dd>
        <dt>Token encryption</dt><dd>${yes(s.encrypted, "On (Fernet)", "Off: install cryptography")}</dd>
        <dt>AI agent</dt><dd>${yes(s.agent_configured, "Ready · " + esc(s.agent_model), "Needs a Claude API key")}</dd>
        <dt>Public URL</dt><dd class="mono">${esc(s.public_url)}</dd>
      </dl></div>
    ${admin ? "" : "<!--"}<div class="card card-pad danger-zone"><h2>Danger zone</h2>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:16px;margin-top:12px">
        <div><b>Clear all logs</b><div class="muted" style="font-size:13px">Deletes the tool call history and resets analytics. Connected accounts and keys are kept.</div></div>
        <button class="btn danger" id="clearLogs">Clear logs</button></div></div>${admin ? "" : "-->"}
  </div>`;
  $("#wsForm").onsubmit = async (e) => {
    e.preventDefault();
    try { const n = e.target.name.value.trim(); await api("settings", { method: "POST", body: { workspace_name: n } }); setWorkspaceName(n); toast("Workspace renamed"); } catch (err) { fail(err); }
  };
  $("#pwBtn").onclick = changePassword;
  wireEmailCard(mail);
  if ($("#clearLogs")) $("#clearLogs").onclick = async () => {
    if (!(await confirmDialog("Clear all logs?", "The tool call history and analytics are deleted for everyone. This can't be undone.", "Clear logs"))) return;
    try { await api("logs", { method: "DELETE" }); toast("Logs cleared"); } catch (err) { fail(err); }
  };
}
$("#view-settings").addEventListener("click", async (e) => {
  if (e.target.closest("#inviteBtn")) return inviteTeammate();
  const r = e.target.closest("[data-resetlink]");
  if (r) {
    try {
      const x = await authApi(`members/${r.dataset.resetlink}/reset-link`, { method: "POST", body: {} });
      await linkDialog(`Reset link for ${r.dataset.email}`, `Send this link to <b>${esc(r.dataset.email)}</b>. It lets them choose a new password, works once and expires in 24 hours.`, x.link);
    } catch (err) { fail(err); }
    return;
  }
  const c = e.target.closest("[data-delinvite]");
  if (c) {
    if (!(await confirmDialog(`Cancel the invite for ${c.dataset.email}?`, "The link in their email stops working. You can invite them again later.", "Cancel invite"))) return;
    try { await authApi("invites/" + c.dataset.delinvite, { method: "DELETE" }); toast("Invite cancelled"); renderSettings($("#view-settings")); } catch (err) { fail(err); }
    return;
  }
  const b = e.target.closest("[data-delmember]");
  if (!b) return;
  if (!(await confirmDialog(`Remove ${b.dataset.email}?`, "They are signed out everywhere and can't sign in again unless they're invited again.", "Remove member"))) return;
  try { await authApi("members/" + b.dataset.delmember, { method: "DELETE" }); toast("Member removed"); renderSettings($("#view-settings")); } catch (err) { fail(err); }
});
$("#view-settings").addEventListener("change", async (e) => {
  const sel = e.target.closest("[data-role-of]");
  if (!sel) return;
  const role = sel.value, was = sel.dataset.was;
  if (!(await confirmDialog(`Make ${sel.dataset.email} ${ROLE_LABEL[role]}?`, ROLE_HELP[role], "Change role", false))) { sel.value = was; return; }
  try { await authApi("members/" + sel.dataset.roleOf, { method: "POST", body: { role } }); toast(`${sel.dataset.email} is now ${ROLE_LABEL[role]}`); renderSettings($("#view-settings")); }
  catch (err) { sel.value = was; fail(err); }
});

// ================= Team: roles, invites and reset links =================
const RANK = { viewer: 0, developer: 1, admin: 2, owner: 3 };
const ROLE_LABEL = { owner: "Owner", admin: "Admin", developer: "Developer", viewer: "Viewer" };
const ROLE_HELP = {
  owner: "Everything, including managing admins. Each workspace has one owner.",
  admin: "Everything except managing the owner: invites, roles, workspace settings, email, the audit log, and deleting keys, connections and logs.",
  developer: "Connects apps, runs tools, uses the AI agent and creates API keys. Can't delete things or change workspace settings.",
  viewer: "Looks around only. Can't run tools or change anything, and never sees API key values.",
};
const rankOf = (r) => RANK[r] ?? 1;
const isAdmin = () => rankOf(state.user?.role) >= 2;
const rolesBelowMe = () => ["admin", "developer", "viewer"].filter((r) => RANK[r] < rankOf(state.user.role));
const canManage = (m) => isAdmin() && m.id !== state.user.id && rankOf(m.role) < rankOf(state.user.role);
function teamCard(members, invites) {
  const me = state.user, admin = isAdmin();
  const roleCell = (m) => canManage(m)
    ? `<select class="role-select" data-role-of="${m.id}" data-was="${m.role}" data-email="${esc(m.email)}" aria-label="Role for ${esc(m.email)}">${rolesBelowMe().map((r) => `<option value="${r}" ${r === m.role ? "selected" : ""}>${ROLE_LABEL[r]}</option>`).join("")}</select>`
    : `<span class="pill ${m.role === "owner" ? "ok" : "plain"}">${ROLE_LABEL[m.role] || esc(m.role)}</span>`;
  return `<div class="card">
    <div class="card-pad team-head"><div><h2>Team</h2>
      <p class="muted" style="margin:6px 0 0">${admin ? "Invite people by email and choose what each person can do. An invite link works once and expires in 7 days." : "Ask an owner or admin to invite people or change roles."}</p></div>
      ${admin ? `<button type="button" class="btn" id="inviteBtn">${icon("plus")}Invite teammate</button>` : ""}</div>
    <div class="table-wrap"><table><thead><tr><th>Member</th><th>Role</th><th>Two-step</th><th>Joined</th><th>Last sign-in</th><th></th></tr></thead><tbody>
    ${members.map((m) => `<tr><td><div class="user-cell">${avatarFor(m.email)}<div><b>${esc(m.name)}</b>${m.id === me.id ? ' <span class="pill ok">You</span>' : ""}<div class="hint" style="margin:0">${esc(m.email)}</div></div></div></td>
      <td>${roleCell(m)}</td><td>${m.two_step ? '<span class="pill ok">On</span>' : '<span class="muted">Off</span>'}</td>
      <td>${ago(m.created_at)}</td><td>${m.last_login ? ago(m.last_login) : "—"}</td>
      <td class="right nowrap">${canManage(m) ? `<button class="btn sm" data-resetlink="${m.id}" data-email="${esc(m.email)}">Reset link</button> <button class="btn sm danger" data-delmember="${m.id}" data-email="${esc(m.email)}">Remove</button>` : ""}</td></tr>`).join("")}
    </tbody></table></div>
    ${invites.length ? `<div class="card-pad invites-head"><h3>Pending invites</h3></div>
    <div class="table-wrap"><table><thead><tr><th>Email</th><th>Role</th><th>Invited by</th><th>Expires</th><th></th></tr></thead><tbody>
    ${invites.map((i) => `<tr><td>${esc(i.email)}</td><td><span class="pill plain">${ROLE_LABEL[i.role]}</span></td><td>${esc(i.invited_by)}</td>
      <td>${inDays(i.expires_at)}</td><td class="right"><button class="btn sm danger" data-delinvite="${i.id}" data-email="${esc(i.email)}">Cancel</button></td></tr>`).join("")}
    </tbody></table></div>` : ""}
    <details class="role-guide card-pad"><summary>What each role can do</summary>
      <dl class="kv">${Object.keys(ROLE_HELP).map((r) => `<dt>${ROLE_LABEL[r]}</dt><dd>${ROLE_HELP[r]}</dd>`).join("")}</dl></details>
  </div>`;
}
const inDays = (ts) => { const d = Math.ceil((ts - Date.now() / 1000) / 86400); return d <= 1 ? "Within a day" : `In ${d} days`; };
function linkDialog(title, html, link) {
  return dialog(`<h3>${esc(title)}</h3><p>${html}</p>
    <div class="copy-line"><code>${esc(link)}</code><button type="button" class="btn sm" data-copy="${esc(link)}">Copy link</button></div>
    <div class="row"><button class="btn primary" value="ok">Done</button></div>`);
}
async function inviteTeammate() {
  const roles = rolesBelowMe();
  const open = dialog(`<h3>Invite a teammate</h3>
    <p class="muted">They get an email with a link to create their account. The link works once and expires in 7 days.</p>
    <label class="field">Email</label><input name="email" type="email" autocomplete="off" placeholder="name@company.com" required>
    <label class="field">Role</label><select name="role">${roles.map((r) => `<option value="${r}" ${r === "developer" ? "selected" : ""}>${ROLE_LABEL[r]}</option>`).join("")}</select>
    <p class="hint" id="roleHint">${ROLE_HELP.developer}</p>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Send invite</button></div>`,
    (f) => ({ email: f.get("email").trim(), role: f.get("role") }));
  const sel = $("#dlgBody [name=role]");
  sel.onchange = () => ($("#roleHint").textContent = ROLE_HELP[sel.value]);
  const v = await open;
  if (!v) return;
  try {
    const r = await authApi("invites", { method: "POST", body: v });
    renderSettings($("#view-settings"));
    await linkDialog(r.email_sent ? "Invite sent" : "Copy the invite link", r.email_sent
      ? `We emailed an invite to <b>${esc(v.email)}</b>. You can also copy the link and send it yourself.`
      : `${r.email_error ? esc(r.email_error) : "Email isn't set up yet, so no email was sent."} Copy this link and send it to <b>${esc(v.email)}</b>. It works once and expires in 7 days.`, r.link);
  } catch (err) { fail(err); }
}

// ================= Email (for invites and password resets) =================
function emailCard(m) {
  if (!m) return "";
  const state_ = m.configured
    ? `<span class="pill ok">Set up</span><span>Sending from <b>${esc(m.from || m.username)}</b> through ${esc(m.host)}</span>`
    : '<span class="pill warn">Not set up</span><span>Invites and reset links have to be copied and sent by hand.</span>';
  if (m.source === "env") return `<div class="card card-pad"><h2>Email</h2><div class="email-state">${state_}</div>
    <p class="hint">Set by the server's environment variables (<code>SMTP_HOST</code> and others), so it can't be changed here.</p>
    <div class="row-actions"><button type="button" class="btn" id="mailTest">Send test email</button></div></div>`;
  const sec = [["starttls", "STARTTLS (usually port 587)"], ["ssl", "SSL/TLS (usually port 465)"], ["none", "None (testing only)"]];
  return `<div class="card card-pad"><h2>Email</h2>
    <p class="muted" style="margin:6px 0 14px">Sends invites and password-reset links. Works with any mail service that offers SMTP, such as Gmail, Microsoft 365, Amazon SES, SendGrid, Mailgun or Resend.</p>
    <div class="email-state">${state_}</div>
    <form id="mailForm" class="mail-grid" autocomplete="off">
      <label>Mail server<input name="host" value="${esc(m.host)}" placeholder="smtp.gmail.com"></label>
      <label>Port<input name="port" type="number" min="1" max="65535" value="${esc(m.port)}"></label>
      <label>Security<select name="security">${sec.map(([v, l]) => `<option value="${v}" ${m.security === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <label>Username<input name="username" value="${esc(m.username)}" autocomplete="off"></label>
      <label>Password<input name="password" type="password" autocomplete="new-password" placeholder="${m.has_password ? "Saved. Leave empty to keep it" : "App password or SMTP key"}"></label>
      <label>Send from<input name="from" value="${esc(m.from)}" placeholder="Team <no-reply@yourcompany.com>"></label>
      <div class="row-actions"><button class="btn primary">Save</button>${m.configured ? '<button type="button" class="btn" id="mailTest">Send test email</button><button type="button" class="btn danger" id="mailOff">Turn off</button>' : ""}</div>
    </form></div>`;
}
function wireEmailCard(m) {
  if (!m) return;
  const f = $("#mailForm");
  if (f) f.onsubmit = async (e) => {
    e.preventDefault();
    const d = new FormData(f), body = { host: d.get("host").trim(), port: d.get("port"), security: d.get("security"), username: d.get("username").trim(), from: d.get("from").trim() };
    if (d.get("password")) body.password = d.get("password");
    try { await authApi("email", { method: "POST", body }); toast("Email settings saved"); renderSettings($("#view-settings")); } catch (err) { fail(err); }
  };
  const t = $("#mailTest");
  if (t) t.onclick = async () => {
    busy(t, true, "Sending…");
    try { const r = await authApi("email/test", { method: "POST", body: {} }); toast(`Test email sent to ${r.to}`); } catch (err) { fail(err); }
    busy(t, false);
  };
  const o = $("#mailOff");
  if (o) o.onclick = async () => {
    if (!(await confirmDialog("Turn off email?", "Invites and password-reset links will no longer be emailed. You can still copy them by hand.", "Turn off"))) return;
    try { await authApi("email", { method: "POST", body: { host: "" } }); toast("Email turned off"); renderSettings($("#view-settings")); } catch (err) { fail(err); }
  };
}

// ================= Audit log =================
const AUDIT_LABEL = {
  signin: "Signed in", "signin.failed": "Sign-in failed", signout: "Signed out", "account.created": "Account created",
  "member.role_changed": "Role changed", "member.removed": "Teammate removed", "invite.created": "Invite sent", "invite.accepted": "Invite accepted",
  "invite.revoked": "Invite cancelled", "password.changed": "Password changed", "password.reset_requested": "Password reset requested",
  "password.reset": "Password reset", "password.reset_link_created": "Reset link created", "two_step.enabled": "Two-step sign-in on",
  "two_step.disabled": "Two-step sign-in off", "api_key.created": "API key created", "api_key.deleted": "API key deleted",
  "app.connected": "App connected", "app.disconnected": "App disconnected", "end_user.removed": "End user removed",
  "settings.changed": "Settings changed", "email.settings_changed": "Email settings changed", "webhook.created": "Webhook added",
  "webhook.updated": "Webhook changed", "webhook.deleted": "Webhook deleted", "logs.cleared": "Logs cleared",
  "oauth_app.configured": "Sign-in app saved", "database.moved": "Data moved to Supabase",
  "portal_link.created": "Portal link made", "portal_link.revoked": "Portal link turned off",
};
const AUDIT_GROUPS = [["", "All"], ["signin", "Sign-ins"], ["member", "Team"], ["invite", "Invites"], ["password", "Passwords"], ["api_key", "API keys"], ["app", "Connections"], ["portal_link", "Client portal"], ["settings", "Settings"]];
async function renderAudit(el) {
  const g = state.auditGroup || "", q = (state.auditQuery || "").toLowerCase();
  const { items } = await authApi("audit?limit=500" + (g ? "&action=" + g : ""));
  const shown = q ? items.filter((e) => [e.actor, e.target, e.detail, e.ip, AUDIT_LABEL[e.action] || e.action].join(" ").toLowerCase().includes(q)) : items;
  const kind = (a) => (/failed/.test(a) ? "bad" : /removed|deleted|revoked|cleared|disabled/.test(a) ? "warn" : "plain");
  el.innerHTML = `<div class="audit-bar">
      <div class="seg" role="group" aria-label="Show">${AUDIT_GROUPS.map(([k, l]) => `<button type="button" data-audit-group="${k}" class="${g === k ? "on" : ""}">${l}</button>`).join("")}</div>
      <input type="search" id="auditSearch" placeholder="Search people, apps, keys…" value="${esc(state.auditQuery || "")}">
      <button type="button" class="btn" id="auditCsv" ${shown.length ? "" : "disabled"}>Export CSV</button></div>
    <div class="card">${shown.length ? `<div class="table-wrap"><table><thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th><th>IP address</th></tr></thead><tbody>
    ${shown.map((e) => `<tr><td class="nowrap" title="${esc(new Date(e.at * 1000).toLocaleString())}">${ago(e.at)}</td><td>${esc(e.actor)}</td>
      <td><span class="pill ${kind(e.action)}">${esc(AUDIT_LABEL[e.action] || e.action)}</span></td>
      <td>${e.target ? `<b>${esc(e.target)}</b>` : ""}${e.detail ? `<div class="hint" style="margin:0">${esc(e.detail)}</div>` : ""}</td><td class="mono">${esc(e.ip || "")}</td></tr>`).join("")}
    </tbody></table></div>` : `<div class="empty-state"><div class="ico">${icon("audit")}</div><h3>${items.length ? "Nothing matches" : "Nothing here yet"}</h3><p class="muted">${items.length ? "Try another filter or search." : "Sign-ins and changes to the team, keys, connections and settings will show up here."}</p></div>`}</div>`;
  $("#auditCsv").onclick = () => {
    const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const csv = [["Time", "Who", "What", "Target", "Details", "IP address"], ...shown.map((e) => [new Date(e.at * 1000).toISOString(), e.actor, AUDIT_LABEL[e.action] || e.action, e.target, e.detail, e.ip])]
      .map((r) => r.map(cell).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `audit-log-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  let t;
  $("#auditSearch").oninput = (e) => { clearTimeout(t); t = setTimeout(async () => { state.auditQuery = e.target.value; await renderAudit(el); const s = $("#auditSearch"); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }, 250); };
}
$("#view-audit").addEventListener("click", (e) => {
  const b = e.target.closest("[data-audit-group]");
  if (b) { state.auditGroup = b.dataset.auditGroup; renderAudit($("#view-audit")).catch(fail); }
});
async function changePassword() {
  const v = await dialog(`<h3>Change password</h3>
    <label class="field">Current password</label><input name="cur" type="password" autocomplete="current-password" required>
    <label class="field">New password</label><input name="new" type="password" autocomplete="new-password" minlength="8" required>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Change password</button></div>`,
    (f) => ({ current_password: f.get("cur"), new_password: f.get("new") }));
  if (!v) return;
  try { await authApi("password", { method: "POST", body: v }); toast("Password changed"); } catch (e) { fail(e); }
}

// ================= Two-step sign-in (Settings) =================
function twoStepRow(ts) {
  if (!ts) return "";
  const n = ts.recovery_codes_left;
  return `<div class="settings-row"><div><h3>Two-step sign-in</h3><p>After your password, sign-in also asks for a code from an authenticator app on your phone.</p></div>
    <div><div class="two-step-state">${ts.enabled ? '<span class="pill ok">On</span>' : '<span class="pill plain">Off</span>'}
      <button class="btn" data-two-step="${ts.enabled ? "off" : "on"}">${ts.enabled ? "Turn off" : "Turn on"}</button></div>
      <p class="hint">${ts.enabled ? `${n} recovery code${n === 1 ? "" : "s"} left.${n < 3 ? " To get new ones, turn two-step sign-in off and on again." : ""}`
        : "Works with Google Authenticator, Microsoft Authenticator, 1Password, Authy and similar apps."}</p></div></div>`;
}
// The QR code is drawn here from the grid the server sends, so the key never goes to another website.
function qrSvg(rows) {
  const n = rows.length, q = 4;
  let d = "";
  rows.forEach((r, y) => { for (let x = 0; x < n; x++) if (r[x] === "1") d += `M${x + q} ${y + q}h1v1h-1z`; });
  return `<svg class="qr" viewBox="0 0 ${n + q * 2} ${n + q * 2}" role="img" aria-label="QR code for your authenticator app" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff" stroke="none"/><path d="${d}" fill="#000" stroke="none"/></svg>`;
}
async function twoStepOn() {
  const pw = await dialog(`<h3>Turn on two-step sign-in</h3>
    <p>You need an authenticator app on your phone, such as Google Authenticator, Microsoft Authenticator, 1Password or Authy. After this, signing in asks for your password and a 6-digit code from that app.</p>
    <label class="field">Your password</label><input name="pw" type="password" autocomplete="current-password" required>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Continue</button></div>`, (f) => f.get("pw"));
  if (!pw) return;
  let setup;
  try { setup = await authApi("two-step/setup", { method: "POST", body: { password: pw } }); } catch (e) { return fail(e); }
  const key = setup.secret.match(/.{1,4}/g).join(" ");
  let codes = null, err = "";
  while (!codes) {
    const code = await dialog(`<h3>Add this account to your authenticator app</h3>
      <p>In the app choose <b>Add account</b> or <b>+</b>, then ${setup.qr ? "scan this QR code" : "type in the key below"}.</p>
      <div class="two-step-setup">${setup.qr ? qrSvg(setup.qr) : ""}
        <div><p class="hint" style="margin-top:0">${setup.qr ? "Can't scan it? Type this key into the app instead:" : "Key for the app:"}</p>
          <div class="two-step-key"><code>${esc(key)}</code><button type="button" class="btn sm" data-copy="${esc(setup.secret)}">Copy</button></div>
          <label class="field">6-digit code the app shows</label><input name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="123456" required>
          ${err ? `<p class="form-error" style="margin:12px 0 0">${esc(err)}</p>` : ""}</div></div>
      <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Turn on</button></div>`, (f) => f.get("code"), true);
    if (!code) return toast("Two-step sign-in was not turned on");
    try { codes = (await authApi("two-step/enable", { method: "POST", body: { code } })).recovery_codes; }
    catch (e) { if (e.kind === "session") return; err = e.message; }
  }
  state.user.two_step = true;
  renderSettings($("#view-settings"));
  await dialog(`<h3>Two-step sign-in is on</h3>
    <p>Save these recovery codes somewhere safe, such as a password manager. Each one signs you in once if you can't use your phone. They are not shown again.</p>
    <div class="recovery-codes">${codes.map((c) => `<code>${esc(c)}</code>`).join("")}</div>
    <div class="row"><button type="button" class="btn" data-copy="${esc(codes.join("\n"))}">Copy codes</button><button class="btn primary" value="ok">I've saved them</button></div>`);
}
async function twoStepOff() {
  const v = await dialog(`<h3>Turn off two-step sign-in</h3>
    <p>Signing in will ask only for your password again.</p>
    <label class="field">Your password</label><input name="pw" type="password" autocomplete="current-password" required>
    <label class="field">Code from your authenticator app, or a recovery code</label><input name="code" autocomplete="one-time-code" maxlength="24" required>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn danger" value="ok">Turn off</button></div>`,
    (f) => ({ password: f.get("pw"), code: f.get("code") }));
  if (!v) return;
  try { await authApi("two-step/disable", { method: "POST", body: v }); state.user.two_step = false; toast("Two-step sign-in is off"); renderSettings($("#view-settings")); } catch (e) { fail(e); }
}
$("#view-settings").addEventListener("click", (e) => { const b = e.target.closest("[data-two-step]"); if (b) (b.dataset.twoStep === "on" ? twoStepOn : twoStepOff)(); });

// ================= Saved agent chats =================
// Every conversation is kept on the server for the signed-in person, so it can be reopened and continued later.
function savedChatsHtml() {
  const list = state.savedChats, cur = state.chat?.id;
  return `<div class="saved-head"><h2>Saved chats</h2>${list?.length ? `<span class="hint" style="margin:0">${list.length}</span>` : ""}</div>`
    + (!list ? '<p class="hint">Loading…</p>'
      : !list.length ? '<p class="hint">Your chats are saved here by themselves, so you can reopen one and carry on later.</p>'
      : `<div class="saved-list">${list.map((c) => `<div class="saved-chat ${c.id === cur ? "on" : ""}">
          <button type="button" class="saved-open" data-open-chat="${c.id}" title="${esc(c.title)}"><b>${esc(c.title)}</b><span>${ago(c.updated_at)}${c.user_id && c.user_id !== userId() ? ` · as ${esc(c.user_id)}` : ""}</span></button>
          <button type="button" class="icon-btn saved-del" data-del-chat="${c.id}" data-title="${esc(c.title)}" aria-label="Delete this chat" title="Delete">${icon("trash")}</button></div>`).join("")}</div>`);
}
async function drawSavedChats(reload) {
  if (!$("#savedChats")) return;
  if (!state.savedChats) $("#savedChats").innerHTML = savedChatsHtml();
  if (reload || !state.savedChats) {
    try { state.savedChats = (await authApi("chats")).items; }
    catch (e) {
      if (!state.savedChats && $("#savedChats")) $("#savedChats").innerHTML = `<div class="saved-head"><h2>Saved chats</h2></div><p class="hint">Saved chats couldn't be loaded. ${esc(e.message)}</p>`;
      return;
    }
  }
  if ($("#savedChats")) $("#savedChats").innerHTML = savedChatsHtml();
}
async function persistChat(chat) {
  const body = { user_id: chat.user, history: chat.history, items: chat.items };
  try {
    const r = await authApi(chat.id ? "chats/" + chat.id : "chats", { method: "POST", body });
    chat.id = r.id; chat.title = r.title;
    if (state.chat === chat) saveChat();
  } catch (e) {
    if (e.status === 404 && chat.id) { chat.id = null; return persistChat(chat); }   // it was deleted elsewhere: keep it as a new chat
    if (e.kind !== "session") toast(e.status === 413 ? e.message : "This chat couldn't be saved. " + e.message, true);
  }
  drawSavedChats(true);
}
async function openSavedChat(id) {
  if (state.chatBusy) return toast("Wait for the agent to finish its answer first", true);
  let c;
  try { c = await authApi("chats/" + id); } catch (e) { fail(e); return drawSavedChats(true); }
  if (c.user_id && c.user_id !== userId()) setActingUser(c.user_id);   // carry on as the same end user the chat was for
  state.chat = { user: userId(), history: c.history, items: c.items, id: c.id, title: c.title };
  saveChat();
  show("agent");
}
$("#view-agent").addEventListener("click", async (e) => {
  const open = e.target.closest("[data-open-chat]"), del = e.target.closest("[data-del-chat]");
  if (open) return openSavedChat(open.dataset.openChat);
  if (!del) return;
  if (!(await confirmDialog("Delete this saved chat?", `“${del.dataset.title}” is removed for good. This can't be undone.`, "Delete chat"))) return;
  try { await authApi("chats/" + del.dataset.delChat, { method: "DELETE" }); toast("Chat deleted"); } catch (err) { if (err.status !== 404) return fail(err); }
  if (state.chat?.id === del.dataset.delChat) { state.chat = newChat(); saveChat(); drawChat(); }
  drawSavedChats(true);
});

// ================= JSON highlighting =================
function hl(text) {
  const t = String(text).trim();
  if (t.length > 200000 || !(t.startsWith("{") || t.startsWith("["))) return esc(text);
  try { JSON.parse(t); } catch { return esc(text); }
  return esc(text).replace(/(&quot;(?:\\.|(?!&quot;)[^\\])*&quot;)(\s*:)?|\b(true|false|null)\b|(-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)/g,
    (m, str, colon, lit, num) => (str ? `<span class="${colon ? "k" : "s"}">${str}</span>${colon || ""}` : `<span class="n">${lit || num}</span>`));
}

// ================= Menus (popovers) =================
function closeMenus(keep) {
  $$(".menu").forEach((m) => { if (m !== keep) m.hidden = true; });
  $$("[data-menu]").forEach((b) => b.setAttribute("aria-expanded", String(!!keep && b.dataset.menu === keep.id)));
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-menu]");
  if (b) {
    const m = $("#" + b.dataset.menu), open = m.hidden;
    closeMenus(open ? m : null);
    m.hidden = !open;
    if (open) onMenuOpen(m.id);
    return;
  }
  if (e.target.closest(".menu")) { if (e.target.closest("a, button.item, [role=menuitem]")) closeMenus(); return; }
  closeMenus();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenus(); });
function onMenuOpen(id) {
  if (id === "actAsMenu") { $("#actAsSearch").value = ""; drawActAs(); setTimeout(() => $("#actAsSearch").focus(), 0); }
  if (id === "notifMenu") { drawNotifs(); markNotifsSeen(); }
}

// ================= Acting-as user switcher =================
function syncActAs() {
  const id = userId(), a = $("#actAsAvatar");
  $("#actAsLabel").textContent = id;
  a.textContent = initials(id);
  a.style.setProperty("--h", hue(id));
}
const knownUsers = () => [...new Set([state.user?.email, userId(), ...state.accounts.map((a) => a.user_id), ...state.logs.map((l) => l.user_id)].filter(Boolean))];
function drawActAs() {
  const q = $("#actAsSearch").value.trim(), ql = q.toLowerCase();
  const list = knownUsers().filter((u) => !ql || u.toLowerCase().includes(ql));
  const html = list.map((u) => `<button type="button" class="item ${u === userId() ? "on" : ""}" data-pick="${esc(u)}" role="option">${avatarFor(u)}<span class="mono">${esc(u)}</span>${u === state.user.email ? '<span class="pill ok">You</span>' : u === userId() ? '<span class="pill plain">Current</span>' : ""}</button>`).join("")
    + (q && !list.some((u) => u.toLowerCase() === ql) ? `<button type="button" class="item" data-pick="${esc(q)}" role="option">${icon("plus")}<span>Act as new user “<b>${esc(q)}</b>”</span></button>` : "");
  $("#actAsList").innerHTML = html || '<div class="notif-empty">No users match</div>';
}
$("#actAsSearch").addEventListener("input", drawActAs);
$("#actAsSearch").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#actAsList [data-pick]")?.click(); } });
$("#actAsList").addEventListener("click", (e) => {
  const b = e.target.closest("[data-pick]");
  if (!b) return;
  setActingUser(b.dataset.pick);
  closeMenus();
  show(state.view);
});

// ================= "New" menu =================
const NEW_ITEMS = [
  ["apps", "Connect an app", () => (location.hash = "apps")],
  ["keys", "Create API key", () => createKeyDialog()],
  ["webhooks", "Add webhook endpoint", () => addWebhookDialog()],
  ["users", "Add end user", () => newEndUser()],
  ["link", "Create connect link", () => { location.hash = "accounts"; setTimeout(() => $("#newLink")?.click(), 350); }],
  ["agent", "New agent chat", () => { state.chat = newChat(); saveChat(); if (location.hash === "#agent") show("agent"); else location.hash = "agent"; }],
];
$("#newMenu").innerHTML = '<div class="menu-title">Create</div>' + NEW_ITEMS.map((x, i) => `<button type="button" class="item" data-new="${i}" role="menuitem">${icon(x[0])}<span>${x[1]}</span></button>`).join("");
$("#newMenu").addEventListener("click", (e) => { const b = e.target.closest("[data-new]"); if (b) NEW_ITEMS[+b.dataset.new][2](); });

// ================= Notifications =================
let notifs = [];
const seenNotifs = () => { try { return new Set(JSON.parse(localStorage.getItem("ab_notif_seen") || "[]")); } catch { return new Set(); } };
async function refreshNotifs() {
  if (!state.user || $("#app").hidden) return;
  let keys = [];
  try {
    const r = await Promise.all([loadAccounts(), loadLogs(), api("api_keys"), api("settings")]);
    keys = r[2].items; state.sys = r[3];
  } catch { return; }
  const out = [], now = Date.now() / 1000, byTool = {};
  for (const l of recentErrors()) { const g = (byTool[l.tool] ||= { n: 0, ts: 0, err: "" }); g.n++; if (l.ts > g.ts) { g.ts = l.ts; g.err = l.error || ""; } }
  Object.entries(byTool).sort((a, b) => b[1].ts - a[1].ts).slice(0, 4).forEach(([tool, g]) => out.push({ id: `err:${tool}:${g.ts}`, kind: "bad", ico: "alert",
    title: `${tool} failed ${g.n === 1 ? "once" : g.n + " times"}`, text: `${String(g.err).slice(0, 110) || "See the log for details"} · ${ago(g.ts)}`, go: () => { state.logFilter = "err"; location.hash = "logs"; if (state.view === "logs") show("logs"); } }));
  for (const k of keys) {
    if (!k.expires_at) continue;
    const days = Math.ceil((k.expires_at - now) / 86400);
    if (days <= 7) out.push({ id: `key:${k.id}:${days <= 0 ? "x" : "soon"}`, kind: days <= 0 ? "bad" : "warn", ico: "keys", title: days <= 0 ? `API key “${k.name}” has expired` : `API key “${k.name}” expires in ${days} day${days > 1 ? "s" : ""}`,
      text: "Agents using it will stop working. Create a replacement key.", go: () => (location.hash = "keys") });
  }
  if (state.sys && state.sys.storage === "file" && !/localhost|127\.0\.0\.1/.test(state.sys.public_url)) out.push({ id: "storage:file", kind: "warn", ico: "db", title: "Data isn't saved permanently",
    text: "This server has no database connected, so accounts and tokens can be lost on restart. Connect Supabase or Upstash Redis.", go: () => (location.hash = "settings") });
  const needOauth = state.toolkits.filter((t) => t.auth.type === "oauth2" && !t.auth.configured);
  if (needOauth.length) out.push({ id: "oauth:" + needOauth.length, kind: "info", ico: "apps", title: `${needOauth.length} Google app${needOauth.length > 1 ? "s" : ""} need OAuth setup`,
    text: needOauth.map((t) => t.name).join(", ") + ". Add your OAuth client once so users can connect.", go: () => { state.appFilter = "setup"; state.appCat = "all"; location.hash = "apps"; if (state.view === "apps") show("apps"); } });
  if (!state.agentConfigured) out.push({ id: "agent:off", kind: "info", ico: "agent", title: "Turn on the AI agent", text: "Add a Claude API key to chat with an agent that uses your apps.", go: () => (location.hash = "agent") });
  notifs = out;
  const seen = seenNotifs();
  $("#notifDot").hidden = !out.some((n) => !seen.has(n.id));
  if (!$("#notifMenu").hidden) drawNotifs();
  updateSetup(); renderNav();
}
function drawNotifs() {
  $("#notifMenu").innerHTML = '<div class="menu-title">Notifications</div>' + (notifs.length
    ? `<div class="menu-list">${notifs.map((n, i) => `<button type="button" class="item notif-item" data-notif="${i}"><span class="ni ${n.kind}">${icon(n.ico)}</span><span><b>${esc(n.title)}</b><span>${esc(n.text)}</span></span></button>`).join("")}</div>`
    : '<div class="notif-empty">You\'re all caught up.<br>Failed calls, expiring keys and setup reminders appear here.</div>');
}
function markNotifsSeen() {
  localStorage.setItem("ab_notif_seen", JSON.stringify([...new Set([...seenNotifs(), ...notifs.map((n) => n.id)])].slice(-200)));
  $("#notifDot").hidden = true;
}
$("#notifMenu").addEventListener("click", (e) => { const b = e.target.closest("[data-notif]"); if (b) notifs[+b.dataset.notif]?.go(); });
setInterval(() => { if (document.visibilityState === "visible") refreshNotifs(); }, 60000);

function updateSetup() {
  if (!state.user) return;
  const steps = setupSteps(), done = steps.filter((s) => s.done).length;
  $("#setupCard").hidden = done === steps.length;
  $("#setupText").textContent = `${done} of ${steps.length}`;
  $("#setupCard").title = `Finish setting up: ${done} of ${steps.length} steps done`;
}

// ================= Sidebar collapse =================
function toggleSidebar(force) {
  const on = $("#app").classList.toggle("collapsed", force);
  localStorage.setItem("ab_side", on ? "collapsed" : "open");
  $("#collapseBtn").title = on ? "Expand sidebar ( [ )" : "Collapse sidebar ( [ )";
}
if (localStorage.getItem("ab_side") === "collapsed") toggleSidebar(true);
$("#collapseBtn").addEventListener("click", () => toggleSidebar());

// ================= Keyboard shortcuts & help =================
const GOTO = { o: "overview", a: "apps", i: "agent", p: "playground", u: "users", c: "accounts", l: "logs", n: "integrate", k: "keys", w: "webhooks", d: "docs", s: "settings" };
let gPending = 0;
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || $("#app").hidden) return;
  if (e.target.closest?.("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open]")) return;
  const k = e.key.toLowerCase();
  if (gPending && Date.now() - gPending < 1500 && GOTO[k]) { gPending = 0; e.preventDefault(); location.hash = GOTO[k]; return; }
  gPending = 0;
  if (k === "g") gPending = Date.now();
  else if (e.key === "?") { e.preventDefault(); showShortcuts(); }
  else if (e.key === "/") { e.preventDefault(); openPalette(); }
  else if (e.key === "[") toggleSidebar();
});
function showShortcuts() {
  const kb = (...keys) => keys.map((x) => `<span class="kbd">${x}</span>`).join("");
  const row = (label, keys) => `<div><span>${label}</span><span>${keys}</span></div>`;
  dialog(`<h3>Keyboard shortcuts</h3><p>Move around without the mouse. Shortcuts work when you're not typing in a field.</p>
    <div class="keys-grid">
      ${row("Search everything", kb("Ctrl", "K") + " or " + kb("/"))}${row("Show this list", kb("?"))}
      ${row("Collapse the sidebar", kb("["))}${row("Run tool (playground)", kb("Ctrl", "Enter"))}
      ${Object.entries(GOTO).map(([k, v]) => row("Go to " + TITLES[v], kb("G", k.toUpperCase()))).join("")}
    </div>
    <div class="row"><button type="button" class="btn" id="helpTour">Take the tour</button><a class="btn" href="#docs" id="helpDocs">API reference</a><button class="btn primary" value="cancel">Got it</button></div>`, null, true);
  $("#helpDocs").onclick = () => $("#dlg").close();
  $("#helpTour").onclick = () => { $("#dlg").close(); startTour(); };
}
$("#helpBtn").addEventListener("click", showShortcuts);
$("#showShortcuts").addEventListener("click", (e) => { e.preventDefault(); showShortcuts(); });
$("#startTour").addEventListener("click", (e) => { e.preventDefault(); startTour(); });

// ================= First-run welcome =================
function maybeWelcome() {
  const k = "ab_welcomed_" + state.user.id;
  if (localStorage.getItem(k)) return false;
  localStorage.setItem(k, "1");
  const choice = (go, ico, title, text, tool = "") => `<button class="choice" value="cancel" data-go="${go}" data-tool="${tool}"><span class="ico">${icon(ico)}</span><span><b>${title}</b><span>${text}</span></span></button>`;
  dialog(`<h3>Welcome to ${esc(state.workspaceName)}, ${esc(firstName())}</h3>
    <p>Your workspace is ready with ${state.toolkits.length} apps. Pick where to start. Everything here is also in the sidebar.</p>
    <div class="choices">
      ${choice("playground", "playground", "Run your first tool", "Try the weather tool. It's filled in for you: just press Run tool.", "WEATHER_GET_CURRENT")}
      ${choice("apps", "apps", "Connect an app", "GitHub, Slack, Gmail, Stripe and more, for yourself or your users.")}
      ${choice("integrate", "integrate", "Connect your own agent", "Copy the MCP URL or REST code into Claude, Cursor or your product.")}
    </div>
    <div class="row"><button class="btn ghost" value="cancel">Explore on my own</button></div>`, null, true);
  $$("#dlgBody [data-go]").forEach((b) => (b.onclick = () => {
    if (b.dataset.tool && allTools().some((x) => x.slug === b.dataset.tool)) { state.pgTool = b.dataset.tool; state.pgArgs = { city: "Ahmedabad" }; state.pgFocusRun = true; }
    location.hash = b.dataset.go;
  }));
  return true;
}

// ================= Guided tour (first sign-in) =================
const TOUR = [
  ["#nav [data-view=overview]", "Home", "Your setup steps and a summary of what your agents did recently."],
  ["#nav [data-view=apps]", "Apps", "Connect GitHub, Slack, Gmail and more, for yourself or for a client."],
  ["#nav [data-view=agent]", "AI agent", "Chat with an AI agent that can use the apps you connected."],
  ["#nav [data-view=users]", "End users", "Your clients. Give each one a portal link so they can see and disconnect their own apps."],
  ["#nav [data-view=logs]", "Logs", "Every tool call and its result. Calls that needed an automatic retry are marked."],
  ["#nav [data-view=keys]", "API keys", "Keys your product or agent uses to call AgentBridge."],
  ["#paletteBtn", "Search", "Jump to any page, app or tool. Press Ctrl K from anywhere."],
  ["#actAsBtn", "Acting as", "Tools run for this person. Switch to a client to test what they would get."],
  ["#helpBtn", "Help", "Keyboard shortcuts, and this tour again whenever you want it."],
];
let tour = null;
const shown = (el) => { if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.right > 0 && r.left < innerWidth; };
function maybeTour() {
  if (state.user && !localStorage.getItem("ab_tour_" + state.user.id) && !$("#app").hidden) setTimeout(startTour, 400);
}
function startTour() {
  endTour();
  const steps = TOUR.filter(([sel]) => shown($(sel)));
  if (!shown($("#nav [data-view=overview]")) && shown($("#menuBtn")))   // narrow screen: the sidebar is folded into the menu
    steps.unshift(["#menuBtn", "Menu", "Home, Apps, AI agent, End users, Logs, API keys and Settings are all in here. End users is where you make portal links for your clients."]);
  if (!steps.length) return;
  const box = document.createElement("div");
  box.className = "tour";
  box.innerHTML = `<div class="tour-hole"></div><div class="tour-pop" role="dialog" aria-labelledby="tourT" aria-describedby="tourD">
    <div class="tour-n" id="tourN"></div><h3 id="tourT"></h3><p id="tourD"></p>
    <div class="tour-row"><button type="button" class="btn ghost sm" data-tour="skip">Skip tour</button><span class="spacer"></span>
      <button type="button" class="btn sm" data-tour="back">Back</button><button type="button" class="btn primary sm" data-tour="next">Next</button></div></div>`;
  document.body.appendChild(box);
  tour = { box, steps, i: 0, place: () => placeTour(), keys: (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); endTour(true); }
    else if (e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); tourGo(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); tourGo(-1); }
    else if (!e.target.closest?.(".tour-pop")) e.stopPropagation();   // no page shortcuts while the tour is open
  } };
  box.addEventListener("click", (e) => {
    const b = e.target.closest("[data-tour]");
    if (!b) return;
    if (b.dataset.tour === "skip") endTour(true); else tourGo(b.dataset.tour === "next" ? 1 : -1);
  });
  addEventListener("resize", tour.place);
  document.addEventListener("keydown", tour.keys, true);
  tourGo(0);
}
function tourGo(d) {
  const t = tour;
  t.i += d;
  if (t.i >= t.steps.length) { endTour(true); return toast("That's the tour. Open it again any time from the ? button."); }
  t.i = Math.max(0, t.i);
  const [sel, title, text] = t.steps[t.i];
  $(sel)?.scrollIntoView({ block: "nearest" });
  $("#tourN").textContent = `${t.i + 1} of ${t.steps.length}`;
  $("#tourT").textContent = title;
  $("#tourD").textContent = text;
  $('[data-tour="back"]', t.box).hidden = t.i === 0;
  $('[data-tour="next"]', t.box).textContent = t.i === t.steps.length - 1 ? "Finish" : "Next";
  placeTour();
  $('[data-tour="next"]', t.box).focus();
}
function placeTour() {
  if (!tour) return;
  const el = $(tour.steps[tour.i][0]), hole = $(".tour-hole", tour.box), pop = $(".tour-pop", tour.box);
  if (!shown(el)) return tourGo(1);
  const r = el.getBoundingClientRect(), pad = 4, gap = 12;
  Object.assign(hole.style, { left: r.left - pad + "px", top: r.top - pad + "px", width: r.width + pad * 2 + "px", height: r.height + pad * 2 + "px" });
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let x, y;
  if (r.right + gap + w <= innerWidth - 8) { x = r.right + gap; y = r.top + r.height / 2 - h / 2; }   // beside (sidebar items)
  else { x = r.left + r.width / 2 - w / 2; y = r.bottom + gap + h <= innerHeight - 8 ? r.bottom + gap : r.top - gap - h; }   // below or above (top bar)
  pop.style.left = Math.min(Math.max(8, x), innerWidth - w - 8) + "px";
  pop.style.top = Math.min(Math.max(8, y), innerHeight - h - 8) + "px";
}
function endTour(done) {
  if (!tour) return;
  removeEventListener("resize", tour.place);
  document.removeEventListener("keydown", tour.keys, true);
  tour.box.remove();
  tour = null;
  if (done && state.user) localStorage.setItem("ab_tour_" + state.user.id, "1");
}

// ================= Appearance =================
const ACCENTS = [["teal", "#0d7a8a", "Teal"], ["iris", "#4654e3", "Iris"], ["ocean", "#1d5f9c", "Ocean"], ["ink", "#262a36", "Charcoal"], ["rose", "#b0305c", "Berry"], ["amber", "#a8551f", "Terracotta"], ["forest", "#0f6b55", "Pine"]];
function setThemePref(p) {
  localStorage.setItem("ab_theme", p);
  document.documentElement.dataset.theme = p === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : p;
}
function appearanceCard() {
  const pref = localStorage.getItem("ab_theme") || "system", acc = document.documentElement.dataset.accent, den = document.documentElement.dataset.density;
  const seg = (attr, cur, opts) => `<div class="seg">${opts.map(([k, l]) => `<button type="button" ${attr}="${k}" class="${cur === k ? "on" : ""}">${l}</button>`).join("")}</div>`;
  return `<div class="card">
    <div class="settings-row"><div><h3>Theme</h3><p>Light, dark, or follow your device.</p></div>${seg("data-theme-pref", pref, [["light", "Light"], ["dark", "Dark"], ["system", "System"]])}</div>
    <div class="settings-row"><div><h3>Brand color</h3><p>Used for buttons, links and highlights.</p></div>
      <div class="swatches">${ACCENTS.map(([k, c, l]) => `<button type="button" class="swatch ${acc === k ? "on" : ""}" data-accent-pick="${k}" style="background:${c}" title="${l}" aria-label="${l} accent" aria-pressed="${acc === k}"></button>`).join("")}</div></div>
    <div class="settings-row"><div><h3>Density</h3><p>Compact fits more rows on screen. Appearance is saved on this device.</p></div>${seg("data-density-pick", den, [["comfortable", "Comfortable"], ["compact", "Compact"]])}</div>
  </div>`;
}

// ================= AI agent key =================
const agentKeyForm = (label) => `<form class="inline-form" data-agent-key><input name="key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-ant-…" aria-label="Claude API key" required><button class="btn primary">${label}</button></form>`;
function agentCard(s) {
  let body;
  if (s.agent_key_source === "env") body = `<span class="pill ok">Ready</span><p style="margin-top:8px">Using the server's <code>ANTHROPIC_API_KEY</code> variable (key ending <span class="mono">${esc(s.agent_key_hint)}</span>). Change it where the server is hosted.</p>`;
  else if (s.agent_key_source === "workspace") body = `<span class="pill ok">Ready</span><p style="margin:8px 0 10px">Key ending <span class="mono">${esc(s.agent_key_hint)}</span>, stored encrypted. It is never shown again.</p>
      <div class="inline-form"><button class="btn" type="button" data-agent-replace>Replace key</button><button class="btn danger" type="button" data-agent-remove>Remove key</button></div>
      <div id="agentReplace" hidden style="margin-top:10px">${agentKeyForm("Save new key")}</div>`;
  else body = `<span class="pill warn">Needs a key</span><p style="margin:8px 0 10px">Paste a Claude API key from the <a href="https://platform.claude.com/settings/keys" target="_blank" rel="noopener">Claude Console ↗</a>. It is checked, then stored encrypted.</p>${agentKeyForm("Save key")}`;
  return `<div class="card">
    <div class="settings-row"><div><h3>AI agent</h3><p>The built-in agent uses Claude. Usage is billed to your Anthropic account.</p></div><div>${body}</div></div>
    <div class="settings-row"><div><h3>Model</h3><p>Which Claude model the agent uses.</p></div>
      <div class="inline-form"><select id="agentModel" aria-label="Agent model">${Object.entries(s.agent_models || {}).map(([k, l]) => `<option value="${k}" ${k === s.agent_model ? "selected" : ""}>${esc(l)}</option>`).join("")}
        ${s.agent_models && !s.agent_models[s.agent_model] ? `<option selected value="${esc(s.agent_model)}">${esc(s.agent_model)}</option>` : ""}</select></div></div>
  </div>`;
}

async function saveAgentKey(form) {
  const btn = form.querySelector("button"), label = btn.textContent, key = form.elements.key.value.trim();
  if (!key) return;
  btn.disabled = true; btn.textContent = "Checking…";
  try {
    const r = await api("settings", { method: "POST", body: { anthropic_api_key: key } });
    state.agentConfigured = r.agent_configured;
    toast(r.message || "Key saved");
    show(state.view); refreshNotifs();
  } catch (e) { fail(e); btn.disabled = false; btn.textContent = label; }
}
document.addEventListener("submit", (e) => { const f = e.target.closest("[data-agent-key]"); if (f) { e.preventDefault(); saveAgentKey(f); } });
$("#view-settings").addEventListener("click", async (e) => {
  const el = $("#view-settings");
  const th = e.target.closest("[data-theme-pref]"), ac = e.target.closest("[data-accent-pick]"), de = e.target.closest("[data-density-pick]");
  if (th) { setThemePref(th.dataset.themePref); return renderSettings(el); }
  if (ac) { document.documentElement.dataset.accent = ac.dataset.accentPick; localStorage.setItem("ab_accent", ac.dataset.accentPick); return renderSettings(el); }
  if (de) { document.documentElement.dataset.density = de.dataset.densityPick; localStorage.setItem("ab_density", de.dataset.densityPick); return renderSettings(el); }
  if (e.target.closest("[data-agent-replace]")) { $("#agentReplace").hidden = false; $("#agentReplace input").focus(); return; }
  if (e.target.closest("[data-agent-remove]")) {
    if (!(await confirmDialog("Remove the Claude API key?", "The AI agent stops working until a new key is added. Nothing else is affected.", "Remove key"))) return;
    try { const r = await api("settings", { method: "POST", body: { anthropic_api_key: "" } }); state.agentConfigured = r.agent_configured; toast("Key removed"); renderSettings(el); refreshNotifs(); } catch (err) { fail(err); }
  }
});
$("#view-settings").addEventListener("change", async (e) => {
  if (e.target.id !== "agentModel") return;
  try { await api("settings", { method: "POST", body: { agent_model: e.target.value } }); toast("Agent model updated"); } catch (err) { fail(err); }
});

// ================= Playground extras =================
const recentTools = () => { try { return JSON.parse(localStorage.getItem("ab_recent_tools") || "[]"); } catch { return []; } };
function pushRecent(slug) { localStorage.setItem("ab_recent_tools", JSON.stringify([slug, ...recentTools().filter((x) => x !== slug)].slice(0, 5))); drawRecent(); }
function drawRecent() {
  const el = $("#pgRecent"); if (!el) return;
  const list = recentTools().filter((s) => allTools().some((x) => x.slug === s));
  el.hidden = !list.length;
  el.innerHTML = "Recent" + list.map((s) => `<button type="button" class="chip" data-recent="${s}">${esc(s)}</button>`).join("");
}
function applyPgArgs() {
  if (!state.pgArgs) return;
  for (const [k, v] of Object.entries(state.pgArgs)) { const f = document.getElementById("f_" + k); if (f) f.value = typeof v === "object" ? JSON.stringify(v) : v; }
  state.pgArgs = null;
}
$("#view-playground").addEventListener("click", (e) => {
  const c = e.target.closest("[data-recent]");
  if (c) { $("#pgTool").value = c.dataset.recent; buildForm(); renderPgOut(); }
});

// ================= Live logs =================
let liveTimer = null;
function setLive(on) {
  clearInterval(liveTimer);
  liveTimer = on ? setInterval(async () => { if (state.view !== "logs") return setLive(false); try { await loadLogs(300); drawLogs(); } catch { /* next tick retries */ } }, 4000) : null;
  const b = $("#liveLogs");
  if (b) { b.classList.toggle("on", on); b.innerHTML = on ? '<span class="live-dot"></span>Live' : "Go live"; b.title = on ? "Refreshing every 4 seconds. Click to stop." : "Refresh automatically every 4 seconds"; }
}

// ================= Sign-in page: example activity =================
let tickTimer = null;
function startTicker(apps) {
  const el = $("#ticker");
  if (!el) return;
  clearInterval(tickTimer);
  const color = (name) => apps.find((a) => a.name === name)?.color || "#6b6f80";
  const S = [["GitHub", "GITHUB_CREATE_ISSUE", "user_1042", "412 ms"], ["Slack", "SLACK_SEND_MESSAGE", "user_88", "236 ms"], ["Gmail", "GMAIL_SEND_EMAIL", "user_1042", "598 ms"],
    ["Stripe", "STRIPE_LIST_CUSTOMERS", "user_7", "301 ms"], ["Notion", "NOTION_SEARCH", "user_311", "344 ms"], ["Weather", "WEATHER_GET_CURRENT", "user_88", "129 ms"],
    ["HubSpot", "HUBSPOT_CREATE_CONTACT", "user_7", "Error"], ["Linear", "LINEAR_CREATE_ISSUE", "user_311", "275 ms"], ["Shopify", "SHOPIFY_LIST_ORDERS", "user_56", "388 ms"]];
  let i = 0;
  const add = () => {
    const [app, tool, user, res] = S[i++ % S.length];
    el.insertAdjacentHTML("afterbegin", `<li><i style="background:${esc(color(app))}">${app[0]}</i><span class="tn">${tool}</span><span class="tu">${user}</span><span class="ts ${res === "Error" ? "err" : ""}">${res}</span></li>`);
    while (el.children.length > 5) el.lastElementChild.remove();
  };
  el.innerHTML = "";
  for (let n = 0; n < 5; n++) add();
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) tickTimer = setInterval(add, 2600);
}

const RENDER = { overview: renderOverview, apps: renderApps, agent: renderAgent, users: renderUsers, accounts: renderAccounts, playground: renderPlayground,
  logs: renderLogs, integrate: renderIntegrate, keys: renderKeys, webhooks: renderWebhooks, docs: renderDocs, settings: renderSettings, audit: renderAudit };

// ---------------- auth & boot ----------------
const SESSION_KEY = "ab_session";
const getSession = () => localStorage.getItem(SESSION_KEY) || sessionStorage.getItem(SESSION_KEY) || "";
function clearSession() { localStorage.removeItem(SESSION_KEY); sessionStorage.removeItem(SESSION_KEY); }
function saveSession(token, remember) { clearSession(); (remember ? localStorage : sessionStorage).setItem(SESSION_KEY, token); }

async function authApi(path, opts = {}) {
  try { return await request("/api/auth/" + path, opts, { "x-session": getSession() }); }
  catch (e) {
    // Signed in, but the server no longer knows the session: it expired or was ended elsewhere.
    if (e.status === 401 && state.user && !/^(login|signup)/.test(path)) { sessionEnded(); e.kind = "session"; }
    throw e;
  }
}
function setWorkspaceName(n) {
  state.workspaceName = n || "AgentBridge";
  $$(".ws-name").forEach((el) => (el.textContent = state.workspaceName));
  document.title = state.workspaceName === "AgentBridge" ? "AgentBridge · Tools and integrations for AI agents" : `${state.workspaceName} · AgentBridge`;
}
async function bootstrap() {
  let b;
  try { b = await request("/api/dashboard/bootstrap", {}, { "x-session": getSession() }); }
  catch (e) { if (e.status === 401) return false; throw e; }
  state.key = b.api_key;
  state.user = b.user;
  state.publicUrl = b.public_url || location.origin;
  state.agentConfigured = !!b.agent_configured;
  setWorkspaceName(b.workspace_name);
  return true;
}
async function enterApp() {
  const u = state.user;
  $("#login").hidden = true;
  syncBrandIntro();
  $("#app").hidden = false;
  $("#avatar").textContent = $("#avatarLg").textContent = initials(u);
  $("#meName").textContent = u.name;
  $("#meEmail").textContent = u.email;
  $$(".me-name").forEach((x) => (x.textContent = u.name));
  $$(".me-email").forEach((x) => (x.textContent = u.email));
  $("#meRole").textContent = ROLE_LABEL[u.role] || u.role;
  document.body.dataset.role = u.role;
  // Tools run for the signed-in person by default: their email is their end-user id.
  $("#userId").value = sessionStorage.getItem("ab_actas_" + u.id) || u.email;
  clearInterval(tickTimer);
  syncActAs();
  await loadToolkits();
  await show(location.hash.slice(1) || "overview");
  refreshNotifs();
  if (maybeWelcome()) $("#dlg").addEventListener("close", maybeTour, { once: true });   // the tour follows the welcome
  else maybeTour();
}
$("#userId").addEventListener("change", () => {
  if (!$("#userId").value.trim()) $("#userId").value = state.user.email;
  sessionStorage.setItem("ab_actas_" + state.user.id, $("#userId").value.trim());
});

// ----- account menu (opened by the shared menu handler) -----
$("#actAsMe").addEventListener("click", (e) => { e.preventDefault(); setActingUser(state.user.email); show(state.view); });
$("#changePw").addEventListener("click", (e) => { e.preventDefault(); changePassword(); });
async function logout() {
  try { await authApi("logout", { method: "POST" }); } catch { /* signing out locally anyway */ }
  clearSession();
  sessionStorage.removeItem("ab_chat_" + userId());
  location.hash = "";
  location.reload();
}
$("#logoutBtn").addEventListener("click", logout);

// ----- sign-in page -----
let authStatus = null;
function setAuthTab(tab) {
  $$("#authTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  $("#signinForm").hidden = tab !== "signin";
  $("#signupForm").hidden = tab !== "signup";
  $$(".auth-form .form-error").forEach((x) => (x.hidden = true));
  askSignInCode(false);
  setTimeout(() => (tab === "signin" ? $("#siEmail") : $("#suName")).focus(), 0);
}
async function showAuth() {
  authStatus = await request("/api/auth/status");
  setWorkspaceName(authStatus.workspace_name);
  $("#statApps").textContent = authStatus.apps;
  $("#statTools").textContent = authStatus.tools;
  $("#authVersion").textContent = "v" + authStatus.version;
  $("#heroLead").textContent = `Connect ${authStatus.apps} apps once, from GitHub, Slack and Gmail to Stripe, HubSpot and Shopify. Any agent can then act on them for each of your users, through a REST API, MCP or the built-in AI agent.`;
  const apps = authStatus.app_list, half = Math.ceil(apps.length / 2);
  const row = (list, rev) => `<div class="logo-row ${rev ? "rev" : ""}">${[...list, ...list].map((a) => `<span class="logo-chip"><i style="background:${esc(a.color)}">${esc(a.name[0])}</i>${esc(a.name)}</span>`).join("")}</div>`;
  $("#logoWall").innerHTML = row(apps.slice(0, half)) + row(apps.slice(half), true);
  startTicker(apps);
  $("#codeField").hidden = !authStatus.needs_code;
  const setup = !authStatus.has_members;
  $("#authTabs").hidden = setup;
  $("#suAlt").hidden = setup;
  $("#suTitle").textContent = setup ? "Set up your workspace" : "Create your account";
  $("#suLead").innerHTML = setup ? "Create the owner account. You'll sign in with this email from now on."
    : `Join <b class="ws-name">${esc(state.workspaceName)}</b>.${authStatus.needs_code ? " Use the invite link from your email, or the workspace access code from the owner." : ""}`;
  $("#suBtn").textContent = setup ? "Create owner account" : "Create account";
  $("#app").hidden = true;
  $("#login").hidden = false;
  syncBrandIntro();
  setAuthTab(setup ? "signup" : "signin");
  const note = sessionStorage.getItem("ab_notice");
  sessionStorage.removeItem("ab_notice");
  $("#siNote").textContent = note || "";
  $("#siNote").hidden = !note || setup;
  if (urlParam("invite")) await useInvite(urlParam("invite"));
}
const urlParam = (k) => new URLSearchParams(location.search).get(k);
function dropUrlParam(k) { const u = new URL(location.href); u.searchParams.delete(k); history.replaceState(null, "", u.pathname + u.search + u.hash); }
let invite = null;
async function useInvite(token) {
  try {
    const i = await request("/api/auth/invite/" + encodeURIComponent(token));
    invite = token;
    setAuthTab("signup");
    $("#suEmail").value = i.email;
    $("#suEmail").readOnly = true;
    $("#codeField").hidden = true;
    $("#suTitle").textContent = "Accept your invite";
    $("#suLead").innerHTML = `You're invited to join <b class="ws-name">${esc(i.workspace_name)}</b> as <b>${esc(ROLE_LABEL[i.role] || i.role)}</b>. Choose your name and a password.`;
    $("#suBtn").textContent = "Join workspace";
    setTimeout(() => $("#suName").focus(), 0);
  } catch (e) {
    dropUrlParam("invite");
    setAuthTab("signin");
    $("#siNote").textContent = e.message;
    $("#siNote").hidden = false;
  }
}
$("#forgotLink").addEventListener("click", async (e) => {
  e.preventDefault();
  const v = await dialog(`<h3>Reset your password</h3>
    <p class="muted">Enter your account's email. We'll send a link to choose a new password.</p>
    <label class="field">Email</label><input name="email" type="email" autocomplete="email" value="${esc($("#siEmail").value.trim())}" required>
    <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Send reset link</button></div>`,
    (f) => f.get("email").trim());
  if (!v) return;
  try {
    const r = await request("/api/auth/forgot", { method: "POST", body: { email: v } });
    await dialog(`<h3>${r.email_configured ? "Check your email" : "Email isn't set up"}</h3><p>${esc(r.message)}</p>
      <div class="row"><button class="btn primary" value="ok">OK</button></div>`);
  } catch (err) { fail(err); }
});
async function useResetLink(token) {
  let who;
  try { who = await request("/api/auth/reset/" + encodeURIComponent(token)); }
  catch (e) {
    dropUrlParam("reset");
    await dialog(`<h3>This link can't be used</h3><p>${esc(e.message)}</p><div class="row"><button class="btn primary" value="ok">OK</button></div>`);
    return;
  }
  for (;;) {
    const v = await dialog(`<h3>Choose a new password</h3>
      <p class="muted">For <b>${esc(who.email)}</b>. You'll be signed out on every device, then you can sign in with the new password.</p>
      <label class="field">New password</label><input name="pw" type="password" autocomplete="new-password" minlength="8" required>
      <label class="field">Type it again</label><input name="pw2" type="password" autocomplete="new-password" minlength="8" required>
      <div class="row"><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn primary" value="ok">Save new password</button></div>`,
      (f) => [f.get("pw"), f.get("pw2")]);
    if (!v) return dropUrlParam("reset");
    if (v[0] !== v[1]) { toast("The two passwords don't match. Try again.", true); continue; }
    try {
      await request("/api/auth/reset", { method: "POST", body: { token, password: v[0] } });
      dropUrlParam("reset");
      clearSession();
      setAuthTab("signin");
      $("#siEmail").value = who.email;
      $("#siNote").textContent = "Your password was changed. Sign in with your new password.";
      $("#siNote").hidden = false;
      setTimeout(() => $("#siPw").focus(), 0);
      return;
    } catch (err) {
      if (err.status === 400 && /expired|used/.test(err.message)) { dropUrlParam("reset"); return fail(err); }
      fail(err);
    }
  }
}
$("#authTabs").addEventListener("click", (e) => { const b = e.target.closest("[data-tab]"); if (b) setAuthTab(b.dataset.tab); });
$("#login").addEventListener("click", (e) => {
  const l = e.target.closest("[data-tab-link]");
  if (l) { e.preventDefault(); setAuthTab(l.dataset.tabLink); }
  const t = e.target.closest("[data-toggle-pw]");
  if (t) { const i = $("#" + t.dataset.togglePw); i.type = i.type === "password" ? "text" : "password"; t.textContent = i.type === "password" ? "Show" : "Hide"; i.focus(); }
});
$("#authThemeBtn").addEventListener("click", toggleTheme);
$("#siPw").addEventListener("keyup", (e) => ($("#siCaps").hidden = !e.getModifierState?.("CapsLock")));
$("#suPw").addEventListener("input", (e) => {
  const v = e.target.value;
  let n = 0;
  if (v.length >= 8) n++;
  if (/[a-z]/.test(v) && /[A-Z]/.test(v)) n++;
  if (/\d/.test(v)) n++;
  if (/[^A-Za-z0-9]/.test(v)) n++;
  if (v.length >= 14) n = Math.min(4, n + 1);
  if (v.length < 8) n = Math.min(n, 1);
  $(".pw-meter").dataset.score = v ? Math.max(1, n) : 0;
  $("#pwLabel").textContent = !v ? "Use 8 or more characters with a mix of letters, numbers and symbols."
    : v.length < 8 ? `${8 - v.length} more character${8 - v.length > 1 ? "s" : ""} needed` : ["Weak", "Weak", "Fair", "Good", "Strong"][n] + " password";
});
function busy(btn, on, label) {
  btn.disabled = on;
  if (on) { btn.dataset.label = btn.textContent; btn.innerHTML = `<span class="spin"></span>${esc(label)}`; } else btn.textContent = btn.dataset.label;
}
const showErr = (id, msg) => { $(id).textContent = msg; $(id).hidden = false; };
const EMAIL_OK = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
async function finishAuth(r, remember) {
  saveSession(r.token, remember);
  if (await bootstrap()) return enterApp();
  throw new Error("Signed in, but the dashboard didn't load. Refresh the page.");
}
$("#signinForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), btn = e.target.querySelector("button[type=submit]");
  const email = f.get("email").trim(), password = f.get("password");
  $("#siErr").hidden = true;
  if (!EMAIL_OK.test(email)) return showErr("#siErr", "Enter a valid email address");
  if (!password) return showErr("#siErr", "Enter your password");
  const codeOn = !$("#siCodeField").hidden, code = codeOn ? f.get("code").trim() : "";
  if (codeOn && !code) return showErr("#siErr", "Enter the 6-digit code from your authenticator app");
  busy(btn, true, "Signing in…");
  try {
    const r = await authApi("login", { method: "POST", body: { email, password, remember: f.has("remember"), code } });
    if (r.two_step) askSignInCode(true);   // the password was right: this account also needs a code
    else await finishAuth(r, f.has("remember"));
  }
  catch (err) { showErr("#siErr", err.message); (codeOn ? $("#siCode") : $("#siPw")).select(); }
  busy(btn, false);
  if (!codeOn && !$("#siCodeField").hidden) $("#siCode").focus();
});
function askSignInCode(on) { $("#siCodeField").hidden = !on; if (!on) $("#siCode").value = ""; }
$("#siEmail").addEventListener("input", () => askSignInCode(false));
$("#signupForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), btn = $("#suBtn");
  const body = { name: f.get("name").trim(), email: f.get("email").trim(), password: f.get("password"), remember: f.has("remember") };
  if (invite) body.invite = invite;
  $("#suErr").hidden = true;
  if (!EMAIL_OK.test(body.email)) return showErr("#suErr", "Enter a valid email address");
  if (body.password.length < 8) return showErr("#suErr", "Use a password with at least 8 characters");
  if (authStatus?.needs_code && !invite && !f.get("code")) return showErr("#suErr", "Enter the workspace access code, or use the invite link from your email");
  busy(btn, true, "Creating account…");
  try {
    const r = await authApi("signup", { method: "POST", body, headers: { "x-admin-password": f.get("code") || "" } });
    if (invite) { invite = null; dropUrlParam("invite"); }
    await finishAuth(r, body.remember);
  }
  catch (err) { showErr("#suErr", err.message); }
  busy(btn, false);
});

let bootTimer = null;
async function boot() {
  clearInterval(bootTimer);
  $("#bootFail")?.remove();
  try {
    if (urlParam("reset")) { await showAuth(); return await useResetLink(urlParam("reset")); }
    if (urlParam("invite")) return await showAuth();   // the invitee makes their own account; any session here is kept
    if (getSession() && (await bootstrap())) return await enterApp();
    clearSession();
    await showAuth();
  } catch (e) {
    console.error(e);
    $("#login").hidden = $("#app").hidden = true;
    const box = document.createElement("div");
    box.id = "bootFail"; box.className = "boot-fail";
    box.innerHTML = `<div class="card load-error"><div class="ico">${icon("alert")}</div><h3>We can't reach AgentBridge right now</h3>
      <p>${esc(e instanceof ApiError ? e.message : "Something went wrong while starting up.")} This page will reconnect by itself as soon as the server answers.</p>
      <div class="row"><button type="button" class="btn primary" id="bootRetry">Try again now</button></div></div>`;
    document.body.appendChild(box);
    $("#bootRetry").onclick = boot;
    bootTimer = setInterval(async () => { try { if ((await fetch("/api/auth/status", { cache: "no-store" })).ok) boot(); } catch { /* not yet */ } }, 5000);
  }
}
boot();
