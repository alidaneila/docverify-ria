/* Interaksi: sambutan, unggah, progres, laporan. Tanpa pustaka luar. */
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var kurang = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Sambutan: kereta "berangkat" lalu masuk */
  var fm = $("#fm"), sb = $("#sambutan");
  if (fm && sb) {
    fm.addEventListener("submit", function (e) {
      if (kurang) return;
      e.preventDefault();
      sb.classList.add("berangkat");
      setTimeout(function () { fm.submit(); }, 1000);
    });
  }

  /* 2. Zona unggah */
  var zona = $("#zona"), pdf = $("#pdf"), kirim = $("#kirim");
  if (zona && pdf) {
    var tampil = function () {
      var f = pdf.files && pdf.files[0];
      if (f) {
        $("#nb").textContent = f.name + " (" + (f.size / 1048576).toFixed(1) + " MB)";
        zona.classList.add("ada"); kirim.disabled = false;
      } else { zona.classList.remove("ada"); kirim.disabled = true; }
    };
    pdf.addEventListener("change", tampil);
    ["dragenter", "dragover"].forEach(function (ev) {
      zona.addEventListener(ev, function (e) { e.preventDefault(); zona.classList.add("tarik"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      zona.addEventListener(ev, function (e) { e.preventDefault(); zona.classList.remove("tarik"); });
    });
    zona.addEventListener("drop", function (e) {
      var fl = e.dataTransfer && e.dataTransfer.files;
      if (fl && fl.length && /\.pdf$/i.test(fl[0].name)) { pdf.files = fl; tampil(); }
    });
    $("#fu").addEventListener("submit", function () {
      kirim.disabled = true; $("span", kirim).textContent = "Mengunggah...";
    });
  }

  /* 3. Progres pemeriksaan */
  if (window.PROGRESS_URL) {
    var jp = $("#jp"), t0 = Date.now(), tampilPct = 0;
    var steps = $$("#tahap li");
    var perbarui = function (p, msg, galat) {
      p = Math.max(0, Math.min(100, p));
      jp.style.setProperty("--p", (p / 100).toFixed(3));
      $("#msg").textContent = msg; if (galat) $("#msg").style.color = "#c42d2d";
      var step = setInterval(function () {
        if (tampilPct === p) { clearInterval(step); return; }
        tampilPct += tampilPct < p ? 1 : -1; $("#pct").textContent = tampilPct;
      }, 14);
      var aktif = -1;
      steps.forEach(function (li, i) { if (p >= +li.dataset.at) aktif = i; });
      steps.forEach(function (li, i) {
        li.className = (p >= 100 || i < aktif) ? "selesai" : (i === aktif ? "jalan" : "");
      });
    };
    var jam = setInterval(function () { $("#wk").textContent = Math.round((Date.now() - t0) / 1000); }, 500);
    (function tick() {
      fetch(window.PROGRESS_URL, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
        if (d.pct < 0) { perbarui(0, d.msg, true); clearInterval(jam); return; }
        perbarui(d.pct, d.msg);
        if (d.done) { clearInterval(jam); setTimeout(function () { location.reload(); }, 900); }
        else setTimeout(tick, 1500);
      }).catch(function () { setTimeout(tick, 3000); });
    })();
  }

  /* 4. Laporan */
  $$("[data-count]").forEach(function (el) {
    var n = +el.dataset.count; if (kurang || !n) return;
    var t = 0; el.textContent = 0;
    var iv = setInterval(function () { t += Math.max(1, Math.round(n / 14)); if (t >= n) { t = n; clearInterval(iv); } el.textContent = t; }, 40);
  });
  var sorot = function (el) {
    if (!el) return; el.scrollIntoView({ behavior: kurang ? "auto" : "smooth", block: "center" });
    el.classList.remove("sorot"); void el.offsetWidth; el.classList.add("sorot");
  };
  $$(".gerbong").forEach(function (g) {
    g.addEventListener("click", function () {
      var iso = g.dataset.tgl;
      sorot(document.getElementById("tgl-" + iso) || document.getElementById("row-" + iso));
    });
  });
  var lv = "ALL", kri = 0;
  var terapkan = function () {
    var tampilTotal = 0;
    $$(".hari-g").forEach(function (g) {
      var ada = 0;
      $$(".temuan", g).forEach(function (t) {
        var ok = (lv === "ALL" || t.dataset.level === lv) && (kri === 0 || +t.dataset.kri === kri);
        t.classList.toggle("hidden", !ok); if (ok) ada++;
      });
      g.classList.toggle("hidden", ada === 0); tampilTotal += ada;
    });
    var ks = $("#kosong-saring"); if (ks) ks.classList.toggle("hidden", tampilTotal !== 0 || !$$(".hari-g").length);
    var kt = $("#ket-saring"); if (kt) kt.textContent = kri ? "Menyaring kriteria " + kri + " (klik kartunya lagi untuk membatalkan)" : "";
  };
  $$(".chip[data-lv]").forEach(function (c) {
    c.addEventListener("click", function () {
      $$(".chip[data-lv]").forEach(function (x) { x.classList.remove("aktif"); });
      c.classList.add("aktif"); lv = c.dataset.lv; terapkan();
    });
  });
  $$(".kri").forEach(function (k) {
    k.addEventListener("click", function () {
      var n = +k.dataset.kri; kri = (kri === n) ? 0 : n;
      $$(".kri").forEach(function (x) { x.classList.toggle("aktif", +x.dataset.kri === kri); });
      terapkan();
      var tujuan = document.querySelector(".saring"); if (tujuan) sorot(tujuan);
    });
  });
  var goT = $("#go-t");
  var hitung = function () {
    var cbs = $$(".flag-cb"), n = 0;
    cbs.forEach(function (x) { var k = x.closest(".kartu-hari"); if (k) k.classList.toggle("tanda", x.checked); if (x.checked) n++; });
    if (goT) goT.textContent = n ? ("Simpan: " + n + " hari bermasalah") : "Konfirmasi dokumen 100% benar";
  };
  $$(".flag-cb").forEach(function (x) { x.addEventListener("change", hitung); });
})();
