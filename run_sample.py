"""Uji cepat dari terminal: python run_sample.py file.pdf  -> hasil di data/<nama>/result.json"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verifier.checks import run_verification
pdf = sys.argv[1]
job = os.path.join("data", os.path.splitext(os.path.basename(pdf))[0])
os.makedirs(job, exist_ok=True)
t = time.time()
res = run_verification(pdf, job, progress=lambda p, m: print(f"[{p:3d}%] {m}", flush=True))
print("selesai dalam", round(time.time() - t), "detik | ERROR", res["n_error"], "| WARN", res["n_warn"])
