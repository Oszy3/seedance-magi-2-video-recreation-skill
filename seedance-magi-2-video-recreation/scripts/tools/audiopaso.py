#!/usr/bin/env python3
"""IMPROVED AUDIO of the evidence package: Whisper "medium" transcript, voice separated from the music (Demucs) and sound labels.

Usage (with the audio environment's Python):
    ~/.cache/seedance-tools/venv-audio/Scripts/python.exe tools/audiopaso.py <id> [--sin-demucs] [--modelo medium]
Writes evidencia/<id>/medidas/audio-mejorado.md with:
  1. Transcript of the ORIGINAL track (Whisper medium, CPU int8, with per-word times).
  2. Transcript of the SEPARATED VOICE (Demucs htdemucs, vocals only): useful with music or noise underneath.
  3. Sound labels per segment (YAMNet, via tools/sonidos.py and the MediaPipe environment): voice, laughter, shout, applause, music...
Installation: see tools/requirements-vision.txt. LIMITS: Whisper can hallucinate short phrases (compare the two transcripts and
check against what the user hears, which wins); YAMNet classifies ~1 s windows and cannot tell people apart; Demucs isolates the
voice but not who is speaking. It is one more objective track; it does not replace the user's ear.
"""
import argparse, json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PY_MP = os.path.expanduser("~/.cache/seedance-tools/venv-mp/Scripts/python.exe")


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def transcribir(modelo, wav):
    from faster_whisper import WhisperModel
    import numpy as np, soundfile as sf
    data, sr = sf.read(wav, dtype="float32")  # read with soundfile (avoids the PyAV version conflict)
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
    return out or ["(no voice detected)"]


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
        sys.exit("%s does not exist (run extract_evidence.py first)" % wav)
    L = ["# Improved audio: %s" % a.id, "",
         "Whisper %s (CPU int8) + Demucs + YAMNet. Additional objective track; what the user hears wins." % a.modelo, "",
         "## 1. Transcript of the original track"] + transcribir(a.modelo, wav)
    tmp = tempfile.mkdtemp(prefix="audiopaso_")
    if not a.sin_demucs:
        voz, err = separar_voz(wav, tmp)
        L += ["", "## 2. Transcript of the separated voice (Demucs)"]
        L += transcribir(a.modelo, voz) if voz else ["(Demucs could not separate: %s)" % err.strip()]
    L += ["", "## 3. Sound labels (YAMNet, ~1 s windows)"]
    if os.path.exists(PY_MP):
        r = subprocess.run([PY_MP, os.path.join(ROOT, "tools", "sonidos.py"), wav], capture_output=True, text=True)
        L += [l for l in r.stdout.splitlines() if l.strip()] or ["(no output: %s)" % r.stderr[-300:]]
    else:
        L += ["(the MediaPipe environment is missing: %s)" % PY_MP]
    os.makedirs(ev(a.id, "medidas"), exist_ok=True)
    open(ev(a.id, "medidas", "audio-mejorado.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("OK -> evidencia/%s/medidas/audio-mejorado.md" % a.id)


if __name__ == "__main__":
    main()
