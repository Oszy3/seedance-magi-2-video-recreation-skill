#!/usr/bin/env python3
"""Pre-steps of a video in ONE call (cost: every generator call re-reads its whole context).

Usage:  py tools/preparar.py <id> [--t0 A --t1 B] [--sin-audio] [--sin-gemini]
Runs, in order, without the generator spending one call per step:
  1. ciclo.py medir <id>          -> medidas/personas.json, auto-trayectorias.md
  2. prepaso.py <id>              -> medidas/partitura.md (venv with MediaPipe)
  3. inicio.py <id> --todo        -> verif/inicio-*.jpg, verif/ventana-*.jpg and verif/ventanas.md (R80 log)
  4. audiopaso.py <id>            -> medidas/audio-mejorado.md (venv with Whisper/Demucs/YAMNet; ~1-2 min)
  5. gemini_video.py describir    -> gemini.md (Gemini watches and listens to the whole video and tells the scene; OPTIONAL:
                                     without a GEMINI_API_KEY, or if Gemini refuses, it is skipped and the rest goes on)
A step that fails does not stop the others: it is noted and reported. Prints a short summary (paths and status), never the content.
Afterwards you must READ the score, the windows (verif/ventana-*.jpg), the improved audio and gemini.md; this script only produces
them. gemini.md is a WITNESS, not a measurement: anything it says that does not match the measurements is asked to the user.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CACHE = os.path.expanduser("~/.cache/seedance-tools")
PY_MP = os.path.join(CACHE, "venv-mp", "Scripts", "python.exe")
PY_AUDIO = os.path.join(CACHE, "venv-audio", "Scripts", "python.exe")


def run(nombre, cmd, salidas):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    faltan = [s for s in salidas if not os.path.exists(os.path.join(ROOT, s))]
    estado = "OK" if ok and not faltan else "FAILED"
    print(f"[{estado}] {nombre}")
    for s in salidas:
        print(f"    {s}" + ("" if s not in faltan else "  (missing)"))
    if estado != "OK":
        cola = (r.stderr or r.stdout).strip().splitlines()[-3:]
        print("    " + " | ".join(l[:140] for l in cola))
    return estado == "OK"


def testigo_gemini(pid, ev):
    """Optional step: does not count as a preparation failure. Does not upload the video again if gemini.md already exists."""
    salida = os.path.join(ROOT, ev, "gemini.md")
    if os.path.exists(salida):
        print(f"[OK] Gemini witness (already existed)\n    {ev}/gemini.md")
        return
    r = subprocess.run([sys.executable, "-X", "utf8", "tools/gemini_video.py", "describir", pid], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 0 and os.path.exists(salida):
        print(f"[OK] Gemini witness\n    {ev}/gemini.md")
    else:
        motivo = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["no detail"]
        print(f"[SKIPPED] Gemini witness (optional): {motivo[0][:180]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--t0")
    ap.add_argument("--t1")
    ap.add_argument("--sin-audio", action="store_true")
    ap.add_argument("--sin-gemini", action="store_true")
    a = ap.parse_args()
    ev = f"evidencia/{a.id}"
    if not os.path.isdir(os.path.join(ROOT, ev)):
        sys.exit(f"{ev} does not exist: run extract_evidence.py first")
    rango = (["--t0", a.t0] if a.t0 else []) + (["--t1", a.t1] if a.t1 else [])
    res = [
        run("measure people", [sys.executable, "tools/ciclo.py", "medir", a.id],
            [f"{ev}/medidas/personas.json"]),
        run("partitura", [PY_MP, "tools/prepaso.py", a.id] + rango, [f"{ev}/medidas/partitura.md"]),
        run("windows (R79/R80)", [sys.executable, "tools/inicio.py", a.id, "--todo"], [f"{ev}/verif/ventanas.md"]),
    ]
    if not a.sin_audio:
        res.append(run("improved audio", [PY_AUDIO, "tools/audiopaso.py", a.id], [f"{ev}/medidas/audio-mejorado.md"]))
    if not a.sin_gemini:
        testigo_gemini(a.id, ev)
    print(f"{sum(res)}/{len(res)} steps done. Still to READ: score, windows (fill in verif/ventanas.md), improved audio and gemini.md.")
    sys.exit(0 if all(res) else 1)


if __name__ == "__main__":
    main()
