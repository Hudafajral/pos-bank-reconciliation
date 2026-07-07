(function () {
  requireAuth();

  const createForm = document.getElementById("create-session-form");
  const createAlert = document.getElementById("create-alert");
  const createBtn = document.getElementById("create-btn");
  const loadingEl = document.getElementById("sessions-loading");
  const tableEl = document.getElementById("sessions-table");
  const tbody = document.getElementById("sessions-tbody");
  const emptyEl = document.getElementById("sessions-empty");

  async function loadSessions() {
    loadingEl.classList.remove("hidden");
    tableEl.classList.add("hidden");
    emptyEl.classList.add("hidden");

    const { ok, data } = await apiJson("/sessions");
    loadingEl.classList.add("hidden");

    if (!ok || !data || data.length === 0) {
      emptyEl.classList.remove("hidden");
      return;
    }

    tbody.innerHTML = data
      .map(
        (s) => `
      <tr>
        <td>#${s.id}</td>
        <td>${s.report_date}</td>
        <td><span class="badge ${statusBadgeClass(s.status)}">${s.status}</span></td>
        <td>${formatDateTime(s.created_at)}</td>
        <td><a href="/sessions-ui/${s.id}" class="btn btn-sm btn-ghost">Buka →</a></td>
      </tr>`
      )
      .join("");
    tableEl.classList.remove("hidden");
  }

  createForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(createAlert);
    const report_date = document.getElementById("report_date").value;
    if (!report_date) return;

    createBtn.disabled = true;
    createBtn.innerHTML = '<span class="spinner"></span> Membuat...';

    const { ok, data } = await apiJson("/sessions", {
      method: "POST",
      json: { report_date },
    });

    createBtn.disabled = false;
    createBtn.textContent = "+ Buat Sesi";

    if (!ok) {
      showAlert(createAlert, (data && data.detail) || "Gagal membuat sesi.");
      return;
    }

    window.location.href = "/sessions-ui/" + data.id;
  });

  loadSessions();
})();
