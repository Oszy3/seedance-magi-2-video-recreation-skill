#!/usr/bin/env python3
"""Splits a long video into a PART (clip) with its own evidence package, so each part can be generated and audited separately.

Usage:  python3 tools/dividir.py <original-id> <t0> <t1> <part-id>
Creates evidencia/<part-id>/ with clip.mp4 (the t0-t1 cut of the original) and the clip's full evidence package
(sheets, frames, transcript, camera). meta.json carries parte_de / offset_s to record which stretch of the original it is.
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
print(f"Part {pid}: {t0}-{t1} s of the original ({m['duration_s']:.2f} s). Its VIDEO to audit is {clip}")
