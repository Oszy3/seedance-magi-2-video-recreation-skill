#!/usr/bin/env python3
"""Measures a video's CAMERA movement (pan, tilt, zoom) with numpy + PIL.

Usage:  python3 tools/measure_camera.py <video> <id> [--fps 10] [--out evidencia]
Writes evidencia/<id>/camera.txt: per interval, horizontal/vertical shift of the frame (in % of the width/height;
+ = the scene moves right/down in the frame, i.e. the camera turns LEFT/up) and accumulated zoom factor (>1 = closer, <1 = farther).
It is a global estimate (phase correlation + scale search): moving people dirty it; look at the confidence column (0-1).
It is rough evidence: check it against 2-3 crops.
"""
import argparse, os, subprocess, sys
import numpy as np
from PIL import Image

W, H = 144, 256

def frames(video, fps):
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", f"fps={fps},scale={W}:{H},format=gray",
           "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (W * H)
    return np.frombuffer(raw[:n * W * H], np.uint8).reshape(n, H, W).astype(np.float32)

WIN = np.outer(np.hanning(H), np.hanning(W)).astype(np.float32)

def rescale(img, s):
    if abs(s - 1) < 1e-6:
        return img
    im = Image.fromarray(img).resize((max(2, round(W * s)), max(2, round(H * s))), Image.BILINEAR)
    a = np.asarray(im, np.float32)
    out = np.full((H, W), img.mean(), np.float32)
    h, w = a.shape
    y0, x0 = (H - h) // 2, (W - w) // 2
    sy, sx = max(0, -y0), max(0, -x0)
    dy, dx = max(0, y0), max(0, x0)
    hh, ww = min(h - sy, H - dy), min(w - sx, W - dx)
    out[dy:dy + hh, dx:dx + ww] = a[sy:sy + hh, sx:sx + ww]
    return out

def pcorr(a, b):
    a = (a - a.mean()) * WIN
    b = (b - b.mean()) * WIN
    R = np.fft.fft2(a) * np.conj(np.fft.fft2(b))
    R /= np.abs(R) + 1e-9
    r = np.real(np.fft.ifft2(R))
    k = np.unravel_index(np.argmax(r), r.shape)
    dy, dx = k
    if dy > H // 2: dy -= H
    if dx > W // 2: dx -= W
    return dx, dy, float(r[k])

def step(a, b):
    best = None
    for s in np.arange(0.94, 1.0601, 0.01):
        dx, dy, c = pcorr(a, rescale(b, s))
        if best is None or c > best[3]:
            best = (dx, dy, s, c)
    return best  # b scaled by s aligns with a shifted by (dx,dy)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("video_id")
    ap.add_argument("--fps", type=float, default=10.0)
    ap.add_argument("--out", default="evidencia")
    a = ap.parse_args()
    fr = frames(a.video, a.fps)
    if len(fr) < 2:
        sys.exit("Too few frames")
    # Fixed overlays (subtitles, watermarks) fool the correlation: pixels that stay almost still across the whole video are masked
    # if they cover little area (if the camera is fixed, everything is static: nothing is masked).
    static = fr.std(axis=0) < 2.0
    masked = 0.0
    if 0 < static.mean() < 0.25:
        masked = float(static.mean())
        mean_img = fr.mean(axis=0)
        fr = np.where(static[None], mean_img[None].mean(), fr)
    zoom, px, py = 1.0, 0.0, 0.0
    rows = [(0.0, 0.0, 0.0, 1.0, 1.0)]
    for i in range(1, len(fr)):
        dx, dy, s, c = step(fr[i - 1], fr[i])
        # convention verified on a test video (zoom out ~x2, pan left, then pan right)
        zoom /= s
        px -= dx / W * 100
        py -= dy / H * 100
        rows.append((i / a.fps, px, py, zoom, c))
    out = os.path.join(a.out, a.video_id)
    os.makedirs(out, exist_ok=True)
    lines = ["Estimated camera movement (global). t=seconds; pan_x/pan_y = accumulated shift of the scene in % of the",
             "width/height (pan_x>0: the scene moves right in the frame = the camera turns left; pan_y>0: scene moves down =",
             "camera tilts up); zoom = accumulated factor relative to t=0 (<1 farther, >1 closer); conf = mean confidence of the interval (0-1).",
             "ROUGH GUIDE: moving people dirty it. Check against crops of a fixed object.", "",
             f"(static pixels masked: {masked*100:.0f}%)" if masked else "(no static overlay detected)",
             "   t(s)   pan_x%   pan_y%   zoom    conf"]
    step_s = 0.5
    last = -1
    cs = []
    for t, x, y, z, c in rows:
        cs.append(c)
        k = int(round(t / step_s))
        if abs(t - k * step_s) < 0.5 / a.fps and k != last:
            lines.append(f"{t:6.2f} {x:8.1f} {y:8.1f} {z:7.2f} {np.mean(cs):6.2f}")
            cs = []
            last = k
    open(os.path.join(out, "camera.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
