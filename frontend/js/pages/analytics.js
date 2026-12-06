import { apiFetch, downloadFile, escapeHtml, showToast } from "../api.js";
import { renderBarChart, renderLineChart, renderStepChart } from "../charts.js";

export async function renderAnalyticsPage(container) {
  const state = {
    device_id: "AMBER_AC_001",
    compare_device_id: "AMBER_AC_002",
    model: "",
    location: "",
    start_date: "",
    end_date: "",
    view: "hourly",
  };

  container.innerHTML = `<div class="card">Loading Historical Data &amp; Analytics...</div>`;
  const initData = await apiFetch(`/api/analytics?device_id=${state.device_id}&compare_device_id=${state.compare_device_id}&view=${state.view}`);

  container.innerHTML = `
    <div class="card" style="margin-bottom:16px;">
      <div class="card-header">
        <div>
          <div class="card-title">Historical Data &amp; Multi-Unit Analytics (DEMO DATA)</div>
          <div class="card-subtitle">8 interactive engineering charts with side-by-side AC comparison &amp; bulk export</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-outline btn-sm" id="an-csv">Export CSV</button>
          <button class="btn btn-cyan btn-sm" id="an-xlsx">Export Excel</button>
        </div>
      </div>

      <div class="toolbar" style="margin-bottom:0;">
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">Primary AC Device</label>
          <select id="an-dev">
            ${initData.devices_options.map(d => `<option value="${escapeHtml(d.device_id)}" ${d.device_id === state.device_id ? "selected" : ""}>${escapeHtml(d.device_id)} (${escapeHtml(d.model)})</option>`).join("")}
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">Compare With (Optional)</label>
          <select id="an-cmp">
            <option value="">— No Comparison —</option>
            ${initData.devices_options.map(d => `<option value="${escapeHtml(d.device_id)}" ${d.device_id === state.compare_device_id ? "selected" : ""}>${escapeHtml(d.device_id)} (${escapeHtml(d.model)})</option>`).join("")}
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">AC Model Filter</label>
          <select id="an-model">
            <option value="">All Models</option>
            ${initData.models.map(m => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("")}
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">Location Filter</label>
          <select id="an-loc">
            <option value="">All Locations</option>
            ${initData.locations.map(l => `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`).join("")}
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">Start Date</label>
          <input class="input" type="date" id="an-start" />
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">End Date</label>
          <input class="input" type="date" id="an-end" />
        </div>
        <div>
          <label style="font-size:11px;font-weight:700;display:block;color:#64748b;">Granularity</label>
          <select id="an-view">
            <option value="hourly">Hourly</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card"><div class="card-header"><div class="card-title">1. Room Temperature vs Time</div></div><div id="g-room"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">2. Set Temperature vs Time</div></div><div id="g-set"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">3. Power Consumption vs Time (W)</div></div><div id="g-pwr"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">4. Current vs Time (A)</div></div><div id="g-curr"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">5. Compressor Operating Cycles</div></div><div id="g-comp"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">6. AC ON / OFF Duration</div></div><div id="g-onoff"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">7. Fan Speed Changes</div></div><div id="g-fan"></div></div>
      <div class="card"><div class="card-header"><div class="card-title">8. Wi-Fi Connectivity History</div></div><div id="g-wifi"></div></div>
    </div>
  `;

  function buildQuery() {
    return new URLSearchParams({
      device_id: state.device_id,
      compare_device_id: state.compare_device_id,
      model: state.model,
      location: state.location,
      start_date: state.start_date,
      end_date: state.end_date,
      view: state.view,
    }).toString();
  }

  function mergeComparison(primary, comp, field) {
    return primary.map((r, i) => ({
      ...r,
      cmp_val: comp[i] ? comp[i][field] : r[field],
    }));
  }

  async function refreshCharts() {
    const res = await apiFetch(`/api/analytics?${buildQuery()}`);
    const s = res.series || [];
    const cmp = res.compare_series || [];
    const hasCmp = cmp.length > 0 && state.compare_device_id;

    // 1. Room Temp vs Time
    const roomRows = hasCmp ? mergeComparison(s, cmp, "room_temperature") : s;
    const roomDefs = [{ key: "room_temperature", label: `${res.device_id} Room °C`, color: "#dc2626", unit: "°C" }];
    if (hasCmp) roomDefs.push({ key: "cmp_val", label: `${res.compare_device_id} Room °C`, color: "#0891b2", dashed: true, unit: "°C" });
    renderLineChart(container.querySelector("#g-room"), roomRows, roomDefs);

    // 2. Set Temp vs Time
    renderLineChart(container.querySelector("#g-set"), s, [
      { key: "set_temperature", label: "Set Temp (°C)", color: "#0b1f3b", unit: "°C" },
    ]);

    // 3. Power vs Time
    const pwrRows = hasCmp ? mergeComparison(s, cmp, "power_watt") : s;
    const pwrDefs = [{ key: "power_watt", label: `${res.device_id} Power (W)`, color: "#0b1f3b", unit: "W" }];
    if (hasCmp) pwrDefs.push({ key: "cmp_val", label: `${res.compare_device_id} Power (W)`, color: "#10b981", dashed: true, unit: "W" });
    renderLineChart(container.querySelector("#g-pwr"), pwrRows, pwrDefs, { minZero: true, decimals: 0 });

    // 4. Current vs Time
    renderLineChart(container.querySelector("#g-curr"), s, [
      { key: "current_amp", label: "Current (A)", color: "#f59e0b", unit: "A" },
    ], { minZero: true, decimals: 2 });

    // 5. Compressor Operating Cycles
    if (state.view === "hourly") {
      renderStepChart(container.querySelector("#g-comp"), s, "compressor_status", "Compressor");
    } else {
      renderBarChart(container.querySelector("#g-comp"), s.map(r => ({ label: r.ts, value: r.compressor_duty_pct ?? 65, color: "#0891b2" })), { label: "Duty %", height: 180 });
    }

    // 6. AC ON/OFF Duration
    if (state.view === "hourly") {
      renderStepChart(container.querySelector("#g-onoff"), s, "power", "AC Power", "#0b1f3b", "#e2e8f0");
    } else {
      renderBarChart(container.querySelector("#g-onoff"), s.map(r => ({ label: r.ts, value: r.ac_on_hours ?? 18, color: "#0b1f3b" })), { label: "ON Hours", height: 180 });
    }

    // 7. Fan Speed Changes
    const fanMap = { LOW: 1, MEDIUM: 2, HIGH: 3, AUTO: 2 };
    const fanRows = s.map(r => ({ ...r, fan_num: r.fan_level ?? fanMap[r.fan_speed] ?? 2 }));
    renderLineChart(container.querySelector("#g-fan"), fanRows, [
      { key: "fan_num", label: "Fan Level (1=Low, 2=Med/Auto, 3=High)", color: "#2563eb" },
    ], { minZero: true, decimals: 1 });

    // 8. Wi-Fi Connectivity History
    if (state.view === "hourly") {
      renderStepChart(container.querySelector("#g-wifi"), s, "wifi_status", "Wi-Fi Connected", "#0891b2", "#ef4444");
    } else {
      renderBarChart(container.querySelector("#g-wifi"), s.map(r => ({ label: r.ts, value: r.wifi_uptime_pct ?? 95, color: "#10b981" })), { label: "Wi-Fi Uptime %", height: 180 });
    }
  }

  container.querySelector("#an-dev").onchange = (e) => { state.device_id = e.target.value; refreshCharts(); };
  container.querySelector("#an-cmp").onchange = (e) => { state.compare_device_id = e.target.value; refreshCharts(); };
  container.querySelector("#an-model").onchange = (e) => { state.model = e.target.value; state.device_id = ""; refreshCharts(); };
  container.querySelector("#an-loc").onchange = (e) => { state.location = e.target.value; state.device_id = ""; refreshCharts(); };
  container.querySelector("#an-start").onchange = (e) => { state.start_date = e.target.value; refreshCharts(); };
  container.querySelector("#an-end").onchange = (e) => { state.end_date = e.target.value; refreshCharts(); };
  container.querySelector("#an-view").onchange = (e) => { state.view = e.target.value; refreshCharts(); };

  container.querySelector("#an-csv").onclick = () =>
    downloadFile(`/api/analytics/export?${buildQuery()}&format=csv`, "amber_analytics.csv").catch(e => showToast(e.message, "error"));
  container.querySelector("#an-xlsx").onclick = () =>
    downloadFile(`/api/analytics/export?${buildQuery()}&format=xlsx`, "amber_analytics.xlsx").catch(e => showToast(e.message, "error"));

  await refreshCharts();
}
