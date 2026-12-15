// Tanpa inline script agar tetap kompatibel dengan CSP (default-src 'self').
document.addEventListener("click", function (e) {
  var t = e.target.closest("[data-confirm]");
  if (t && !window.confirm(t.getAttribute("data-confirm"))) e.preventDefault();
  var p = e.target.closest("[data-toggle-pw]");
  if (p) {
    var i = document.getElementById(p.getAttribute("data-toggle-pw"));
    i.type = i.type === "password" ? "text" : "password";
    p.setAttribute("aria-label", i.type === "password" ? "Tampilkan password" : "Sembunyikan password");
  }
});

// Hitung mundur cooldown login; tombol Masuk dinonaktifkan sampai waktu habis.
(function () {
  var box = document.getElementById("cooldown");
  if (!box) return;
  var sisa = parseInt(box.getAttribute("data-sisa"), 10) || 0;
  var out = document.getElementById("cooldown-time");
  var btn = document.getElementById("login-btn");
  function render() {
    if (sisa <= 0) {
      box.hidden = true; btn.disabled = false; return;
    }
    out.textContent = sisa; btn.disabled = true; sisa -= 1; setTimeout(render, 1000);
  }
  render();
})();

setTimeout(function () {
  document.querySelectorAll(".flash.ok").forEach(function (el) {
    el.style.transition = "opacity .4s"; el.style.opacity = "0";
    setTimeout(function () { el.remove(); }, 400);
  });
}, 5000);
