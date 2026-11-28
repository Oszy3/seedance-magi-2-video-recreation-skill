#!/usr/bin/env python3
"""OBJECTIVE measurement of people in the original video (EfficientDet-Lite0 detector, no conversational AI).

Usage:  python3 tools/medir_personas.py <id> [--fps 8] [--t0 0 --t1 7] [--umbral 0.35]
Writes evidencia/<id>/medidas/personas.json with, per instant, the person boxes (fractions of the frame 0-1)
and continuous tracks (p1, p2...) linked by overlap between samples. It does NOT interpret: it only measures boxes.
Boxes flagged  recortado=true  touch the edge of the frame (the person enters/leaves or is cut off): their height is NOT usable
to estimate distance to the camera, and trayectoria.py discards them.

Why it exists: the generator and the auditor are the same kind of model and share perception biases (e.g. "walks toward the
camera"). This measurement comes from CODE, not from either of them, and is the basis of the decision rules in trayectoria.py.
Limits: the box includes arms and objects the person holds (a long golf club can add ~10-25 % of height) and a margin: the
ABSOLUTE HEIGHTS of the boxes are not the person's proportions (for "fills half the height" read head-to-feet on the frame grid
of fotogramas.py); only RELATIVE CHANGES of the same track and pose are comparable (height varies with posture); small people
(<8 % of the height) are lost; a track's identity can jump if two people cross (check with  fotogramas.py --cajas ).

Requirements (optional; if missing, the flow goes on with manual annotation): pip install ai-edge-litert  and the model, which is
downloaded automatically the first time to ~/.cache/seedance-tools/ (7 MB, storage.googleapis.com, MediaPipe EfficientDet-Lite0).
"""
import argparse, json, math, os, subprocess, sys, tempfile, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float16/latest/"
             "efficientdet_lite0.tflite")
MODEL = os.path.expanduser(os.environ.get("SEEDANCE_DETECTOR_MODEL", "~/.cache/seedance-tools/efficientdet_lite0.tflite"))
S = 320  # side of the model input
STRIDES = [8, 16, 32, 64, 128]
FMAPS = [40, 20, 10, 5, 3]
EDGE = 0.012  # margin to consider that the box touches the edge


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
            raise SystemExit("ai-edge-litert is missing (pip install ai-edge-litert). Without it, annotate positions by hand "
                             f"(see tools/trayectoria.py). Detail: {e}")
        self.np = np
        if not os.path.exists(MODEL):
            os.makedirs(os.path.dirname(MODEL), exist_ok=True)
            try:
                urllib.request.urlretrieve(MODEL_URL, MODEL)
            except Exception as e:  # noqa: BLE001
                raise SystemExit(f"Could not download the model ({e}). Copy it to {MODEL} or set SEEDANCE_DETECTOR_MODEL.")
        self.it = Interpreter(model_path=MODEL)
        self.it.allocate_tensors()
        self.inp = self.it.get_input_details()[0]["index"]
        self.outs = {o["name"]: o["index"] for o in self.it.get_output_details()}
        self.A = np.array(anchors(), dtype=np.float32)
        self.umbral = umbral

    def detect(self, img):
        """img: PIL.Image RGB. Returns [(x1,y1,x2,y2,score)] as fractions of the original frame."""
        np = self.np
        from PIL import Image
        W, H = img.size
        k = S / max(W, H)  # letterbox: keeps proportions, gray padding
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
    """Tracks by IoU overlap (or by center proximity) between consecutive samples."""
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
                if s == 0:  # no overlap: nearby centers (fast movement)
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
                if (y2 - y1) < 0.08 or (x2 - x1) < 0.04:  # tiny people or degenerate boxes at the letterbox edge
                    continue
                rec = x1 <= EDGE or x2 >= 1 - EDGE or y2 >= 1 - EDGE or y1 <= EDGE
                dets.append({"x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4),
                             "score": round(s, 3), "recortado": bool(rec)})
            frames.append({"t": t, "dets": dets})
    tracks = link_tracks(frames)
    out = {"fuente": "medir_personas.py (EfficientDet-Lite0, automatic measurement; NOT interpretation)",
           "fps": a.fps, "t0": a.t0, "t1": t1, "umbral": a.umbral, "muestras": frames,
           "pistas": {k: {"n": len(v), "t_ini": min(v), "t_fin": max(v)} for k, v in tracks.items()}}
    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    json.dump(out, open(ev(a.id, "medidas", "personas.json"), "w"), indent=1)
    print(f"OK {a.id}: {len(frames)} instants, {len(tracks)} track(s): " +
          ", ".join(f"{k} ({v['n']} samples, {v['t_ini']:.2f}-{v['t_fin']:.2f}s)" for k, v in out["pistas"].items()))


if __name__ == "__main__":
    main()
