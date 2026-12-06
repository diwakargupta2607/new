import { apiFetch, escapeHtml, formatTs, showToast } from "../api.js";

const CATEGORIES = [
  "Device Offline",
  "Wi-Fi Disconnected",
  "Cloud Connection Failure",
  "Abnormal Temperature",
  "High Power Consumption",
  "AC Communication Failure",
  "IoT Module Failure",
  "Firmware Update Failure",
];

function sevBadge(sev) {
  if (sev === "Critical") return "badge-red";
  if (sev === "High") return "badge-amber";
  if (sev === "Medium") return "badge-cyan";
  return "badge-slate";
}

export async function renderAlertsPage(container, ctx) {
  const canEdit = ctx.user.role !== "Viewer";
  const state = { severity: "", status: "", alert_type: "", device_id: "" };

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Alerts &amp; Fault Notifications (DEMO DATA)</div>
          <div class="card-subtitle">Monitor, filter, acknowledge, and resolve R&amp;D field trial anomalies</div>
        </div>
      </div>

      <div class="toolbar">
        <input class="input" id="al-dev" placeholder="Filter by Device ID or Serial..." style="min-width:210px;" />
        <select id="al-sev">
          <option value="">All Severities</option>
          <option>Critical</option><option>High</option><option>Medium</option><option>Low</option>
        </select>
        <select id="al-cat">
          <option value="">All Categories</option>
          ${CATEGORIES.map(c => `<option>${c}</option>`).join("")}
        </select>
        <select id="al-st">
          <option value="">All History (Active + Resolved)</option>
          <option value="Active">Active Only</option>
          <option value="Acknowledged">Acknowledged</option>
          <option value="Resolved">Resolved History</option>
        </select>
      </div>

      <div id="al-table-wrap">Loading alerts...</div>
    </div>
  `;

  async function loadAlerts() {
    const p = new URLSearchParams(state);
    const res = await apiFetch(`/api/alerts?${p.toString()}`);
    const rows = res.alerts || [];
    const wrap = container.querySelector("#al-table-wrap");

    wrap.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Alert ID</th><th>Device ID</th><th>Serial Number</th><th>Alert Type</th>
              <th>Severity</th><th>Description</th><th>Date &amp; Time</th><th>Status</th>${canEdit ? "<th>Actions</th>" : ""}
            </tr>
          </thead>
          <tbody>
            ${rows.map(a => `
              <tr>
                <td class="mono"><strong>${escapeHtml(a.alert_id)}</strong></td>
                <td><a href="#" class="al-jump mono" data-id="${escapeHtml(a.device_id)}" style="color:#0891b2;font-weight:700;text-decoration:none;">${escapeHtml(a.device_id)}</a></td>
                <td class="mono" style="font-size:11.5px;">${escapeHtml(a.serial_number)}</td>
                <td><strong>${escapeHtml(a.alert_type)}</strong></td>
                <td><span class="badge ${sevBadge(a.severity)}">${escapeHtml(a.severity)}</span></td>
                <td style="max-width:195px;font-size:11.8px;">
                  <div>${escapeHtml(a.description)}</div>
                  ${a.resolution_note ? `<div style="font-size:10.5px;color:#059669;margin-top:2px;">Note: ${escapeHtml(a.resolution_note)}</div>` : ""}
                </td>
                <td style="font-size:11px;white-space:nowrap;">${formatTs(a.created_at).slice(0, 16)} UTC</td>
                <td><span class="badge ${a.status === "Active" ? "badge-red" : (a.status === "Acknowledged" ? "badge-amber" : "badge-green")}">${escapeHtml(a.status)}</span></td>
                ${canEdit ? `
                  <td style="white-space:nowrap;">
                    ${a.status === "Active" ? `<button class="btn btn-outline btn-sm al-ack" data-id="${a.alert_id}" style="padding:4px 7px;font-size:11px;">Ack</button>` : ""}
                    ${a.status !== "Resolved" ? `<button class="btn btn-success btn-sm al-res" data-id="${a.alert_id}" style="padding:4px 7px;font-size:11px;">Resolve</button>` : `<span style="font-size:11px;color:#64748b;">Closed</span>`}
                  </td>
                ` : ""}
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;

    wrap.querySelectorAll(".al-jump").forEach((el) => {
      el.onclick = (e) => { e.preventDefault(); ctx.openLiveDevice(el.dataset.id); };
    });
    wrap.querySelectorAll(".al-ack").forEach((btn) => {
      btn.onclick = async () => {
        await apiFetch(`/api/alerts/${btn.dataset.id}/acknowledge`, { method: "POST" });
        showToast(`Acknowledged ${btn.dataset.id}`, "success");
        ctx.refreshAlertCount();
        loadAlerts();
      };
    });
    wrap.querySelectorAll(".al-res").forEach((btn) => {
      btn.onclick = () => {
        ctx.openModal(`Resolve Alert ${btn.dataset.id}`, `
          <form id="res-form">
            <div class="form-group">
              <label>Root-Cause / Resolution Note</label>
              <textarea name="resolution_note" rows="3" required>Verified field unit status and cleared protection fault.</textarea>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;">
              <button type="button" class="btn btn-outline" id="r-cancel">Cancel</button>
              <button type="submit" class="btn btn-success">Mark Resolved</button>
            </div>
          </form>
        `, (m) => {
          m.querySelector("#r-cancel").onclick = ctx.closeModal;
          m.querySelector("#res-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(e.target).entries());
            await apiFetch(`/api/alerts/${btn.dataset.id}/resolve`, { method: "POST", body: JSON.stringify(fd) });
            showToast(`Resolved ${btn.dataset.id}`, "success");
            ctx.closeModal();
            ctx.refreshAlertCount();
            loadAlerts();
          };
        });
      };
    });
  }

  container.querySelector("#al-dev").oninput = (e) => { state.device_id = e.target.value; loadAlerts(); };
  container.querySelector("#al-sev").onchange = (e) => { state.severity = e.target.value; loadAlerts(); };
  container.querySelector("#al-cat").onchange = (e) => { state.alert_type = e.target.value; loadAlerts(); };
  container.querySelector("#al-st").onchange = (e) => { state.status = e.target.value; loadAlerts(); };

  await loadAlerts();
}
