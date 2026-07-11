(function () {
  requireAuth();

  const SESSION_ID = document.querySelector("main.main").dataset.sessionId;

  /* ---------------- Ringkasan Sesi ---------------- */
  async function loadSummary() {
    const loading = document.getElementById("summary-loading");
    const grid = document.getElementById("summary-grid");
    const statusBadge = document.getElementById("session-status-badge");
    const validationResultEl = document.getElementById("validation-result");
    const validEl = document.getElementById("stat-valid");
    const validationBadge = document.getElementById("v-is-valid");

    const { ok, data } = await apiJson(`/sessions/${SESSION_ID}`);

    loading.classList.add("hidden");

    if (!ok || !data) {
      return;
    }

    // Kotak validasi selalu terlihat.
    validationResultEl.classList.remove("hidden");

    statusBadge.textContent = data.session.status;
    statusBadge.className =
      "badge " + statusBadgeClass(data.session.status);

    /* Rincian PDF */
    const pdfTotalsBox = document.getElementById("pdf-totals-box");

    if (data.pdf_totals && Object.keys(data.pdf_totals).length > 0) {
      document.getElementById("pdf-totals-tbody").innerHTML =
        Object.entries(data.pdf_totals)
          .map(([key, value]) => {
            if (Array.isArray(value)) {
              if (value.length === 0) {
                return `
                  <tr>
                    <td>${key}</td>
                    <td class="muted">(kosong)</td>
                  </tr>
                `;
              }

              const rows = value
                .map(
                  (item) => `
                    <tr>
                      <td>${item.pelanggan ?? "-"}</td>
                      <td>${formatMoney(item.nominal ?? 0)}</td>
                    </tr>
                  `
                )
                .join("");

              return `
                <tr>
                  <td>${key}</td>
                  <td>
                    <div class="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Pelanggan</th>
                            <th>Nominal</th>
                          </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                      </table>
                    </div>
                  </td>
                </tr>
              `;
            }

            return `
              <tr>
                <td>${key}</td>
                <td>
                  ${
                    typeof value === "number"
                      ? formatMoney(value)
                      : value
                  }
                </td>
              </tr>
            `;
          })
          .join("");

      pdfTotalsBox.classList.remove("hidden");
    } else {
      pdfTotalsBox.classList.add("hidden");
    }

    /* Ringkasan umum */
    document.getElementById("stat-transfer-sum").textContent =
      formatMoney(data.transfer_sum);

    document.getElementById("stat-cash-net").textContent =
      formatMoney(data.cash_net);

    /* Hasil validasi terakhir */
    if (data.validation) {
      document.getElementById("v-debit-pdf").textContent =
        formatMoney(data.validation.debit_pdf);

      document.getElementById("v-debit-ss").textContent =
        formatMoney(data.validation.debit_ss);

      document.getElementById("v-debit-diff").textContent =
        formatMoney(data.validation.debit_diff);

      document.getElementById(
        "v-debit-diff-setelah-piutang"
      ).textContent = formatMoney(
        data.validation.debit_diff_setelah_piutang
      );

      document.getElementById("v-tunai-pdf").textContent =
        formatMoney(data.validation.tunai_pdf);

      document.getElementById("v-tunai-input").textContent =
        formatMoney(data.validation.tunai_input_net);

      document.getElementById("v-tunai-diff").textContent =
        formatMoney(data.validation.tunai_diff);

      const sisaDebitLebih = Math.max(
        Number(
          data.validation.debit_diff_setelah_piutang || 0
        ),
        0
      );

      document.getElementById("v-debit-lebih").textContent =
        formatMoney(sisaDebitLebih);

      if (data.session.status === "READY") {
        // Input berubah, tetapi hasil validasi terakhir tetap ditampilkan.
        validEl.textContent = "PERLU VALIDASI ULANG";
        validEl.style.color = "var(--warning)";

        validationBadge.textContent = "HASIL TERAKHIR";
        validationBadge.className = "badge badge-belum";
      } else {
        const isValid = Boolean(data.validation.is_valid);

        validEl.textContent =
          isValid ? "VALID" : "TIDAK VALID";

        validEl.style.color =
          isValid ? "var(--primary)" : "var(--danger)";

        validationBadge.textContent =
          isValid ? "VALID" : "TIDAK VALID";

        validationBadge.className =
          "badge " + (isValid ? "badge-ok" : "badge-bad");
      }
    } else {
      // Belum pernah menjalankan validasi.
      document.getElementById("v-debit-pdf").textContent = "-";
      document.getElementById("v-debit-ss").textContent = "-";
      document.getElementById("v-debit-diff").textContent = "-";
      document.getElementById(
        "v-debit-diff-setelah-piutang"
      ).textContent = "-";
      document.getElementById("v-debit-lebih").textContent = "-";
      document.getElementById("v-tunai-pdf").textContent = "-";
      document.getElementById("v-tunai-input").textContent = "-";
      document.getElementById("v-tunai-diff").textContent = "-";

      validEl.textContent = "BELUM DIJALANKAN";
      validEl.style.color = "";

      validationBadge.textContent = "BELUM DIJALANKAN";
      validationBadge.className = "badge";
    }

    grid.classList.remove("hidden");
  }

  /* ---------------- Upload PDF ---------------- */
  const pdfForm = document.getElementById("pdf-form");
  const pdfAlert = document.getElementById("pdf-alert");
  const pdfBtn = document.getElementById("pdf-btn");

  pdfForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearAlert(pdfAlert);

    const file = document.getElementById("pdf-file").files[0];

    if (!file) {
      return;
    }

    pdfBtn.disabled = true;
    pdfBtn.innerHTML =
      '<span class="spinner"></span> Mengunggah...';

    const formData = new FormData();
    formData.append("pdf", file);

    const response = await apiFetch(
      `/sessions/${SESSION_ID}/upload-pdf`,
      {
        method: "POST",
        body: formData,
      }
    );

    pdfBtn.disabled = false;
    pdfBtn.textContent = "Upload PDF";

    if (!response) {
      return;
    }

    const data = await response.json();

    if (!response.ok) {
      showAlert(
        pdfAlert,
        data.detail || "Gagal mengunggah PDF."
      );
      return;
    }

    showAlert(pdfAlert, "PDF berhasil diproses.", "success");

    document.getElementById("pdf-preview").textContent =
      data.extracted_text_preview || "(kosong)";

    document
      .getElementById("pdf-result")
      .classList.remove("hidden");

    await loadSummary();
    await loadCredits();

    // Tidak menjalankan validasi otomatis.
  });

  /* ---------------- Upload Transfer ---------------- */
  const transferForm = document.getElementById("transfer-form");
  const transferAlert = document.getElementById("transfer-alert");
  const transferBtn = document.getElementById("transfer-btn");
  const transferResults = document.getElementById(
    "transfer-results"
  );

  transferForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearAlert(transferAlert);

    const files = document.getElementById(
      "transfer-files"
    ).files;

    if (!files.length) {
      return;
    }

    transferBtn.disabled = true;
    transferBtn.innerHTML =
      '<span class="spinner"></span> Memproses OCR...';

    const formData = new FormData();

    for (const file of files) {
      formData.append("files", file);
    }

    const response = await apiFetch(
      `/sessions/${SESSION_ID}/upload-transfers`,
      {
        method: "POST",
        body: formData,
      }
    );

    transferBtn.disabled = false;
    transferBtn.textContent = "Upload & Proses";

    if (!response) {
      return;
    }

    const data = await response.json();

    if (!response.ok) {
      showAlert(
        transferAlert,
        data.detail || "Gagal memproses bukti transfer."
      );
      return;
    }

    showAlert(
      transferAlert,
      `${data.items.length} gambar berhasil diproses.`,
      "success"
    );

    transferResults.innerHTML = data.items
      .map((item) => {
        const rows = item.entries
          .map(
            (entry) => `
              <tr>
                <td>${entry.type}</td>
                <td>${formatMoney(entry.amount)}</td>
                <td>${entry.name || "-"}</td>
                <td>${entry.note || "-"}</td>
              </tr>
            `
          )
          .join("");

        return `
          <div class="divider"></div>
          <p class="muted">
            Gambar #${item.image_id} —
            ${item.entries.length} transaksi terdeteksi
          </p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Tipe</th>
                  <th>Jumlah</th>
                  <th>Nama</th>
                  <th>Catatan</th>
                </tr>
              </thead>
              <tbody>
                ${
                  rows ||
                  `
                    <tr>
                      <td colspan="4" class="muted">
                        Tidak ada transaksi terdeteksi
                      </td>
                    </tr>
                  `
                }
              </tbody>
            </table>
          </div>
        `;
      })
      .join("");

    await loadSummary();

    // Tidak menjalankan validasi otomatis.
  });

  /* ---------------- Transaksi Kas Manual ---------------- */
  const cashTbody = document.getElementById("cash-tbody");
  const cashAlert = document.getElementById("cash-alert");

  function addCashRow(
    type = "SAFE_IN",
    amount = "",
    note = ""
  ) {
    const row = document.createElement("tr");

    row.innerHTML = `
      <td>
        <select class="cash-type">
          <option
            value="SAFE_IN"
            ${type === "SAFE_IN" ? "selected" : ""}
          >
            SAFE_IN (setor brankas)
          </option>
          <option
            value="DRAWER_OUT"
            ${type === "DRAWER_OUT" ? "selected" : ""}
          >
            DRAWER_OUT (ambil laci)
          </option>
        </select>
      </td>
      <td>
        <input
          type="number"
          class="cash-amount"
          min="0"
          value="${amount}"
        />
      </td>
      <td>
        <input
          type="text"
          class="cash-note"
          value="${note}"
          placeholder="opsional"
        />
      </td>
      <td>
        <button class="btn btn-ghost btn-sm cash-remove">
          ✕
        </button>
      </td>
    `;

    row
      .querySelector(".cash-remove")
      .addEventListener("click", () => row.remove());

    cashTbody.appendChild(row);
  }

  document
    .getElementById("cash-add-row")
    .addEventListener("click", () => addCashRow());

  addCashRow();

  document
    .getElementById("cash-save-btn")
    .addEventListener("click", async () => {
      clearAlert(cashAlert);

      const rows = Array.from(
        cashTbody.querySelectorAll("tr")
      );

      const items = rows.map((row) => ({
        type: row.querySelector(".cash-type").value,
        amount: Number(
          row.querySelector(".cash-amount").value || 0
        ),
        note:
          row.querySelector(".cash-note").value || null,
      }));

      const { ok, data } = await apiJson(
        `/sessions/${SESSION_ID}/cash-transactions`,
        {
          method: "POST",
          json: { items },
        }
      );

      if (!ok) {
        showAlert(
          cashAlert,
          (data && data.detail) ||
            "Gagal menyimpan transaksi kas."
        );
        return;
      }

      showAlert(
        cashAlert,
        "Transaksi kas tersimpan.",
        "success"
      );

      await loadSummary();

      // Tidak menjalankan validasi otomatis.
    });

  /* ---------------- Jalankan Validasi ---------------- */
  const validationAlert = document.getElementById(
    "validation-alert"
  );
  const runBtn = document.getElementById(
    "run-validation-btn"
  );

  async function executeValidation() {
    clearAlert(validationAlert);

    runBtn.disabled = true;
    runBtn.innerHTML =
      '<span class="spinner"></span> Menjalankan...';

    const { ok, data } = await apiJson(
      `/sessions/${SESSION_ID}/run-validation`,
      {
        method: "POST",
      }
    );

    runBtn.disabled = false;
    runBtn.textContent = "▶ Jalankan Validasi";

    if (!ok) {
      showAlert(
        validationAlert,
        (data && data.detail) ||
          "Gagal menjalankan validasi."
      );
      return;
    }

    document.getElementById("v-debit-pdf").textContent =
      formatMoney(data.debit_pdf);

    document.getElementById("v-debit-ss").textContent =
      formatMoney(data.debit_ss);

    document.getElementById("v-debit-diff").textContent =
      formatMoney(data.debit_diff);

    document.getElementById(
      "v-debit-diff-setelah-piutang"
    ).textContent = formatMoney(
      data.debit_diff_setelah_piutang ?? 0
    );

    document.getElementById("v-tunai-pdf").textContent =
      formatMoney(data.tunai_pdf);

    document.getElementById("v-tunai-input").textContent =
      formatMoney(data.tunai_input_net);

    document.getElementById("v-tunai-diff").textContent =
      formatMoney(data.tunai_diff);

    const sisaDebitLebih = Math.max(
      Number(data.debit_diff_setelah_piutang || 0),
      0
    );

    document.getElementById("v-debit-lebih").textContent =
      formatMoney(sisaDebitLebih);

    const badge = document.getElementById("v-is-valid");

    badge.textContent =
      data.is_valid ? "VALID" : "TIDAK VALID";

    badge.className =
      "badge " +
      (data.is_valid ? "badge-ok" : "badge-bad");

    document
      .getElementById("validation-result")
      .classList.remove("hidden");

    await loadSummary();
    await loadCredits();
  }

  runBtn.addEventListener("click", executeValidation);

  /* ---------------- Modal Penyesuaian Manual ---------------- */
  const adjModal = document.getElementById(
    "adjustment-modal"
  );
  const adjForm = document.getElementById("adj-form");
  const adjAlert = document.getElementById("adj-alert");
  const adjModeSelect = document.getElementById("adj-mode");

  const adjModeContainer = document.getElementById(
    "adj-mode-container"
  );

  const adjCreditContainer = document.getElementById(
    "adj-credit-select-container"
  );

  const adjCreditMultiToggle = document.getElementById(
    "adj-credit-multi-toggle"
  );

  const adjCreditMultiMenu = document.getElementById(
    "adj-credit-multi-menu"
  );

  const adjCreditMultiLabel = document.getElementById(
    "adj-credit-multi-label"
  );

  const adjCreditCheckboxList = document.getElementById(
    "adj-credit-checkbox-list"
  );

  const adjCreditMultipleContainer = document.getElementById(
    "adj-credit-multiple-container"
  );

  
  const adjCreditIdSelect = document.getElementById(
    "adj-credit-id"
  );

  document
    .getElementById("adjust-debit-btn")
    .addEventListener(
      "click",
      () => openAdjustmentModal("DEBIT")
    );

  document
    .getElementById("adjust-cash-btn")
    .addEventListener(
      "click",
      () => openAdjustmentModal("CASH")
    );

  function setAdjustmentModeOptions(type) {
    if (type === "CASH") {
      adjModeSelect.innerHTML = `
        <option value="CREDIT_ENTRIES">
          Alokasikan ke Beberapa Piutang
        </option>
        <option value="NOMINAL">
          Input Nominal Override Manual
        </option>
      `;

      adjModeSelect.value = "CREDIT_ENTRIES";
      return;
    }

    adjModeSelect.innerHTML = `
      <option value="CREDIT_ENTRY">
        Pilih Satu Piutang
      </option>
    `;

    adjModeSelect.value = "CREDIT_ENTRY";
  }

  function updateAdjustmentModeUI() {
    const type = document.getElementById(
      "adj-type"
    ).value;

    const mode = adjModeSelect.value;

    const multipleContainer = document.getElementById(
      "adj-credit-multiple-container"
    );

    // Sembunyikan semua pilihan piutang terlebih dahulu.
    adjCreditContainer.classList.add("hidden");
    multipleContainer.classList.add("hidden");

    // CASH ke beberapa piutang.
    if (
      type === "CASH" &&
      mode === "CREDIT_ENTRIES"
    ) {
      multipleContainer.classList.remove("hidden");
      return;
    }

    // DEBIT ke satu piutang.
    if (
      type === "DEBIT" &&
      mode === "CREDIT_ENTRY"
    ) {
      adjCreditContainer.classList.remove("hidden");
    }

    // Mode NOMINAL tidak menampilkan pilihan piutang.
  }

  function getActiveCredits(data) {
    if (!Array.isArray(data)) {
      return [];
    }

    return data.filter(
      (entry) =>
        ["OUTSTANDING", "PARTIAL"].includes(
          entry.status
        ) &&
        Number(entry.sisa || 0) > 0 &&
        entry.nama_debitur !== null &&
        entry.nama_debitur !== "null"
    );
  }

  async function fetchActiveCredits() {
    const { ok, data } = await apiJson(
      `/sessions/${SESSION_ID}/available-credits`
    );

    if (!ok || !data) {
      return {
        ok: false,
        credits: [],
      };
    }

    return {
      ok: true,
      credits: getActiveCredits(data),
    };
  }

  function renderSingleCreditOptions(credits) {
    adjCreditIdSelect.innerHTML =
      credits
        .map(
          (entry) => `
            <option value="${entry.id}">
              ${entry.nama_debitur}
              (Sisa: ${formatMoney(entry.sisa)})
            </option>
          `
        )
        .join("") ||
      `
        <option value="">
          -- Tidak ada piutang aktif --
        </option>
      `;
  }

  function renderMultipleCreditOptions(credits) {
    adjCreditCheckboxList.innerHTML =
      credits
        .map(
          (entry) => `
            <label class="credit-checkbox-item">
              <input
                type="checkbox"
                class="adj-credit-checkbox"
                value="${entry.id}"
              />

              <span class="credit-checkbox-content">
                <span class="credit-checkbox-name">
                  ${entry.nama_debitur}
                </span>

                <span class="credit-checkbox-detail">
                  Sisa ${formatMoney(entry.sisa)}
                  — ${entry.status}
                </span>
              </span>
            </label>
          `
        )
        .join("") ||
      `
        <p class="muted credit-checkbox-empty">
          Tidak ada piutang aktif.
        </p>
      `;
  }

  function updateAdjustmentFields() {
    const type = document.getElementById(
      "adj-type"
    ).value;

    const mode = adjModeSelect.value;

    adjCreditContainer.classList.add("hidden");
    adjCreditMultipleContainer.classList.add("hidden");

    if (
      type === "CASH" &&
      mode === "CREDIT_ENTRIES"
    ) {
      adjCreditMultipleContainer.classList.remove(
        "hidden"
      );
      return;
    }

    if (
      type === "DEBIT" &&
      mode === "CREDIT_ENTRY"
    ) {
      adjCreditContainer.classList.remove("hidden");
    }
  }

  adjModeSelect.addEventListener(
    "change",
    updateAdjustmentModeUI
  );

  function closeCreditMultiSelect() {
  adjCreditMultiMenu.classList.add("hidden");

  adjCreditMultiToggle.setAttribute(
    "aria-expanded",
    "false"
  );
}

function openCreditMultiSelect() {
  adjCreditMultiMenu.classList.remove("hidden");

  adjCreditMultiToggle.setAttribute(
    "aria-expanded",
    "true"
  );
}

function updateCreditMultiLabel() {
  const selected = Array.from(
    document.querySelectorAll(
      ".adj-credit-checkbox:checked"
    )
  );

  if (selected.length === 0) {
    adjCreditMultiLabel.textContent =
      "Pilih beberapa piutang";
    return;
  }

  const selectedNames = selected
    .map((checkbox) => checkbox.dataset.name)
    .filter(Boolean);

  if (selectedNames.length <= 2) {
    adjCreditMultiLabel.textContent =
      selectedNames.join(", ");
    return;
  }

  adjCreditMultiLabel.textContent =
    `${selectedNames.length} piutang dipilih`;
}

adjCreditMultiToggle.addEventListener(
  "click",
  (event) => {
    event.stopPropagation();

    const isOpen =
      adjCreditMultiToggle.getAttribute(
        "aria-expanded"
      ) === "true";

    if (isOpen) {
      closeCreditMultiSelect();
    } else {
      openCreditMultiSelect();
    }
  }
);

adjCreditMultiMenu.addEventListener(
  "click",
  (event) => {
    event.stopPropagation();
  }
);

document.addEventListener("click", () => {
  closeCreditMultiSelect();
});

adjCreditCheckboxList.addEventListener(
  "change",
  (event) => {
    if (
      event.target.classList.contains(
        "adj-credit-checkbox"
      )
    ) {
      updateCreditMultiLabel();
    }
  }
);


  async function openAdjustmentModal(type) {
    document.getElementById("adj-type").value = type;

    document.getElementById(
      "adj-modal-title"
    ).textContent =
      `Penyesuaian Manual — Selisih ${type}`;

    const amountInput = document.getElementById(
      "adj-amount"
    );

    amountInput.value = "";
    amountInput.disabled = false;
    amountInput.removeAttribute("max");
    amountInput.placeholder = "";

    delete amountInput.dataset.availableCash;

    document.getElementById("adj-note").value = "";
    clearAlert(adjAlert);

    closeCreditMultiSelect();

    adjCreditMultiLabel.textContent =
      "Pilih beberapa piutang";

    // Isi dropdown sesuai CASH atau DEBIT.
    setAdjustmentModeOptions(type);

    if (type === "CASH") {
      const {
        ok: cashLimitOk,
        data: cashLimitData,
      } = await apiJson(
        `/sessions/${SESSION_ID}/cash-adjustment-limit`
      );

      if (!cashLimitOk || !cashLimitData) {
        showAlert(
          adjAlert,
          "Gagal mengambil batas maksimal CASH."
        );
      } else {
        const availableCash = Math.max(
          Number(
            cashLimitData.available_cash || 0
          ),
          0
        );

        amountInput.max = String(availableCash);

        amountInput.dataset.availableCash =
          String(availableCash);

        amountInput.placeholder =
          `Maksimal ${formatMoney(availableCash)}`;

        // Isi otomatis sesuai sisa CASH.
        amountInput.value =
          availableCash > 0
            ? String(availableCash)
            : "";

        if (availableCash <= 0) {
          amountInput.disabled = true;

          showAlert(
            adjAlert,
            "Tidak ada sisa CASH yang dapat dialokasikan."
          );
        }
      }
    }

    document
      .getElementById("adj-mode-container")
      .classList.remove("hidden");

    const multipleContainer = document.getElementById(
      "adj-credit-multiple-container"
    );

    const checkboxList = document.getElementById(
      "adj-credit-checkbox-list"
    );

    // Sembunyikan pilihan sebelum data selesai dimuat.
    adjCreditContainer.classList.add("hidden");
    multipleContainer.classList.add("hidden");

    const { ok, data } = await apiJson(
      `/sessions/${SESSION_ID}/available-credits`
    );

    if (type === "CASH") {
      if (!ok || !Array.isArray(data)) {
        checkboxList.innerHTML = `
          <p class="muted credit-checkbox-empty">
            Gagal memuat daftar piutang.
          </p>
        `;
      } else {
        checkboxList.innerHTML =
          data
            .map(
              (entry) => `
                <label class="credit-checkbox-item">
                  <input
                    type="checkbox"
                    class="adj-credit-checkbox"
                    value="${entry.id}"
                    data-name="${entry.nama_debitur}"
                  />

                  <span class="credit-checkbox-content">
                    <span class="credit-checkbox-name">
                      ${entry.nama_debitur}
                    </span>

                    <span class="credit-checkbox-detail">
                      Sisa ${formatMoney(entry.sisa)}
                      — ${entry.status}
                      — Sesi #${entry.session_id_asal}
                      — ${entry.report_date || "-"}
                    </span>
                  </span>
                </label>
              `
            )
            .join("") ||
          `
            <p class="muted credit-checkbox-empty">
              Tidak ada piutang aktif yang tersimpan.
            </p>
          `;
      }
    }

    if (type === "DEBIT") {
      const singleCreditSelect = document.getElementById(
        "adj-credit-id"
      );

      if (!ok || !Array.isArray(data)) {
        singleCreditSelect.innerHTML = `
          <option value="">
            -- Gagal memuat piutang --
          </option>
        `;
      } else {
        singleCreditSelect.innerHTML =
          data
            .map(
              (entry) => `
                <option value="${entry.id}">
                  ${entry.nama_debitur}
                  — Sisa ${formatMoney(entry.sisa)}
                  — Sesi #${entry.session_id_asal}
                </option>
              `
            )
            .join("") ||
          `
            <option value="">
              -- Tidak ada piutang aktif --
            </option>
          `;
      }
    }

    // Tampilkan bagian yang sesuai dengan mode awal.
    updateAdjustmentModeUI();

    adjModal.classList.remove("hidden");
  }

  document
    .getElementById("adj-modal-close")
    .addEventListener(
      "click",
      () => adjModal.classList.add("hidden")
    );

  adjModal.addEventListener("click", (event) => {
    if (event.target === adjModal) {
      adjModal.classList.add("hidden");
    }
  });

  adjForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearAlert(adjAlert);

    const type = document.getElementById(
      "adj-type"
    ).value;

    const mode = adjModeSelect.value;

    const amount = Number(
      document.getElementById("adj-amount").value
    );

    const creditEntryId = adjCreditIdSelect.value;

    const note = document
      .getElementById("adj-note")
      .value
      .trim();

    const selectedCreditIds = Array.from(
      document.querySelectorAll(
        ".adj-credit-checkbox:checked"
      )
    ).map((checkbox) => Number(checkbox.value));

    if (!Number.isFinite(amount) || amount <= 0) {
      showAlert(
        adjAlert,
        "Nominal penyesuaian harus lebih dari 0."
      );
      return;
    }
      if (
        type === "CASH" &&
        mode === "CREDIT_ENTRIES"
      ) {
        const availableCash = Number(
          document
            .getElementById("adj-amount")
            .dataset.availableCash || 0
        );

        if (amount > availableCash) {
          showAlert(
            adjAlert,
            `Nominal maksimal ${formatMoney(
              availableCash
            )}.`
          );
          return;
        }
      }
    

    if (!note) {
      showAlert(
        adjAlert,
        "Catatan atau alasan wajib diisi."
      );
      return;
    }

    if (
      mode === "CREDIT_ENTRIES" &&
      selectedCreditIds.length === 0
    ) {
      showAlert(
        adjAlert,
        "Pilih minimal satu piutang."
      );
      return;
    }

    if (
      mode === "CREDIT_ENTRY" &&
      !creditEntryId
    ) {
      showAlert(
        adjAlert,
        "Pilih piutang terlebih dahulu."
      );
      return;
    }

    const submitButton = adjForm.querySelector(
      'button[type="submit"]'
    );

    const originalButtonText =
      submitButton.textContent;

    submitButton.disabled = true;
    submitButton.innerHTML =
      '<span class="spinner"></span> Menyimpan...';

    const { ok, data } = await apiJson(
      `/sessions/${SESSION_ID}/adjust-manual`,
      {
        method: "POST",
        json: {
          adjustment_type: type,
          mode,
          amount,

          credit_entry_id:
            mode === "CREDIT_ENTRY"
              ? Number(creditEntryId)
              : null,

          credit_entry_ids:
            mode === "CREDIT_ENTRIES"
              ? selectedCreditIds
              : [],

          note,
        },
      }
    );

    submitButton.disabled = false;
    submitButton.textContent = originalButtonText;

    if (!ok) {
      showAlert(
        adjAlert,
        (data && data.detail) ||
          "Gagal menerapkan penyesuaian."
      );
      return;
    }

    adjModal.classList.add("hidden");

    await loadCredits();
    await loadSummary();

    /*
      loadSummary() masih menampilkan hasil validasi lama.
      Setelah itu, timpa Selisih Tunai dengan sisa CASH terbaru.
    */
    if (
      type === "CASH" &&
      mode === "CREDIT_ENTRIES"
    ) {
      let remainingCash = data?.remaining_cash;

      /*
        Fallback jika response adjust-manual belum
        mengembalikan remaining_cash.
      */
      if (
        remainingCash === null ||
        remainingCash === undefined
      ) {
        const {
          ok: limitOk,
          data: limitData,
        } = await apiJson(
          `/sessions/${SESSION_ID}/cash-adjustment-limit`
        );

        if (limitOk && limitData) {
          remainingCash = Number(
            limitData.available_cash || 0
          );
        }
      }

      if (
        remainingCash !== null &&
        remainingCash !== undefined
      ) {
        document.getElementById(
          "v-tunai-diff"
        ).textContent = formatMoney(
          Number(remainingCash)
        );
      }
    }

    showAlert(
      validationAlert,
      "Pembayaran piutang tersimpan. " +
        "Sisa CASH sudah diperbarui. " +
        "Jalankan validasi ulang untuk menyimpan hasil akhir.",
      "success"
    );
  });

  /* ---------------- Ringkasan Kredit / Piutang ---------------- */
  const creditLoading = document.getElementById(
    "credit-loading"
  );
  const creditList = document.getElementById("credit-list");
  const creditEmpty = document.getElementById(
    "credit-empty"
  );

  async function loadCredits() {
    creditLoading.classList.remove("hidden");
    creditList.innerHTML = "";
    creditEmpty.classList.add("hidden");

    let { ok, data } = await apiJson(
      `/credits/by-session/${SESSION_ID}`
    );

    creditLoading.classList.add("hidden");

    if (!ok || !data || data.length === 0) {
      creditEmpty.classList.remove("hidden");
      return;
    }

    data = data.filter(
      (entry) =>
        entry.nama_debitur !== null &&
        entry.nama_debitur !== "null"
    );

    if (data.length === 0) {
      creditEmpty.classList.remove("hidden");
      return;
    }

    const totalAmount = data.reduce(
      (sum, entry) => sum + (entry.nominal_awal || 0),
      0
    );

    const labelSesi =
      data[0].keterangan ||
      "Auto-parsed via Simple Credit Matcher";

    creditList.innerHTML = `
      <div
        class="accordion-item open"
        id="credit-accordion-session"
      >
        <div class="accordion-head">
          <span>
            <strong>
              Sesi #${SESSION_ID} —
              ${formatMoney(totalAmount)}
            </strong>
            <span class="muted">(${labelSesi})</span>
          </span>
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

    const tbody = document.getElementById(
      "credit-entries-tbody"
    );

    tbody.innerHTML = data
      .map((entry) => {
        const statusText = entry.status;

        let badgeClass = "badge-belum";

        if (statusText === "LUNAS") {
          badgeClass = "badge-lunas";
        }

        const payButton =
          statusText === "LUNAS"
            ? ""
            : `
              <button
                class="btn btn-sm btn-accent pay-btn"
                data-name="${entry.nama_debitur}"
                data-id="${entry.id}"
              >
                Bayar
              </button>
            `;

        return `
          <tr data-entry-id="${entry.id}">
            <td>
              <strong>${entry.nama_debitur}</strong>
            </td>
            <td>
              <span class="muted">
                ${entry.keterangan || "-"}
              </span>
            </td>
            <td>${formatMoney(entry.nominal_awal)}</td>
            <td>
              <span
                style="
                  color: var(--danger);
                  font-weight: bold;
                "
              >
                ${formatMoney(entry.sisa)}
              </span>
            </td>
            <td>
              <span class="badge ${badgeClass}">
                ${statusText}
              </span>
            </td>
            <td>${payButton}</td>
          </tr>
        `;
      })
      .join("");

    const accordionHead =
      creditList.querySelector(".accordion-head");

    accordionHead.addEventListener("click", () => {
      document
        .getElementById("credit-accordion-session")
        .classList.toggle("open");
    });

    tbody.querySelectorAll(".pay-btn").forEach((button) => {
      button.addEventListener("click", () => {
        openPayModal(
          button.dataset.id,
          button.dataset.name
        );
      });
    });
  }

  /* ---------------- Modal Pembayaran Piutang ---------------- */
  const payModal = document.getElementById("pay-modal");
  const payForm = document.getElementById("pay-form");
  const payAlert = document.getElementById("pay-alert");

  function openPayModal(entryId, name) {
    document.getElementById("pay-debtor-id").value =
      entryId;

    document.getElementById("pay-debtor-name").value =
      name;

    document.getElementById("pay-amount").value = "";

    const now = new Date();

    now.setMinutes(
      now.getMinutes() - now.getTimezoneOffset()
    );

    document.getElementById("pay-datetime").value =
      now.toISOString().slice(0, 16);

    clearAlert(payAlert);
    payModal.classList.remove("hidden");
  }

  document
    .getElementById("pay-modal-close")
    .addEventListener(
      "click",
      () => payModal.classList.add("hidden")
    );

  payModal.addEventListener("click", (event) => {
    if (event.target === payModal) {
      payModal.classList.add("hidden");
    }
  });

  payForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearAlert(payAlert);

    const entryId =
      document.getElementById("pay-debtor-id").value;

    const amount = Number(
      document.getElementById("pay-amount").value
    );

    const paidAtRaw =
      document.getElementById("pay-datetime").value;

    const paidAt =
      paidAtRaw.length === 16
        ? `${paidAtRaw}:00`
        : paidAtRaw;

    const paymentMethod =
      document.getElementById("pay-method").value;

    const { ok, data } = await apiJson(
      `/credits/${entryId}/pay-manual`,
      {
        method: "POST",
        json: {
          amount,
          paid_at: paidAt,
         
          // CASH atau DEBIT dari pilihan modal.
          method: paymentMethod,
          // Sesi tempat pembayaran dilakukan.
         
          note:
          paymentMethod === "CASH"
          ? "Pembayaran manual tunai"
          : "Pembayaran manual debit",

        },
      }
    );

    if (!ok) {
      showAlert(
        payAlert,
        (data && data.detail) ||
          "Gagal menyimpan pembayaran."
      );
      return;
    }

    payModal.classList.add("hidden");

    await loadCredits();
    await loadSummary();

    // Tidak menjalankan validasi otomatis.
  });

  /* ---------------- Inisialisasi Halaman ---------------- */
  async function initPage() {
    await loadSummary();
    await loadCredits();
  }

  initPage();

  window.loadCredits = loadCredits;
})();