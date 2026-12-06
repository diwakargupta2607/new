import { apiFetch, escapeHtml, formatTs, setToken, showToast } from "../api.js";

export function renderLoginScreen(root, onSuccess) {
  root.innerHTML = `
    <div class="login-shell">
      <div class="login-hero">
        <div>
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:28px;">
            <div class="brand-mark" style="width:46px;height:46px;font-size:19px;">AI</div>
            <div>
              <div style="font-size:21px;font-weight:800;letter-spacing:0.2px;">Anarish IoT</div>
              <div style="font-size:12px;color:#22d3ee;font-weight:600;">CONNECTED APPLIANCE CLOUD</div>
            </div>
          </div>
          <span class="badge badge-cyan" style="margin-bottom:14px;">CLIENT PORTAL • AMBER GROUP</span>
          <h1 style="font-size:34px;line-height:1.18;font-weight:800;margin-bottom:16px;">
            Amber Group AC R&amp;D<br/>Field Testing &amp; IoT Monitoring
          </h1>
          <p style="font-size:15px;color:#cbd5e1;max-width:520px;line-height:1.6;">
            Centralized telemetry, live unit diagnostics, historical trend analytics, failure alerts, and OTA management for Amber Enterprises' laboratory and field trial air conditioners.
          </p>
        </div>

        <div style="background:rgba(255,255,255,0.07);border:1px solid rgba(34,211,238,0.25);border-radius:12px;padding:18px;">
          <div style="font-size:12px;font-weight:700;color:#22d3ee;margin-bottom:8px;">END-TO-END IOT ARCHITECTURE (DEMO ENVIRONMENT)</div>
          <div style="font-size:12.5px;color:#e2e8f0;line-height:1.6;">
            Amber AC Main Controller PCB → Anarish IoT Module (UART/RS485/GPIO) → Wi-Fi / MQTT TLS → Anarish IoT Cloud → R&amp;D Web Dashboard
          </div>
        </div>
      </div>

      <div class="login-panel">
        <div class="login-card">
          <h2 style="font-size:22px;font-weight:800;color:#0b1f3b;margin-bottom:4px;">Sign in to Dashboard</h2>
          <p style="font-size:13px;color:#64748b;margin-bottom:20px;">Use your Anarish IoT or Amber R&amp;D credentials</p>

          <form id="login-form">
            <div class="form-group">
              <label>Email / Username</label>
              <input class="input" type="email" id="login-email" required placeholder="name@ambergroup.in" value="navraj.sharma@ambergroup.in" />
            </div>
            <div class="form-group">
              <label>Password</label>
              <input class="input" type="password" id="login-pass" required placeholder="Enter password" value="Amber@123" />
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;font-size:12.5px;">
              <label style="display:flex;align-items:center;gap:6px;cursor:pointer;color:#475569;">
                <input type="checkbox" id="login-rem" checked /> Remember me
              </label>
              <a href="#" id="forgot-link" style="color:#0891b2;font-weight:600;text-decoration:none;">Forgot password?</a>
            </div>
            <button type="submit" class="btn btn-primary" style="width:100%;padding:10px;" id="login-btn">Sign In</button>
          </form>

          <div style="margin-top:20px;padding-top:16px;border-top:1px solid #e2e8f0;">
            <div style="font-size:11.5px;font-weight:700;color:#64748b;margin-bottom:8px;">DEMO ROLE ACCOUNTS (CLICK TO FILL)</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-outline btn-sm demo-fill" data-e="admin@anarish.io" data-p="Admin@123">Admin</button>
              <button type="button" class="btn btn-outline btn-sm demo-fill" data-e="navraj.sharma@ambergroup.in" data-p="Amber@123">R&amp;D Engineer</button>
              <button type="button" class="btn btn-outline btn-sm demo-fill" data-e="viewer@ambergroup.in" data-p="Viewer@123">Viewer</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  root.querySelectorAll(".demo-fill").forEach((b) => {
    b.onclick = () => {
      root.querySelector("#login-email").value = b.dataset.e;
      root.querySelector("#login-pass").value = b.dataset.p;
    };
  });

  root.querySelector("#forgot-link").onclick = async (e) => {
    e.preventDefault();
    const email = root.querySelector("#login-email").value.trim();
    try {
      const res = await apiFetch("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: email || "navraj.sharma@ambergroup.in" }),
      });
      showToast(res.message, "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  root.querySelector("#login-form").onsubmit = async (e) => {
    e.preventDefault();
    const email = root.querySelector("#login-email").value.trim();
    const password = root.querySelector("#login-pass").value;
    const remember_me = root.querySelector("#login-rem").checked;
    try {
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, remember_me }),
      });
      setToken(res.token, remember_me);
      showToast(`Signed in as ${res.user.name} (${res.user.role})`, "success");
      onSuccess(res.user);
    } catch (err) {
      showToast(err.message, "error");
    }
  };
}

export async function renderUsersPage(container, ctx) {
  const isAdmin = ctx.user.role === "Admin";
  if (ctx.user.role === "Viewer") {
    container.innerHTML = `<div class="card"><strong>Access Restricted:</strong> User Role Management requires R&amp;D Engineer or Admin privileges.</div>`;
    return;
  }

  async function loadUsers() {
    const res = await apiFetch("/api/users");
    container.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">User &amp; Role Management (RBAC)</div>
            <div class="card-subtitle">Manage Admin, R&amp;D Engineer, and Viewer access across Amber Group &amp; Anarish IoT</div>
          </div>
          ${isAdmin ? `<button class="btn btn-primary btn-sm" id="add-user-btn">+ Add User</button>` : `<span class="badge badge-slate">Read-only (Admin required to modify)</span>`}
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Status</th><th>Last Login</th>${isAdmin ? "<th>Actions</th>" : ""}</tr></thead>
            <tbody>
              ${res.users.map(u => `
                <tr>
                  <td class="mono">${u.id}</td>
                  <td><strong>${escapeHtml(u.name)}</strong></td>
                  <td class="mono">${escapeHtml(u.email)}</td>
                  <td>
                    ${isAdmin ? `
                      <select class="u-role-sel" data-id="${u.id}">
                        ${["Admin", "R&D Engineer", "Viewer"].map(r => `<option ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}
                      </select>
                    ` : `<span class="badge badge-navy">${escapeHtml(u.role)}</span>`}
                  </td>
                  <td>${escapeHtml(u.department)}</td>
                  <td><span class="badge ${u.status === "Active" ? "badge-green" : "badge-red"}">${escapeHtml(u.status)}</span></td>
                  <td style="font-size:11.5px;">${formatTs(u.last_login)}</td>
                  ${isAdmin ? `
                    <td>
                      <button class="btn btn-outline btn-sm u-toggle" data-id="${u.id}" data-st="${u.status}">${u.status === "Active" ? "Disable" : "Enable"}</button>
                      ${u.id !== ctx.user.id ? `<button class="btn btn-danger btn-sm u-del" data-id="${u.id}">Delete</button>` : ""}
                    </td>
                  ` : ""}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    if (isAdmin) {
      container.querySelector("#add-user-btn").onclick = () => {
        ctx.openModal("Create User Account", `
          <form id="new-user-form">
            <div class="form-group"><label>Full Name</label><input class="input" name="name" required /></div>
            <div class="form-group"><label>Email</label><input class="input" type="email" name="email" required /></div>
            <div class="form-group"><label>Initial Password</label><input class="input" type="password" name="password" value="Amber@123" required /></div>
            <div class="form-group">
              <label>Role</label>
              <select name="role"><option>R&amp;D Engineer</option><option>Viewer</option><option>Admin</option></select>
            </div>
            <div class="form-group"><label>Department</label><input class="input" name="department" value="Amber R&D" /></div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px;">
              <button type="button" class="btn btn-outline" id="u-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Create User</button>
            </div>
          </form>
        `, (m) => {
          m.querySelector("#u-cancel").onclick = ctx.closeModal;
          m.querySelector("#new-user-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(e.target).entries());
            try {
              await apiFetch("/api/users", { method: "POST", body: JSON.stringify(fd) });
              showToast(`Created user ${fd.email}`, "success");
              ctx.closeModal();
              loadUsers();
            } catch (err) {
              showToast(err.message, "error");
            }
          };
        });
      };
      container.querySelectorAll(".u-role-sel").forEach((sel) => {
        sel.onchange = async () => {
          await apiFetch(`/api/users/${sel.dataset.id}`, { method: "PATCH", body: JSON.stringify({ role: sel.value }) });
          showToast("Role updated", "success");
          loadUsers();
        };
      });
      container.querySelectorAll(".u-toggle").forEach((btn) => {
        btn.onclick = async () => {
          const next = btn.dataset.st === "Active" ? "Inactive" : "Active";
          await apiFetch(`/api/users/${btn.dataset.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
          loadUsers();
        };
      });
      container.querySelectorAll(".u-del").forEach((btn) => {
        btn.onclick = async () => {
          await apiFetch(`/api/users/${btn.dataset.id}`, { method: "DELETE" });
          showToast("User deleted", "success");
          loadUsers();
        };
      });
    }
  }

  await loadUsers();
}
