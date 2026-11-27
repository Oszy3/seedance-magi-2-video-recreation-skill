#!/usr/bin/env python3
"""Genera el paquete de evidencia de un video para el auditor de prompts.

Uso:
    python3 tools/extract_evidence.py <video.mp4> <id-del-video> [--fps 4] [--out evidencia]

Crea  evidencia/<id-del-video>/  con:
    meta.json          duración, resolución, fps, si tiene audio
    scenes.txt         instantes (s) de cortes de plano detectados
    sheets/            fichas de contacto con el tiempo de cada fotograma escrito encima
    frames/            fotogramas sueltos (JPG) a --fps, nombrados por tiempo (t_003.50.jpg)
    audio.wav          audio mono 16 kHz
    transcript.txt     transcripción con tiempos por palabra (si Whisper está disponible)
    pitch.txt          tono medio (Hz) por segmento hablado, orientativo para género de la voz
    LEEME.md           qué hay en el paquete y cómo leerlo

El paquete es evidencia OBJETIVA del video: no contiene interpretación.
La carpeta evidencia/ está en .gitignore.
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
        return "PIL no disponible: no se generaron fichas de contacto (usa frames/)."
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
    return f"{n} fichas generadas"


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
        open(out_txt, "w").write("TRANSCRIPCIÓN NO DISPONIBLE: no hay faster-whisper en este entorno.\n"
                                 "El auditor debe marcar los diálogos como NO VERIFICABLES.\n")
        return False
    r = run([py, "-c", WHISPER_SNIPPET, wav])
    open(out_txt, "w").write(r.stdout + (("\nERRORES:\n" + r.stderr) if r.returncode else ""))
    return r.returncode == 0


def pitch_by_segment(wav, transcript_txt, out_txt):
    import re
    try:
        import numpy as np
        import wave
    except Exception:
        open(out_txt, "w").write("numpy no disponible.\n")
        return
    segs = []
    for line in open(transcript_txt):
        m = re.match(r"\[(\d+\.\d+)-(\d+\.\d+)\]\s*(.*)", line)
        if m:
            segs.append((float(m[1]), float(m[2]), m[3]))
    with wave.open(wav) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)
    lines = ["Tono medio por segmento (orientativo: ~85-155 Hz suele ser voz masculina, ~165-255 Hz femenina)."]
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
        med = f"{float(np.median(f0s)):.0f} Hz ({len(f0s)} tramas)" if f0s else "sin estimación"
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
        sys.exit(f"No existe el video: {a.video}")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"Falta {tool}")

    out = os.path.join(a.out, a.video_id)
    os.makedirs(out, exist_ok=True)

    meta = probe(a.video)
    meta["source"] = os.path.abspath(a.video)
    meta["frames_fps"] = a.fps
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2)

    frames = extract_frames(a.video, os.path.join(out, "frames"), a.fps)
    sheets_msg = make_sheets(frames, os.path.join(out, "sheets"))

    cuts = scene_cuts(a.video)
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
        open(os.path.join(out, "transcript.txt"), "w").write("El video no tiene pista de audio.\n")

    cam = run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure_camera.py"),
               a.video, a.video_id, "--out", a.out])
    cam_ok = cam.returncode == 0

    open(os.path.join(out, "LEEME.md"), "w").write(f"""# Paquete de evidencia: {a.video_id}

Video original: `{meta['source']}`
Duración: {meta['duration_s']:.2f} s · {meta['width']}x{meta['height']} · {meta['fps']} fps · audio: {meta['has_audio']}

- `sheets/`  fichas de contacto; cada celda lleva su tiempo en segundos. Empieza por aquí.
- `frames/`  fotogramas individuales a {a.fps} fps; el nombre es el tiempo (`t_003.50.jpg` = 3.50 s). Para más detalle usa ffmpeg sobre el video original.
- `scenes.txt`  cortes de plano.
- `camera.txt`  movimiento de cámara estimado (pan, inclinación, zoom) cada 0.5 s: medido={cam_ok}. Orientativo; contrástalo con un objeto fijo.
- `transcript.txt` / `pitch.txt`  diálogo con tiempos por palabra y tono medio de la voz (si Whisper estaba disponible: {tr_ok}).
- {sheets_msg}

Esto es evidencia objetiva; no incluye interpretación. Toda afirmación sobre el video debe poder señalarse aquí o en el video original.
""")
    print(f"OK -> {out}  ({len(frames)} fotogramas; {sheets_msg}; transcripción: {tr_ok}; cortes: {len(cuts)})")


if __name__ == "__main__":
    main()
