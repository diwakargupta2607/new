import { apiFetch, downloadFile, escapeHtml, showToast } from "../api.js";
import { renderBarChart } from "../charts.js";

const REPORT_TYPES = [
  { id: "daily", label: "1. Daily AC Performance" },
  { id: "weekly", label: "2. Weekly AC Performance" },
  { id: "monthly", label: "3. Monthly AC Performance" },
  { id: "connectivity", label: "4. Device Connectivity" },
  { id: "energy", label: "5. Energy Consumption" },
  { id: "compressor", label: "6. Compressor Performance" },
  { id: "field_testing", label: "7. Field Testing Report" },
  { id: "model_comparison", label: "8. Model-wise Comparison" },
];

export async function renderReportsPage(container) {
  let activeType = "daily";

  container.innerHTML = `
    <div class="card" style="margin-bottom:16px;">
      <div class="card-header">
        <div>
          <div class="card-title">Reports &amp; Engineering Analytics (DEMO DATA)</div>
          <div class="card-subtitle">8 standardized Amber R&amp;D reports with live preview and PDF, Excel (.xlsx), and CSV export</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-danger btn-sm" id="rep-pdf">Export PDF</button>
          <button class="btn btn-cyan btn-sm" id="rep-xlsx">Export Excel</button>
          <button class="btn btn-outline btn-sm" id="rep-csv">Export CSV</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;" id="rep-tabs">
        ${REPORT_TYPES.map(r => `<button class="btn btn-sm ${r.id === activeType ? "btn-primary" : "btn-outline"} rep-tab" data-type="${r.id}">${r.label}</button>`).join("")}
      </div>
    </div>

    <div id="rep-body">Loading report...</div>
  `;

  async function loadReport() {
    container.querySelectorAll(".rep-tab").forEach((b) => {
      b.className = `btn btn-sm ${b.dataset.type === activeType ? "btn-primary" : "btn-outline"} rep-tab`;
    });
    const rep = await apiFetch(`/api/reports/${activeType}`);
    const body = container.querySelector("#rep-body");
    body.innerHTML = `
      <div class="grid-12">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">${escapeHtml(rep.title)}</div>
              <div class="card-subtitle">Summary observations &amp; structured telemetry table</div>
            </div>
          </div>
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:10px 14px;margin-bottom:14px;">
            ${rep.summary.map(s => `<div style="font-size:12.5px;color:#334155;margin-bottom:3px;">• ${escapeHtml(s)}</div>`).join("")}
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr>${rep.headers.map(h => `<th>${escapeHtml(h)}</th>`).join("")}</tr></thead>
              <tbody>
                ${rep.rows.map(r => `<tr>${r.map(c => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title">Visual Trend Summary</div>
          </div>
          <div id="rep-chart"></div>
        </div>
      </div>
    `;
    renderBarChart(
      body.querySelector("#rep-chart"),
      rep.chart.map(c => ({ label: c.label, value: c.value, color: "#0b1f3b" })),
      { height: 260 }
    );
  }

  container.querySelectorAll(".rep-tab").forEach((b) => {
    b.onclick = () => { activeType = b.dataset.type; loadReport(); };
  });
  container.querySelector("#rep-pdf").onclick = () =>
    downloadFile(`/api/reports/${activeType}/export?format=pdf`, `amber_${activeType}_report.pdf`).catch(e => showToast(e.message, "error"));
  container.querySelector("#rep-xlsx").onclick = () =>
    downloadFile(`/api/reports/${activeType}/export?format=xlsx`, `amber_${activeType}_report.xlsx`).catch(e => showToast(e.message, "error"));
  container.querySelector("#rep-csv").onclick = () =>
    downloadFile(`/api/reports/${activeType}/export?format=csv`, `amber_${activeType}_report.csv`).catch(e => showToast(e.message, "error"));

  await loadReport();
}
