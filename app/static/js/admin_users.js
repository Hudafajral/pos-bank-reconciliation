(function () {
  requireAuth();
  requireAdmin();

  const tbody = document.getElementById("users-tbody");
  const table = document.getElementById("users-table");
  const loading = document.getElementById("users-loading");

  async function loadUsers() {
    loading.classList.remove("hidden");
    table.classList.add("hidden");

    const { ok, data } = await apiJson("/admin/users");
    loading.classList.add("hidden");
    if (!ok) return;

    tbody.innerHTML = data
      .map(
        (u) => `
      <tr>
        <td>#${u.id}</td>
        <td>${u.username}</td>
        <td>${u.email || "-"}</td>
        <td><span class="badge badge-${u.role === "ADMIN" ? "admin" : "user"}">${u.role}</span></td>
        <td>${u.is_active ? '<span class="badge badge-ok">AKTIF</span>' : '<span class="badge badge-bad">NONAKTIF</span>'}</td>
        <td>
          <button class="btn btn-sm btn-ghost reset-btn" data-id="${u.id}" data-username="${u.username}">Reset Pass</button>
          ${u.is_active ? `<button class="btn btn-sm btn-danger disable-btn" data-id="${u.id}">Nonaktifkan</button>` : ""}
        </td>
      </tr>`
      )
      .join("");
    table.classList.remove("hidden");

    tbody.querySelectorAll(".disable-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Nonaktifkan user ini?")) return;
        await apiJson(`/admin/users/${btn.dataset.id}/disable`, { method: "PATCH" });
        loadUsers();
      });
    });

    tbody.querySelectorAll(".reset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("reset-user-id").value = btn.dataset.id;
        clearAlert(document.getElementById("reset-alert"));
        document.getElementById("reset-new-password").value = "";
        document.getElementById("reset-modal").classList.remove("hidden");
      });
    });
  }

  /* Create user */
  const createForm = document.getElementById("create-user-form");
  const createAlert = document.getElementById("create-alert");

  createForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(createAlert);

    const body = {
      username: document.getElementById("u-username").value.trim(),
      password: document.getElementById("u-password").value,
      role: document.getElementById("u-role").value,
    };
    const email = document.getElementById("u-email").value.trim();
    if (email) body.email = email;

    const { ok, data } = await apiJson("/admin/users", { method: "POST", json: body });
    if (!ok) {
      showAlert(createAlert, (data && data.detail) || "Gagal menambah user.");
      return;
    }
    createForm.reset();
    showAlert(createAlert, "User berhasil dibuat.", "success");
    loadUsers();
  });

  /* Reset password modal */
  const resetModal = document.getElementById("reset-modal");
  document.getElementById("reset-modal-close").addEventListener("click", () => resetModal.classList.add("hidden"));
  resetModal.addEventListener("click", (e) => { if (e.target === resetModal) resetModal.classList.add("hidden"); });

  document.getElementById("reset-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const alertBox = document.getElementById("reset-alert");
    clearAlert(alertBox);
    const userId = document.getElementById("reset-user-id").value;
    const newPassword = document.getElementById("reset-new-password").value;

    const { ok, data } = await apiJson(`/admin/users/${userId}/reset-password`, {
      method: "POST",
      json: { new_password: newPassword },
    });

    if (!ok) {
      showAlert(alertBox, (data && data.detail) || "Gagal reset password.");
      return;
    }
    resetModal.classList.add("hidden");
  });

  loadUsers();
})();
