import { apiFetch, escapeHtml, formatTs } from "../api.js";
import { renderBarChart, renderPieChart } from "../charts.js";

export async function renderOverviewPage(container, ctx) {
  container.innerHTML = `<div class="card">Loading Overview Dashboard (DEMO DATA)...</div>`;
  try {
    const data = await apiFetch("/api/overview");
    const k = data.kpis;

    const opColors = { COOL: "#0891b2", DRY: "#2563eb", FAN: "#10b981", AUTO: "#0b1f3b", HEAT: "#f59e0b", "STANDBY/OFF": "#94a3b8" };
    const opSeries = data.operational_status.map((o) => ({
      label: o.label,
      value: o.count,
      color: opColors[o.label] || "#0891b2",
    }));

    container.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-top"><span>Total Registered ACs</span><span class="badge badge-navy">FLEET</span></div>
          <div class="kpi-val" id="kpi-total">${k.total_devices}</div>
          <div class="kpi-foot">Demo R&amp;D + Field Fleet</div>
        </div>
        <div class="kpi-card green">
          <div class="kpi-top"><span>Online Devices</span><span class="badge badge-green">LIVE</span></div>
          <div class="kpi-val" id="kpi-online">${k.online_devices}</div>
          <div class="kpi-foot">${((k.online_devices / (k.total_devices || 1)) * 100).toFixed(1)}% Cloud Connected</div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-top"><span>Offline Devices</span><span class="badge badge-red">OFFLINE</span></div>
          <div class="kpi-val" id="kpi-offline">${k.offline_devices}</div>
          <div class="kpi-foot">Local flash buffer active</div>
        </div>
        <div class="kpi-card cyan">
          <div class="kpi-top"><span>Active Testing Devices</span><span class="badge badge-cyan">R&amp;D</span></div>
          <div class="kpi-val" id="kpi-testing">${k.active_testing}</div>
          <div class="kpi-foot">Ongoing lab &amp; field trials</div>
        </div>
        <div class="kpi-card blue">
          <div class="kpi-top"><span>Testing Locations</span><span class="badge badge-navy">INDIA</span></div>
          <div class="kpi-val" id="kpi-locs">${k.testing_locations}</div>
          <div class="kpi-foot">Labs &amp; regional climate zones</div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-top"><span>Active Alerts</span><span class="badge badge-amber">ATTN</span></div>
          <div class="kpi-val" id="kpi-alerts">${k.active_alerts}</div>
          <div class="kpi-foot"><a href="#alerts" style="color:#0891b2;font-weight:600;text-decoration:none;">View &amp; acknowledge →</a></div>
        </div>
      </div>

      <div class="grid-3">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Device Connectivity</div>
              <div class="card-subtitle">Cloud online vs offline split (DEMO DATA)</div>
            </div>
          </div>
          <div id="ov-pie"></div>
        </div>
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">AC Operational Status</div>
              <div class="card-subtitle">Active modes across online units</div>
            </div>
          </div>
          <div id="ov-op-bar"></div>
        </div>
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Daily Device Activity (7 Days)</div>
              <div class="card-subtitle">Online fleet vs active R&amp;D test units</div>
            </div>
          </div>
          <div id="ov-daily-bar"></div>
        </div>
      </div>

      <div class="grid-21">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Recent Alerts</div>
              <div class="card-subtitle">Latest critical &amp; warning telemetry events</div>
            </div>
            <button class="btn btn-outline btn-sm" id="ov-go-alerts">Manage Alerts</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Alert ID</th><th>Device</th><th>Type</th><th>Severity</th><th>Status</th><th>Time</th></tr></thead>
              <tbody>
                ${data.recent_alerts.map(a => `
                  <tr class="clickable" data-goto="alerts">
                    <td class="mono"><strong>${escapeHtml(a.alert_id)}</strong></td>
                    <td>${escapeHtml(a.device_id)}</td>
                    <td>${escapeHtml(a.alert_type)}</td>
                    <td><span class="badge ${a.severity === "Critical" || a.severity === "High" ? "badge-red" : (a.severity === "Medium" ? "badge-amber" : "badge-slate")}">${escapeHtml(a.severity)}</span></td>
                    <td><span class="badge ${a.status === "Active" ? "badge-red" : (a.status === "Acknowledged" ? "badge-amber" : "badge-green")}">${escapeHtml(a.status)}</span></td>
                    <td style="font-size:11.5px;">${formatTs(a.created_at)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Testing Activity Summary</div>
              <div class="card-subtitle">Managed R&amp;D validation sessions</div>
            </div>
            <button class="btn btn-outline btn-sm" id="ov-go-testing">Open Tests</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:9px;margin-bottom:14px;">
            ${data.testing_summary.map(t => {
              const cls = t.status === "Completed" ? "badge-green" : (t.status === "Failed" ? "badge-red" : (t.status === "In Progress" ? "badge-cyan" : "badge-slate"));
              return `<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">
                <span class="badge ${cls}">${escapeHtml(t.status)}</span>
                <strong style="font-size:16px;color:#0b1f3b;">${t.cnt} sessions</strong>
              </div>`;
            }).join("")}
          </div>
          <div style="background:#f1f5f9;border-radius:8px;padding:10px;font-size:12px;color:#334155;">
            <strong>IoT Data Pipeline (Demo Architecture):</strong>
            <div class="arch-chain" style="margin-top:6px;">
              <span class="arch-node">Amber AC PCB</span><span class="arch-arrow">→</span>
              <span class="arch-node">Anarish Module</span><span class="arch-arrow">→</span>
              <span class="arch-node">Wi-Fi / MQTT</span><span class="arch-arrow">→</span>
              <span class="arch-node">Anarish Cloud</span><span class="arch-arrow">→</span>
              <span class="arch-node">R&amp;D Portal</span>
            </div>
          </div>
        </div>
      </div>

      <div class="grid-12">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Device-Wise Status Overview</div>
              <div class="card-subtitle">Click any unit to inspect Live AC Monitoring</div>
            </div>
            <button class="btn btn-cyan btn-sm" id="ov-go-devices">View All 250 Devices</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Device ID</th><th>Serial</th><th>Model</th><th>Location</th><th>Temp (Set/Room)</th><th>Power</th><th>Status</th></tr></thead>
              <tbody>
                ${data.device_table_preview.map(d => `
                  <tr class="clickable ov-dev-row" data-id="${escapeHtml(d.device_id)}">
                    <td class="mono"><strong>${escapeHtml(d.device_id)}</strong></td>
                    <td class="mono">${escapeHtml(d.serial_number)}</td>
                    <td>${escapeHtml(d.model)}</td>
                    <td>${escapeHtml(d.testing_location)}</td>
                    <td>${d.set_temperature}°C / <strong>${d.room_temperature}°C</strong></td>
                    <td>${Math.round(d.power_watt)} W</td>
                    <td><span class="badge ${d.cloud_status === "connected" ? "badge-green" : "badge-red"}">${escapeHtml(d.device_status)}</span></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Recently Connected Devices</div>
              <div class="card-subtitle">Latest MQTT heartbeats (SIMULATED)</div>
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${data.recent_devices.map(d => `
              <div class="ov-dev-row" data-id="${escapeHtml(d.device_id)}" style="cursor:pointer;display:flex;align-items:center;justify-content:space-between;padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;background:#fbfdff;">
                <div>
                  <div style="font-weight:700;color:#0b1f3b;font-size:13px;">${escapeHtml(d.device_id)} <span style="font-weight:500;color:#64748b;">(${escapeHtml(d.model)})</span></div>
                  <div style="font-size:11.5px;color:#64748b;">${escapeHtml(d.testing_location)} • RSSI ${d.rssi} dBm</div>
                </div>
                <span class="badge badge-green">● ${escapeHtml(d.mode)} ${d.room_temperature}°C</span>
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;

    renderPieChart(container.querySelector("#ov-pie"), data.connectivity_pie, "Total ACs");
    renderBarChart(container.querySelector("#ov-op-bar"), opSeries, { height: 210 });
    renderBarChart(container.querySelector("#ov-daily-bar"), data.daily_activity, {
      height: 210,
      keys: [
        { key: "online", label: "Online", color: "#0891b2" },
        { key: "testing", label: "Active Testing", color: "#0b1f3b" },
      ],
    });

    container.querySelector("#ov-go-alerts").onclick = () => ctx.navigate("alerts");
    container.querySelector("#ov-go-testing").onclick = () => ctx.navigate("testing");
    container.querySelector("#ov-go-devices").onclick = () => ctx.navigate("devices");
    container.querySelectorAll("[data-goto='alerts']").forEach((el) => (el.onclick = () => ctx.navigate("alerts")));
    container.querySelectorAll(".ov-dev-row").forEach((el) => {
      el.onclick = () => ctx.openLiveDevice(el.dataset.id);
    });
  } catch (err) {
    container.innerHTML = `<div class="card">Failed to load overview: ${escapeHtml(err.message)}</div>`;
  }
}
