"""Menjalankan seluruh pemeriksaan dan menyusun hasil (temuan per hari + ringkasan)."""
import json
import os
import re
import statistics
from datetime import date, datetime, timedelta

import cv2
import pytesseract

import config
from .imgquality import dhash, hamming, sharpness
from .ocr import HARI as OCR_HARI, read_overlay
from .pdf_parser import BULAN, HARI, _thumb, month_days, parse_pdf, resolve_dates
from .smartcard import read_smartcard

STREET_RE = re.compile(r"(?i)\b(j[l1i]\.?|jalan|gg\.?|gang)\s*[A-Za-z0-9]")
SHIFT_OK = ("PAGI", "SIANG", "MALAM")


def _lbl(d):
    return f"{HARI[d.weekday()]}, {d.day} {BULAN[d.month]} {d.year}" if d else "?"


class Collector:
    def __init__(self):
        self.items = []

    def add(self, level, kode, d, page, judul, detail="", saran=""):
        self.items.append({"level": level, "kode": kode, "tanggal": d.isoformat() if d else None,
                           "tgl_label": _lbl(d) if d else "Umum", "halaman": page,
                           "judul": judul, "detail": detail, "saran": saran})


def _bersih(addr):
    """Rapikan hasil OCR alamat untuk ditampilkan: buang serpihan 1-2 huruf dan simbol acak."""
    keep = []
    for t in addr.split():
        core = re.sub(r"\W", "", t)
        if len(core) >= 3 or re.fullmatch(r"\d+|No\.?|RT\.?|RW\.?|Jl\.?|Kec\.?", t, re.I):
            keep.append(re.sub(r"[^A-Za-z0-9\.,/ ]", "", t))
    return " ".join(k for k in keep if k)


def _tess_setup():
    if config.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD


def _near(d_read, d_page, shift):
    """Selisih hari antara tanggal pada foto dan tanggal kegiatan; shift malam boleh melewati tengah malam."""
    diff = (d_read - d_page).days
    if diff == 0:
        return "ok"
    if shift == "MALAM" and diff == 1:
        return "malam"
    return "beda"


def run_verification(pdf_path, job_dir, progress=lambda p, m: None):
    _tess_setup()
    C = Collector()
    progress(2, "Membaca struktur PDF")
    parsed = parse_pdf(pdf_path, job_dir)
    info, days = resolve_dates(parsed["raw_days"])
    hdr = parsed["header"]
    th_dir = os.path.join(job_dir, "thumb")

    if not hdr:
        C.add("ERROR", "T14", None, 3, "Header laporan (Nama/NIPP/Jabatan) tidak terbaca",
              "Teks NAMA, NIPP, dan JABATAN pada halaman laporan pertama tidak ditemukan.",
              "Pastikan PDF dibuat dari template laporan IO yang sama.")
    if not days or not info:
        C.add("ERROR", "T14", None, None, "Tidak ada halaman harian yang dikenali",
              "Sistem tidak menemukan halaman berformat TANGGAL / KEGIATAN / DOKUMENTASI / SERAH TERIMA.", "Periksa file PDF.")
        res = {"meta": {"file": os.path.basename(pdf_path)}, "temuan": C.items, "hari": [], "status": "PERLU REVISI"}
        json.dump(res, open(os.path.join(job_dir, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return res

    month, year = info["month"], info["year"]
    ndays = month_days(year, month)
    period_end = date(year, month, ndays)

    # ---------------- Struktur: kelengkapan hari
    got = {}
    for d in days:
        if d["date"] is None:
            C.add("ERROR", "T05", None, d["page"], f"Tanggal pada halaman {d['page']} tidak valid", f"Tertulis: {d['raw_text']}", "Perbaiki tanggal.")
            continue
        got.setdefault(d["date"], []).append(d)
    for k in range(1, ndays + 1):
        dd = date(year, month, k)
        if dd not in got:
            C.add("ERROR", "T14", dd, None, "Halaman untuk tanggal ini tidak ada", "Laporan harus memuat satu halaman per hari.", "Tambahkan halaman hari ini (LIBUR/CUTI/dinas).")
    for dd, lst in got.items():
        if len(lst) > 1:
            C.add("ERROR", "T04", dd, lst[1]["page"], "Tanggal ini muncul lebih dari satu kali",
                  f"Pada halaman {', '.join(str(x['page']) for x in lst)}.", "Hapus halaman ganda.")
    fmt = [d for d in days if d["format_berbeda"]]
    for d in fmt:
        C.add("WARN", "T05", d["date"], d["page"], "Format penulisan tanggal berbeda dari halaman lain",
              f"Tertulis \"{d['raw_text']}\" (hari/bulan), sedangkan halaman lain memakai bulan/hari.", "Samakan format tanggal pada seluruh halaman.")
    for d in days:
        if d["shift"] == "LAINNYA":
            C.add("WARN", "T14", d["date"], d["page"], "Label kegiatan tidak dikenali", f"Tertulis: \"{d['kegiatan']}\".", "Gunakan PAGI/SIANG/MALAM/LIBUR/CUTI.")

    # ---------------- Foto & serah terima: kualitas + OCR
    work = [d for d in days if d["date"] and d["shift"] in SHIFT_OK]
    n_work = max(1, len(work))
    for i, d in enumerate(work):
        progress(5 + int(80 * i / n_work), f"Memeriksa foto tanggal {d['date'].day} ({i + 1}/{len(work)})")
        paths = [p for p in d["paths"] if p]
        d["foto"] = paths[0] if len(paths) >= 1 else None
        d["serah"] = paths[1] if len(paths) >= 2 else None
        if d["foto"]:
            d["ocr"] = read_overlay(d["foto"])
            d["lap_foto"] = sharpness(d["foto"], region=(0, 0.62))
            d["hash_foto"] = dhash(d["foto"])
            _thumb(d["foto"], os.path.join(th_dir, f"foto_{d['date'].day:02d}.jpg"), 420)
            _thumb(d["foto"], os.path.join(th_dir, f"overlay_{d['date'].day:02d}.jpg"), 170, region=(0.64, 1.0))
        if d["serah"]:
            d["lap_serah"] = sharpness(d["serah"], region=(0.15, 0.75))
            d["hash_serah"] = dhash(d["serah"], scene_only=False)
            _thumb(d["serah"], os.path.join(th_dir, f"serah_{d['date'].day:02d}.jpg"), 380, region=(0.05, 0.55))

    med_f = statistics.median([d["lap_foto"] for d in work if d.get("lap_foto")] or [0])
    med_s = statistics.median([d["lap_serah"] for d in work if d.get("lap_serah")] or [0])

    for d in work:
        dd, pg = d["date"], d["page"]
        if not d["foto"]:
            C.add("ERROR", "T01", dd, pg, "Foto dokumentasi tidak ada", "Hari dinas wajib memiliki satu foto dokumentasi.", "Lampirkan foto saat bertugas dengan timestamp jelas.")
        if not d["serah"]:
            C.add("ERROR", "T01", dd, pg, "Foto serah terima tidak ada", "Hari dinas wajib memiliki foto serah terima.", "Lampirkan foto serah terima yang terbaca.")
        o = d.get("ocr")
        if o:
            # --- tanggal & hari pada timestamp
            if o["month"] is None:
                C.add("WARN", "T06", dd, pg, "Tanggal pada timestamp foto tidak terbaca otomatis",
                      "Kemungkinan timestamp buram, kontras rendah (mis. teks putih di latar terang), terpotong, atau tertutup.",
                      "Ganti dengan foto yang timestamp tanggal, jam, dan alamatnya terbaca jelas.")
            else:
                if o["day"] is None:
                    C.add("WARN", "T06", dd, pg, "Angka tanggal pada timestamp tidak terbaca otomatis",
                          f"Terbaca bulan {BULAN[o['month']]} {o['year']}, angka hari tidak jelas.", "Ganti dengan foto yang timestampnya jelas.")
                else:
                    try:
                        dr = date(o["year"], o["month"], o["day"])
                    except (ValueError, TypeError):
                        dr = None
                    if dr is None:
                        C.add("WARN", "T06", dd, pg, "Tanggal pada timestamp tidak valid", f"Terbaca {o['day']}/{o['month']}/{o['year']}.", "Periksa foto.")
                    else:
                        d["read_date"] = dr.isoformat()
                        st = _near(dr, dd, d["shift"])
                        if st == "beda":
                            C.add("ERROR", "T05", dd, pg, "Tanggal pada foto tidak sama dengan tanggal kegiatan",
                                  f"Timestamp foto: {_lbl(dr)}. Tanggal kegiatan: {_lbl(dd)}.", "Gunakan foto yang diambil pada tanggal kegiatan.")
                        elif st == "malam":
                            C.add("INFO", "T05", dd, pg, "Foto shift malam diambil setelah tengah malam",
                                  f"Timestamp foto: {_lbl(dr)}. Dianggap wajar untuk shift MALAM.", "")
                        if o["weekday"] is not None and OCR_HARI[dr.weekday()] != OCR_HARI[o["weekday"]]:
                            C.add("WARN", "T05", dd, pg, "Nama hari pada foto tidak cocok dengan tanggalnya",
                                  f"Foto menampilkan \"{OCR_HARI[o['weekday']].capitalize()}\" tetapi {_lbl(dr)} adalah {HARI[dr.weekday()]}. Bisa salah baca OCR atau indikasi tanggal diubah.",
                                  "Periksa foto asli.")
            # --- alamat / lokasi
            addr = o["address"]
            clean = bool(re.search(r"(?i)kec\.?\s*\w+", addr)) and bool(re.search(r"(?i)(surabaya|jawa\s*timur|\b\d{5}\b)", addr))
            if len(addr) < 8:
                C.add("WARN", "T07", dd, pg, "Alamat/lokasi pada foto tidak terbaca otomatis",
                      "Tidak ditemukan teks alamat pada bagian bawah foto.", "Pastikan alamat tertera dan terbaca jelas.")
            elif not clean:
                C.add("WARN", "T07", dd, pg, "Alamat pada foto tidak terbaca jelas oleh sistem",
                      "Teks alamat tidak terbaca utuh oleh sistem. Kemungkinan teks buram, kecil, atau kontras rendah terhadap latar. Cek potongan overlay pada lembar cek cepat.",
                      "Jika di foto asli juga sulit dibaca, ganti dengan foto yang alamatnya jelas.")
            else:
                if not STREET_RE.search(addr):
                    C.add("WARN", "T08", dd, pg, "Alamat pada foto tidak memuat nama jalan",
                          f"Terbaca: \"{_bersih(addr)[:90]}\". Hanya kelurahan/kecamatan, tanpa nama jalan.", "Aktifkan alamat lengkap pada aplikasi timestamp atau ganti foto.")
                if config.WILAYAH_KEYWORDS and not any(k in addr.upper() for k in config.WILAYAH_KEYWORDS):
                    C.add("INFO", "T08", dd, pg, "Alamat pada foto tidak memuat kota yang diharapkan",
                          f"Terbaca: \"{_bersih(addr)[:90]}\".", "Periksa lokasi foto.")
        # --- ketajaman
        if d.get("lap_foto") is not None and d["lap_foto"] < max(config.BLUR_ABS_FOTO, config.BLUR_REL_FOTO * med_f):
            C.add("INFO", "T09", dd, pg, "Ketajaman foto dokumentasi rendah",
                  f"Ketajaman {d['lap_foto']:.0f} ({d['lap_foto'] / med_f * 100:.0f}% dari rata-rata dokumen). Bisa karena adegan polos (dinding/mesin) dan bukan buram; lihat di lembar cek cepat.",
                  "Hanya perlu diganti bila terlihat buram.")
        if d.get("foto"):
            _im = cv2.imread(d["foto"])
            if _im is not None and min(_im.shape[:2]) < config.MIN_FOTO_SISI:
                C.add("INFO", "T09", dd, pg, "Resolusi foto dokumentasi rendah",
                      f"Ukuran {_im.shape[1]}x{_im.shape[0]} piksel (dokumen lain umumnya 1536x2048). Teks timestamp bisa kurang jelas.", "")
        if d.get("lap_serah") is not None and d["lap_serah"] < max(config.BLUR_ABS_SERAH, config.BLUR_REL_SERAH * med_s):
            C.add("WARN", "T09", dd, pg, "Foto serah terima tampak buram",
                  f"Ketajaman {d['lap_serah']:.0f} ({d['lap_serah'] / med_s * 100:.0f}% dari rata-rata dokumen).", "Ganti dengan foto yang tulisannya terbaca.")

    # ---------------- Duplikat lintas hari
    progress(88, "Mencari foto yang dipakai ulang")
    for key, thr, label in (("hash_foto", config.DUP_MAX_HAMMING_FOTO, "Foto dokumentasi"),
                            ("hash_serah", config.DUP_MAX_HAMMING_SERAH, "Foto serah terima")):
        for i in range(len(work)):
            for j in range(i + 1, len(work)):
                a, b = work[i], work[j]
                if a.get(key) is None or b.get(key) is None:
                    continue
                dist = hamming(a[key], b[key])
                if dist <= thr:
                    for x, y in ((a, b), (b, a)):
                        C.add("ERROR", "T04", x["date"], x["page"], f"{label} sama dengan foto pada {_lbl(y['date'])}",
                              f"Isi gambar identik/hampir identik (selisih {dist} dari 256 bit; foto berbeda biasanya di atas 80). Satu foto tidak mungkin diambil pada dua tanggal.",
                              "Ganti dengan foto asli hari tersebut. Periksa juga apakah ada kekeliruan saat menyusun PDF.")

    # ---------------- Cuti
    for d in days:
        if d["shift"] != "CUTI" or not d["date"]:
            continue
        paths = [p for p in d["paths"] if p]
        if not paths:
            C.add("ERROR", "T01", d["date"], d["page"], "Bukti cuti tidak ada", "Hari berlabel CUTI wajib dilengkapi bukti persetujuan cuti.", "Lampirkan tangkapan layar persetujuan cuti.")
            continue
        _thumb(paths[0], os.path.join(th_dir, f"bukti_{d['date'].day:02d}.jpg"), 420)
        d["bukti"] = paths[0]
        im = cv2.imread(paths[0], cv2.IMREAD_GRAYSCALE)
        txt = pytesseract.image_to_string(im, config="--psm 6") if im is not None else ""
        d["bukti_teks"] = txt
        if not re.search(r"(?i)disetujui", txt):
            C.add("WARN", "T13", d["date"], d["page"], "Status \"Disetujui\" pada bukti cuti tidak terbaca", "Pastikan bukti memperlihatkan status persetujuan.", "")
        m = re.search(r"(\d{1,2})\s*(jan|feb|mar|apr|mei|jun|jul|agu|sep|okt|nov|des)[a-z]*\.?\s*(20\d\d)", txt, re.I)
        if m:
            mm = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "jun": 6, "jul": 7, "agu": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12}[m.group(2).lower()[:3]]
            try:
                dc = date(int(m.group(3)), mm, int(m.group(1)))
                if dc != d["date"]:
                    C.add("ERROR", "T13", d["date"], d["page"], "Tanggal cuti pada bukti tidak sama dengan tanggal halaman",
                          f"Bukti: {_lbl(dc)}. Halaman: {_lbl(d['date'])}.", "Lampirkan bukti cuti untuk tanggal yang benar.")
            except ValueError:
                pass
        else:
            C.add("WARN", "T13", d["date"], d["page"], "Tanggal cuti pada bukti tidak terbaca otomatis", "", "Periksa manual.")
        nama_tok = [t for t in re.findall(r"[A-Za-z]{4,}", hdr.get("nama", "")) if t]
        if hdr and hdr.get("nipp", "") not in txt and not any(t.lower() in txt.lower() for t in nama_tok):
            C.add("WARN", "T13", d["date"], d["page"], "Bukti cuti tidak memuat nama atau NIPP pegawai",
                  "Tangkapan layar tidak menampilkan identitas pemohon, sehingga sulit dibuktikan bahwa cuti ini milik personil yang bersangkutan.",
                  "Gunakan tangkapan layar yang menampilkan nama/NIPP pemohon.")

    # ---------------- Smartcard
    progress(92, "Membaca smartcard")
    sc_out = {"ada": False}
    sc = parsed["smartcard"]
    if not sc:
        C.add("ERROR", "T01", None, 1, "Halaman smartcard tidak ditemukan", "Halaman pertama seharusnya memuat foto smartcard (tanda pengenal kecakapan).", "Lampirkan smartcard.")
    else:
        r = read_smartcard(sc["path"])
        if r["kategori"]:
            r["kategori"] = " ".join(w for w in r["kategori"].split() if len(w) > 1 or w == "A")
        sc_out = {"ada": True, "kategori": r["kategori"], "berlaku": r["berlaku"].isoformat() if r["berlaku"] else None, "page": sc["page"]}
        if r["berlaku"] is None:
            C.add("WARN", "T13", None, sc["page"], "Masa berlaku smartcard tidak terbaca otomatis", "Periksa tanggal \"Berlaku s.d\" pada kartu.", "Pastikan foto smartcard jelas.")
        elif r["berlaku"] < period_end:
            C.add("ERROR", "T13", None, sc["page"], "Smartcard sudah tidak berlaku pada bulan laporan",
                  f"Berlaku s.d {r['berlaku'].day} {BULAN[r['berlaku'].month]} {r['berlaku'].year}; bulan laporan berakhir {period_end.day} {BULAN[period_end.month]} {period_end.year}.",
                  "Perpanjang atau ganti smartcard.")
        elif (r["berlaku"] - period_end).days <= config.SMARTCARD_WARN_DAYS:
            C.add("WARN", "T13", None, sc["page"], "Smartcard segera habis masa berlakunya",
                  f"Berlaku s.d {r['berlaku'].day} {BULAN[r['berlaku'].month]} {r['berlaku'].year}.", "Siapkan perpanjangan.")
        jab = hdr.get("jabatan", "").upper()
        want = config.JABATAN_KATEGORI.get(jab)
        if want is None:
            C.add("INFO", "T13", None, sc["page"], f"Kesesuaian kategori smartcard untuk jabatan {jab or '?'} belum dikonfigurasi",
                  f"Kategori terbaca: {r['kategori'] or 'tidak terbaca'}.", "Isi JABATAN_KATEGORI di config.py.")
        elif not r["kategori"] or not any(w in r["kategori"].upper() for w in want):
            C.add("ERROR", "T13", None, sc["page"], "Kategori kecakapan smartcard tidak sesuai jabatan",
                  f"Jabatan {jab}; kategori terbaca: {r['kategori'] or 'tidak terbaca'}.", "Periksa smartcard.")
        nama_tok = [t for t in re.findall(r"[A-Za-z]{4,}", hdr.get("nama", ""))]
        if nama_tok and not any(t.upper() in r["nama_terbaca"] for t in nama_tok):
            C.add("INFO", "T13", None, sc["page"], "Nama pada smartcard belum bisa dicocokkan otomatis",
                  f"Nama laporan: {hdr.get('nama')}. Cocokkan manual pada lembar cek cepat.", "")

    # ---------------- Daftar hadir (jadwal bulan tersebut)
    dh = parsed["daftar_hadir"]
    if not dh:
        C.add("ERROR", "T01", None, 2, "Halaman daftar hadir (jadwal bulan ini) tidak ditemukan",
              "Kriteria 2: harus ada jadwal dinas pada bulan tersebut.", "Lampirkan daftar hadir bulan ini.")
    counts = {}
    for d in days:
        counts[d["shift"]] = counts.get(d["shift"], 0) + 1

    # ---------------- Susun hasil
    progress(96, "Menyusun laporan")
    def _day_out(d):
        dd = d["date"]
        key = dd.isoformat() if dd else None
        fl = [x for x in C.items if x["tanggal"] == key]
        lv = "ERROR" if any(x["level"] == "ERROR" for x in fl) else ("WARN" if any(x["level"] == "WARN" for x in fl) else "OK")
        o = d.get("ocr") or {}
        return {"tanggal": key, "tgl_label": _lbl(dd), "hari": dd.day if dd else None, "page": d["page"], "kegiatan": d["kegiatan"], "shift": d["shift"],
                "status": lv, "n_temuan": len([x for x in fl if x["level"] in ("ERROR", "WARN")]),
                "foto": (f"foto_{dd.day:02d}.jpg" if d.get("foto") else None), "overlay": (f"overlay_{dd.day:02d}.jpg" if d.get("foto") else None),
                "serah": (f"serah_{dd.day:02d}.jpg" if d.get("serah") else None), "bukti": (f"bukti_{dd.day:02d}.jpg" if d.get("bukti") else None),
                "ocr_tanggal": d.get("read_date"), "ocr_alamat": _bersih(o.get("address") or "")[:110]}
    out_days = sorted([_day_out(d) for d in days if d["date"]], key=lambda x: x["tanggal"])
    n_err = sum(1 for x in C.items if x["level"] == "ERROR")
    n_warn = sum(1 for x in C.items if x["level"] == "WARN")
    status = "PERLU REVISI" if n_err else "PERLU KONFIRMASI MANUAL"
    res = {
        "meta": {"file": os.path.basename(pdf_path), "nama": hdr.get("nama"), "nipp": hdr.get("nipp"), "jabatan": hdr.get("jabatan"),
                 "bulan": month, "tahun": year, "periode": f"{BULAN[month]} {year}", "n_halaman": parsed["n_pages"],
                 "diproses": datetime.now().strftime("%d-%m-%Y %H:%M"), "daop": config.DAOP},
        "status": status, "n_error": n_err, "n_warn": n_warn, "n_info": sum(1 for x in C.items if x["level"] == "INFO"),
        "jumlah_kegiatan": counts, "smartcard": sc_out, "daftar_hadir": bool(dh),
        "hari": out_days, "temuan": C.items,
    }
    json.dump(res, open(os.path.join(job_dir, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    progress(100, "Selesai")
    return res
