document.addEventListener("DOMContentLoaded", function () {
  requireAuth();

  const tbody = document.getElementById("credits-list-tbody");
  if (!tbody) return;

  function statusBadge(status) {
    if (status === "LUNAS") {
      return `<span style="background: #065f46; color: #34d399; padding: 0.25rem 0.5rem; border-radius: 4px; font-size: 0.75rem; font-weight: bold;">LUNAS</span>`;
    }
    if (status === "PARTIAL") {
      return `<span style="background: #1e3a8a; color: #93c5fd; padding: 0.25rem 0.5rem; border-radius: 4px; font-size: 0.75rem; font-weight: bold;">PARTIAL</span>`;
    }
    return `<span style="background: #78350f; color: #fcd34d; padding: 0.25rem 0.5rem; border-radius: 4px; font-size: 0.75rem; font-weight: bold;">OUTSTANDING</span>`;
  }

  async function loadAllCredits() {
    // 👉 Pakai apiJson() dari api.js, bukan fetch manual -- otomatis kirim
    // header Authorization yang benar (token diambil dari key "sv_token")
    // dan otomatis redirect ke /login kalau sesi habis (401).
    const { ok, data } = await apiJson("/credits/");

    if (!ok) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted" style="text-align: center; color: #ef4444;">Gagal mengambil data credit dari server.</td></tr>`;
      return;
    }

    if (!Array.isArray(data) || data.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted" style="text-align: center;">Tidak ada data piutang/credit yang tersimpan.</td></tr>`;
      return;
    }

    tbody.innerHTML = data
      .map((item) => `
        <tr>
          <td><strong>${item.nama_debitur || "Tanpa Nama"}</strong></td>
          <td>${formatMoney(item.nominal_awal)}</td>
          <td style="color: ${item.sisa > 0 ? "#f59e0b" : "#34d399"}; font-weight: bold;">${formatMoney(item.sisa)}</td>
          <td>${statusBadge(item.status)}</td>
          <td class="muted">${formatDateTime(item.tanggal_dibuat)}</td>
          <td class="muted">${formatDateTime(item.tanggal_lunas)}</td>
          <td><span style="font-size: 0.85rem;">${item.keterangan || "-"}</span></td>
        </tr>
      `)
      .join("");
  }

  loadAllCredits();
});