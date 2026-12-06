// Interactive SVG Chart Library (zero external dependencies, hover tooltips & responsive viewBox)

function ensureTooltip(container) {
  let tip = container.querySelector(".chart-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "chart-tooltip";
    container.appendChild(tip);
  }
  return tip;
}

function shortLabel(s) {
  if (!s) return "";
  const str = String(s);
  if (/^\d{4}-\d{2}-\d{2}T/.test(str)) return str.slice(11, 16);
  return str.slice(0, 14);
}

export function renderPieChart(container, items, centerLabel = "Total") {
  if (!container) return;
  const total = items.reduce((acc, it) => acc + (Number(it.count ?? it.value) || 0), 0) || 1;
  const w = 280, h = 210, cx = 105, cy = 105, r = 74, inner = 44;
  let angle = -Math.PI / 2;
  const slices = [];

  items.forEach((it) => {
    const val = Number(it.count ?? it.value) || 0;
    const sweep = (val / total) * Math.PI * 2;
    const x1 = cx + r * Math.cos(angle);
    const y1 = cy + r * Math.sin(angle);
    const x2 = cx + r * Math.cos(angle + sweep);
    const y2 = cy + r * Math.sin(angle + sweep);
    const ix1 = cx + inner * Math.cos(angle + sweep);
    const iy1 = cy + inner * Math.sin(angle + sweep);
    const ix2 = cx + inner * Math.cos(angle);
    const iy2 = cy + inner * Math.sin(angle);
    const large = sweep > Math.PI ? 1 : 0;
    const d = `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${ix1} ${iy1} A ${inner} ${inner} 0 ${large} 0 ${ix2} ${iy2} Z`;
    slices.push({ d, color: it.color || "#0891b2", label: it.label, val, pct: ((val / total) * 100).toFixed(1) });
    angle += sweep;
  });

  container.className = "chart-box";
  container.innerHTML = `
    <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;justify-content:center;">
      <svg viewBox="0 0 ${w} ${h}" style="width:220px;max-width:100%;height:auto;">
        ${slices.map((s, idx) => `<path d="${s.d}" fill="${s.color}" data-idx="${idx}" class="pie-slice" style="cursor:pointer;transition:opacity .15s" stroke="#fff" stroke-width="2"></path>`).join("")}
        <text x="${cx}" y="${cy - 4}" text-anchor="middle" font-size="22" font-weight="800" fill="#0b1f3b">${total}</text>
        <text x="${cx}" y="${cy + 14}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#64748b">${centerLabel}</text>
      </svg>
      <div style="display:flex;flex-direction:column;gap:8px;">
        ${slices.map(s => `
          <div style="display:flex;align-items:center;gap:8px;font-size:12.5px;">
            <span class="legend-dot" style="background:${s.color};width:11px;height:11px;"></span>
            <span style="color:#334155;font-weight:600;">${s.label}:</span>
            <strong style="color:#0b1f3b;">${s.val}</strong>
            <span style="color:#64748b;">(${s.pct}%)</span>
          </div>
        `).join("")}
      </div>
    </div>
  `;
  const tip = ensureTooltip(container);
  container.querySelectorAll(".pie-slice").forEach((el) => {
    el.addEventListener("mousemove", (e) => {
      const s = slices[Number(el.dataset.idx)];
      tip.style.display = "block";
      tip.textContent = `${s.label}: ${s.val} (${s.pct}%)`;
      const rect = container.getBoundingClientRect();
      tip.style.left = `${e.clientX - rect.left + 10}px`;
      tip.style.top = `${e.clientY - rect.top - 28}px`;
    });
    el.addEventListener("mouseleave", () => (tip.style.display = "none"));
  });
}

export function renderBarChart(container, series, options = {}) {
  if (!container) return;
  const items = series || [];
  if (!items.length) {
    container.innerHTML = `<div style="padding:28px;text-align:center;color:#94a3b8;">No chart data available</div>`;
    return;
  }
  const W = options.width || 560;
  const H = options.height || 230;
  const padL = 44, padR = 18, padT = 18, padB = 48;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const multi = Array.isArray(options.keys) && options.keys.length > 0;
  const keys = multi ? options.keys : [{ key: "value", label: options.label || "Count", color: options.color || "#0891b2" }];

  let maxVal = 1;
  items.forEach((it) => {
    keys.forEach((k) => {
      const v = Number(it[k.key] ?? it.count ?? 0);
      if (v > maxVal) maxVal = v;
    });
  });
  maxVal = Math.ceil(maxVal * 1.15);

  const grpW = cw / items.length;
  const barW = Math.max(8, Math.min(34, (grpW * 0.72) / keys.length));

  let barsSvg = "";
  let labelsSvg = "";
  const angleLabels = items.length >= 5;
  items.forEach((it, idx) => {
    const gx = padL + idx * grpW + grpW * 0.14;
    const rawLbl = String(it.label ?? it.day ?? "");
    const lbl = shortLabel(rawLbl);
    const lx = padL + idx * grpW + grpW / 2;
    const ly = angleLabels ? H - 22 : H - 14;
    const rot = angleLabels ? ` transform="rotate(-16 ${lx} ${ly})"` : "";
    labelsSvg += `<text x="${lx}" y="${ly}" text-anchor="middle" font-size="9.5" fill="#475569"${rot}>${lbl}</text>`;
    keys.forEach((k, ki) => {
      const val = Number(it[k.key] ?? it.count ?? 0);
      const bh = (val / maxVal) * ch;
      const bx = gx + ki * (barW + 3);
      const by = padT + ch - bh;
      const col = it.color || k.color;
      barsSvg += `<rect x="${bx}" y="${by}" width="${barW}" height="${Math.max(2, bh)}" rx="3" fill="${col}" class="bar-rect" data-label="${rawLbl} (${k.label}): ${val}" style="cursor:pointer"></rect>`;
    });
  });

  let gridSvg = "";
  for (let g = 0; g <= 4; g++) {
    const gy = padT + (ch * g) / 4;
    const gv = Math.round(maxVal * (1 - g / 4));
    gridSvg += `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="#e2e8f0" stroke-width="1"/>`;
    gridSvg += `<text x="${padL - 6}" y="${gy + 3}" text-anchor="end" font-size="10" fill="#64748b">${gv}</text>`;
  }

  container.className = "chart-box";
  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      ${gridSvg}
      ${barsSvg}
      ${labelsSvg}
    </svg>
    ${multi ? `<div class="chart-legend">${keys.map(k => `<span class="legend-item"><span class="legend-dot" style="background:${k.color}"></span>${k.label}</span>`).join("")}</div>` : ""}
  `;
  const tip = ensureTooltip(container);
  container.querySelectorAll(".bar-rect").forEach((el) => {
    el.addEventListener("mousemove", (e) => {
      tip.style.display = "block";
      tip.textContent = el.dataset.label;
      const rect = container.getBoundingClientRect();
      tip.style.left = `${e.clientX - rect.left + 10}px`;
      tip.style.top = `${e.clientY - rect.top - 28}px`;
    });
    el.addEventListener("mouseleave", () => (tip.style.display = "none"));
  });
}

export function renderLineChart(container, rows, seriesDefs, options = {}) {
  if (!container) return;
  if (!rows || !rows.length) {
    container.innerHTML = `<div style="padding:28px;text-align:center;color:#94a3b8;">No time-series points in selected range</div>`;
    return;
  }
  const W = options.width || 620;
  const H = options.height || 235;
  const padL = 46, padR = 16, padT = 18, padB = 34;
  const cw = W - padL - padR;
  const ch = H - padT - padB;

  let minV = Infinity, maxV = -Infinity;
  rows.forEach((r) => {
    seriesDefs.forEach((s) => {
      const v = Number(r[s.key]);
      if (!Number.isNaN(v)) {
        if (v < minV) minV = v;
        if (v > maxV) maxV = v;
      }
    });
  });
  if (minV === Infinity) { minV = 0; maxV = 100; }
  if (options.minZero) minV = 0;
  if (maxV === minV) maxV = minV + 10;
  const padRange = (maxV - minV) * 0.12;
  if (!options.minZero) minV = Math.floor((minV - padRange) * 10) / 10;
  maxV = Math.ceil((maxV + padRange) * 10) / 10;

  const xPos = (i) => padL + (rows.length === 1 ? cw / 2 : (i / (rows.length - 1)) * cw);
  const yPos = (v) => padT + ch - ((v - minV) / (maxV - minV)) * ch;

  let gridSvg = "";
  for (let g = 0; g <= 4; g++) {
    const gy = padT + (ch * g) / 4;
    const gv = (maxV - ((maxV - minV) * g) / 4).toFixed(options.decimals ?? 1);
    gridSvg += `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="#e2e8f0" stroke-width="1"/>`;
    gridSvg += `<text x="${padL - 6}" y="${gy + 3}" text-anchor="end" font-size="10" fill="#64748b">${gv}</text>`;
  }

  let xLabels = "";
  const labelSteps = Math.min(6, rows.length);
  for (let i = 0; i < labelSteps; i++) {
    const idx = labelSteps === 1 ? 0 : Math.round((i / (labelSteps - 1)) * (rows.length - 1));
    const lbl = shortLabel(rows[idx].ts);
    xLabels += `<text x="${xPos(idx)}" y="${H - 10}" text-anchor="middle" font-size="10" fill="#64748b">${lbl}</text>`;
  }

  let pathsSvg = "";
  let hitSvg = "";
  seriesDefs.forEach((s) => {
    const pts = rows.map((r, i) => `${xPos(i).toFixed(1)},${yPos(Number(r[s.key]) || 0).toFixed(1)}`);
    const dash = s.dashed ? 'stroke-dasharray="5 4"' : "";
    pathsSvg += `<polyline fill="none" stroke="${s.color}" stroke-width="2.3" ${dash} points="${pts.join(" ")}"/>`;
  });

  rows.forEach((r, i) => {
    const cx = xPos(i);
    const summary = seriesDefs.map((s) => `${s.label}: ${r[s.key]}${s.unit || ""}`).join(" | ");
    hitSvg += `<circle cx="${cx}" cy="${padT + ch / 2}" r="10" fill="transparent" class="pt-hit" data-info="${shortLabel(r.ts)} — ${summary}" style="cursor:crosshair"></circle>`;
  });

  container.className = "chart-box";
  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      ${gridSvg}
      ${pathsSvg}
      ${xLabels}
      ${hitSvg}
    </svg>
    <div class="chart-legend">
      ${seriesDefs.map(s => `<span class="legend-item"><span class="legend-dot" style="background:${s.color}"></span>${s.label}</span>`).join("")}
    </div>
  `;
  const tip = ensureTooltip(container);
  container.querySelectorAll(".pt-hit").forEach((el) => {
    el.addEventListener("mousemove", (e) => {
      tip.style.display = "block";
      tip.textContent = el.dataset.info;
      const rect = container.getBoundingClientRect();
      tip.style.left = `${Math.min(rect.width - 210, Math.max(8, e.clientX - rect.left + 10))}px`;
      tip.style.top = `${Math.max(4, e.clientY - rect.top - 30)}px`;
    });
    el.addEventListener("mouseleave", () => (tip.style.display = "none"));
  });
}

export function renderStepChart(container, rows, key, label, onColor = "#10b981", offColor = "#cbd5e1") {
  if (!container) return;
  if (!rows || !rows.length) {
    container.innerHTML = `<div style="padding:20px;text-align:center;color:#94a3b8;">No state cycle data</div>`;
    return;
  }
  const W = 580, H = 120, padL = 42, padR = 12, padT = 16, padB = 26;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const segW = cw / rows.length;

  let rects = "";
  rows.forEach((r, i) => {
    const isOn = String(r[key]).toUpperCase() === "ON" || String(r[key]).toLowerCase() === "connected";
    const col = isOn ? onColor : offColor;
    const h = isOn ? ch * 0.78 : ch * 0.28;
    const y = padT + ch - h;
    rects += `<rect x="${padL + i * segW}" y="${y}" width="${Math.max(2, segW - 1)}" height="${h}" fill="${col}" rx="1.5" class="step-r" data-info="${shortLabel(r.ts)}: ${r[key]}"></rect>`;
  });

  container.className = "chart-box";
  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      <text x="${padL - 6}" y="${padT + 14}" text-anchor="end" font-size="9.5" fill="#059669" font-weight="700">ON</text>
      <text x="${padL - 6}" y="${padT + ch - 4}" text-anchor="end" font-size="9.5" fill="#64748b">OFF</text>
      ${rects}
      <text x="${padL}" y="${H - 6}" font-size="9.5" fill="#64748b">${shortLabel(rows[0].ts)}</text>
      <text x="${W - padR}" y="${H - 6}" text-anchor="end" font-size="9.5" fill="#64748b">${shortLabel(rows[rows.length - 1].ts)}</text>
    </svg>
    <div class="chart-legend">
      <span class="legend-item"><span class="legend-dot" style="background:${onColor}"></span>${label} Active / Connected</span>
      <span class="legend-item"><span class="legend-dot" style="background:${offColor}"></span>Inactive / Disconnected</span>
    </div>
  `;
  const tip = ensureTooltip(container);
  container.querySelectorAll(".step-r").forEach((el) => {
    el.addEventListener("mousemove", (e) => {
      tip.style.display = "block";
      tip.textContent = el.dataset.info;
      const rect = container.getBoundingClientRect();
      tip.style.left = `${e.clientX - rect.left + 8}px`;
      tip.style.top = `${e.clientY - rect.top - 26}px`;
    });
    el.addEventListener("mouseleave", () => (tip.style.display = "none"));
  });
}
