#!/usr/bin/env python3
"""Clasifica los SONIDOS del audio de un video (YAMNet, MediaPipe): voz, risa, grito, aplauso, música, murmullo…

Uso (con el Python del entorno de MediaPipe):
    ~/.cache/seedance-tools/venv-mp/Scripts/python.exe tools/sonidos.py <audio.wav> [--paso 0.5] [--umbral 0.25]
Imprime, por tramo de ~0.5 s, las 3 etiquetas más probables (solo las de puntuación ≥ umbral). Lo usa tools/audiopaso.py.
LÍMITES: YAMNet distingue 521 clases de sonido general, no personas ni palabras; con voz y música mezcladas puede etiquetar
«Speech» y «Music» a la vez; la risa de una persona entre mucho ruido puede quedar como «Speech» o «Crowd». Es una pista
objetiva, no una verdad: lo que oye el usuario manda.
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
        print("%.2f s: %s" % (t, "; ".join("%s %.2f" % c for c in cats) or "(sin etiqueta clara)"))


if __name__ == "__main__":
    main()
