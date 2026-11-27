#!/usr/bin/env python3
"""TRACKING of objects in the video (YOLO11 + tracker): ball, phone, knife, bottle... per frame, with their trajectory.

Usage (with the YOLO environment's Python):
    ~/.cache/seedance-tools/venv-yolo/Scripts/python.exe tools/objetos.py <id> [--clases "sports ball,cell phone"] [--t0 0 --t1 7] [--fps 12] [--conf 0.2]
Writes evidencia/<id>/medidas/objetos.md and objetos.json: for each tracked object (track id), its position in the frame
(x, y in % of the width and height), its relative size and the instants where it is seen; summarizes where it starts, where it
ends and whether it leaves the frame. Without --clases all detected COCO classes are listed (people included). Useful classes:
"sports ball", "cell phone", "bottle", "cup", "handbag", "backpack", "knife", "chair", "tennis racket", "baseball bat", "skateboard".
LIMITS: YOLO11-nano is fast but fails on very small objects (<2 % of the height), blurry or partly hidden ones; "sports ball"
detects any ball (it does not tell soccer from American football); objects not in COCO (handcuffs, brush) are not detected:
measure those by hand. The position is the position in the frame, camera movement included. It is an objective clue, not a truth.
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
        sys.exit("Video %s does not exist; the evidence frames (4 fps) are too sparse to track objects." % src)
    frames = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    os.makedirs(os.path.dirname(MODELO), exist_ok=True)
    model = YOLO(MODELO if os.path.exists(MODELO) else "yolo11n.pt")
    if not os.path.exists(MODELO) and os.path.exists("yolo11n.pt"):
        os.replace("yolo11n.pt", MODELO)
    nombres = model.names
    quiere = {c.strip() for c in a.clases.split(",") if c.strip()}
    ids = [i for i, n in nombres.items() if not quiere or n in quiere]
    if quiere and not ids:
        sys.exit("No class matches. COCO classes: " + ", ".join(sorted(nombres.values())))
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
    L = ["# Tracked objects: %s (%.2f-%.2f s, %g fps, conf >= %.2f)" % (a.id, a.t0, t1, a.fps, a.conf), "",
         "YOLO11-nano + ByteTrack. Position in % of the frame (x: 0 left -> 100 right; y: 0 top -> 100 bottom). With a moving camera, the position includes that movement.",
         "Limits: small, blurry or hidden objects are lost; \"sports ball\" does not tell the type of ball; anything not in COCO (handcuffs, brush) is not detected.", ""]
    if not pistas:
        L.append("(no object of the requested classes was detected: %s)" % (a.clases or "all"))
    for tid, p in sorted(pistas.items(), key=lambda kv: kv[1]["muestras"][0]["t"]):
        m = p["muestras"]
        borde = [x for x in m if x["x"] < 3 or x["x"] > 97 or x["y"] < 3 or x["y"] > 97]
        L.append("## Track %d: %s - %d detections, %.2f-%.2f s" % (tid, p["clase"], len(m), m[0]["t"], m[-1]["t"]))
        L.append("- Starts at x%.0f%% y%.0f%% (width %.1f%%) and ends at x%.0f%% y%.0f%%%s." % (
            m[0]["x"], m[0]["y"], m[0]["ancho"], m[-1]["x"], m[-1]["y"], "; touches the edge of the frame" if borde else ""))
        paso = max(1, len(m) // 14)
        L.append("- Trajectory: " + " -> ".join("%.2fs(x%.0f,y%.0f)" % (x["t"], x["x"], x["y"]) for x in m[::paso]))
        L.append("")
    open(ev(a.id, "medidas", "objetos.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("OK -> evidencia/%s/medidas/objetos.md (%d tracks)" % (a.id, len(pistas)))


if __name__ == "__main__":
    main()
