// REST API Client, Token Persistence, File Download & Live SSE Stream

const TOKEN_KEY = "anarish_amber_token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(token, remember) {
  localStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
  if (!token) return;
  if (remember) localStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.setItem(TOKEN_KEY, token);
}

export async function apiFetch(path, options = {}) {
  const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401 && !path.includes("/api/auth/login")) {
    setToken("", false);
    window.dispatchEvent(new CustomEvent("anarish:unauthorized"));
  }
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

export async function downloadFile(url, fallbackFilename) {
  const token = getToken();
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="([^"]+)"/);
  const fname = match ? match[1] : fallbackFilename;
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = fname;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 2000);
}

export function connectTelemetryStream(onUpdate, onStatus) {
  const token = getToken();
  if (!token) return null;
  const es = new EventSource(`/api/stream?token=${encodeURIComponent(token)}`);
  es.addEventListener("connected", () => onStatus && onStatus("connected"));
  es.addEventListener("telemetry_batch", (ev) => {
    try {
      const payload = JSON.parse(ev.data);
      onUpdate && onUpdate(payload);
    } catch {
      // ignore malformed SSE chunk
    }
  });
  es.onerror = () => onStatus && onStatus("reconnecting");
  return es;
}

export function showToast(msg, type = "info") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function formatTs(iso) {
  if (!iso) return "—";
  return iso.replace("T", " ").replace("+00:00", " UTC").replace("Z", " UTC").slice(0, 23);
}
