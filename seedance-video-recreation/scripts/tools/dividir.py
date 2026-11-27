#!/usr/bin/env python3
"""Divide un video largo en una PARTE (recorte) con su propio paquete de evidencia, para generar y auditar cada parte por separado.

Uso:  python3 tools/dividir.py <id-original> <t0> <t1> <id-parte>
Crea evidencia/<id-parte>/ con clip.mp4 (recorte t0-t1 del original) y el paquete completo de evidencia del recorte
(fichas, fotogramas, transcripción, cámara). meta.json lleva parte_de / offset_s para saber de qué tramo del original es.
Policy (R5): a video up to the clip limit (project.json video.max_clip_seconds, default 30 s) is one clip; a longer one is TRIMMED to the limit by removing only what is dispensable (never split into parts unless the user asks).
"""
import sys, os, json, subprocess
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
oid, t0, t1, pid = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
meta = json.load(open(os.path.join(ROOT, "evidencia", oid, "meta.json")))
out = os.path.join(ROOT, "evidencia", pid)
os.makedirs(out, exist_ok=True)
clip = os.path.join(out, "clip.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0}", "-to", f"{t1}", "-i", meta["source"], "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-c:a", "aac", clip], check=True)
r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "extract_evidence.py"), clip, pid, "--out", os.path.join(ROOT, "evidencia")], capture_output=True, text=True)
print(r.stdout.strip() or r.stderr.strip())
m = json.load(open(os.path.join(out, "meta.json")))
m.update({"parte_de": oid, "offset_s": t0, "fin_original_s": t1, "source_original": meta["source"]})
json.dump(m, open(os.path.join(out, "meta.json"), "w"), indent=2)
print(f"Parte {pid}: {t0}-{t1} s del original ({m['duration_s']:.2f} s). Su VIDEO para auditar es {clip}")
