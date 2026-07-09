(function () {
  requireAuth();

  const SESSION_ID = document.querySelector("main.main").dataset.sessionId;

  /* ---------------- Ringkasan Sesi ---------------- */
  async function loadSummary() {
    const loading = document.getElementById("summary-loading");
    const grid = document.getElementById("summary-grid");
    const statusBadge = document.getElementById("session-status-badge");

    const { ok, data } = await apiJson(`/sessions/${SESSION_ID}`);
    loading.classList.add("hidden");
    if (!ok) return;

    statusBadge.textContent = data.session.status;
    statusBadge.className = "badge " + statusBadgeClass(data.session.status);

    const pdfTotalsBox = document.getElementById("pdf-totals-box");
    if (data.pdf_totals && Object.keys(data.pdf_totals).length) {
      document.getElementById("pdf-totals-tbody").innerHTML = Object.entries(data.pdf_totals)
        .map(([k, v]) => {
          // debit_items_breakdown adalah array of objects (bukan angka tunggal),
          // jadi harus dirender sebagai tabel nested -- kalau dipaksa ${v} biasa,
          // JS manggil toString() ke tiap object dan hasilnya jadi literal
          // "[object Object],[object Object],..." (bug yang kemarin muncul).
          if (Array.isArray(v)) {
            if (v.length === 0) {
              return `<tr><td>${k}</td><td class="muted">(kosong)</td></tr>`;
            }
            const rows = v
              .map((item) => `<tr><td>${item.pelanggan ?? "-"}</td><td>${formatMoney(item.nominal ?? 0)}</td></tr>`)
              .join("");
            return `<tr><td>${k}</td><td>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Pelanggan</th><th>Nominal</th></tr></thead>
                  <tbody>${rows}</tbody>
                </table>
              </div>
            </td></tr>`;
          }
          return `<tr><td>${k}</td><td>${typeof v === "number" ? formatMoney(v) : v}</td></tr>`;
        })
        .join("");
      pdfTotalsBox.classList.remove("hidden");
    } else {
      pdfTotalsBox.classList.add("hidden");
    }

    document.getElementById("stat-transfer-sum").textContent = formatMoney(data.transfer_sum);
    document.getElementById("stat-cash-net").textContent = formatMoney(data.cash_net);

    const validEl = document.getElementById("stat-valid");
    if (data.validation) {
      validEl.textContent = data.validation.is_valid ? "VALID" : "TIDAK VALID";
      validEl.style.color = data.validation.is_valid ? "var(--primary)" : "var(--danger)";
    } else {
      validEl.textContent = "Belum dijalankan";
    }

    grid.classList.remove("hidden");
  }

  /* ---------------- Upload PDF ---------------- */
  const pdfForm = document.getElementById("pdf-form");
  const pdfAlert = document.getElementById("pdf-alert");
  const pdfBtn = document.getElementById("pdf-btn");

  pdfForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(pdfAlert);
    const file = document.getElementById("pdf-file").files[0];
    if (!file) return;

    pdfBtn.disabled = true;
    pdfBtn.innerHTML = '<span class="spinner"></span> Mengunggah...';

    const fd = new FormData();
    fd.append("pdf", file);

    const res = await apiFetch(`/sessions/${SESSION_ID}/upload-pdf`, { method: "POST", body: fd });
    pdfBtn.disabled = false;
    pdfBtn.textContent = "Upload PDF";

    if (!res) return;
    const data = await res.json();
    if (!res.ok) {
      showAlert(pdfAlert, data.detail || "Gagal mengunggah PDF.");
      return;
    }

    showAlert(pdfAlert, "PDF berhasil diproses.", "success");
    document.getElementById("pdf-preview").textContent = data.extracted_text_preview || "(kosong)";
    document.getElementById("pdf-result").classList.remove("hidden");

    loadSummary();
    loadCredits(); // Me-reload otomatis data kredit baru setelah upload
  });

  /* ---------------- Upload Transfers ---------------- */
  const transferForm = document.getElementById("transfer-form");
  const transferAlert = document.getElementById("transfer-alert");
  const transferBtn = document.getElementById("transfer-btn");
  const transferResults = document.getElementById("transfer-results");

  transferForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(transferAlert);
    const files = document.getElementById("transfer-files").files;
    if (!files.length) return;

    transferBtn.disabled = true;
    transferBtn.innerHTML = '<span class="spinner"></span> Memproses OCR...';

    const fd = new FormData();
    for (const f of files) fd.append("files", f);

    const res = await apiFetch(`/sessions/${SESSION_ID}/upload-transfers`, { method: "POST", body: fd });
    transferBtn.disabled = false;
    transferBtn.textContent = "Upload & Proses";

    if (!res) return;
    const data = await res.json();
    if (!res.ok) {
      showAlert(transferAlert, data.detail || "Gagal memproses bukti transfer.");
      return;
    }

    showAlert(transferAlert, `${data.items.length} gambar berhasil diproses.`, "success");
    transferResults.innerHTML = data.items
      .map((item) => {
        const rows = item.entries
          .map(
            (e) => `<tr><td>${e.type}</td><td>${formatMoney(e.amount)}</td><td>${e.name || "-"}</td><td>${e.note || "-"}</td></tr>`
          )
          .join("");
        return `
        <div class="divider"></div>
        <p class="muted">Gambar #${item.image_id} — ${item.entries.length} transaksi terdeteksi</p>
        <div class="table-wrap">
          <table><thead><tr><th>Tipe</th><th>Jumlah</th><th>Nama</th><th>Catatan</th></tr></thead>
          <tbody>${rows || '<tr><td colspan="4" class="muted">Tidak ada transaksi terdeteksi</td></tr>'}</tbody></table>
        </div>`;
      })
      .join("");

    loadSummary();
  });

  /* ---------------- Transaksi Kas Manual ---------------- */
  const cashTbody = document.getElementById("cash-tbody");
  const cashAlert = document.getElementById("cash-alert");

  function addCashRow(type = "SAFE_IN", amount = "", note = "") {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>
        <select class="cash-type">
          <option value="SAFE_IN" ${type === "SAFE_IN" ? "selected" : ""}>SAFE_IN (setor brankas)</option>
          <option value="DRAWER_OUT" ${type === "DRAWER_OUT" ? "selected" : ""}>DRAWER_OUT (ambil laci)</option>
        </select>
      </td>
      <td><input type="number" class="cash-amount" min="0" value="${amount}" /></td>
      <td><input type="text" class="cash-note" value="${note}" placeholder="opsional" /></td>
      <td><button class="btn btn-ghost btn-sm cash-remove">✕</button></td>
    `;
    tr.querySelector(".cash-remove").addEventListener("click", () => tr.remove());
    cashTbody.appendChild(tr);
  }

  document.getElementById("cash-add-row").addEventListener("click", () => addCashRow());
  addCashRow(); 

  document.getElementById("cash-save-btn").addEventListener("click", async () => {
    clearAlert(cashAlert);
    const rows = Array.from(cashTbody.querySelectorAll("tr"));
    const items = rows.map((tr) => ({
      type: tr.querySelector(".cash-type").value,
      amount: Number(tr.querySelector(".cash-amount").value || 0),
      note: tr.querySelector(".cash-note").value || null,
    }));

    const { ok, data } = await apiJson(`/sessions/${SESSION_ID}/cash-transactions`, {
      method: "POST",
      json: { items },
    });

    if (!ok) {
      showAlert(cashAlert, (data && data.detail) || "Gagal menyimpan transaksi kas.");
      return;
    }
    showAlert(cashAlert, "Transaksi kas tersimpan.", "success");
    loadSummary();
  });

  
 /* ---------------- Jalankan Validasi & Perhitungan Lebih ---------------- */
  const validationAlert = document.getElementById("validation-alert");
  const runBtn = document.getElementById("run-validation-btn");

  runBtn.addEventListener("click", async () => {
    clearAlert(validationAlert);
    runBtn.disabled = true;
    runBtn.innerHTML = '<span class="spinner"></span> Menjalankan...';

    const { ok, data } = await apiJson(`/sessions/${SESSION_ID}/run-validation`, { method: "POST" });

    runBtn.disabled = false;
    runBtn.textContent = "▶ Jalankan Validasi";

    if (!ok) {
      showAlert(validationAlert, (data && data.detail) || "Gagal menjalankan validasi.");
      return;
    }

    document.getElementById("v-debit-pdf").textContent = formatMoney(data.debit_pdf);
    document.getElementById("v-debit-ss").textContent = formatMoney(data.debit_ss);
    document.getElementById("v-debit-diff").textContent = formatMoney(data.debit_diff);
    document.getElementById("v-tunai-pdf").textContent = formatMoney(data.tunai_pdf);
    document.getElementById("v-tunai-input").textContent = formatMoney(data.tunai_input_net);
    document.getElementById("v-tunai-diff").textContent = formatMoney(data.tunai_diff);

    // 🌟 Hitung Sisa Debit Lebih (Jika hasil screenshot melebihi tuntutan PDF)
    const sisaLebih = data.debit_ss > data.debit_pdf ? (data.debit_ss - data.debit_pdf) : 0;
    document.getElementById("v-debit-lebih").textContent = formatMoney(sisaLebih);

    const badge = document.getElementById("v-is-valid");
    badge.textContent = data.is_valid ? "VALID" : "TIDAK VALID";
    badge.className = "badge " + (data.is_valid ? "badge-ok" : "badge-bad");

    document.getElementById("validation-result").classList.remove("hidden");
    loadSummary();
    loadCredits(); 
  });

  /* ---------------- Modal Intervensi Manual (Debit / Cash) ---------------- */
  const adjModal = document.getElementById("adjustment-modal");
  const adjForm = document.getElementById("adj-form");
  const adjAlert = document.getElementById("adj-alert");
  const adjModeSelect = document.getElementById("adj-mode");
  const adjCreditContainer = document.getElementById("adj-credit-select-container");

  // Aksi tombol edit di Selisih Debit
  document.getElementById("adjust-debit-btn").addEventListener("click", () => openAdjustmentModal("DEBIT"));
  // Aksi tombol edit di Selisih Tunai
  document.getElementById("adjust-cash-btn").addEventListener("click", () => openAdjustmentModal("CASH"));

  async function openAdjustmentModal(type) {
    document.getElementById("adj-type").value = type;
    document.getElementById("adj-modal-title").textContent = `Penyesuaian Manual — Selisih ${type}`;
    document.getElementById("adj-amount").value = "";
    document.getElementById("adj-note").value = "";
    clearAlert(adjAlert);

    if (type === "CASH") {
      // Selisih cash hanya boleh di-override nominal langsung
      adjModeSelect.value = "NOMINAL";
      document.getElementById("adj-mode-container").classList.add("hidden");
      adjCreditContainer.classList.add("hidden");
    } else {
      // Selisih debit bisa pilih potong credit piutang atau input nominal bebas
      document.getElementById("adj-mode-container").classList.remove("hidden");
      adjModeSelect.value = "CREDIT_ENTRY";
      
      // Ambil opsi piutang yang outstanding untuk dimasukkan ke dropdown select
      const { ok, data } = await apiJson(`/credits/by-session/${SESSION_ID}`);
      if (ok && data) {
        const activeCredits = data.filter(e => e.status == "OUTSTANDING" && e.nama_debitur !== null);
        document.getElementById("adj-credit-id").innerHTML = activeCredits
          .map(e => `<option value="${e.id}">${e.nama_debitur} (Sisa: ${formatMoney(e.sisa)})</option>`)
          .join("") || '<option value="">-- Tidak ada piutang aktif --</option>';
      }
      adjCreditContainer.classList.remove("hidden");
    }

    adjModal.classList.remove("hidden");
  }

  adjModeSelect.addEventListener("change", (e) => {
    if (e.target.value === "CREDIT_ENTRY") {
      adjCreditContainer.classList.remove("hidden");
    } else {
      adjCreditContainer.classList.add("hidden");
    }
  });

  document.getElementById("adj-modal-close").addEventListener("click", () => adjModal.classList.add("hidden"));

  adjForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(adjAlert);

    const type = document.getElementById("adj-type").value;
    const mode = adjModeSelect.value;
    const amount = Number(document.getElementById("adj-amount").value);
    const creditEntryId = document.getElementById("adj-credit-id").value;
    const note = document.getElementById("adj-note").value;

    const { ok, data } = await apiJson(`/sessions/${SESSION_ID}/adjust-manual`, {
      method: "POST",
      json: {
        adjustment_type: type,
        mode: mode,
        amount: amount,
        credit_entry_id: mode === "CREDIT_ENTRY" ? Number(creditEntryId) : null,
        note: note
      }
    });

    if (!ok) {
      showAlert(adjAlert, (data && data.detail) || "Gagal menerapkan penyesuaian.");
      return;
    }

    adjModal.classList.add("hidden");
    // Refresh semua data widget dan tabel setelah berhasil override manual
    loadSummary();
    loadCredits();
    document.getElementById("run-validation-btn").click(); // Trigger simulasi hitung ulang status validasi
  });

 /* ---------------- Ringkasan Kredit / Piutang (SISTEM BARU) ---------------- */
  const creditLoading = document.getElementById("credit-loading");
  const creditList = document.getElementById("credit-list");
  const creditEmpty = document.getElementById("credit-empty");

  async function loadCredits() {
    creditLoading.classList.remove("hidden");
    creditList.innerHTML = "";
    creditEmpty.classList.add("hidden");

    let { ok, data } = await apiJson(`/credits/by-session/${SESSION_ID}`);
    creditLoading.classList.add("hidden");

    if (!ok || !data || data.length === 0) {
      creditEmpty.classList.remove("hidden");
      return;
    }

    // 👉 1. FILTER: Buang data yang namanya 'null' atau tidak valid dari list tabel
    data = data.filter(entry => entry.nama_debitur !== null && entry.nama_debitur !== "null");

    if (data.length === 0) {
      creditEmpty.classList.remove("hidden");
      return;
    }

    // 👉 2. HITUNG TOTAL: Sekarang total hanya menghitung piutang riil yang asli dari PDF
    const totalAmount = data.reduce((sum, entry) => sum + (entry.nominal_awal || 0), 0);
    const labelSesi = data[0].keterangan || "Auto-parsed via Simple Credit Matcher";

    creditList.innerHTML = `
      <div class="accordion-item open" id="credit-accordion-session">
        <div class="accordion-head">
          <span><strong>Sesi #${SESSION_ID} — ${formatMoney(totalAmount)}</strong> <span class="muted">(${labelSesi})</span></span>
          <span class="chevron">▾</span>
        </div>
        <div class="accordion-body">
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Nama Debitur</th>
                  <th>Keterangan / Sesi</th>
                  <th>Nominal Awal</th>
                  <th>Sisa Piutang</th>
                  <th>Status</th>
                  <th>Aksi</th>
                </tr>
              </thead>
              <tbody id="credit-entries-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    const tbody = document.getElementById("credit-entries-tbody");

    // Di bawah ini otomatis hanya me-render data yang sudah bersih dari 'null'
    tbody.innerHTML = data
      .map((entry) => {
        const statusTeks = entry.status;
        
        let badgeKelas = "badge-belum";
        if (statusTeks === "LUNAS") badgeKelas = "badge-lunas";
        if (statusTeks === "PARTIAL") badgeKelas = "badge-belum"; 

        const tombolBayar = (statusTeks === "LUNAS") 
          ? "" 
          : `<button class="btn btn-sm btn-accent pay-btn" data-name="${entry.nama_debitur}" data-id="${entry.id}">Bayar</button>`;

        return `
          <tr data-entry-id="${entry.id}">
            <td><strong>${entry.nama_debitur}</strong></td>
            <td><span class="muted">${entry.keterangan || "-"}</span></td>
            <td>${formatMoney(entry.nominal_awal)}</td>
            <td><span style="color: var(--danger); font-weight: bold;">${formatMoney(entry.sisa)}</span></td>
            <td><span class="badge ${badgeKelas}">${statusTeks}</span></td>
            <td>${tombolBayar}</td>
          </tr>
        `;
      })
      .join("");

    const head = document.querySelector(".accordion-head");
    head.addEventListener("click", () => {
      document.getElementById("credit-accordion-session").classList.toggle("open");
    });

    tbody.querySelectorAll(".pay-btn").forEach((btn) => {
      btn.addEventListener("click", () => openPayModal(btn.dataset.id, btn.dataset.name));
    });
  }
  /* ---------------- Modal Pembayaran Piutang Manual ---------------- */
  const payModal = document.getElementById("pay-modal");
  const payForm = document.getElementById("pay-form");
  const payAlert = document.getElementById("pay-alert");

  function openPayModal(entryId, name) {
    document.getElementById("pay-debtor-id").value = entryId;
    document.getElementById("pay-debtor-name").value = name;
    document.getElementById("pay-amount").value = "";
    
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    document.getElementById("pay-datetime").value = now.toISOString().slice(0, 16);
    
    clearAlert(payAlert);
    payModal.classList.remove("hidden");
  }

  document.getElementById("pay-modal-close").addEventListener("click", () => payModal.classList.add("hidden"));
  payModal.addEventListener("click", (e) => {
    if (e.target === payModal) payModal.classList.add("hidden");
  });

  payForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(payAlert);

    const entryId = document.getElementById("pay-debtor-id").value;
    const amount = Number(document.getElementById("pay-amount").value);
    const paidAtRaw = document.getElementById("pay-datetime").value; 
    const paid_at = paidAtRaw.length === 16 ? paidAtRaw + ":00" : paidAtRaw;

    // Menembak endpoint backend baru: /credits/{entry_id}/pay-manual
    const { ok, data } = await apiJson(`/credits/${entryId}/pay-manual`, {
      method: "POST",
      json: { 
        amount: amount, 
        paid_at: paid_at, 
        note: "Setoran tunai via kas laci" 
      },
    });

    if (!ok) {
      showAlert(payAlert, (data && data.detail) || "Gagal menyimpan pembayaran.");
      return;
    }

    payModal.classList.add("hidden");
    loadCredits();
    loadSummary();
  });

  // Jalankan fungsi awal saat halaman dimuat
  loadSummary();
  loadCredits();
  window.loadCredits = loadCredits;
})();