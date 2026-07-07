(function () {
  requireAuth();
  requireAdmin();

  const loading = document.getElementById("settings-loading");
  const form = document.getElementById("settings-form");
  const alertBox = document.getElementById("settings-alert");

  async function loadSettings() {
    const { ok, data } = await apiJson("/admin/settings");
    loading.classList.add("hidden");
    if (!ok) {
      showAlert(alertBox, "Gagal memuat pengaturan.");
      return;
    }
    document.getElementById("s-tolerance").value = data.tolerance;
    document.getElementById("s-payment-mode").value = data.payment_mode;
    document.getElementById("s-pdf-template").value = JSON.stringify(data.pdf_template_json || {}, null, 2);
    form.classList.remove("hidden");
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(alertBox);

    let pdfTemplate;
    try {
      pdfTemplate = JSON.parse(document.getElementById("s-pdf-template").value || "{}");
    } catch (err) {
      showAlert(alertBox, "Format JSON template PDF tidak valid.");
      return;
    }

    const body = {
      tolerance: Number(document.getElementById("s-tolerance").value),
      payment_mode: document.getElementById("s-payment-mode").value,
      pdf_template_json: pdfTemplate,
    };

    const { ok, data } = await apiJson("/admin/settings", { method: "PUT", json: body });
    if (!ok) {
      showAlert(alertBox, (data && data.detail) || "Gagal menyimpan pengaturan.");
      return;
    }
    showAlert(alertBox, "Pengaturan berhasil disimpan.", "success");
  });

  loadSettings();
})();
