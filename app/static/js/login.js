(function () {
  // Jika sudah login, langsung ke dashboard
  if (getToken()) {
    window.location.href = "/dashboard";
    return;
  }

  const form = document.getElementById("login-form");
  const alertBox = document.getElementById("login-alert");
  const btn = document.getElementById("login-btn");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(alertBox);
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Masuk...';

    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;

    try {
      // /auth/login pakai OAuth2PasswordRequestForm -> harus form-urlencoded
      const body = new URLSearchParams();
      body.set("username", username);
      body.set("password", password);
      body.set("grant_type", "password");

      const res = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: body.toString(),
      });

      const data = await res.json();

      if (!res.ok) {
        showAlert(alertBox, data.detail || "Login gagal. Periksa username/password.");
        return;
      }

      // Simpan token, lalu ambil profil user dari /auth/me
      localStorage.setItem("sv_token", data.access_token);

      const meRes = await fetch("/auth/me", {
        headers: { Authorization: "Bearer " + data.access_token },
      });
      const me = await meRes.json();

      setSession(data.access_token, me);
      window.location.href = "/dashboard";
    } catch (err) {
      showAlert(alertBox, "Tidak dapat terhubung ke server.");
    } finally {
      btn.disabled = false;
      btn.textContent = "Masuk";
    }
  });
})();
