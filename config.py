"""Pengaturan verifikasi. Ubah nilai di sini tanpa menyentuh kode lain."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")             # hasil pemeriksaan (lokal, tidak dikirim ke mana pun)
SIAP_UPLOAD_DIR = os.path.join(BASE_DIR, "siap_upload")  # PDF yang sudah dikonfirmasi 100% benar
DAOP = "DAOP 8 Surabaya"

# Lokasi program tesseract (wajib diisi di Windows bila tidak ada di PATH), contoh:
# TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
_STD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSERACT_CMD = os.environ.get("TESSERACT_CMD") or (_STD if os.path.exists(_STD) else None)

# --- Ambang batas (perlu dikalibrasi dengan lebih banyak contoh) ---
DUP_MAX_HAMMING_FOTO = 20    # dari 256 bit; pada sampel foto identik bernilai 2, foto berbeda >= 87
DUP_MAX_HAMMING_SERAH = 14   # pada sampel pasangan terdekat bernilai 37
BLUR_REL_FOTO = 0.45         # foto < 45% median dokumen hanya diberi catatan INFO (metrik ini tidak andal untuk adegan polos)
MIN_FOTO_SISI = 1100         # sisi terpendek foto (piksel); di bawah ini diberi catatan resolusi rendah
BLUR_ABS_FOTO = 60
BLUR_REL_SERAH = 0.40
BLUR_ABS_SERAH = 500

# Alamat pada foto harus memuat salah satu kata ini (huruf besar). Kosongkan [] untuk menonaktifkan.
WILAYAH_KEYWORDS = ["SURABAYA"]

# Kategori kecakapan pada smartcard yang dianggap sesuai untuk tiap jabatan.
# HANYA PPKA yang terkonfirmasi dari contoh. Lengkapi jabatan lain sesuai isi smartcard sebenarnya.
JABATAN_KATEGORI = {
    "PPKA": ["PENGATUR PERJALANAN"],
    # "PLR": ["..."],
    # "PAP": ["..."],
}

# Peringatan dini masa berlaku smartcard (hari setelah akhir bulan dokumen)
SMARTCARD_WARN_DAYS = 60
