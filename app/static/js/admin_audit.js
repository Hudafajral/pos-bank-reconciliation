(function () {
  requireAuth();
  requireAdmin();

  const loading = document.getElementById("audit-loading");
  const table = document.getElementById("audit-table");
  const tbody = document.getElementById("audit-tbody");
  const empty = document.getElementById("audit-empty");

  async function loadAudit() {
    const { ok, data } = await apiJson("/admin/audit");
    loading.classList.add("hidden");

    if (!ok || !data || data.length === 0) {
      empty.classList.remove("hidden");
      return;
    }

    tbody.innerHTML = data
      .map(
        (l) => `
      <tr>
        <td>${formatDateTime(l.created_at)}</td>
        <td>${l.user_id ?? "-"}</td>
        <td><code>${l.action}</code></td>
        <td><pre style="white-space:pre-wrap;font-size:.78rem;color:var(--text-muted);margin:0">${JSON.stringify(l.payload_json)}</pre></td>
      </tr>`
      )
      .join("");
    table.classList.remove("hidden");
  }

  loadAudit();
})();
