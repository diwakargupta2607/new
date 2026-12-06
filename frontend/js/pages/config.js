import { apiFetch, escapeHtml, formatTs, showToast } from "../api.js";

export async function renderConfigPage(container, ctx) {
  const canEdit = ctx.user.role !== "Viewer";
  let selectedId = ctx.selectedDeviceId || "AMBER_AC_001";

  const devList = await apiFetch("/api/devices?page=1&page_size=50");
  const options = devList.devices || [];

  async function loadConfig() {
    const res = await apiFetch(`/api/config/${encodeURIComponent(selectedId)}`);
    const d = res.device;

    container.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="toolbar" style="margin-bottom:0;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <label style="font-weight:700;color:#0b1f3b;">Target Device:</label>
            <select id="cfg-dev-sel" style="min-width:290px;">
              ${options.map(x => `<option value="${escapeHtml(x.device_id)}" ${x.device_id === selectedId ? "selected" : ""}>${escapeHtml(x.device_id)} (${escapeHtml(x.serial_number)}) — ${escapeHtml(x.model)}</option>`).join("")}
            </select>
          </div>
          <span class="badge ${d.cloud_status === "connected" ? "badge-green" : "badge-red"}">Cloud: ${escapeHtml(d.cloud_status.toUpperCase())}</span>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Device Identification &amp; Registration</div>
              <div class="card-subtitle">Hardware, module, Wi-Fi &amp; MQTT provisioning status</div>
            </div>
          </div>
          <div class="table-wrap">
            <table>
              <tbody>
                <tr><td><strong>Device ID</strong></td><td class="mono">${escapeHtml(d.device_id)}</td></tr>
                <tr><td><strong>Serial Number</strong></td><td class="mono">${escapeHtml(d.serial_number)}</td></tr>
                <tr><td><strong>IoT Module ID</strong></td><td class="mono">${escapeHtml(d.iot_module_id)}</td></tr>
                <tr><td><strong>Hardware Version</strong></td><td class="mono">${escapeHtml(d.hardware_version)}</td></tr>
                <tr><td><strong>Firmware Version</strong></td><td class="mono"><strong>${escapeHtml(d.firmware_version)}</strong></td></tr>
                <tr><td><strong>Wi-Fi Configuration</strong></td><td><span class="badge ${d.wifi_status === "connected" ? "badge-green" : "badge-red"}">${escapeHtml(d.wifi_status)}</span> (${escapeHtml(d.wifi_ssid)})</td></tr>
                <tr><td><strong>MQTT Status</strong></td><td><span class="badge ${d.mqtt_status === "Connected" ? "badge-green" : "badge-red"}">${escapeHtml(d.mqtt_status)}</span> (TLS 1.2 Port 8883)</td></tr>
                <tr><td><strong>Registered On</strong></td><td>${formatTs(d.created_at)}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Communication Settings &amp; OTA Update</div>
              <div class="card-subtitle">${canEdit ? "All parameter changes are logged with User ID, Date & Time" : "Read-only view (Admin or R&D Engineer required to edit)"}</div>
            </div>
          </div>
          <form id="cfg-form">
            <div class="grid-2" style="margin-bottom:0;">
              <div class="form-group">
                <label>Configured Wi-Fi SSID</label>
                <input class="input" name="wifi_ssid" value="${escapeHtml(d.wifi_ssid)}" ${!canEdit ? "disabled" : ""} />
              </div>
              <div class="form-group">
                <label>Data Transmission Interval (sec)</label>
                <select name="transmission_interval_sec" ${!canEdit ? "disabled" : ""}>
                  ${[2, 5, 10, 30, 60, 300].map(sec => `<option value="${sec}" ${Number(d.transmission_interval_sec) === sec ? "selected" : ""}>${sec} seconds</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label>MQTT Broker Mode</label>
                <select name="mqtt_status" ${!canEdit ? "disabled" : ""}>
                  ${["Connected", "Paused", "Diagnostics"].map(m => `<option ${d.mqtt_status === m ? "selected" : ""}>${m}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label>Hardware Revision</label>
                <input class="input" name="hardware_version" value="${escapeHtml(d.hardware_version)}" ${!canEdit ? "disabled" : ""} />
              </div>
            </div>
            <div class="form-group">
              <label>Assigned Testing Location</label>
              <input class="input" name="testing_location" value="${escapeHtml(d.testing_location)}" ${!canEdit ? "disabled" : ""} />
            </div>
            ${canEdit ? `<button type="submit" class="btn btn-primary">Save Configuration</button>` : ""}
          </form>

          <div style="margin-top:18px;padding-top:14px;border-top:1px solid #e2e8f0;">
            <div style="font-weight:700;color:#0b1f3b;margin-bottom:8px;">OTA Firmware Management</div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              <select id="ota-ver" ${!canEdit ? "disabled" : ""}>
                ${res.available_firmware.map(v => `<option value="${escapeHtml(v)}" ${d.firmware_version === v ? "selected" : ""}>${escapeHtml(v)}</option>`).join("")}
              </select>
              ${canEdit ? `<button class="btn btn-cyan btn-sm" id="ota-push-btn">Trigger OTA Update</button>` : ""}
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Configuration Change History (Audit Log)</div>
            <div class="card-subtitle">Every modification recorded with User ID, Email, Date &amp; Time</div>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Date &amp; Time</th><th>User ID</th><th>User Email</th><th>Parameter</th><th>Old Value</th><th>New Value</th></tr></thead>
            <tbody>
              ${res.history.length ? res.history.map(h => `
                <tr>
                  <td style="font-size:11.5px;">${formatTs(h.changed_at)}</td>
                  <td class="mono">${h.user_id ?? "—"}</td>
                  <td class="mono">${escapeHtml(h.user_email)}</td>
                  <td><strong>${escapeHtml(h.parameter_name)}</strong></td>
                  <td class="mono">${escapeHtml(h.old_value)}</td>
                  <td class="mono" style="color:#059669;font-weight:700;">${escapeHtml(h.new_value)}</td>
                </tr>
              `).join("") : `<tr><td colspan="6" style="text-align:center;color:#94a3b8;">No configuration changes recorded for this unit yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelector("#cfg-dev-sel").onchange = (e) => {
      selectedId = e.target.value;
      ctx.selectedDeviceId = selectedId;
      loadConfig();
    };

    if (canEdit) {
      container.querySelector("#cfg-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        fd.transmission_interval_sec = Number(fd.transmission_interval_sec);
        try {
          await apiFetch(`/api/config/${encodeURIComponent(selectedId)}`, { method: "PATCH", body: JSON.stringify(fd) });
          showToast(`Saved configuration for ${selectedId}`, "success");
          loadConfig();
        } catch (err) {
          showToast(err.message, "error");
        }
      };

      container.querySelector("#ota-push-btn").onclick = async () => {
        const fw = container.querySelector("#ota-ver").value;
        try {
          const r = await apiFetch(`/api/config/${encodeURIComponent(selectedId)}/ota`, {
            method: "POST",
            body: JSON.stringify({ firmware_version: fw }),
          });
          showToast(`OTA triggered: ${r.old_version} → ${r.new_version}`, "success");
          loadConfig();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    }
  }

  await loadConfig();
}
