import { apiFetch, escapeHtml, formatTs, showToast } from "../api.js";
import { renderLineChart, renderStepChart } from "../charts.js";

function statusBadgeClass(st) {
  if (st.startsWith("LIVE")) return "badge-green";
  if (st.startsWith("HISTORICAL")) return "badge-cyan";
  return "badge-slate";
}

function paramCard(p) {
  const unavail = p.status === "UNAVAILABLE";
  return `
    <div class="param-box ${unavail ? "unavailable" : ""}">
      <div class="param-label">${escapeHtml(p.label)}</div>
      <div class="param-val">${escapeHtml(p.value)}</div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
        <span class="badge ${statusBadgeClass(p.status)}">${escapeHtml(p.status)}</span>
      </div>
      ${p.note ? `<div style="font-size:10.5px;color:#64748b;margin-top:4px;">${escapeHtml(p.note)}</div>` : ""}
    </div>
  `;
}

export async function renderLivePage(container, ctx) {
  let selectedId = ctx.selectedDeviceId || "AMBER_AC_001";
  let range = "6h";

  container.innerHTML = `<div class="card">Loading Live AC Telemetry...</div>`;
  const listRes = await apiFetch("/api/devices?page=1&page_size=50");
  const deviceOptions = listRes.devices || [];

  async function loadDevice() {
    const data = await apiFetch(`/api/live/${encodeURIComponent(selectedId)}?range=${encodeURIComponent(range)}`);
    const d = data.device;
    const isOnline = d.cloud_status === "connected";

    container.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="toolbar" style="margin-bottom:0;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <label style="font-weight:700;color:#0b1f3b;">Select AC Unit:</label>
            <select id="live-dev-sel" style="min-width:290px;">
              ${deviceOptions.map(x => `<option value="${escapeHtml(x.device_id)}" ${x.device_id === selectedId ? "selected" : ""}>${escapeHtml(x.device_id)} (${escapeHtml(x.serial_number)}) — ${escapeHtml(x.model)}</option>`).join("")}
            </select>
            <select id="live-range-sel">
              ${[["15m", "Last 15 Min"], ["1h", "Last 1 Hour"], ["6h", "Last 6 Hours"], ["24h", "Last 24 Hours"], ["7d", "Last 7 Days"]].map(([val, lbl]) => `<option value="${val}" ${range === val ? "selected" : ""}>${lbl}</option>`).join("")}
            </select>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="badge ${isOnline ? "badge-green" : "badge-red"}">${isOnline ? "● SIMULATED STREAM LIVE" : "● DEVICE OFFLINE (HISTORICAL)"}</span>
            <button class="btn btn-outline btn-sm" id="live-refresh-btn">Refresh</button>
            <button class="btn btn-cyan btn-sm" id="live-push-btn">Simulate JSON Packet Push</button>
          </div>
        </div>
        <div style="margin-top:10px;font-size:12px;color:#475569;display:flex;gap:16px;flex-wrap:wrap;">
          <span><strong>Serial:</strong> <span class="mono">${escapeHtml(d.serial_number)}</span></span>
          <span><strong>Model:</strong> ${escapeHtml(d.model)} (${escapeHtml(d.capacity)})</span>
          <span><strong>Location:</strong> ${escapeHtml(d.testing_location)}</span>
          <span><strong>Hardware:</strong> ${escapeHtml(d.hardware_version)}</span>
          <span><strong>Last Packet:</strong> ${formatTs(d.last_communication)}</span>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <div class="card-title">Operating Parameters</div>
            <div class="card-subtitle">Each metric explicitly tagged as LIVE (SIMULATED), HISTORICAL, or UNAVAILABLE</div>
          </div>
        </div>
        <div class="param-grid">${data.parameters.operating.map(paramCard).join("")}</div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Electrical Parameters</div>
          </div>
          <div class="param-grid">${data.parameters.electrical.map(paramCard).join("")}</div>
        </div>
        <div class="card">
          <div class="card-header">
            <div class="card-title">IoT Connectivity &amp; Module Health</div>
          </div>
          <div class="param-grid">${data.parameters.connectivity.map(paramCard).join("")}</div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Room Temperature vs Set Temperature (°C)</div>
              <div class="card-subtitle">Real-time simulated thermal tracking</div>
            </div>
          </div>
          <div id="live-temp-chart"></div>
        </div>
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Power (W) &amp; Current Consumption (A)</div>
              <div class="card-subtitle">Inverter load profile</div>
            </div>
          </div>
          <div id="live-pwr-chart"></div>
        </div>
      </div>

      <div class="grid-12">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Compressor ON / OFF History</div>
              <div class="card-subtitle">Binary duty-cycle timeline</div>
            </div>
          </div>
          <div id="live-comp-chart"></div>
        </div>
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Demo IoT JSON Payload (Section 5 Spec)</div>
              <div class="card-subtitle">Demonstration schema — not a finalized Amber protocol</div>
            </div>
          </div>
          <pre class="json-box">${escapeHtml(JSON.stringify(data.sample_json, null, 2))}</pre>
        </div>
      </div>
    `;

    renderLineChart(container.querySelector("#live-temp-chart"), data.series, [
      { key: "room_temperature", label: "Room Temp (°C)", color: "#dc2626", unit: "°C" },
      { key: "set_temperature", label: "Set Temp (°C)", color: "#0891b2", dashed: true, unit: "°C" },
    ]);
    renderLineChart(container.querySelector("#live-pwr-chart"), data.series, [
      { key: "power_watt", label: "Power (W)", color: "#0b1f3b", unit: "W" },
      { key: "current_amp", label: "Current x100 (A)", color: "#f59e0b", unit: "A" },
    ].map((s, idx) => s), { minZero: true });

    // Render pure Power and scaled Current accurately by mapping rows for chart 2
    const pwrSeries = data.series.map(r => ({ ...r, current_scaled: Math.round(r.current_amp * 100) }));
    renderLineChart(container.querySelector("#live-pwr-chart"), pwrSeries, [
      { key: "power_watt", label: "Power (W)", color: "#0b1f3b", unit: " W" },
      { key: "current_scaled", label: "Current (x100 mA / 10)", color: "#f59e0b", unit: "" },
    ], { minZero: true, decimals: 0 });

    renderStepChart(container.querySelector("#live-comp-chart"), data.series, "compressor_status", "Compressor");

    container.querySelector("#live-dev-sel").onchange = (e) => {
      selectedId = e.target.value;
      ctx.selectedDeviceId = selectedId;
      loadDevice();
    };
    container.querySelector("#live-range-sel").onchange = (e) => {
      range = e.target.value;
      loadDevice();
    };
    container.querySelector("#live-refresh-btn").onclick = loadDevice;
    container.querySelector("#live-push-btn").onclick = async () => {
      const payload = {
        ...data.sample_json,
        timestamp: new Date().toISOString().slice(0, 19) + "Z",
        ac_status: {
          ...data.sample_json.ac_status,
          room_temperature: Number((data.sample_json.ac_status.room_temperature + (Math.random() - 0.5) * 0.8).toFixed(1)),
        },
      };
      try {
        await apiFetch("/api/iot/ingest", { method: "POST", body: JSON.stringify(payload) });
        showToast(`Ingested demo JSON packet for ${selectedId}`, "success");
        loadDevice();
      } catch (err) {
        showToast(err.message, "error");
      }
    };
  }

  // Subscribe to SSE live updates while on this page
  ctx.onLiveTick = (batch) => {
    if (!document.body.contains(container) || !container.querySelector("#live-temp-chart")) return;
    const hit = (batch.updates || []).find((u) => u.device_id === selectedId);
    if (hit) loadDevice();
  };

  await loadDevice();
}
