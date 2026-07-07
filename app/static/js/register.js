(function () {
  const form = document.getElementById("register-form");
  const alertBox = document.getElementById("register-alert");
  const btn = document.getElementById("register-btn");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert(alertBox);

    const username = document.getElementById("username").value.trim();
    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;
    const passwordConfirm = document.getElementById("password_confirm").value;

    if (password !== passwordConfirm) {
      showAlert(alertBox, "Password dan konfirmasi password tidak sama.");
      return;
    }

    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Mendaftar...';

    try {
      const res = await fetch("/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, email, password }),
      });

      const data = await res.json();

      if (!res.ok) {
        showAlert(alertBox, data.detail || "Registrasi gagal. Coba lagi.");
        return;
      }

      // Berhasil daftar -> arahkan ke halaman login
      window.location.href = "/login";
    } catch (err) {
      showAlert(alertBox, "Tidak dapat terhubung ke server.");
    } finally {
      btn.disabled = false;
      btn.textContent = "Daftar";
    }
  });
})();