import { apiFetch, escapeHtml, showToast } from "../api.js";
import { renderBarChart } from "../charts.js";

function statusClass(st) {
  if (st === "Completed") return "badge-green";
  if (st === "Failed") return "badge-red";
  if (st === "In Progress") return "badge-cyan";
  if (st === "Paused") return "badge-amber";
  return "badge-slate";
}

export async function renderTestingPage(container, ctx) {
  const canEdit = ctx.user.role !== "Viewer";
  let filterStatus = "";

  async function loadPage() {
    const [testsRes, cmpRes, devRes] = await Promise.all([
      apiFetch("/api/tests"),
      apiFetch("/api/tests/compare"),
      apiFetch("/api/devices?page=1&page_size=40"),
    ]);

    const tests = (testsRes.tests || []).filter((t) => !filterStatus || t.status === filterStatus);

    container.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <div class="card-title">Field Testing Session Management (DEMO DATA)</div>
            <div class="card-subtitle">Assign AC units, track testing durations, attach documents &amp; log engineering observations</div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <select id="tst-filter">
              <option value="">All Statuses</option>
              ${["Not Started", "In Progress", "Paused", "Completed", "Failed"].map(s => `<option ${filterStatus === s ? "selected" : ""}>${s}</option>`).join("")}
            </select>
            ${canEdit ? `<button class="btn btn-primary btn-sm" id="tst-new-btn">+ Create Testing Session</button>` : ""}
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Test ID</th><th>Serial Number</th><th>AC Model</th><th>Location</th>
                <th>Test Engineer</th><th>Installed</th><th>Start Date</th><th>End Date</th>
                <th>Duration (h)</th><th>Status</th><th>Observations &amp; Docs</th>${canEdit ? "<th>Actions</th>" : ""}
              </tr>
            </thead>
            <tbody>
              ${tests.map(t => `
                <tr>
                  <td class="mono"><strong>${escapeHtml(t.test_id)}</strong></td>
                  <td class="mono">${escapeHtml(t.serial_number)}</td>
                  <td>${escapeHtml(t.model)}</td>
                  <td>${escapeHtml(t.testing_location)}</td>
                  <td>${escapeHtml(t.test_engineer)}</td>
                  <td class="mono" style="font-size:11.5px;">${escapeHtml(t.installation_date)}</td>
                  <td class="mono" style="font-size:11.5px;">${escapeHtml(t.start_date)}</td>
                  <td class="mono" style="font-size:11.5px;">${escapeHtml(t.end_date || "—")}</td>
                  <td><strong>${t.duration_hours}</strong></td>
                  <td><span class="badge ${statusClass(t.status)}">${escapeHtml(t.status)}</span></td>
                  <td style="max-width:250px;">
                    <div style="font-size:12px;">${escapeHtml(t.observations || "—")}</div>
                    <div style="margin-top:4px;display:flex;gap:4px;flex-wrap:wrap;">
                      ${(t.documents || []).map(doc => `<span class="badge badge-slate">📄 ${escapeHtml(doc.name)}</span>`).join("")}
                    </div>
                  </td>
                  ${canEdit ? `
                    <td style="white-space:nowrap;">
                      ${t.status !== "In Progress" ? `<button class="btn btn-cyan btn-sm tst-act" data-id="${t.test_id}" data-st="In Progress">Start</button>` : `<button class="btn btn-outline btn-sm tst-act" data-id="${t.test_id}" data-st="Paused">Pause</button>`}
                      ${t.status !== "Completed" ? `<button class="btn btn-success btn-sm tst-act" data-id="${t.test_id}" data-st="Completed">Complete</button>` : ""}
                      <button class="btn btn-outline btn-sm tst-obs" data-id="${t.test_id}">Edit / Upload</button>
                    </td>
                  ` : ""}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-12">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Model-Wise Field Testing Comparison</div>
              <div class="card-subtitle">Cross-model validation summary across lab &amp; field cohorts</div>
            </div>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>AC Model</th><th>Sessions</th><th>Completed</th><th>Failed</th><th>Avg Hours</th><th>Avg Power (W)</th><th>Faults</th></tr></thead>
              <tbody>
                ${cmpRes.comparison.map(c => `
                  <tr>
                    <td><strong>${escapeHtml(c.model)}</strong></td>
                    <td>${c.test_count}</td>
                    <td><span class="badge badge-green">${c.completed}</span></td>
                    <td><span class="badge ${c.failed > 0 ? "badge-red" : "badge-slate"}">${c.failed}</span></td>
                    <td>${c.avg_hours}</td>
                    <td>${c.avg_power_w} W</td>
                    <td>${c.total_faults}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title">Average Power by Model (W)</div>
          </div>
          <div id="tst-cmp-chart"></div>
        </div>
      </div>
    `;

    renderBarChart(
      container.querySelector("#tst-cmp-chart"),
      cmpRes.comparison.map(c => ({ label: c.model, value: c.avg_power_w, color: "#0891b2" })),
      { height: 220 }
    );

    container.querySelector("#tst-filter").onchange = (e) => { filterStatus = e.target.value; loadPage(); };

    const newBtn = container.querySelector("#tst-new-btn");
    if (newBtn) {
      newBtn.onclick = () => {
        ctx.openModal("Create New Field Testing Session", `
          <form id="tst-form">
            <div class="form-group">
              <label>Assign AC Device</label>
              <select name="device_id">
                ${devRes.devices.map(d => `<option value="${escapeHtml(d.device_id)}">${escapeHtml(d.device_id)} — ${escapeHtml(d.serial_number)} (${escapeHtml(d.model)})</option>`).join("")}
              </select>
            </div>
            <div class="grid-2" style="margin-bottom:0;">
              <div class="form-group">
                <label>Testing Location</label>
                <input class="input" name="testing_location" value="Rajpura Psychrometric Lab" required />
              </div>
              <div class="form-group">
                <label>Test Engineer</label>
                <input class="input" name="test_engineer" value="${escapeHtml(ctx.user.name)}" required />
              </div>
              <div class="form-group">
                <label>Installation Date</label>
                <input class="input" type="date" name="installation_date" value="${new Date().toISOString().slice(0, 10)}" />
              </div>
              <div class="form-group">
                <label>Initial Status</label>
                <select name="status"><option>In Progress</option><option>Not Started</option></select>
              </div>
            </div>
            <div class="form-group">
              <label>Initial Observations</label>
              <textarea name="observations" rows="3" placeholder="Describe ambient chamber conditions, probe placements, or failure symptom..."></textarea>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;">
              <button type="button" class="btn btn-outline" id="t-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Create Session</button>
            </div>
          </form>
        `, (m) => {
          m.querySelector("#t-cancel").onclick = ctx.closeModal;
          m.querySelector("#tst-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(e.target).entries());
            try {
              await apiFetch("/api/tests", { method: "POST", body: JSON.stringify(fd) });
              showToast("Testing session created", "success");
              ctx.closeModal();
              loadPage();
            } catch (err) {
              showToast(err.message, "error");
            }
          };
        });
      };
    }

    container.querySelectorAll(".tst-act").forEach((b) => {
      b.onclick = async () => {
        await apiFetch(`/api/tests/${b.dataset.id}`, { method: "PATCH", body: JSON.stringify({ status: b.dataset.st }) });
        showToast(`Session ${b.dataset.id} → ${b.dataset.st}`, "success");
        loadPage();
      };
    });

    container.querySelectorAll(".tst-obs").forEach((b) => {
      b.onclick = () => {
        const t = testsRes.tests.find(x => x.test_id === b.dataset.id);
        ctx.openModal(`Edit Observations & Upload Docs (${t.test_id})`, `
          <form id="obs-form">
            <div class="form-group">
              <label>Test Status</label>
              <select name="status">
                ${["Not Started", "In Progress", "Paused", "Completed", "Failed"].map(s => `<option ${t.status === s ? "selected" : ""}>${s}</option>`).join("")}
              </select>
            </div>
            <div class="form-group">
              <label>Observations</label>
              <textarea name="observations" rows="4">${escapeHtml(t.observations)}</textarea>
            </div>
            <div class="form-group">
              <label>Upload Test Document (PDF, CSV, Image, Log)</label>
              <input type="file" id="obs-file" class="input" />
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;">
              <button type="button" class="btn btn-outline" id="o-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Save &amp; Upload</button>
            </div>
          </form>
        `, (m) => {
          m.querySelector("#o-cancel").onclick = ctx.closeModal;
          m.querySelector("#obs-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(e.target).entries());
            await apiFetch(`/api/tests/${t.test_id}`, { method: "PATCH", body: JSON.stringify(fd) });
            const fileInput = m.querySelector("#obs-file");
            if (fileInput.files && fileInput.files[0]) {
              const file = fileInput.files[0];
              const b64 = await new Promise((resolve) => {
                const reader = new FileReader();
                reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
                reader.readAsDataURL(file);
              });
              await apiFetch(`/api/tests/${t.test_id}/upload`, {
                method: "POST",
                body: JSON.stringify({ filename: file.name, content_base64: b64 }),
              });
            }
            showToast(`Updated ${t.test_id}`, "success");
            ctx.closeModal();
            loadPage();
          };
        });
      };
    });
  }

  await loadPage();
}
