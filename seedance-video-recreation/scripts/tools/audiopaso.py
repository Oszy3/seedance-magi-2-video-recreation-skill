#!/usr/bin/env python3
"""AUDIO mejorado del paquete de evidencia: transcripción con Whisper «medium», voz separada de la música (Demucs) y etiquetas de sonido.

Uso (con el Python del entorno de audio):
    ~/.cache/seedance-tools/venv-audio/Scripts/python.exe tools/audiopaso.py <id> [--sin-demucs] [--modelo medium]
Escribe evidencia/<id>/medidas/audio-mejorado.md con:
  1. Transcripción de la pista ORIGINAL (Whisper medium, CPU int8, con tiempos por palabra).
  2. Transcripción de la VOZ SEPARADA (Demucs htdemucs, solo voz): útil con música o ruido debajo.
  3. Etiquetas de sonido por tramo (YAMNet, vía tools/sonidos.py y el entorno de MediaPipe): voz, risa, grito, aplauso, música…
Instalación: ver tools/requirements-vision.txt. LÍMITES: Whisper puede alucinar frases cortas (comparar las dos transcripciones y
contrastar con lo que oye el usuario, que manda); YAMNet clasifica por ventanas de ~1 s y no distingue personas; Demucs aísla la voz
pero no quién habla. Es una pista objetiva más; no sustituye al oído del usuario.
"""
import argparse, json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PY_MP = os.path.expanduser("~/.cache/seedance-tools/venv-mp/Scripts/python.exe")


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def transcribir(modelo, wav):
    from faster_whisper import WhisperModel
    import numpy as np, soundfile as sf
    data, sr = sf.read(wav, dtype="float32")  # se lee con soundfile (evita el conflicto de versiones de PyAV)
    if data.ndim > 1:
        data = data.mean(1)
    if sr != 16000:
        n = int(len(data) * 16000 / sr)
        data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data).astype("float32")
    m = WhisperModel(modelo, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(data, word_timestamps=True, language="en", beam_size=5, vad_filter=False,
                           condition_on_previous_text=False)
    out = []
    for s in segs:
        out.append("[%.2f-%.2f] %s" % (s.start, s.end, s.text.strip()))
        out.append("   " + " ".join("%s(%.2f)" % (w.word.strip(), w.start) for w in s.words))
    return out or ["(sin voz detectada)"]


def separar_voz(wav, tmp):
    r = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-d", "cpu", "-o", tmp, wav],
                       capture_output=True, text=True)
    base = os.path.splitext(os.path.basename(wav))[0]
    voz = os.path.join(tmp, "htdemucs", base, "vocals.wav")
    return voz if os.path.exists(voz) else None, (r.stderr or "")[-400:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--modelo", default="medium")
    ap.add_argument("--sin-demucs", action="store_true")
    a = ap.parse_args()
    wav = ev(a.id, "audio.wav")
    if not os.path.exists(wav):
        sys.exit("No existe %s (corre extract_evidence.py primero)" % wav)
    L = ["# Audio mejorado: %s" % a.id, "",
         "Whisper %s (CPU int8) + Demucs + YAMNet. Pista objetiva adicional; lo que oye el usuario manda." % a.modelo, "",
         "## 1. Transcripción de la pista original"] + transcribir(a.modelo, wav)
    tmp = tempfile.mkdtemp(prefix="audiopaso_")
    if not a.sin_demucs:
        voz, err = separar_voz(wav, tmp)
        L += ["", "## 2. Transcripción de la voz separada (Demucs)"]
        L += transcribir(a.modelo, voz) if voz else ["(Demucs no pudo separar: %s)" % err.strip()]
    L += ["", "## 3. Etiquetas de sonido (YAMNet, ventanas de ~1 s)"]
    if os.path.exists(PY_MP):
        r = subprocess.run([PY_MP, os.path.join(ROOT, "tools", "sonidos.py"), wav], capture_output=True, text=True)
        L += [l for l in r.stdout.splitlines() if l.strip()] or ["(sin salida: %s)" % r.stderr[-300:]]
    else:
        L += ["(falta el entorno de MediaPipe: %s)" % PY_MP]
    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    open(ev(a.id, "medidas", "audio-mejorado.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("OK -> evidencia/%s/medidas/audio-mejorado.md" % a.id)


if __name__ == "__main__":
    main()
