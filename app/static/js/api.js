/* api.js — lapisan komunikasi ke backend FastAPI yang sudah ada.
   Tidak ada endpoint baru di sini, hanya wrapper fetch + auth token. */

const TOKEN_KEY = "sv_token";
const USER_KEY = "sv_user";

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function getUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY));
  } catch (e) {
    return null;
  }
}

function setSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

function requireAuth() {
  if (!getToken()) {
    window.location.href = "/login";
  }
}

function requireAdmin() {
  const u = getUser();
  if (!u || u.role !== "ADMIN") {
    window.location.href = "/dashboard";
  }
}

/**
 * Wrapper fetch ke API backend.
 * options.json -> otomatis di-stringify + set Content-Type application/json
 * options.form -> FormData mentah (untuk upload file), header dibiarkan browser yang set
 */
async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = options.headers ? { ...options.headers } : {};

  if (token) headers["Authorization"] = "Bearer " + token;

  let body = options.body;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }

  const res = await fetch(path, {
    method: options.method || "GET",
    headers,
    body,
  });

  if (res.status === 401) {
    clearSession();
    window.location.href = "/login";
    return null;
  }
  return res;
}

async function apiJson(path, options = {}) {
  const res = await apiFetch(path, options);
  if (!res) return { ok: false, data: null, status: 0 };
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null;
  }
  return { ok: res.ok, data, status: res.status };
}

function formatMoney(n) {
  const val = Number(n || 0);
  return "Rp " + val.toLocaleString("id-ID");
}

function formatDateTime(s) {
  if (!s) return "-";
  const d = new Date(s);
  if (isNaN(d.getTime())) return s;
  return d.toLocaleString("id-ID", {
    day: "2-digit", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

function statusBadgeClass(status) {
  switch (status) {
    case "DRAFT": return "badge-draft";
    case "READY": return "badge-ready";
    case "VALIDATED": return "badge-validated";
    default: return "badge-user";
  }
}

function showAlert(container, message, type = "error") {
  container.innerHTML =
    `<div class="alert alert-${type === "error" ? "error" : "success"}">${message}</div>`;
}

function clearAlert(container) {
  container.innerHTML = "";
}

/* ---------- Navbar umum (dipakai semua halaman via base.html) ---------- */
function initNavbar() {
  const user = getUser();
  const userLabel = document.getElementById("nav-user-label");
  const adminOnlyEls = document.querySelectorAll(".admin-only");
  const logoutBtn = document.getElementById("nav-logout-btn");

  if (user && userLabel) {
    userLabel.innerHTML = `<b>${user.username}</b> <span class="badge badge-${user.role === "ADMIN" ? "admin" : "user"}">${user.role}</span>`;
  }

  adminOnlyEls.forEach((el) => {
    el.style.display = user && user.role === "ADMIN" ? "" : "none";
  });

  if (logoutBtn) {
    logoutBtn.addEventListener("click", async (e) => {
      e.preventDefault();
      await apiFetch("/auth/logout", { method: "POST" });
      clearSession();
      window.location.href = "/login";
    });
  }
}

document.addEventListener("DOMContentLoaded", initNavbar);
