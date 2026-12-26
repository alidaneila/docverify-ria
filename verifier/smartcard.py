"""Pembacaan smartcard (Tanda Pengenal Kecakapan) secara best-effort."""
import re
import cv2
import pytesseract
from datetime import date

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7, "agu": 8, "aug": 8,
          "sep": 9, "okt": 10, "oct": 10, "nov": 11, "des": 12, "dec": 12}


def read_smartcard(path):
    im = cv2.imread(path)
    res = {"kategori": None, "berlaku": None, "nama_terbaca": "", "raw": ""}
    if im is None:
        return res
    h, w = im.shape[:2]
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    texts = []
    # seluruh kartu + irisan area data (tempat kategori & masa berlaku)
    for (y0, y1, x1) in ((0.0, 1.0, 1.0), (0.30, 0.50, 0.80), (0.55, 0.68, 0.80), (0.52, 0.70, 0.80)):
        crop = g[int(h * y0):int(h * y1), 0:int(w * x1)]
        c = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        texts.append(pytesseract.image_to_string(c, config="--psm 6"))
        _, o = cv2.threshold(c, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        texts.append(pytesseract.image_to_string(o, config="--psm 6"))
    allt = "\n".join(texts)
    res["raw"] = allt
    up = allt.upper()
    m = re.search(r"KATEGORI\s*KECAKAPAN\s*[:;]?\s*([A-Z \.]{6,50})", up)
    if m:
        res["kategori"] = re.sub(r"\s+", " ", m.group(1)).strip(" .")
        if "PENGATUR PERJALANAN" in res["kategori"]:
            res["kategori"] = "PENGATUR PERJALANAN KA"
    elif "PENGATUR PERJALANAN" in up:
        res["kategori"] = "PENGATUR PERJALANAN KA"
    cands = []
    for m in re.finditer(r"(\d{1,2})\s*(jan|feb|mar|apr|mei|may|jun|jul|agu|aug|sep|okt|oct|nov|des|dec)[a-z]*\.?\s*(20\d\d)", allt, re.I):
        try:
            cands.append(date(int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1))))
        except ValueError:
            pass
    if cands:
        # tanggal yang paling sering muncul (hasil OCR berulang pada beberapa irisan)
        res["berlaku"] = max(set(cands), key=cands.count)
    res["nama_terbaca"] = up
    return res
