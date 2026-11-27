#!/usr/bin/env python3
"""Medición OBJETIVA de personas en el video original (detector EfficientDet-Lite0, sin IA conversacional).

Uso:  python3 tools/medir_personas.py <id> [--fps 8] [--t0 0 --t1 7] [--umbral 0.35]
Escribe evidencia/<id>/medidas/personas.json con, por instante, las cajas de persona (fracciones del encuadre 0-1)
y pistas continuas (p1, p2…) por solapamiento entre muestras. NO interpreta: solo mide cajas.
Las cajas marcadas  recortado=true  tocan el borde del encuadre (la persona entra/sale o está cortada): su altura NO sirve
para estimar la distancia a la cámara y trayectoria.py las descarta.

Por qué existe: el generador y el auditor son el mismo tipo de modelo y comparten sesgos de percepción (p. ej. «camina hacia
la cámara»). Esta medición sale de CÓDIGO, no de ninguno de los dos, y es la base de las reglas de decisión de trayectoria.py.
Límites: la caja incluye brazos y objetos que sostiene (un palo de golf largo puede añadir ~10-25 % de alto) y un margen: las ALTURAS ABSOLUTAS de las cajas
no son la proporción de la persona (para «ocupa la mitad del alto» lee cabeza-pies en la rejilla de fotogramas.py); solo los CAMBIOS RELATIVOS de una misma
pista y pose son comparables (la altura varía con la postura); personas pequeñas (<8 % del alto) se pierden;
la identidad de una pista puede saltar si dos personas se cruzan (revisar con  fotogramas.py --cajas ).

Requisitos (opcionales; si faltan, el flujo sigue con anotación manual): pip install ai-edge-litert  y el modelo, que se
descarga solo la primera vez a ~/.cache/seedance-tools/ (7 MB, storage.googleapis.com, MediaPipe EfficientDet-Lite0).
"""
import argparse, json, math, os, subprocess, sys, tempfile, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float16/latest/"
             "efficientdet_lite0.tflite")
MODEL = os.path.expanduser(os.environ.get("SEEDANCE_DETECTOR_MODEL", "~/.cache/seedance-tools/efficientdet_lite0.tflite"))
S = 320  # lado de entrada del modelo
STRIDES = [8, 16, 32, 64, 128]
FMAPS = [40, 20, 10, 5, 3]
EDGE = 0.012  # margen para considerar que la caja toca el borde


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def anchors():
    out = []
    for stride, fm in zip(STRIDES, FMAPS):
        cfg = [(2 ** (o / 3), a) for o in range(3) for a in (1.0, 2.0, 0.5)]
        for iy in range(fm):
            for ix in range(fm):
                y, x = (iy + .5) * stride, (ix + .5) * stride
                for sc, a in cfg:
                    base = 4.0 * stride * sc
                    out.append((y, x, base / math.sqrt(a), base * math.sqrt(a)))
    return out


def nms(boxes, scores, thr=0.5):
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    keep = []
    while order:
        i = order.pop(0)
        keep.append(i)
        rest = []
        for j in order:
            x1, y1 = max(boxes[i][0], boxes[j][0]), max(boxes[i][1], boxes[j][1])
            x2, y2 = min(boxes[i][2], boxes[j][2]), min(boxes[i][3], boxes[j][3])
            inter = max(0, x2 - x1) * max(0, y2 - y1)
            ua = ((boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1]) +
                  (boxes[j][2] - boxes[j][0]) * (boxes[j][3] - boxes[j][1]) - inter)
            if ua <= 0 or inter / ua < thr:
                rest.append(j)
        order = rest
    return keep


class Detector:
    def __init__(self, umbral=0.35):
        try:
            import numpy as np
            from ai_edge_litert.interpreter import Interpreter
        except Exception as e:  # noqa: BLE001
            raise SystemExit("Falta ai-edge-litert (pip install ai-edge-litert). Sin él, anota las posiciones a mano "
                             f"(ver tools/trayectoria.py). Detalle: {e}")
        self.np = np
        if not os.path.exists(MODEL):
            os.makedirs(os.path.dirname(MODEL), exist_ok=True)
            try:
                urllib.request.urlretrieve(MODEL_URL, MODEL)
            except Exception as e:  # noqa: BLE001
                raise SystemExit(f"No se pudo descargar el modelo ({e}). Cópialo a {MODEL} o define SEEDANCE_DETECTOR_MODEL.")
        self.it = Interpreter(model_path=MODEL)
        self.it.allocate_tensors()
        self.inp = self.it.get_input_details()[0]["index"]
        self.outs = {o["name"]: o["index"] for o in self.it.get_output_details()}
        self.A = np.array(anchors(), dtype=np.float32)
        self.umbral = umbral

    def detect(self, img):
        """img: PIL.Image RGB. Devuelve [(x1,y1,x2,y2,score)] en fracciones del encuadre original."""
        np = self.np
        from PIL import Image
        W, H = img.size
        k = S / max(W, H)  # letterbox: conserva proporciones, relleno gris
        nw, nh = max(1, round(W * k)), max(1, round(H * k))
        canvas = Image.new("RGB", (S, S), (127, 127, 127))
        ox, oy = (S - nw) // 2, (S - nh) // 2
        canvas.paste(img.resize((nw, nh)), (ox, oy))
        a = (np.asarray(canvas, np.float32) - 127.5) / 127.5
        self.it.set_tensor(self.inp, a[None])
        self.it.invoke()
        sc = self.it.get_tensor(self.outs["StatefulPartitionedCall:1"])[0][:, 0]
        bx = self.it.get_tensor(self.outs["StatefulPartitionedCall:0"])[0]
        m = sc > self.umbral
        if not m.any():
            return []
        ya, xa, ha, wa = self.A[m].T
        ty, tx, th, tw = bx[m].T
        yc, xc, h, w = ty * ha + ya, tx * wa + xa, np.exp(th) * ha, np.exp(tw) * wa
        b = np.stack([xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2], 1)
        b[:, [0, 2]] = (b[:, [0, 2]] - ox) / nw
        b[:, [1, 3]] = (b[:, [1, 3]] - oy) / nh
        b = b.clip(0, 1)
        s = sc[m]
        keep = nms(b.tolist(), s.tolist())
        return [(*[float(v) for v in b[i]], float(s[i])) for i in keep]


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def link_tracks(frames, min_iou=0.2):
    """Pistas por solapamiento IoU (o por cercanía de centros) entre muestras consecutivas."""
    nxt, tracks, last = 1, {}, {}
    for fr in frames:
        used = set()
        for d in sorted(fr["dets"], key=lambda d: -d["score"]):
            box = (d["x1"], d["y1"], d["x2"], d["y2"])
            best, bs = None, 0.0
            for pid, pb in last.items():
                if pid in used:
                    continue
                s = iou(box, pb)
                if s == 0:  # sin solape: centros cercanos (movimiento rápido)
                    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                    px, py = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
                    s = 0.15 if math.hypot(cx - px, cy - py) < 0.12 else 0.0
                if s > bs:
                    best, bs = pid, s
            if best is None or bs < min_iou * 0.75:
                best = f"p{nxt}"
                nxt += 1
            used.add(best)
            d["pista"] = best
            last[best] = box
            tracks.setdefault(best, []).append(d["t"] if "t" in d else fr["t"])
    return tracks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--fps", type=float, default=8.0)
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--umbral", type=float, default=0.35)
    a = ap.parse_args()
    meta = json.load(open(ev(a.id, "meta.json")))
    t1 = a.t1 if a.t1 is not None else meta["duration_s"]
    from PIL import Image
    det = Detector(a.umbral)
    frames = []
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a.t0}", "-i", meta["source"], "-t", f"{t1 - a.t0}",
                        "-vf", f"fps={a.fps}", "-qscale:v", "2", os.path.join(td, "f_%04d.jpg")], check=True)
        names = sorted(n for n in os.listdir(td) if n.endswith(".jpg"))
        for i, n in enumerate(names):
            t = round(a.t0 + i / a.fps, 3)
            img = Image.open(os.path.join(td, n)).convert("RGB")
            dets = []
            for (x1, y1, x2, y2, s) in det.detect(img):
                if (y2 - y1) < 0.08 or (x2 - x1) < 0.04:  # personas diminutas o cajas degeneradas del borde del letterbox
                    continue
                rec = x1 <= EDGE or x2 >= 1 - EDGE or y2 >= 1 - EDGE or y1 <= EDGE
                dets.append({"x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4),
                             "score": round(s, 3), "recortado": bool(rec)})
            frames.append({"t": t, "dets": dets})
    tracks = link_tracks(frames)
    out = {"fuente": "medir_personas.py (EfficientDet-Lite0, medición automática; NO es interpretación)",
           "fps": a.fps, "t0": a.t0, "t1": t1, "umbral": a.umbral, "muestras": frames,
           "pistas": {k: {"n": len(v), "t_ini": min(v), "t_fin": max(v)} for k, v in tracks.items()}}
    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    json.dump(out, open(ev(a.id, "medidas", "personas.json"), "w"), indent=1)
    print(f"OK {a.id}: {len(frames)} instantes, {len(tracks)} pista(s): " +
          ", ".join(f"{k} ({v['n']} muestras, {v['t_ini']:.2f}-{v['t_fin']:.2f}s)" for k, v in out["pistas"].items()))


if __name__ == "__main__":
    main()
