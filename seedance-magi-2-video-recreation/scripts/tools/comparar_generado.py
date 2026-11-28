"""Side-by-side contact sheets of a generated video and its original (6 instants), to spot differences in scale, framing and garments.
Usage: py tools/comparar_generado.py <generated.mp4> <original.mp4> [output_dir]"""
import subprocess, sys, tempfile
from pathlib import Path

def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return float(r.stdout.strip())

def hoja(video, out, n=6):
    d = dur(video)
    ts = [d * (i + 0.5) / n for i in range(n)]
    tmp = Path(tempfile.mkdtemp())
    for i, t in enumerate(ts):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=360:-1", str(tmp / f"{i}.png")], check=True)
    ins = []
    for i in range(n):
        ins += ["-i", str(tmp / f"{i}.png")]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", f"hstack={n}", str(out)], check=True)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    gen, orig = Path(sys.argv[1]), Path(sys.argv[2])
    sal = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(".")
    sal.mkdir(parents=True, exist_ok=True)
    hoja(orig, sal / "hoja-original.png")
    hoja(gen, sal / "hoja-generado.png")
    print(f"Sheets in {sal}: hoja-original.png and hoja-generado.png (same relative instants)")
