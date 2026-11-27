#!/usr/bin/env python3
"""Builds the evidence package of a video for the prompt auditor.

Usage:
    python3 tools/extract_evidence.py <video.mp4> <video-id> [--fps 4] [--out evidencia]

Creates  evidencia/<video-id>/  with:
    meta.json          duration, resolution, fps, whether it has audio
    scenes.txt         times (s) of the detected shot cuts
    sheets/            contact sheets with each frame's time written on it
    frames/            single frames (JPG) at --fps, named by time (t_003.50.jpg)
    audio.wav          mono 16 kHz audio
    transcript.txt     transcript with per-word times (if Whisper is available)
    pitch.txt          mean pitch (Hz) per spoken segment, a rough guide to the speaker's gender
    LEEME.md           what is in the package and how to read it

The package is OBJECTIVE evidence of the video: it contains no interpretation.
The evidencia/ folder is in .gitignore.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def probe(video):
    r = run(["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,width,height,r_frame_rate",
             "-of", "json", video])
    info = json.loads(r.stdout or "{}")
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    num, _, den = (v.get("r_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    return {
        "duration_s": float(info.get("format", {}).get("duration", 0)),
        "width": v.get("width"),
        "height": v.get("height"),
        "fps": round(fps, 2),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }


def extract_frames(video, out_frames, fps):
    os.makedirs(out_frames, exist_ok=True)
    tmp = os.path.join(out_frames, "_%05d.jpg")
    run(["ffmpeg", "-v", "error", "-i", video, "-vf", f"fps={fps}", "-qscale:v", "3", tmp, "-y"])
    names = sorted(glob.glob(os.path.join(out_frames, "_*.jpg")))
    for i, p in enumerate(names):
        t = i / fps
        os.replace(p, os.path.join(out_frames, f"t_{t:06.2f}.jpg"))
    return sorted(glob.glob(os.path.join(out_frames, "t_*.jpg")))


def make_sheets(frames, out_sheets, per_sheet=12, cols=4, width=360):
    os.makedirs(out_sheets, exist_ok=True)
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return "PIL not available: no contact sheets were generated (use frames/)."
    n = 0
    for start in range(0, len(frames), per_sheet):
        chunk = frames[start:start + per_sheet]
        tiles = []
        for p in chunk:
            im = Image.open(p).convert("RGB")
            h = int(im.height * width / im.width)
            im = im.resize((width, h))
            t = os.path.basename(p)[2:-4]
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 64, 18), fill=(0, 0, 0))
            d.text((4, 3), f"{t}s", fill=(255, 255, 0))
            tiles.append(im)
        rows = (len(tiles) + cols - 1) // cols
        th = tiles[0].height
        sheet = Image.new("RGB", (cols * width, rows * th), (0, 0, 0))
        for i, im in enumerate(tiles):
            sheet.paste(im, ((i % cols) * width, (i // cols) * th))
        t0 = os.path.basename(chunk[0])[2:-4]
        t1 = os.path.basename(chunk[-1])[2:-4]
        sheet.save(os.path.join(out_sheets, f"sheet_{t0}-{t1}.jpg"), quality=88)
        n += 1
    return f"{n} sheets generated"


def scene_cuts(video):
    r = run(["ffmpeg", "-v", "error", "-i", video, "-vf",
             "select='gt(scene,0.25)',showinfo", "-f", "null", "-"])
    import re
    times = re.findall(r"pts_time:([0-9.]+)", r.stderr or "")
    return [float(t) for t in times]


def find_whisper_python():
    try:
        import faster_whisper  # noqa: F401
        return sys.executable
    except Exception:
        pass
    env = os.environ.get("WHISPER_PYTHON")
    cands = [env] if env else []
    cands += glob.glob("/tmp/claude-*/**/venv/bin/python", recursive=True)
    for c in cands:
        if c and os.path.exists(c):
            r = run([c, "-c", "import faster_whisper"])
            if r.returncode == 0:
                return c
    return None


WHISPER_SNIPPET = r'''
import sys, wave
import numpy as np
from faster_whisper import WhisperModel
with wave.open(sys.argv[1], "rb") as w:
    sr = w.getframerate(); n = w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
m = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = m.transcribe(a, word_timestamps=True, language=sys.argv[2] if len(sys.argv) > 2 else None, beam_size=5)
print("language", info.language)
for s in segs:
    print(f"[{s.start:.2f}-{s.end:.2f}] {s.text.strip()}")
    for w in (s.words or []):
        print(f"   {w.start:.2f}-{w.end:.2f} {w.word}")
'''


def transcribe(wav, out_txt):
    py = find_whisper_python()
    if not py:
        open(out_txt, "w").write("TRANSCRIPT NOT AVAILABLE: faster-whisper is not installed in this environment.\n"
                                 "The auditor must mark the dialogue as NO VERIFICABLE (not verifiable).\n")
        return False
    r = run([py, "-c", WHISPER_SNIPPET, wav])
    open(out_txt, "w").write(r.stdout + (("\nERRORS:\n" + r.stderr) if r.returncode else ""))
    return r.returncode == 0


def pitch_by_segment(wav, transcript_txt, out_txt):
    import re
    try:
        import numpy as np
        import wave
    except Exception:
        open(out_txt, "w").write("numpy not available.\n")
        return
    segs = []
    for line in open(transcript_txt):
        m = re.match(r"\[(\d+\.\d+)-(\d+\.\d+)\]\s*(.*)", line)
        if m:
            segs.append((float(m[1]), float(m[2]), m[3]))
    with wave.open(wav) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)
    lines = ["Mean pitch per segment (rough guide: ~85-155 Hz is usually a male voice, ~165-255 Hz a female voice)."]
    for a, b, text in segs:
        s = x[int(a * sr):int(b * sr)]
        f0s = []
        for i in range(0, len(s) - 800, 400):
            fr = s[i:i + 800] - s[i:i + 800].mean()
            if np.sqrt((fr ** 2).mean()) < 300:
                continue
            ac = np.correlate(fr, fr, "full")[799:]
            lo, hi = int(sr / 400), int(sr / 70)
            k = int(np.argmax(ac[lo:hi])) + lo
            if ac[0] and ac[k] / ac[0] > 0.4:
                f0s.append(sr / k)
        med = f"{float(np.median(f0s)):.0f} Hz ({len(f0s)} frames)" if f0s else "no estimate"
        lines.append(f"[{a:.2f}-{b:.2f}] {med}  \"{text}\"")
    open(out_txt, "w").write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("video_id")
    ap.add_argument("--fps", type=float, default=4.0)
    ap.add_argument("--out", default="evidencia")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        sys.exit(f"Video not found: {a.video}")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"Missing tool: {tool}")

    out = os.path.join(a.out, a.video_id)
    os.makedirs(out, exist_ok=True)

    meta = probe(a.video)
    meta["source"] = os.path.abspath(a.video)
    meta["frames_fps"] = a.fps
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2)

    frames = extract_frames(a.video, os.path.join(out, "frames"), a.fps)
    sheets_msg = make_sheets(frames, os.path.join(out, "sheets"))

    cuts = scene_cuts(a.video)
    # Keep this line in Spanish: lint_extra.py looks for "ninguno" (= none) to know the take is continuous.
    open(os.path.join(out, "scenes.txt"), "w").write(
        "Cortes de plano detectados (s): " + (", ".join(f"{c:.2f}" for c in cuts) if cuts else "ninguno") + "\n")

    tr_ok = False
    if meta["has_audio"]:
        wav = os.path.join(out, "audio.wav")
        run(["ffmpeg", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav, "-y"])
        tr_ok = transcribe(wav, os.path.join(out, "transcript.txt"))
        if tr_ok:
            pitch_by_segment(wav, os.path.join(out, "transcript.txt"), os.path.join(out, "pitch.txt"))
    else:
        open(os.path.join(out, "transcript.txt"), "w").write("The video has no audio track.\n")

    cam = run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure_camera.py"),
               a.video, a.video_id, "--out", a.out])
    cam_ok = cam.returncode == 0

    open(os.path.join(out, "LEEME.md"), "w").write(f"""# Evidence package: {a.video_id}

Original video: `{meta['source']}`
Duration: {meta['duration_s']:.2f} s · {meta['width']}x{meta['height']} · {meta['fps']} fps · audio: {meta['has_audio']}

- `sheets/`  contact sheets; each cell carries its time in seconds. Start here.
- `frames/`  single frames at {a.fps} fps; the name is the time (`t_003.50.jpg` = 3.50 s). For more detail run ffmpeg on the original video.
- `scenes.txt`  shot cuts.
- `camera.txt`  estimated camera movement (pan, tilt, zoom) every 0.5 s: measured={cam_ok}. Rough guide; check it against a fixed object.
- `transcript.txt` / `pitch.txt`  dialogue with per-word times and mean pitch of the voice (if Whisper was available: {tr_ok}).
- {sheets_msg}

This is objective evidence; it contains no interpretation. Every claim about the video must be traceable to this package or to the original video.
""")
    print(f"OK -> {out}  ({len(frames)} frames; {sheets_msg}; transcript: {tr_ok}; cuts: {len(cuts)})")


if __name__ == "__main__":
    main()
