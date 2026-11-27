#!/usr/bin/env python3
"""Classifies the SOUNDS of a video's audio (YAMNet, MediaPipe): voice, laughter, shout, applause, music, murmur...

Usage (with the MediaPipe environment's Python):
    ~/.cache/seedance-tools/venv-mp/Scripts/python.exe tools/sonidos.py <audio.wav> [--paso 0.5] [--umbral 0.25]
Prints, for each ~0.5 s segment, the 3 most probable labels (only those scoring >= threshold). Used by tools/audiopaso.py.
LIMITS: YAMNet tells 521 classes of general sound, not people or words; with voice and music mixed it may label "Speech" and
"Music" at once; one person's laughter amid a lot of noise may end up as "Speech" or "Crowd". It is an objective clue, not a
truth: what the user hears wins.
"""
import argparse, os, sys
import numpy as np

MODEL = os.path.expanduser("~/.cache/seedance-tools/models/yamnet.tflite")
INTERES = ("Laughter", "Giggle", "Chuckle", "Belly laugh", "Shout", "Yell", "Screaming", "Applause", "Clapping", "Cheering",
           "Crowd", "Music", "Speech", "Male speech", "Female speech", "Whispering", "Singing", "Gunshot", "Door", "Footsteps")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--umbral", type=float, default=0.25)
    a = ap.parse_args()
    import soundfile as sf  # noqa
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import audio as mpa
    from mediapipe.tasks.python.components import containers
    data, sr = sf.read(a.audio, dtype="float32")
    if data.ndim > 1:
        data = data.mean(1)
    if sr != 16000:
        n = int(len(data) * 16000 / sr)
        data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data).astype("float32")
        sr = 16000
    opts = mpa.AudioClassifierOptions(base_options=mpt.BaseOptions(model_asset_path=MODEL), max_results=5,
                                      running_mode=mpa.RunningMode.AUDIO_CLIPS)
    with mpa.AudioClassifier.create_from_options(opts) as clf:
        res = clf.classify(containers.AudioData.create_from_array(data, sr))
    for r in res:
        t = r.timestamp_ms / 1000.0
        cats = [(c.category_name, c.score) for c in r.classifications[0].categories if c.score >= a.umbral]
        print("%.2f s: %s" % (t, "; ".join("%s %.2f" % c for c in cats) or "(no clear label)"))


if __name__ == "__main__":
    main()
