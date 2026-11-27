#!/usr/bin/env python3
"""Enlarged sheets at 0.125 s (R79): the start, or the whole video in 1.5 s windows.

0.25 s contact sheets do not show small objects (a ball is ~3 pixels) or who set them in motion. For each zone
(top-left, top-right, center, bottom-left, bottom-right) this generates a sheet of frames at 0.125 s, cropped and
enlarged x2, so the ORIGIN of whatever moves can be read by eye (who throws, where it comes from, which side of the
net/table/door).

Usage:
  python3 tools/inicio.py <id>                      # only the first 1.5 s  -> verif/inicio-<zone>.jpg
  python3 tools/inicio.py <id> --t0 2 --t1 3.5      # one specific window   -> verif/inicio-<zone>.jpg
  python3 tools/inicio.py <id> --todo               # the WHOLE video in 1.5 s windows
                                                    #   -> verif/ventana-<t0>-<zone>.jpg + verif/ventanas.md (log)
  python3 tools/inicio.py <id> --revisar            # lists the log windows still PENDIENTE (exit 1 if any)

The log verif/ventanas.md has one section per window with 5 fixed questions and "Estado: PENDIENTE" (status: pending);
when the sheets of that window are read it is filled in and changed to "Estado: LEÍDA" (read). The lint (W4) warns if the
log is missing or windows are still pending. The sheets do not replace watching the video: they only put within reach
the detail that 0.25 s does not give.
"""
import argparse
import json
import os
import re
import subprocess
import sys

ZONAS = {
    "arriba-izq": "0:0:0.55:0.5",
    "arriba-der": "0.45:0:0.55:0.5",
    "centro": "0.2:0.25:0.6:0.5",
    "abajo-izq": "0:0.5:0.55:0.5",
    "abajo-der": "0.45:0.5:0.55:0.5",
}
VENTANA = 1.5

PLANTILLA = """## {a}-{b} s
- Estado: PENDIENTE (pending; change to LEÍDA = read, once the window's sheets are read)
- What moves or changes in this window:
- Origin of each moving object (who sets it moving and from which side):
- Objects that enter or leave the frame (when and where):
- People: position (% of the width), side of the net/table/door, who is in front and who behind:
- Camera: what is visible now that was not before (pan, zoom, advance):
"""


def hojas(ev, src, t0, t1, fps, prefijo):
    n = max(1, int(round((t1 - t0) * fps)))
    cols = 4
    filas = -(-n // cols)
    salidas = []
    for nombre, z in ZONAS.items():
        x, y, w, h = z.split(":")
        vf = "fps=%g,crop=iw*%s:ih*%s:iw*%s:ih*%s,scale=480:-1,tile=%dx%d" % (fps, w, h, x, y, cols, filas)
        salida = os.path.join(ev, "verif", "%s-%s.jpg" % (prefijo, nombre))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t0), "-t", str(t1 - t0), "-i", src, "-vf", vf,
                        "-frames:v", "1", salida], check=True)
        salidas.append(salida)
    return salidas


def pendientes(ruta):
    """Log windows with "Estado: PENDIENTE" (or None if the log does not exist)."""
    if not os.path.exists(ruta):
        return None
    texto = open(ruta, encoding="utf-8").read()
    return [m[1] for m in re.finditer(r"## ([\d.]+-[\d.]+) s\n- Estado: (PENDIENTE)", texto)] or []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=VENTANA)
    ap.add_argument("--fps", type=float, default=8.0)
    ap.add_argument("--todo", action="store_true")
    ap.add_argument("--revisar", action="store_true")
    ap.add_argument("--out", default="evidencia")
    a = ap.parse_args()
    ev = os.path.join(a.out, a.id)
    registro = os.path.join(ev, "verif", "ventanas.md")
    if a.revisar:
        p = pendientes(registro)
        if p is None:
            sys.exit("No log %s: run --todo." % registro)
        print("Pending windows: %s" % (", ".join(p) if p else "none"))
        sys.exit(1 if p else 0)
    meta = json.load(open(os.path.join(ev, "meta.json"), encoding="utf-8"))
    src = meta.get("source", "")
    if not os.path.exists(src):
        sys.exit("The original video does not exist: %s" % src)
    os.makedirs(os.path.join(ev, "verif"), exist_ok=True)
    if not a.todo:
        for s in hojas(ev, src, a.t0, a.t1, a.fps, "inicio"):
            print(s)
        print("Each sheet: %d frames, %g s apart, starting at %g s (left→right, top→bottom)." % (
            int(round((a.t1 - a.t0) * a.fps)), 1 / a.fps, a.t0))
        return
    dur = float(meta.get("duration_s", 0) or 0)
    if dur <= 0:
        sys.exit("meta.json has no duration_s.")
    ventanas, t = [], 0.0
    while t < dur - 0.05:
        ventanas.append((t, min(t + VENTANA, dur)))
        t += VENTANA
    previo = open(registro, encoding="utf-8").read() if os.path.exists(registro) else ""
    nuevo = previo
    for t0, t1 in ventanas:
        for s in hojas(ev, src, t0, t1, a.fps, "ventana-%g" % t0):
            print(s)
        clave = "## %g-%g s" % (t0, t1)
        if clave not in previo:
            nuevo += ("\n" if nuevo else "# Window log (R79): %s\n\n" % a.id) + PLANTILLA.format(a="%g" % t0, b="%g" % t1)
    open(registro, "w", encoding="utf-8").write(nuevo)
    print("%d windows of ≤%g s; %d sheets. Fill in %s (one section per window) and mark \"Estado: LEÍDA\"." % (
        len(ventanas), VENTANA, len(ventanas) * len(ZONAS), registro))


if __name__ == "__main__":
    main()
