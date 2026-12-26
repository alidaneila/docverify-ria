"""Aplikasi web verifikasi dokumen IO personil (jalan lokal, data tidak keluar dari komputer)."""
import csv
import io
import json
import os
import re
import shutil
import threading
from datetime import datetime
from functools import wraps

from flask import (Flask, Response, abort, flash, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)

import config
from verifier.checks import run_verification

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ganti-dengan-kunci-acak")
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024
import hmac

@app.before_request
def cek_sandi():
    pw = os.environ.get("APP_PASSWORD")
    if not pw:
        if os.environ.get("RAILWAY_ENVIRONMENT_NAME"):
            return Response("APP_PASSWORD belum diset", 503)
        return None  # lokal tetap tanpa password
    auth = request.authorization
    if not auth or not hmac.compare_digest((auth.password or "").encode(), pw.encode()):
        return Response("Perlu login", 401, {"WWW-Authenticate": 'Basic realm="IO"'})
os.makedirs(config.DATA_DIR, exist_ok=True)
os.makedirs(config.SIAP_UPLOAD_DIR, exist_ok=True)

PROGRESS = {}
LV_ORDER = {"ERROR": 0, "WARN": 1, "INFO": 2}


# ---------------------------------------------------------------- sambutan (pintu masuk)
def salam():
    h = datetime.now().hour
    return "pagi" if 4 <= h < 11 else "siang" if 11 <= h < 15 else "sore" if 15 <= h < 18 else "malam"


def wajib_masuk(fn):
    """Halaman aplikasi hanya terbuka setelah menekan 'Masuk' di halaman sambutan (tanpa akun/kata sandi)."""
    @wraps(fn)
    def wrap(*a, **kw):
        if not session.get("masuk"):
            if request.path.startswith("/api/"):
                return jsonify({"pct": 0, "msg": "Sesi berakhir", "done": False}), 401
            return redirect(url_for("sambutan"))
        return fn(*a, **kw)
    return wrap


@app.route("/")
def sambutan():
    return render_template("welcome.html", waktu=salam(), sudah=bool(session.get("masuk")))


@app.route("/masuk", methods=["POST"])
def masuk():
    session["masuk"] = True
    return redirect(url_for("beranda"))


@app.route("/keluar")
def keluar():
    session.clear()
    return redirect(url_for("sambutan"))


# ---------------------------------------------------------------- utilitas
def _job_dir(job):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", job):
        abort(404)
    p = os.path.join(config.DATA_DIR, job)
    if not os.path.isdir(p):
        abort(404)
    return p


def _load(job):
    p = os.path.join(_job_dir(job), "result.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def _decision(job):
    p = os.path.join(_job_dir(job), "keputusan.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def kriteria_of(t):
    j = t["judul"].lower()
    if "smartcard" in j:
        return 1
    if "serah terima" in j:
        return 4
    if "daftar hadir" in j or t["kode"] == "T14" or "cuti" in j or "format penulisan tanggal" in j or "halaman untuk tanggal" in j or "lebih dari satu kali" in j:
        return 2
    return 3


KRITERIA = {1: "Smartcard aktif dan sesuai jabatan", 2: "Jadwal dan kelengkapan hari dalam bulan",
            3: "Foto kegiatan: tanggal, nama jalan, dan lokasi", 4: "Serah terima: terbaca dan tidak buram"}


def _worker(job, pdf):
    jd = os.path.join(config.DATA_DIR, job)

    def prog(p, m):
        PROGRESS[job] = {"pct": p, "msg": m}
        json.dump(PROGRESS[job], open(os.path.join(jd, "progress.json"), "w", encoding="utf-8"), ensure_ascii=False)
    try:
        run_verification(pdf, jd, prog)
    except Exception as e:  # tampilkan galat di halaman progres
        PROGRESS[job] = {"pct": -1, "msg": f"Gagal memproses: {e}"}
        json.dump(PROGRESS[job], open(os.path.join(jd, "progress.json"), "w", encoding="utf-8"), ensure_ascii=False)


# ---------------------------------------------------------------- halaman aplikasi
@app.route("/beranda")
@wajib_masuk
def beranda():
    jobs = []
    for d in sorted(os.listdir(config.DATA_DIR), reverse=True):
        rp = os.path.join(config.DATA_DIR, d, "result.json")
        if os.path.exists(rp):
            r = json.load(open(rp, encoding="utf-8"))
            if not r.get("hari"):
                continue
            dec = _decision(d)
            jobs.append({"id": d, "meta": r["meta"], "n_error": r.get("n_error", 0), "n_warn": r.get("n_warn", 0),
                         "status": dec["status"] if dec else r["status"]})
    return render_template("index.html", jobs=jobs[:30], waktu=salam())


@app.route("/upload", methods=["POST"])
@wajib_masuk
def upload():
    f = request.files.get("pdf")
    if not f or not f.filename.lower().endswith(".pdf"):
        flash("Pilih berkas PDF.")
        return redirect(url_for("beranda"))
    stem = re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(f.filename)[0])[:40] or "dok"
    job = f"{datetime.now():%Y%m%d_%H%M%S}_{stem}"
    jd = os.path.join(config.DATA_DIR, job)
    os.makedirs(jd, exist_ok=True)
    pdf = os.path.join(jd, "input.pdf")
    f.save(pdf)
    PROGRESS[job] = {"pct": 0, "msg": "Menunggu"}
    threading.Thread(target=_worker, args=(job, pdf), daemon=True).start()
    return redirect(url_for("job", job=job))


@app.route("/api/job/<job>/progress")
@wajib_masuk
def api_progress(job):
    _job_dir(job)
    if os.path.exists(os.path.join(config.DATA_DIR, job, "result.json")):
        return {"pct": 100, "msg": "Selesai", "done": True}
    p = PROGRESS.get(job)
    if not p:
        pp = os.path.join(config.DATA_DIR, job, "progress.json")
        p = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else {"pct": 0, "msg": "Menunggu"}
    return {**p, "done": False}


@app.route("/job/<job>")
@wajib_masuk
def job(job):
    r = _load(job)
    if r is None:
        return render_template("progress.html", job=job)
    if not r.get("hari"):
        return render_template("report.html", r=r, job=job, groups=[], krit=[], dec=None, infos=[], day_map={})
    dec = _decision(job)
    temuan = sorted(r["temuan"], key=lambda t: (t["tanggal"] or "0000", LV_ORDER[t["level"]]))
    for t in temuan:
        t["kri"] = kriteria_of(t)
    by_day = {}
    for t in temuan:
        by_day.setdefault(t["tanggal"], []).append(t)
    groups = []
    for k in sorted(by_day, key=lambda x: (x is not None, x or "")):
        items = [t for t in by_day[k] if t["level"] in ("ERROR", "WARN")]
        if items:
            groups.append({"key": k, "label": items[0]["tgl_label"], "rows": sorted(items, key=lambda t: LV_ORDER[t["level"]])})
    krit = []
    for k, nama in KRITERIA.items():
        its = [t for t in r["temuan"] if kriteria_of(t) == k]
        ne = sum(1 for t in its if t["level"] == "ERROR")
        nw = sum(1 for t in its if t["level"] == "WARN")
        krit.append({"no": k, "nama": nama, "n_error": ne, "n_warn": nw,
                     "status": "ERROR" if ne else ("WARN" if nw else "OK")})
    infos = [t for t in temuan if t["level"] == "INFO"]
    day_map = {h["tanggal"]: h for h in r["hari"]}
    return render_template("report.html", r=r, job=job, groups=groups, krit=krit, dec=dec, infos=infos, day_map=day_map)


@app.route("/job/<job>/thumb/<fn>")
@wajib_masuk
def thumb(job, fn):
    return send_from_directory(os.path.join(_job_dir(job), "thumb"), os.path.basename(fn))


@app.route("/job/<job>/img/<fn>")
@wajib_masuk
def full_img(job, fn):
    return send_from_directory(os.path.join(_job_dir(job), "img"), os.path.basename(fn))


@app.route("/job/<job>/konfirmasi", methods=["POST"])
@wajib_masuk
def konfirmasi(job):
    r = _load(job)
    if r is None:
        abort(404)
    jd = _job_dir(job)
    if r.get("n_error", 0) > 0:
        flash("Masih ada kesalahan otomatis. Perbaiki dokumen lalu unggah ulang.")
        return redirect(url_for("job", job=job))
    flagged = request.form.getlist("bermasalah")
    notes = {t: request.form.get(f"catatan_{t}", "").strip() for t in flagged}
    if flagged:
        dec = {"status": "PERLU REVISI (hasil cek manual)", "waktu": datetime.now().strftime("%d-%m-%Y %H:%M"),
               "manual_bermasalah": [{"tanggal": t, "catatan": notes[t]} for t in flagged]}
        json.dump(dec, open(os.path.join(jd, "keputusan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        flash(f"{len(flagged)} hari ditandai bermasalah pada pemeriksaan manual. Dokumen belum dapat diunggah.")
        return redirect(url_for("job", job=job))
    need = ["cek_smartcard", "cek_jadwal", "cek_foto", "cek_serah", "ack_warn"]
    if not all(request.form.get(n) for n in need):
        flash("Centang semua pernyataan konfirmasi terlebih dahulu.")
        return redirect(url_for("job", job=job))
    m = r["meta"]
    folder = os.path.join(config.SIAP_UPLOAD_DIR, config.DAOP.replace(" ", "_"), f"{m['tahun']}-{m['bulan']:02d}")
    os.makedirs(folder, exist_ok=True)
    nama = re.sub(r"[^A-Za-z0-9]+", "_", f"{m['jabatan']}_{m['nipp']}_{m['nama']}_{m['periode']}")
    dst = os.path.join(folder, nama + ".pdf")
    shutil.copy(os.path.join(jd, "input.pdf"), dst)
    dec = {"status": "SIAP UPLOAD", "waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "berkas": dst}
    json.dump(dec, open(os.path.join(jd, "keputusan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    flash("Dokumen dikonfirmasi 100% benar dan disalin ke folder siap upload.")
    return redirect(url_for("job", job=job))


@app.route("/job/<job>/temuan.csv")
@wajib_masuk
def csv_temuan(job):
    r = _load(job) or abort(404)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tingkat", "kode", "tanggal", "halaman", "temuan", "detail", "saran"])
    for t in sorted(r["temuan"], key=lambda t: (t["tanggal"] or "0000", LV_ORDER[t["level"]])):
        w.writerow([t["level"], t["kode"], t["tgl_label"], t["halaman"], t["judul"], t["detail"], t["saran"]])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=temuan_{job}.csv"})


@app.route("/job/<job>/revisi.txt")
@wajib_masuk
def revisi_txt(job):
    r = _load(job) or abort(404)
    m = r["meta"]
    lines = [f"DAFTAR REVISI - {m.get('jabatan','')} {m.get('nama','')} (NIPP {m.get('nipp','')}) - {m.get('periode','')}", ""]
    cur = None
    for t in sorted(r["temuan"], key=lambda t: (t["tanggal"] or "0000", LV_ORDER[t["level"]])):
        if t["level"] == "INFO":
            continue
        if t["tgl_label"] != cur:
            cur = t["tgl_label"]
            lines.append(cur)
        lines.append(f"  - [{'WAJIB' if t['level']=='ERROR' else 'CEK'}] {t['judul']}. {t['saran']}".rstrip())
    return Response("\n".join(lines), mimetype="text/plain; charset=utf-8")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
