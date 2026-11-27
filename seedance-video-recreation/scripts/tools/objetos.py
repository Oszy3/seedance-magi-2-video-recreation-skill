#!/usr/bin/env python3
"""SEGUIMIENTO de objetos en el video (YOLO11 + tracker): balón, teléfono, cuchillo, botella… por fotograma, con su trayectoria.

Uso (con el Python del entorno de YOLO):
    ~/.cache/seedance-tools/venv-yolo/Scripts/python.exe tools/objetos.py <id> [--clases "sports ball,cell phone"] [--t0 0 --t1 7] [--fps 12] [--conf 0.2]
Escribe evidencia/<id>/medidas/objetos.md y objetos.json: por cada objeto seguido (id de pista), su posición en el encuadre
(x, y en % del ancho y del alto), su tamaño relativo y los instantes en que se ve; resume dónde empieza, dónde acaba y si sale del encuadre.
Sin --clases se listan todas las clases COCO detectadas (persona incluida). Clases útiles: «sports ball», «cell phone», «bottle», «cup»,
«handbag», «backpack», «knife», «chair», «tennis racket», «baseball bat», «skateboard».
LÍMITES: YOLO11-nano es rápido pero falla con objetos muy pequeños (<2 % del alto), borrosos o parcialmente tapados; «sports ball»
detecta cualquier balón (no distingue fútbol de fútbol americano); objetos que no están en COCO (esposas, cepillo) no se detectan:
esos se miden a mano. La posición es la del encuadre, con la cámara en movimiento incluida. Es una pista objetiva, no una verdad.
"""
import argparse, json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODELO = os.path.expanduser("~/.cache/seedance-tools/models/yolo11n.pt")


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def video_de(pid):
    clip = ev(pid, "clip.mp4")
    if os.path.exists(clip):
        return clip
    return json.load(open(ev(pid, "meta.json"), encoding="utf-8"))["source"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--clases", default="")
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--fps", type=float, default=12.0)
    ap.add_argument("--conf", type=float, default=0.2)
    a = ap.parse_args()
    from ultralytics import YOLO
    meta = json.load(open(ev(a.id, "meta.json"), encoding="utf-8"))
    dur = meta.get("duration_s", 8.0)
    t1 = min(a.t1 if a.t1 is not None else dur, dur)
    src = video_de(a.id)
    tmp = tempfile.mkdtemp(prefix="objetos_")
    if os.path.exists(src):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.t0), "-to", str(t1), "-i", src, "-vf", "fps=%g" % a.fps,
                        os.path.join(tmp, "f_%04d.jpg")], check=True)
    else:
        sys.exit("No existe el video %s; los fotogramas de evidencia (4 fps) son demasiado escasos para seguir objetos." % src)
    frames = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    os.makedirs(os.path.dirname(MODELO), exist_ok=True)
    model = YOLO(MODELO if os.path.exists(MODELO) else "yolo11n.pt")
    if not os.path.exists(MODELO) and os.path.exists("yolo11n.pt"):
        os.replace("yolo11n.pt", MODELO)
    nombres = model.names
    quiere = {c.strip() for c in a.clases.split(",") if c.strip()}
    ids = [i for i, n in nombres.items() if not quiere or n in quiere]
    if quiere and not ids:
        sys.exit("Ninguna clase coincide. Clases COCO: " + ", ".join(sorted(nombres.values())))
    pistas = {}
    for k, fn in enumerate(frames):
        t = a.t0 + k / a.fps
        r = model.track(os.path.join(tmp, fn), persist=True, conf=a.conf, classes=ids, verbose=False, tracker="bytetrack.yaml")[0]
        H, W = r.orig_shape
        if r.boxes is None or r.boxes.id is None:
            continue
        for b, tid, cl, sc in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist(), r.boxes.cls.int().tolist(), r.boxes.conf.tolist()):
            cx, cy = (b[0] + b[2]) / 2 / W * 100, (b[1] + b[3]) / 2 / H * 100
            ancho, alto = (b[2] - b[0]) / W * 100, (b[3] - b[1]) / H * 100
            pistas.setdefault(tid, {"clase": nombres[cl], "muestras": []})["muestras"].append(
                {"t": round(t, 3), "x": round(cx, 1), "y": round(cy, 1), "ancho": round(ancho, 1), "alto": round(alto, 1), "conf": round(sc, 2)})
    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    json.dump({"id": a.id, "fuente": src, "fps": a.fps, "pistas": pistas}, open(ev(a.id, "medidas", "objetos.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    L = ["# Objetos seguidos: %s (%.2f-%.2f s, %g fps, conf ≥ %.2f)" % (a.id, a.t0, t1, a.fps, a.conf), "",
         "YOLO11-nano + ByteTrack. Posición en % del encuadre (x: 0 izquierda → 100 derecha; y: 0 arriba → 100 abajo). Con la cámara en movimiento, la posición incluye ese movimiento.",
         "Límites: objetos pequeños, borrosos o tapados se pierden; «sports ball» no distingue el tipo de balón; lo que no está en COCO (esposas, cepillo) no se detecta.", ""]
    if not pistas:
        L.append("(no se detectó ningún objeto de las clases pedidas: %s)" % (a.clases or "todas"))
    for tid, p in sorted(pistas.items(), key=lambda kv: kv[1]["muestras"][0]["t"]):
        m = p["muestras"]
        borde = [x for x in m if x["x"] < 3 or x["x"] > 97 or x["y"] < 3 or x["y"] > 97]
        L.append("## Pista %d: %s — %d detecciones, %.2f-%.2f s" % (tid, p["clase"], len(m), m[0]["t"], m[-1]["t"]))
        L.append("- Empieza en x%.0f%% y%.0f%% (ancho %.1f%%) y acaba en x%.0f%% y%.0f%%%s." % (
            m[0]["x"], m[0]["y"], m[0]["ancho"], m[-1]["x"], m[-1]["y"], "; toca el borde del encuadre" if borde else ""))
        paso = max(1, len(m) // 14)
        L.append("- Trayectoria: " + " → ".join("%.2fs(x%.0f,y%.0f)" % (x["t"], x["x"], x["y"]) for x in m[::paso]))
        L.append("")
    open(ev(a.id, "medidas", "objetos.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("OK -> evidencia/%s/medidas/objetos.md (%d pistas)" % (a.id, len(pistas)))


if __name__ == "__main__":
    main()
