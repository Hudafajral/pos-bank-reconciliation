(function () {
  requireAuth();

  const SESSION_ID = document.querySelector("main.main").dataset.sessionId;

  /* ---------------- Ringkasan sesi ---------------- */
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
        .map(([k, v]) => `<tr><td>${k}</td><td>${typeof v === "number" ? formatMoney(v) : v}</td></tr>`)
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
    loadCredits();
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

  /* ---------------- Cash Transactions ---------------- */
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
  addCashRow(); // baris awal biar user langsung bisa isi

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

  /* ---------------- Run Validation ---------------- */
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

    const badge = document.getElementById("v-is-valid");
    badge.textContent = data.is_valid ? "VALID" : "TIDAK VALID";
    badge.className = "badge " + (data.is_valid ? "badge-ok" : "badge-bad");

    document.getElementById("validation-result").classList.remove("hidden");
    loadSummary();
  });

  /* ---------------- Credit summary & debtors ---------------- */
  const creditLoading = document.getElementById("credit-loading");
  const creditList = document.getElementById("credit-list");
  const creditEmpty = document.getElementById("credit-empty");

  async function loadCredits() {
    creditLoading.classList.remove("hidden");
    creditList.innerHTML = "";
    creditEmpty.classList.add("hidden");

    const { ok, data } = await apiJson(`/credits/by-date?session_id=${SESSION_ID}`);
    creditLoading.classList.add("hidden");

    if (!ok || !data || data.length === 0) {
      creditEmpty.classList.remove("hidden");
      return;
    }

    creditList.innerHTML = data
      .map(
        (c) => `
      <div class="accordion-item" data-credit-id="${c.id}">
        <div class="accordion-head">
          <span>${c.date} — ${formatMoney(c.total_amount)} ${c.note ? `<span class="muted">(${c.note})</span>` : ""}</span>
          <span class="chevron">▾</span>
        </div>
        <div class="accordion-body">
          <div class="muted debtors-loading">Memuat piutang...</div>
          <div class="table-wrap debtors-table hidden">
            <table><thead><tr><th>Nama</th><th>Jumlah</th><th>Status</th><th></th></tr></thead>
            <tbody></tbody></table>
          </div>
        </div>
      </div>`
      )
      .join("");

    creditList.querySelectorAll(".accordion-item").forEach((item) => {
      const head = item.querySelector(".accordion-head");
      head.addEventListener("click", async () => {
        const wasOpen = item.classList.contains("open");
        creditList.querySelectorAll(".accordion-item").forEach((i) => i.classList.remove("open"));
        if (wasOpen) return;
        item.classList.add("open");

        const debtorsTable = item.querySelector(".debtors-table");
        const debtorsLoading = item.querySelector(".debtors-loading");
        if (debtorsTable.dataset.loaded === "1") return;

        const creditId = item.dataset.creditId;
        const { ok, data: debtors } = await apiJson(`/credits/${creditId}/debtors`);
        debtorsLoading.classList.add("hidden");
        if (!ok) return;

        // === GANTI TOTAL MENJADI INI ===
        debtorsTable.querySelector("tbody").innerHTML = debtors
          .map((d) => {
            // 1. Cek secara paksa apakah nama mengandung kata UMUM atau CASH
            const isUmumCash = d.name.toLowerCase().includes("umum") || d.name.toLowerCase().includes("cash");
            
            // 2. Jika iya, paksa statusnya jadi BELUM_LUNAS dan pakai kelas CSS warna kuning (badge-belum)
            const statusTeks = isUmumCash ? "BELUM_LUNAS" : d.status;
            const badgeKelas = (statusTeks === "LUNAS") ? "badge-lunas" : "badge-belum";
            
            // 3. Jika statusnya bukan LUNAS (termasuk UMUM/CASH yang kita paksa), munculkan tombol Bayar
            const tombolBayar = (statusTeks === "LUNAS") 
              ? "" 
              : `<button class="btn btn-sm btn-accent pay-btn" data-name="${d.name}" data-id="${d.id}">Bayar</button>`;

            return `
          <tr data-debtor-id="${d.id}">
            <td>${d.name}</td>
            <td>${formatMoney(d.amount)}</td>
            <td><span class="badge ${badgeKelas}">${statusTeks}</span></td>
            <td>${tombolBayar}</td>
          </tr>`;
          })
          .join("");

        debtorsTable.dataset.loaded = "1";
        debtorsTable.classList.remove("hidden");

        debtorsTable.querySelectorAll(".pay-btn").forEach((btn) => {
          btn.addEventListener("click", () => openPayModal(btn.dataset.id, btn.dataset.name, creditId));
        });
      });
    });
  }

  /* ---------------- Pay debtor modal ---------------- */
  const payModal = document.getElementById("pay-modal");
  const payForm = document.getElementById("pay-form");
  const payAlert = document.getElementById("pay-alert");
  let activeCreditId = null;

  function openPayModal(debtorId, name, creditId) {
    activeCreditId = creditId;
    document.getElementById("pay-debtor-id").value = debtorId;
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

    const debtorId = document.getElementById("pay-debtor-id").value;
    const method = document.getElementById("pay-method").value;
    const amount = Number(document.getElementById("pay-amount").value);
    const paidAtRaw = document.getElementById("pay-datetime").value; // "YYYY-MM-DDTHH:MM"
    const paid_at = paidAtRaw.length === 16 ? paidAtRaw + ":00" : paidAtRaw;

    const { ok, data } = await apiJson(`/credits/debtors/${debtorId}/pay`, {
      method: "POST",
      json: { method, amount, paid_at },
    });

    if (!ok) {
      showAlert(payAlert, (data && data.detail) || "Gagal menyimpan pembayaran.");
      return;
    }

    payModal.classList.add("hidden");
    // reset cache supaya baris debtor di-refresh
    document.querySelectorAll(".debtors-table").forEach((t) => (t.dataset.loaded = ""));
    loadCredits();
  });

  loadSummary();
  loadCredits();
  window.loadCredits = loadCredits;
})();
