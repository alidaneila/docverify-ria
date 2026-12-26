"""Pembacaan teks overlay (Timemark dsb.) pada foto dokumentasi."""
import re
import cv2
import numpy as np
import pytesseract

BULAN = {"jan":1,"feb":2,"mar":3,"apr":4,"mei":5,"jun":6,"jul":7,"agu":8,"agt":8,"sep":9,"okt":10,"nov":11,"des":12}
HARI = ["senin","selasa","rabu","kamis","jumat","sabtu","minggu"]  # index = date.weekday()

def _variants(gray):
    out = []
    for t in (205, 180, 155):
        _, th = cv2.threshold(gray, t, 255, cv2.THRESH_BINARY)
        out.append(cv2.bitwise_not(th))
    out.append(cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 41, 12))
    return out

def _ocr(img, psm=6, whitelist=None):
    cfg = f"--psm {psm}"
    if whitelist:
        cfg += f" -c tessedit_char_whitelist={whitelist}"
    return pytesseract.image_to_string(img, config=cfg)

def _find_time(text):
    for m in re.finditer(r"(?<!\d)([01]?\d|2[0-3])\s*[:.;]\s*([0-5]\d)(?!\d)", text):
        return int(m.group(1)), int(m.group(2))
    return None

def _find_date(text):
    t = text.replace("\n", " ")
    m = re.search(r"(\d{1,2})\s*(jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des)[a-z]*\.?\s*(20\d\d)", t, re.I)
    if m:
        return int(m.group(1)), BULAN[m.group(2).lower()[:3]], int(m.group(3)), "teks"
    m = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(20\d\d)", t)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3)), "angka"
    # hari-bulan tahun tanpa angka hari yang terbaca
    m = re.search(r"(jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des)[a-z]*\.?\s*(20\d\d)", t, re.I)
    if m:
        return None, BULAN[m.group(1).lower()[:3]], int(m.group(2)), "teks"
    return None

def _find_weekday(text):
    t = text.lower()
    for i, h in enumerate(HARI):
        if h in t or (h[:5] in t and len(h) > 5):
            return i
    return None


def read_overlay(path):
    im = cv2.imread(path)
    h, w = im.shape[:2]
    res = {"time": None, "day": None, "month": None, "year": None, "weekday": None,
           "address": "", "coords": None, "raw": "", "timemark": False}
    # --- teks utama (tanggal, hari, alamat): sepertiga bawah
    band = im[int(h * 0.62):h, 0:int(w * 0.92)]
    g = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    texts = []
    vs = _variants(g)
    for v in (vs[0], vs[1], vs[3]):
        texts.append(_ocr(v, 6))
    allt = "\n".join(texts)
    res["raw"] = allt
    # waktu: ambil yang paling sering muncul
    # catatan: jam besar sengaja tidak dibaca (akurasi OCR rendah -> berisiko alarm palsu)
    # tanggal: voting
    dc = {}
    for t in texts:
        d = _find_date(t)
        if d:
            dc[d] = dc.get(d, 0) + 1
    if dc:
        full = {k: v for k, v in dc.items() if k[0] is not None}
        pick = max((full or dc).items(), key=lambda kv: kv[1])[0]
        res["day"], res["month"], res["year"] = pick[0], pick[1], pick[2]
    wc = {}
    for t in texts:
        wd = _find_weekday(t)
        if wd is not None:
            wc[wd] = wc.get(wd, 0) + 1
    if wc:
        res["weekday"] = max(wc.items(), key=lambda kv: kv[1])[0]
    # alamat: baris yang memuat kata kunci alamat, ambil varian dengan baris terbanyak
    best = ""
    for t in texts:
        lines = [l.strip(" |_~-—=»") for l in t.splitlines() if re.search(r"(Jl\.?|Jalan|Gg\.?|Kec\.?|Surabaya|Jawa|Timur|RT\.?\s*\d|RW)", l, re.I)]
        cand_addr = " ".join(lines)
        if len(cand_addr) > len(best):
            best = cand_addr
    res["address"] = re.sub(r"\s+", " ", best)
    m = re.search(r"(\d{1,2}\.\d{3,6})\s*°?\s*([SU])\s*,?\s*(\d{2,3}\.\d{3,6})\s*°?\s*([TBE])", allt)
    if m:
        res["coords"] = f"{m.group(1)}{m.group(2)}, {m.group(3)}{m.group(4)}"
    res["timemark"] = bool(re.search(r"time\s*mark|timemark|keaslian|akurat", allt, re.I))
    return res
