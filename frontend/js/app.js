import { apiFetch, connectTelemetryStream, escapeHtml, getToken, setToken, showToast } from "./api.js";
import { Icons } from "./icons.js";
import { renderLoginScreen, renderUsersPage } from "./pages/login.js";
import { renderOverviewPage } from "./pages/overview.js";
import { renderDevicesPage } from "./pages/devices.js";
import { renderLivePage } from "./pages/live.js";
import { renderAnalyticsPage } from "./pages/analytics.js";
import { renderTestingPage } from "./pages/testing.js";
import { renderAlertsPage } from "./pages/alerts.js";
import { renderReportsPage } from "./pages/reports.js";
import { renderConfigPage } from "./pages/config.js";

const PAGES = [
  { id: "overview", label: "Overview Dashboard", sub: "Fleet KPIs, connectivity & daily activity", icon: "dashboard", section: "MONITORING" },
  { id: "devices", label: "Device Management", sub: "250 AC unit registry, bulk onboarding & export", icon: "devices", section: "MONITORING" },
  { id: "live", label: "Live AC Monitoring", sub: "Real-time operating, electrical & RSSI parameters", icon: "live", section: "MONITORING" },
  { id: "analytics", label: "Historical Analytics", sub: "8 historical trend graphs & multi-unit comparison", icon: "analytics", section: "ANALYSIS" },
  { id: "testing", label: "Field Testing", sub: "Manage R&D sessions, observations & documents", icon: "testing", section: "ANALYSIS" },
  { id: "alerts", label: "Alerts & Faults", sub: "Acknowledge, resolve & inspect alert history", icon: "alerts", section: "OPERATIONS" },
  { id: "reports", label: "Reports & Exports", sub: "8 performance & comparison reports (PDF/XLSX/CSV)", icon: "reports", section: "OPERATIONS" },
  { id: "config", label: "Device Config & OTA", sub: "Communication settings, firmware OTA & audit logs", icon: "config", section: "ADMINISTRATION" },
  { id: "users", label: "User & Role Access", sub: "Admin, R&D Engineer & Viewer RBAC directory", icon: "users", section: "ADMINISTRATION" },
];

const ctx = {
  user: null,
  activePage: "overview",
  selectedDeviceId: "AMBER_AC_001",
  streamStatus: "connecting",
  eventSource: null,
  onLiveTick: null,
  navigate(pageId) {
    ctx.activePage = pageId;
    window.location.hash = pageId;
    renderCurrentPage();
  },
  openLiveDevice(deviceId) {
    ctx.selectedDeviceId = deviceId;
    ctx.navigate("live");
  },
  openModal(title, bodyHtml, onMount) {
    const root = document.getElementById("modal-root");
    root.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <h3 style="font-size:16px;font-weight:800;color:#0b1f3b;">${escapeHtml(title)}</h3>
            <button class="btn btn-outline btn-sm" id="modal-close-x">✕</button>
          </div>
          <div id="modal-body">${bodyHtml}</div>
        </div>
      </div>
    `;
    root.querySelector("#modal-close-x").onclick = ctx.closeModal;
    if (onMount) onMount(root.querySelector(".modal"));
  },
  closeModal() {
    document.getElementById("modal-root").innerHTML = "";
  },
  async refreshAlertCount() {
    try {
      const res = await apiFetch("/api/alerts?status=Active");
      const badge = document.getElementById("nav-alert-badge");
      if (badge) {
        const c = (res.alerts || []).length;
        badge.textContent = c;
        badge.style.display = c > 0 ? "inline-block" : "none";
      }
    } catch {
      // ignore
    }
  },
};

function renderShell() {
  const root = document.getElementById("app");
  let lastSection = "";
  const navHtml = PAGES.map((p) => {
    const secHeader = p.section !== lastSection ? `<div class="nav-section-label">${p.section}</div>` : "";
    lastSection = p.section;
    const badge = p.id === "alerts" ? `<span class="nav-badge" id="nav-alert-badge">6</span>` : "";
    return `${secHeader}<button class="nav-item ${ctx.activePage === p.id ? "active" : ""}" data-page="${p.id}">${Icons[p.icon]()}<span>${p.label}</span>${badge}</button>`;
  }).join("");

  const initials = (ctx.user.name || "U").replace(/\(.*?\)/g, "").trim().split(/\s+/).filter(Boolean).slice(0, 2).map(s => s[0]).join("").toUpperCase() || "U";

  root.innerHTML = `
    <div class="shell">
      <aside class="sidebar" id="sidebar">
        <div class="sidebar-brand">
          <div class="brand-row">
            <div class="brand-mark">AI</div>
            <div>
              <div class="brand-title">Anarish IoT</div>
              <div class="brand-sub">Industrial Cloud</div>
            </div>
          </div>
          <div class="client-chip">
            <div><span style="display:block;font-size:9.5px;color:#94a3b8;">CLIENT PROJECT</span><strong>Amber Group</strong></div>
            <span>AC R&amp;D</span>
          </div>
        </div>
        <nav class="sidebar-nav">${navHtml}</nav>
        <div class="sidebar-footer">
          <div class="user-mini">
            <div class="avatar">${escapeHtml(initials)}</div>
            <div class="user-meta">
              <div class="uname">${escapeHtml(ctx.user.name)}</div>
              <div class="urole">${escapeHtml(ctx.user.role)}</div>
            </div>
            <button class="btn btn-outline btn-sm" id="logout-btn" title="Sign Out" style="padding:5px 7px;background:rgba(255,255,255,0.08);border-color:rgba(255,255,255,0.2);color:#fff;">
              ${Icons.logout()}
            </button>
          </div>
        </div>
      </aside>

      <div class="main-col">
        <header class="topbar">
          <div class="topbar-left">
            <button class="menu-btn" id="menu-toggle">${Icons.menu()}</button>
            <div>
              <div class="page-heading" id="top-title">Overview Dashboard</div>
              <div class="page-sub" id="top-sub">Amber Group AC R&amp;D Telemetry</div>
            </div>
          </div>
          <div class="topbar-right">
            <span class="demo-pill">DEMO DATA • SIMULATED TELEMETRY</span>
            <span class="badge badge-green" id="stream-pill"><span class="live-dot"></span> Stream Connected</span>
            <button class="btn btn-outline btn-sm" id="arch-btn">${Icons.cpu()} System Architecture</button>
          </div>
        </header>
        <main class="content" id="page-content"></main>
      </div>
    </div>
  `;

  root.querySelectorAll(".nav-item").forEach((b) => {
    b.onclick = () => {
      document.getElementById("sidebar").classList.remove("open");
      ctx.navigate(b.dataset.page);
    };
  });
  root.querySelector("#menu-toggle").onclick = () => {
    document.getElementById("sidebar").classList.toggle("open");
  };
  root.querySelector("#logout-btn").onclick = async () => {
    try { await apiFetch("/api/auth/logout", { method: "POST" }); } catch {}
    if (ctx.eventSource) ctx.eventSource.close();
    setToken("", false);
    ctx.user = null;
    bootstrap();
  };
  root.querySelector("#arch-btn").onclick = () => {
    ctx.openModal("IoT System Architecture & JSON Contract", `
      <p style="font-size:12.5px;color:#475569;margin-bottom:10px;">
        <strong>Amber Group AC R&amp;D End-to-End Pipeline:</strong> Demonstration architecture connecting prototype and field ACs to Amber R&amp;D engineers.
      </p>
      <div class="arch-chain" style="margin-bottom:14px;">
        <span class="arch-node">Amber AC Main Controller PCB</span><span class="arch-arrow">→</span>
        <span class="arch-node">Anarish IoT Module</span><span class="arch-arrow">→</span>
        <span class="arch-node">UART / RS485 / GPIO</span><span class="arch-arrow">→</span>
        <span class="arch-node">Wi-Fi Connectivity</span><span class="arch-arrow">→</span>
        <span class="arch-node">MQTT / HTTPS</span><span class="arch-arrow">→</span>
        <span class="arch-node">Anarish IoT Cloud</span><span class="arch-arrow">→</span>
        <span class="arch-node">Cloud Database</span><span class="arch-arrow">→</span>
        <span class="arch-node">Web Dashboard</span><span class="arch-arrow">→</span>
        <span class="arch-node">Amber R&amp;D Engineers</span>
      </div>
      <div style="font-size:12px;font-weight:700;color:#0b1f3b;margin-bottom:6px;">Sample IoT JSON Structure (Demo Only — Not Finalized Amber Protocol)</div>
      <pre class="json-box">{
  "device_id": "AMBER_AC_001",
  "serial_number": "AMBER20260001",
  "model": "AC_1.5_TON",
  "timestamp": "2026-12-06T10:30:00Z",
  "connectivity": { "wifi_status": "connected", "rssi": -55, "cloud_status": "connected" },
  "ac_status": { "power": "ON", "mode": "COOL", "set_temperature": 24, "room_temperature": 28, "fan_speed": "HIGH", "compressor_status": "ON" },
  "electrical_parameters": { "voltage": 230, "current": 5.2, "power": 1100, "energy": 2.5 }
}</pre>
    `);
  };

  ctx.refreshAlertCount();
}

async function renderCurrentPage() {
  const pageDef = PAGES.find((p) => p.id === ctx.activePage) || PAGES[0];
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.page === pageDef.id);
  });
  const tEl = document.getElementById("top-title");
  const sEl = document.getElementById("top-sub");
  if (tEl) tEl.textContent = pageDef.label;
  if (sEl) sEl.textContent = pageDef.sub;

  ctx.onLiveTick = null;
  const content = document.getElementById("page-content");
  if (!content) return;

  switch (pageDef.id) {
    case "overview": await renderOverviewPage(content, ctx); break;
    case "devices": await renderDevicesPage(content, ctx); break;
    case "live": await renderLivePage(content, ctx); break;
    case "analytics": await renderAnalyticsPage(content, ctx); break;
    case "testing": await renderTestingPage(content, ctx); break;
    case "alerts": await renderAlertsPage(content, ctx); break;
    case "reports": await renderReportsPage(content, ctx); break;
    case "config": await renderConfigPage(content, ctx); break;
    case "users": await renderUsersPage(content, ctx); break;
    default: await renderOverviewPage(content, ctx);
  }
}

function startStream() {
  if (ctx.eventSource) ctx.eventSource.close();
  ctx.eventSource = connectTelemetryStream(
    (batch) => {
      if (ctx.onLiveTick) ctx.onLiveTick(batch);
    },
    (st) => {
      const pill = document.getElementById("stream-pill");
      if (!pill) return;
      if (st === "connected") {
        pill.className = "badge badge-green";
        pill.innerHTML = `<span class="live-dot"></span> Stream Connected`;
      } else {
        pill.className = "badge badge-amber";
        pill.textContent = "Reconnecting Stream...";
      }
    }
  );
}

async function bootstrap() {
  const app = document.getElementById("app");
  const hash = (window.location.hash || "").replace("#", "");
  if (PAGES.some((p) => p.id === hash)) ctx.activePage = hash;

  if (getToken()) {
    try {
      const me = await apiFetch("/api/auth/me");
      ctx.user = me.user;
      renderShell();
      startStream();
      await renderCurrentPage();
      return;
    } catch {
      setToken("", false);
    }
  }

  renderLoginScreen(app, async (user) => {
    ctx.user = user;
    renderShell();
    startStream();
    await renderCurrentPage();
  });
}

window.addEventListener("anarish:unauthorized", () => {
  if (ctx.eventSource) ctx.eventSource.close();
  ctx.user = null;
  bootstrap();
});

window.addEventListener("hashchange", () => {
  const hash = (window.location.hash || "").replace("#", "");
  if (ctx.user && PAGES.some((p) => p.id === hash) && hash !== ctx.activePage) {
    ctx.activePage = hash;
    renderCurrentPage();
  }
});

window.__ANARISH_APP_BOOTED = true;
bootstrap();
