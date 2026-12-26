"""Ukuran kualitas gambar: ketajaman relatif dan sidik jari visual (untuk mendeteksi gambar yang dipakai ulang)."""
import cv2
import numpy as np


def sharpness(path, region=None, height=1400):
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if im is None:
        return 0.0
    h, w = im.shape
    im = cv2.resize(im, (max(1, int(w * height / h)), height), interpolation=cv2.INTER_AREA)
    if region:
        im = im[int(height * region[0]):int(height * region[1])]
    return float(cv2.Laplacian(im, cv2.CV_64F).var())


def dhash(path, scene_only=True, size=16):
    """Hash 256 bit. scene_only memotong sepertiga bawah (tempat teks timestamp) agar yang dibandingkan adalah isi foto."""
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if im is None:
        return None
    h, w = im.shape
    if scene_only:
        im = im[:int(h * 0.62), :]
    s = cv2.resize(im, (size + 1, size), interpolation=cv2.INTER_AREA)
    return (s[:, 1:] > s[:, :-1]).flatten()


def hamming(a, b):
    if a is None or b is None:
        return 999
    return int((a != b).sum())
