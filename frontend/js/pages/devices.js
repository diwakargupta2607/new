import { apiFetch, downloadFile, escapeHtml, formatTs, showToast } from "../api.js";

export async function renderDevicesPage(container, ctx) {
  const state = { page: 1, search: "", model: "", capacity: "", status: "", location: "" };
  const canEdit = ctx.user.role !== "Viewer";

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Device Management Registry (DEMO DATA)</div>
          <div class="card-subtitle">Search, filter, register, edit, export, or click any unit for Live AC Monitoring</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${canEdit ? `<button class="btn btn-primary btn-sm" id="dev-add-btn">+ Add Device</button>` : ""}
          ${canEdit ? `<button class="btn btn-cyan btn-sm" id="dev-bulk-btn">+ Bulk Register</button>` : ""}
          <button class="btn btn-outline btn-sm" id="dev-csv-btn">Export CSV</button>
          <button class="btn btn-outline btn-sm" id="dev-xlsx-btn">Export Excel</button>
        </div>
      </div>

      <div class="toolbar">
        <input class="input" id="dev-search" placeholder="Search Serial / Device ID / Location..." style="min-width:240px;flex:1;" />
        <select id="dev-model"><option value="">All Models</option></select>
        <select id="dev-cap">
          <option value="">All Capacities</option>
          <option value="1 Ton">1 Ton</option>
          <option value="1.5 Ton">1.5 Ton</option>
          <option value="2 Ton">2 Ton</option>
        </select>
        <select id="dev-status">
          <option value="">All Connectivity</option>
          <option value="online">Online Only</option>
          <option value="offline">Offline Only</option>
          <option value="testing">Active Testing Only</option>
        </select>
        <select id="dev-loc"><option value="">All Locations</option></select>
      </div>

      <div id="dev-table-area">Loading devices...</div>
    </div>
  `;

  let filtersLoaded = false;

  async function loadTable() {
    const params = new URLSearchParams({
      page: state.page,
      page_size: 15,
      search: state.search,
      model: state.model,
      capacity: state.capacity,
      status: state.status,
      location: state.location,
    });
    const data = await apiFetch(`/api/devices?${params.toString()}`);
    if (!filtersLoaded && data.filters) {
      filtersLoaded = true;
      const mSel = container.querySelector("#dev-model");
      data.filters.models.forEach((m) => mSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`));
      const lSel = container.querySelector("#dev-loc");
      data.filters.locations.forEach((l) => lSel.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`));
    }

    const area = container.querySelector("#dev-table-area");
    area.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Device ID</th><th>Serial Number</th><th>AC Model</th><th>Capacity</th>
              <th>Firmware</th><th>IoT Module ID</th><th>Testing Location</th>
              <th>Wi-Fi</th><th>Cloud</th><th>Last Communication</th><th>Status</th><th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.devices.map((d) => `
              <tr class="clickable dev-row" data-id="${escapeHtml(d.device_id)}">
                <td class="mono"><strong>${escapeHtml(d.device_id)}</strong></td>
                <td class="mono">${escapeHtml(d.serial_number)}</td>
                <td>${escapeHtml(d.model)}</td>
                <td>${escapeHtml(d.capacity)}</td>
                <td class="mono">${escapeHtml(d.firmware_version)}</td>
                <td class="mono">${escapeHtml(d.iot_module_id)}</td>
                <td>${escapeHtml(d.testing_location)}</td>
                <td><span class="badge ${d.wifi_status === "connected" ? "badge-green" : "badge-red"}">${escapeHtml(d.wifi_status)}</span></td>
                <td><span class="badge ${d.cloud_status === "connected" ? "badge-green" : "badge-red"}">${escapeHtml(d.cloud_status)}</span></td>
                <td style="font-size:11.5px;">${formatTs(d.last_communication)}</td>
                <td><span class="badge ${d.device_status === "Offline" ? "badge-red" : (d.device_status === "Testing" ? "badge-cyan" : "badge-green")}">${escapeHtml(d.device_status)}</span></td>
                <td onclick="event.stopPropagation()" style="white-space:nowrap;">
                  <button class="btn btn-cyan btn-sm act-live" data-id="${escapeHtml(d.device_id)}">Live</button>
                  ${canEdit ? `<button class="btn btn-outline btn-sm act-edit" data-id="${escapeHtml(d.device_id)}">Edit</button>` : ""}
                  ${canEdit ? `<button class="btn btn-danger btn-sm act-del" data-id="${escapeHtml(d.device_id)}">Del</button>` : ""}
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
      <div class="pagination">
        <div>Showing page <strong>${data.page}</strong> of <strong>${data.total_pages}</strong> (${data.total} matching devices)</div>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-outline btn-sm" id="pg-prev" ${data.page <= 1 ? "disabled" : ""}>← Previous</button>
          <button class="btn btn-outline btn-sm" id="pg-next" ${data.page >= data.total_pages ? "disabled" : ""}>Next →</button>
        </div>
      </div>
    `;

    area.querySelectorAll(".dev-row, .act-live").forEach((el) => {
      el.onclick = () => ctx.openLiveDevice(el.dataset.id);
    });
    area.querySelectorAll(".act-edit").forEach((el) => {
      el.onclick = () => openEditModal(data.devices.find((x) => x.device_id === el.dataset.id));
    });
    area.querySelectorAll(".act-del").forEach((el) => {
      el.onclick = () => openDeleteConfirm(el.dataset.id);
    });
    const prev = area.querySelector("#pg-prev");
    const next = area.querySelector("#pg-next");
    if (prev) prev.onclick = () => { state.page--; loadTable(); };
    if (next) next.onclick = () => { state.page++; loadTable(); };
  }

  function openDeviceFormModal(existing = null) {
    const isEdit = !!existing;
    ctx.openModal(isEdit ? `Edit Device: ${existing.device_id}` : "Add New AC Device", `
      <form id="dev-form">
        <div class="grid-2" style="margin-bottom:0;">
          <div class="form-group">
            <label>Device ID</label>
            <input class="input" name="device_id" value="${escapeHtml(existing?.device_id || "")}" ${isEdit ? "readonly" : "required"} placeholder="e.g. AMBER_AC_251" />
          </div>
          <div class="form-group">
            <label>Serial Number</label>
            <input class="input" name="serial_number" value="${escapeHtml(existing?.serial_number || "")}" required placeholder="e.g. AMBER20260251" />
          </div>
          <div class="form-group">
            <label>AC Model</label>
            <input class="input" name="model" value="${escapeHtml(existing?.model || "AC_1.5_TON")}" required />
          </div>
          <div class="form-group">
            <label>AC Capacity</label>
            <select name="capacity">
              ${["1 Ton", "1.5 Ton", "2 Ton"].map(c => `<option ${existing?.capacity === c ? "selected" : ""}>${c}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label>Firmware Version</label>
            <input class="input" name="firmware_version" value="${escapeHtml(existing?.firmware_version || "v2.4.1")}" />
          </div>
          <div class="form-group">
            <label>IoT Module ID</label>
            <input class="input" name="iot_module_id" value="${escapeHtml(existing?.iot_module_id || "ANR-IOT-0251")}" />
          </div>
        </div>
        <div class="form-group">
          <label>Testing Location</label>
          <input class="input" name="testing_location" value="${escapeHtml(existing?.testing_location || "Rajpura Psychrometric Lab")}" required />
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px;">
          <button type="button" class="btn btn-outline" id="m-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? "Save Changes" : "Register Device"}</button>
        </div>
      </form>
    `, (modal) => {
      modal.querySelector("#m-cancel").onclick = ctx.closeModal;
      modal.querySelector("#dev-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = Object.fromEntries(new FormData(e.target).entries());
        try {
          if (isEdit) {
            await apiFetch(`/api/devices/${encodeURIComponent(existing.device_id)}`, { method: "PATCH", body: JSON.stringify(fd) });
            showToast(`Updated ${existing.device_id}`, "success");
          } else {
            await apiFetch("/api/devices", { method: "POST", body: JSON.stringify(fd) });
            showToast(`Registered ${fd.device_id}`, "success");
          }
          ctx.closeModal();
          loadTable();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    });
  }

  function openEditModal(dev) { if (dev) openDeviceFormModal(dev); }

  function openDeleteConfirm(deviceId) {
    ctx.openModal("Confirm Device Deletion", `
      <p style="margin-bottom:16px;color:#334155;">Are you sure you want to delete device <strong class="mono">${escapeHtml(deviceId)}</strong> from the registry? This removes its telemetry history.</p>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button class="btn btn-outline" id="del-cancel">Cancel</button>
        <button class="btn btn-danger" id="del-confirm">Delete Device</button>
      </div>
    `, (modal) => {
      modal.querySelector("#del-cancel").onclick = ctx.closeModal;
      modal.querySelector("#del-confirm").onclick = async () => {
        try {
          await apiFetch(`/api/devices/${encodeURIComponent(deviceId)}`, { method: "DELETE" });
          showToast(`Deleted ${deviceId}`, "success");
          ctx.closeModal();
          loadTable();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    });
  }

  function openBulkModal() {
    ctx.openModal("Bulk Register Multiple Devices", `
      <p style="font-size:12.5px;color:#475569;margin-bottom:8px;">Enter one unit per line: <code class="mono">device_id, serial_number, model, capacity, location</code></p>
      <textarea id="bulk-txt" rows="6" style="width:100%;font-family:Consolas,monospace;font-size:12px;">AMBER_AC_251, AMBER20260251, AC_1.5_TON, 1.5 Ton, Rajpura Psychrometric Lab
AMBER_AC_252, AMBER20260252, AC_2.0_TON, 2 Ton, Gurugram Field Site - North</textarea>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px;">
        <button class="btn btn-outline" id="b-cancel">Cancel</button>
        <button class="btn btn-cyan" id="b-submit">Register Batch</button>
      </div>
    `, (modal) => {
      modal.querySelector("#b-cancel").onclick = ctx.closeModal;
      modal.querySelector("#b-submit").onclick = async () => {
        const lines = modal.querySelector("#bulk-txt").value.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
        const devices = lines.map((l) => {
          const [device_id, serial_number, model, capacity, testing_location] = l.split(",").map(s => (s || "").trim());
          return { device_id, serial_number, model: model || "AC_1.5_TON", capacity: capacity || "1.5 Ton", testing_location: testing_location || "Rajpura Psychrometric Lab" };
        });
        try {
          const res = await apiFetch("/api/devices/bulk", { method: "POST", body: JSON.stringify({ devices }) });
          showToast(`Bulk registered ${res.added} device(s), skipped ${res.skipped}`, "success");
          ctx.closeModal();
          loadTable();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    });
  }

  container.querySelector("#dev-search").oninput = (e) => { state.search = e.target.value; state.page = 1; loadTable(); };
  container.querySelector("#dev-model").onchange = (e) => { state.model = e.target.value; state.page = 1; loadTable(); };
  container.querySelector("#dev-cap").onchange = (e) => { state.capacity = e.target.value; state.page = 1; loadTable(); };
  container.querySelector("#dev-status").onchange = (e) => { state.status = e.target.value; state.page = 1; loadTable(); };
  container.querySelector("#dev-loc").onchange = (e) => { state.location = e.target.value; state.page = 1; loadTable(); };

  const addBtn = container.querySelector("#dev-add-btn");
  if (addBtn) addBtn.onclick = () => openDeviceFormModal(null);
  const bulkBtn = container.querySelector("#dev-bulk-btn");
  if (bulkBtn) bulkBtn.onclick = openBulkModal;

  container.querySelector("#dev-csv-btn").onclick = () => {
    const p = new URLSearchParams({ format: "csv", search: state.search, model: state.model, capacity: state.capacity, status: state.status, location: state.location });
    downloadFile(`/api/devices/export?${p.toString()}`, "amber_iot_devices.csv").catch(e => showToast(e.message, "error"));
  };
  container.querySelector("#dev-xlsx-btn").onclick = () => {
    const p = new URLSearchParams({ format: "xlsx", search: state.search, model: state.model, capacity: state.capacity, status: state.status, location: state.location });
    downloadFile(`/api/devices/export?${p.toString()}`, "amber_iot_devices.xlsx").catch(e => showToast(e.message, "error"));
  };

  loadTable();
}
