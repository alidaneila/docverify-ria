"""Membaca struktur PDF laporan IO: header, smartcard, daftar hadir, dan satu halaman per hari."""
import os
import re
import calendar
from collections import Counter
from datetime import date

import cv2
import pymupdf

DATE_RE = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(20\d\d)(?!\d)")
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def _save_img(doc, xref, path):
    pix = pymupdf.Pixmap(doc, xref)
    if pix.n >= 4 or pix.colorspace is None or pix.colorspace.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    pix.save(path)


def _thumb(src, dst, height=520, region=None):
    im = cv2.imread(src)
    if im is None:
        return False
    h, w = im.shape[:2]
    if region:
        y0, y1 = region
        im = im[int(h * y0):int(h * y1), :]
        h, w = im.shape[:2]
    s = height / h
    im = cv2.resize(im, (max(1, int(w * s)), height), interpolation=cv2.INTER_AREA)
    cv2.imwrite(dst, im, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return True


def _shift(kegiatan):
    k = kegiatan.upper()
    for s in ("LIBUR", "CUTI", "PAGI", "SIANG", "MALAM"):
        if s in k:
            return s
    return "LAINNYA"


def parse_pdf(pdf_path, job_dir):
    img_dir = os.path.join(job_dir, "img")
    th_dir = os.path.join(job_dir, "thumb")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(th_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    out = {"n_pages": len(doc), "header": {}, "smartcard": None, "daftar_hadir": None, "raw_days": []}

    texts = [p.get_text() for p in doc]
    # --- header (nama, NIPP, jabatan)
    for t in texts:
        m = re.search(r"NAMA\s*\n\s*(.+?)\s*\n\s*NIPP\s*\n?\s*(\d+)\s*\n\s*JABATAN\s*\n\s*(.+?)\s*\n", t)
        if m:
            out["header"] = {"nama": m.group(1).strip(), "nipp": m.group(2).strip(), "jabatan": m.group(3).strip()}
            break

    day_started = False
    for i, page in enumerate(doc):
        pno = i + 1
        t = texts[i]
        # gambar pada halaman, urut dari kiri ke kanan
        items = []
        for x in page.get_images(full=True):
            for r in page.get_image_rects(x[0]):
                items.append((r.x0, x[0]))
        items.sort()
        paths = []
        for k, (_, xref) in enumerate(items):
            fn = os.path.join(img_dir, f"p{pno:02d}_{k}.png")
            try:
                _save_img(doc, xref, fn)
                paths.append(fn)
            except Exception:
                paths.append(None)
        m = DATE_RE.search(t)
        is_day = bool(m) and "KEGIATAN" in t
        if not is_day and not day_started:
            if "SMART" in t.upper() and paths:
                out["smartcard"] = {"page": pno, "path": paths[0]}
                _thumb(paths[0], os.path.join(th_dir, "smartcard.jpg"), 420)
            elif paths and out["smartcard"] and not out["daftar_hadir"]:
                out["daftar_hadir"] = {"page": pno, "path": paths[0]}
                _thumb(paths[0], os.path.join(th_dir, "daftar_hadir.jpg"), 700)
            continue
        if not is_day:
            continue
        day_started = True
        after = t[m.end():].strip().split("\n")
        kegiatan = after[0].strip() if after and after[0].strip() else ""
        out["raw_days"].append({"page": pno, "raw": (int(m.group(1)), int(m.group(2)), int(m.group(3))),
                                "raw_text": m.group(0), "kegiatan": kegiatan, "paths": paths})
    return out


def resolve_dates(raw_days):
    """Tentukan posisi bulan (d/m atau m/d) berdasarkan mayoritas halaman."""
    if not raw_days:
        return None, []
    ca = Counter(r["raw"][0] for r in raw_days)
    cb = Counter(r["raw"][1] for r in raw_days)
    va, na = ca.most_common(1)[0]
    vb, nb = cb.most_common(1)[0]
    month_pos, month = (0, va) if na >= nb else (1, vb)
    year = Counter(r["raw"][2] for r in raw_days).most_common(1)[0][0]
    days = []
    for r in raw_days:
        a, b, y = r["raw"]
        mm, dd = (a, b) if month_pos == 0 else (b, a)
        fmt_diff = False
        if mm != month:
            # coba format sebaliknya
            mm2, dd2 = (b, a) if month_pos == 0 else (a, b)
            if mm2 == month:
                mm, dd, fmt_diff = mm2, dd2, True
        try:
            d = date(y, mm, dd)
        except ValueError:
            d = None
        days.append({**r, "date": d, "format_berbeda": fmt_diff,
                     "shift": _shift(r["kegiatan"])})
    return {"month": month, "year": year, "month_pos": month_pos}, days


def month_days(year, month):
    return calendar.monthrange(year, month)[1]
