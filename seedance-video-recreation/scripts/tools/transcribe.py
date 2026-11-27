import sys, wave
import numpy as np
from faster_whisper import WhisperModel
with wave.open(sys.argv[1], "rb") as w:
    sr = w.getframerate(); n = w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
print("sr", sr, "dur", len(a)/sr)
m = WhisperModel("small", device="cpu", compute_type="int8")
segs, info = m.transcribe(a, word_timestamps=True, language="en", beam_size=5)
for s in segs:
    print(f"[{s.start:.2f}-{s.end:.2f}] {s.text.strip()}")
    for w in (s.words or []):
        print(f"   {w.start:.2f}-{w.end:.2f} {w.word}")
