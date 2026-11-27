#!/usr/bin/env python3
"""SCORE of actions of the ORIGINAL video (measured by code; the generator writes only what the score supports).

Usage (with the isolated environment's Python, which has MediaPipe):
    ~/.cache/seedance-tools/venv-mp/Scripts/python.exe tools/prepaso.py <id> [--t0 0 --t1 7 --paso 0.125]
Writes evidencia/<id>/medidas/partitura.md and partitura.json. For each instant:
  - ARMS per person (pose): the person's left/right wrist "up" (above the shoulder), "mid" or "down", and its x in the frame
    (0-100 %). Left/right = sides of the person's BODY (facing the camera, their left falls on the RIGHT of the frame; with their
    back to the camera, on the left). People are numbered left to right of the frame at each instant (no tracking: a person can
    change number if two cross).
  - FACE (blendshapes): smile, open mouth, blink and gaze (eyes relative to the head; with the head turned the real gaze may be
    different: check against a crop of the face).
  - HANDS (hand landmarker): side, position and gesture (open / fist / pointing).
  - BALL (object detector, class "sports ball"): position and size.
  - CONTACTS: minimum distance between wrists of different people ("hands close" if < 10 % of the width).
  - CAMERA in words (camera.txt): pan left/right, tilt up/down, move closer. camera.txt convention: pan_x > 0 = the SCENE moves
    right = the camera turns LEFT; pan_y > 0 = the scene moves down = the camera tilts UP.
LIMITS: small people (<10 % of the height), seen from behind, blurry or heavily occluded are detected badly ("?" = no reliable
data); camera movement is not subtracted from the positions; none of this replaces looking at the frames: it is the basis for
writing precisely and for knowing what to ask the user.
"""
import argparse, json, math, os, re, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODELS = os.path.expanduser("~/.cache/seedance-tools/models")
M_POSE = os.path.join(MODELS, "pose_landmarker_full.task")
M_FACE = os.path.join(MODELS, "face_landmarker.task")
M_HAND = os.path.join(MODELS, "hand_landmarker.task")
M_OBJ = os.path.expanduser("~/.cache/seedance-tools/efficientdet_lite0.tflite")


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def video_de(pid):
    clip = ev(pid, "clip.mp4")
    if os.path.exists(clip):
        return clip
    return json.load(open(ev(pid, "meta.json"), encoding="utf-8"))["source"]


def camara_en_palabras(pid):
    """Camera-movement segments from camera.txt (accumulated every 0.5 s)."""
    p = ev(pid, "camera.txt")
    if not os.path.exists(p):
        return ["(no camera.txt)"]
    filas = []
    for l in open(p, encoding="utf-8"):
        m = re.match(r"\s*(\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)", l)
        if m:
            filas.append(tuple(float(x) for x in m.groups()))
    out = []
    for a, b in zip(filas, filas[1:]):
        dx, dy, dz = b[1] - a[1], b[2] - a[2], b[3] / a[3] - 1
        partes = []
        if abs(dx) >= 2.0:
            partes.append("the camera turns LEFT (the scene goes right) %.0f %%" % abs(dx) if dx > 0 else
                          "the camera turns RIGHT (the scene goes left) %.0f %%" % abs(dx))
        if abs(dy) >= 2.0:
            partes.append("tilts UP %.0f %%" % abs(dy) if dy > 0 else "tilts DOWN %.0f %%" % abs(dy))
        if abs(dz) >= 0.03:
            partes.append("moves CLOSER (zoom or dolly, cannot tell) x%.2f" % (1 + dz) if dz > 0 else
                          "moves AWAY (zoom or pull-back, cannot tell) x%.2f" % (1 + dz))
        if partes:
            out.append("- %.1f-%.1f s (conf %.2f): %s" % (a[0], b[0], (a[4] + b[4]) / 2, "; ".join(partes)))
    return out or ["- no measurable camera movement (camera.txt)"]


def dedos(h):
    """Gesture of one hand from 21 points (MediaPipe indices)."""
    w = h[0]
    d = lambda p: math.hypot(p.x - w.x, p.y - w.y)
    ext = [d(h[t]) > d(h[p]) * 1.08 for t, p in ((8, 6), (12, 10), (16, 14), (20, 18))]
    n = sum(ext)
    if n == 0:
        return "fist"
    if ext[0] and n == 1:
        return "pointing"
    if n >= 3:
        return "open"
    return "%d fingers" % n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--paso", type=float, default=0.125)
    a = ap.parse_args()
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision

    src = video_de(a.id)
    meta = json.load(open(ev(a.id, "meta.json"), encoding="utf-8"))
    dur = meta.get("duration_s", 8.0)
    t1 = min(a.t1 if a.t1 is not None else dur, dur)
    tmp = tempfile.mkdtemp(prefix="prepaso_")
    fps = 1.0 / a.paso
    if os.path.exists(src):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.t0), "-to", str(t1), "-i", src, "-vf", "fps=%g" % fps,
                        os.path.join(tmp, "f_%04d.png")], check=True)
    else:  # the original video is gone: use the evidence package frames (4 fps, fixed step 0.25 s)
        import shutil
        a.paso = 0.25
        fdir = ev(a.id, "frames")
        k = 0
        for fn in sorted(os.listdir(fdir)):
            m = re.match(r"t_(\d+\.\d+)\.jpg", fn)
            if m and a.t0 - 1e-6 <= float(m.group(1)) <= t1 + 1e-6:
                k += 1
                shutil.copy(os.path.join(fdir, fn), os.path.join(tmp, "f_%04d.jpg" % k))
        print("WARNING: %s does not exist; using the evidence frames at 0.25 s" % src)
    frames = sorted(f for f in os.listdir(tmp) if f.endswith((".png", ".jpg")))

    B = mpt.BaseOptions
    pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=B(model_asset_path=M_POSE), num_poses=4, min_pose_detection_confidence=0.4))
    face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=B(model_asset_path=M_FACE), num_faces=4, output_face_blendshapes=True, min_face_detection_confidence=0.4))
    hand = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=B(model_asset_path=M_HAND), num_hands=4, min_hand_detection_confidence=0.4))
    obj = None
    if os.path.exists(M_OBJ):
        obj = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
            base_options=B(model_asset_path=M_OBJ), score_threshold=0.25, category_allowlist=["sports ball"]))

    rows = []
    for i, fn in enumerate(frames):
        t = a.t0 + i * a.paso
        img = mp.Image.create_from_file(os.path.join(tmp, fn))
        r = {"t": round(t, 3), "personas": [], "caras": [], "manos": [], "balon": None, "contactos": None}
        pr = pose.detect(img)
        for lm in pr.pose_landmarks:
            g = lambda k: lm[k]
            ok = lambda k: getattr(lm[k], "visibility", 1.0) >= 0.5
            hombros = [lm[11].y, lm[12].y]
            caderas = [lm[23].y, lm[24].y]
            sh_y, hip_y = sum(hombros) / 2, sum(caderas) / 2
            def brazo(w, s):
                if not (ok(w) and ok(s)):
                    return {"estado": "?", "x": None}
                y = lm[w].y
                est = "up" if y < lm[s].y - 0.02 else ("mid" if y < hip_y else "down")
                return {"estado": est, "x": round(lm[w].x * 100)}
            cx = (lm[11].x + lm[12].x + lm[23].x + lm[24].x) / 4
            r["personas"].append({"cx": round(cx * 100), "izq": brazo(15, 11), "der": brazo(16, 12),
                                  "munecas": [(lm[15].x, lm[15].y), (lm[16].x, lm[16].y)],
                                  "alto_torso": round(abs(hip_y - sh_y), 3)})
        r["personas"].sort(key=lambda p: p["cx"])
        fr = face.detect(img)
        for k, bs in enumerate(fr.face_blendshapes):
            d = {c.category_name: c.score for c in bs}
            sonrisa = (d.get("mouthSmileLeft", 0) + d.get("mouthSmileRight", 0)) / 2
            boca = d.get("jawOpen", 0)
            parp = (d.get("eyeBlinkLeft", 0) + d.get("eyeBlinkRight", 0)) / 2
            h = ((d.get("eyeLookOutLeft", 0) - d.get("eyeLookInLeft", 0)) + (d.get("eyeLookInRight", 0) - d.get("eyeLookOutRight", 0))) / 2
            v = ((d.get("eyeLookUpLeft", 0) + d.get("eyeLookUpRight", 0)) - (d.get("eyeLookDownLeft", 0) + d.get("eyeLookDownRight", 0))) / 2
            mir = []
            if h > 0.25:
                mir.append("to THEIR left")
            elif h < -0.25:
                mir.append("to THEIR right")
            if v > 0.25:
                mir.append("up")
            elif v < -0.25:
                mir.append("down")
            nar = fr.face_landmarks[k][1]
            r["caras"].append({"x": round(fr.face_landmarks[k][1].x * 100), "sonrisa": round(sonrisa, 2), "boca": round(boca, 2),
                               "parpadeo": round(parp, 2), "mirada": " and ".join(mir) or "straight ahead/at the lens"})
        r["caras"].sort(key=lambda c: c["x"])
        hr = hand.detect(img)
        for k, h in enumerate(hr.hand_landmarks):
            lado = hr.handedness[k][0].category_name
            r["manos"].append({"lado_mediapipe": lado, "x": round(h[0].x * 100), "y": round(h[0].y * 100), "gesto": dedos(h)})
        if obj is not None:
            orr = obj.detect(img)
            if orr.detections:
                bb = max(orr.detections, key=lambda d: d.categories[0].score).bounding_box
                r["balon"] = {"x": round((bb.origin_x + bb.width / 2) / img.width * 100), "y": round((bb.origin_y + bb.height / 2) / img.height * 100),
                              "ancho": round(bb.width / img.width * 100, 1)}
        mun = [(pi, m) for pi, p in enumerate(r["personas"]) for m in p["munecas"]]
        best = None
        for (pa, ma) in mun:
            for (pb, mb) in mun:
                if pa < pb:
                    dd = math.hypot((ma[0] - mb[0]), (ma[1] - mb[1]) * img.height / img.width)
                    best = dd if best is None or dd < best else best
        r["contactos"] = round(best * 100) if best is not None else None
        for p in r["personas"]:
            p.pop("munecas", None)
        rows.append(r)

    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    json.dump({"id": a.id, "fuente": src, "paso": a.paso, "t0": a.t0, "t1": t1, "filas": rows},
              open(ev(a.id, "medidas", "partitura.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = ["# Action score: %s (%.3f-%.3f s, step %.3f s)" % (a.id, a.t0, t1, a.paso), "",
         "Measured by code (MediaPipe). Side = side of the person's BODY; \"x\" = position in the frame (%). \"?\" = no reliable data.",
         "People numbered left to right at each instant. Nothing here replaces looking at the frames.", "",
         "## Camera in words (camera.txt)"] + camara_en_palabras(a.id) + ["", "## Per instant"]
    for r in rows:
        partes = []
        for k, p in enumerate(r["personas"]):
            partes.append("P%d(x%d%%) left:%s%s right:%s%s" % (k + 1, p["cx"], p["izq"]["estado"], "" if p["izq"]["x"] is None else "@%d" % p["izq"]["x"],
                                                              p["der"]["estado"], "" if p["der"]["x"] is None else "@%d" % p["der"]["x"]))
        if r["caras"]:
            partes.append("FACES " + "; ".join("x%d%%: smile %.2f mouth %.2f blink %.2f gaze %s" % (c["x"], c["sonrisa"], c["boca"], c["parpadeo"], c["mirada"]) for c in r["caras"]))
        if r["manos"]:
            partes.append("HANDS " + "; ".join("%s x%d%% y%d%% %s" % (m["lado_mediapipe"], m["x"], m["y"], m["gesto"]) for m in r["manos"]))
        if r["balon"]:
            partes.append("BALL x%d%% y%d%% (width %.1f%%)" % (r["balon"]["x"], r["balon"]["y"], r["balon"]["ancho"]))
        if r["contactos"] is not None and r["contactos"] < 10:
            partes.append("**HANDS CLOSE between people (%d %% of the width)**" % r["contactos"])
        L.append("- %.3f s: %s" % (r["t"], " | ".join(partes) if partes else "(no detections)"))
    open(ev(a.id, "medidas", "partitura.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("OK score -> evidencia/%s/medidas/partitura.md (%d instants)" % (a.id, len(rows)))


if __name__ == "__main__":
    main()
