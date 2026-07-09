(function () {
  requireAuth();

  const createForm = document.getElementById("create-session-form");
  const createAlert = document.getElementById("create-alert");
  const createBtn = document.getElementById("create-btn");
  const loadingEl = document.getElementById("sessions-loading");
  const tableEl = document.getElementById("sessions-table");
  const tbody = document.getElementById("sessions-tbody");
  const emptyEl = document.getElementById("sessions-empty");

  /* ---------------- Memuat Riwayat Sesi ---------------- */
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
      <tr id="session-row-${s.id}">
        <td>#${s.id}</td>
        <td>${s.report_date}</td>
        <td><span class="badge ${statusBadgeClass(s.status)}">${s.status}</span></td>
        <td>${formatDateTime(s.created_at)}</td>
        <td>
          <div style="display: flex; gap: var(--space-xs);">
            <a href="/sessions-ui/${s.id}" class="btn btn-sm btn-ghost">Buka →</a>
            <button class="btn btn-sm btn-danger delete-session-btn" data-id="${s.id}" style="background: var(--danger); color: white; border: none; padding: 0.25rem 0.5rem; border-radius: 4px; cursor: pointer;">Hapus</button>
          </div>
        </td>
      </tr>`
      )
      .join("");
    tableEl.classList.remove("hidden");

    // Pasang event listener ke seluruh tombol hapus yang baru di-render di tabel
    tbody.querySelectorAll(".delete-session-btn").forEach((btn) => {
      btn.addEventListener("click", () => handleDeleteSession(btn.dataset.id));
    });
  }

  /* ---------------- Fungsi Aksi Hapus Sesi & Reset Kredit ---------------- */
  async function handleDeleteSession(sessionId) {
    const konfirmasi = confirm(`Apakah kamu yakin ingin menghapus Sesi #${sessionId}? Semua data piutang ("Tanpa Nama" dll) dan riwayat pembayaran pada sesi ini akan DI-RESET TOTAL.`);
    if (!konfirmasi) return;

    const { ok, data } = await apiJson(`/sessions/${sessionId}`, {
      method: "DELETE"
    });

    if (!ok) {
      alert((data && data.detail) || "Gagal menghapus sesi.");
      return;
    }

    alert(`Sesi #${sessionId} berhasil dihapus.`);
    
    // Sinkronisasi ulang tabel dan box total sisa credit secara real-time
    loadSessions();
    loadCreditSummaryWidget();
  }

  /* ---------------- Membuat Sesi Baru ---------------- */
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

  /* ---------------- Widget Total Sisa Kredit Navbar ---------------- */
  async function loadCreditSummaryWidget() {
    const totalEl = document.getElementById("widget-total-outstanding");
    
    // Jika elemen belum ter-render sempurna oleh browser, hentikan proses agar tidak error
    if (!totalEl) {
      console.warn("Elemen widget-total-outstanding belum siap di DOM.");
      return;
    }

    const { ok, data } = await apiJson("/credits/summary");
    if (!ok || !data) return;

    if (data.total_outstanding !== undefined) {
      totalEl.textContent = formatMoney(data.total_outstanding);
    }
  }

  // PASTIKAN SEMUA KOMPONEN SELESAI DI-RENDER SEBELUM MENGISI DATA
  window.addEventListener("load", () => {
    loadSessions();
    loadCreditSummaryWidget();
  });
})();