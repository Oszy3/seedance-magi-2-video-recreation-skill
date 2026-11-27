#!/usr/bin/env python3
"""Hojas ampliadas a 0.125 s (R79): inicio o video completo por ventanas de 1.5 s.

Las hojas de contactos de 0.25 s no dejan ver objetos pequeños (un balón son ~3 píxeles) ni quién los puso en
movimiento. Esto genera, para cada zona (arriba-izq., arriba-der., centro, abajo-izq., abajo-der.), una hoja con
fotogramas a 0.125 s recortados y ampliados x2, para leer a ojo el ORIGEN de lo que se mueve (quién lanza, de dónde
sale, qué lado de la red/mesa/puerta).

Uso:
  python3 tools/inicio.py <id>                      # solo el primer 1.5 s  -> verif/inicio-<zona>.jpg
  python3 tools/inicio.py <id> --t0 2 --t1 3.5      # una ventana concreta  -> verif/inicio-<zona>.jpg
  python3 tools/inicio.py <id> --todo               # TODO el video en ventanas de 1.5 s
                                                    #   -> verif/ventana-<t0>-<zona>.jpg + verif/ventanas.md (registro)
  python3 tools/inicio.py <id> --revisar            # lista las ventanas del registro aún PENDIENTES (sale 1 si hay)

El registro verif/ventanas.md tiene una sección por ventana con 5 preguntas fijas y «Estado: PENDIENTE»; al leer
las hojas de esa ventana se rellena y se cambia a «Estado: LEÍDA». El lint (W4) avisa si falta el registro o hay
ventanas pendientes. Las hojas no sustituyen mirar el video: solo dejan a mano el detalle que 0.25 s no alcanza.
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
- Estado: PENDIENTE
- Qué se mueve o cambia en esta ventana:
- Origen de cada objeto en movimiento (quién lo pone así y desde qué lado):
- Objetos que entran o salen del encuadre (cuándo y por dónde):
- Personas: posición (% del ancho), lado de la red/mesa/puerta, quién está delante y quién detrás:
- Cámara: qué se ve ahora que antes no (giro, zoom, avance):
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
    """Ventanas del registro con «Estado: PENDIENTE» (o None si no existe el registro)."""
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
            sys.exit("No hay registro %s: ejecuta --todo." % registro)
        print("Ventanas pendientes: %s" % (", ".join(p) if p else "ninguna"))
        sys.exit(1 if p else 0)
    meta = json.load(open(os.path.join(ev, "meta.json"), encoding="utf-8"))
    src = meta.get("source", "")
    if not os.path.exists(src):
        sys.exit("No existe el video original: %s" % src)
    os.makedirs(os.path.join(ev, "verif"), exist_ok=True)
    if not a.todo:
        for s in hojas(ev, src, a.t0, a.t1, a.fps, "inicio"):
            print(s)
        print("Cada hoja: %d fotogramas, %g s entre ellos, desde %g s (izq→der, arriba→abajo)." % (
            int(round((a.t1 - a.t0) * a.fps)), 1 / a.fps, a.t0))
        return
    dur = float(meta.get("duration_s", 0) or 0)
    if dur <= 0:
        sys.exit("meta.json no tiene duration_s.")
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
            nuevo += ("\n" if nuevo else "# Registro por ventanas (R79): %s\n\n" % a.id) + PLANTILLA.format(a="%g" % t0, b="%g" % t1)
    open(registro, "w", encoding="utf-8").write(nuevo)
    print("%d ventanas de ≤%g s; %d hojas. Rellena %s (una sección por ventana) y marca «Estado: LEÍDA»." % (
        len(ventanas), VENTANA, len(ventanas) * len(ZONAS), registro))


if __name__ == "__main__":
    main()
