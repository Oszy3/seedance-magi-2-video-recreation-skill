#!/usr/bin/env python3
"""Pre-pasos de un video en UNA sola llamada (consumo: cada llamada del generador relee todo su contexto).

Uso:  py tools/preparar.py <id> [--t0 A --t1 B] [--sin-audio] [--sin-gemini]
Ejecuta en orden, sin que el generador gaste una llamada por paso:
  1. ciclo.py medir <id>          -> medidas/personas.json, auto-trayectorias.md
  2. prepaso.py <id>              -> medidas/partitura.md (venv con MediaPipe)
  3. inicio.py <id> --todo        -> verif/inicio-*.jpg, verif/ventana-*.jpg y verif/ventanas.md (registro R80)
  4. audiopaso.py <id>            -> medidas/audio-mejorado.md (venv con Whisper/Demucs/YAMNet; ~1-2 min)
  5. gemini_video.py describir    -> gemini.md (R140: Gemini ve y oye el video entero y cuenta la escena; OPCIONAL: sin
                                     clave GEMINI_API_KEY o si Gemini se niega, se omite y el resto sigue igual)
Un paso que falla no detiene los demás: se anota y se declara. Imprime un resumen corto (rutas y estado), nunca el contenido.
Hay que LEER después: la partitura, las ventanas (verif/ventana-*.jpg), el audio mejorado y gemini.md; este script solo los
produce. gemini.md es un TESTIGO, no una medida: lo que diga y no coincida con las mediciones se pregunta al usuario.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CACHE = os.path.expanduser("~/.cache/seedance-tools")
PY_MP = os.path.join(CACHE, "venv-mp", "Scripts", "python.exe")
PY_AUDIO = os.path.join(CACHE, "venv-audio", "Scripts", "python.exe")


def run(nombre, cmd, salidas):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    faltan = [s for s in salidas if not os.path.exists(os.path.join(ROOT, s))]
    estado = "OK" if ok and not faltan else "FALLÓ"
    print(f"[{estado}] {nombre}")
    for s in salidas:
        print(f"    {s}" + ("" if s not in faltan else "  (no existe)"))
    if estado != "OK":
        cola = (r.stderr or r.stdout).strip().splitlines()[-3:]
        print("    " + " | ".join(l[:140] for l in cola))
    return estado == "OK"


def testigo_gemini(pid, ev):
    """Paso opcional: no cuenta como fallo de la preparación. No vuelve a subir el video si gemini.md ya existe."""
    salida = os.path.join(ROOT, ev, "gemini.md")
    if os.path.exists(salida):
        print(f"[OK] testigo Gemini (ya existía)\n    {ev}/gemini.md")
        return
    r = subprocess.run([sys.executable, "-X", "utf8", "tools/gemini_video.py", "describir", pid], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 0 and os.path.exists(salida):
        print(f"[OK] testigo Gemini\n    {ev}/gemini.md")
    else:
        motivo = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["sin detalle"]
        print(f"[OMITIDO] testigo Gemini (opcional): {motivo[0][:180]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--t0")
    ap.add_argument("--t1")
    ap.add_argument("--sin-audio", action="store_true")
    ap.add_argument("--sin-gemini", action="store_true")
    a = ap.parse_args()
    ev = f"evidencia/{a.id}"
    if not os.path.isdir(os.path.join(ROOT, ev)):
        sys.exit(f"No existe {ev}: ejecuta antes extract_evidence.py")
    rango = (["--t0", a.t0] if a.t0 else []) + (["--t1", a.t1] if a.t1 else [])
    res = [
        run("medir personas", [sys.executable, "tools/ciclo.py", "medir", a.id],
            [f"{ev}/medidas/personas.json"]),
        run("partitura", [PY_MP, "tools/prepaso.py", a.id] + rango, [f"{ev}/medidas/partitura.md"]),
        run("ventanas (R79/R80)", [sys.executable, "tools/inicio.py", a.id, "--todo"], [f"{ev}/verif/ventanas.md"]),
    ]
    if not a.sin_audio:
        res.append(run("audio mejorado", [PY_AUDIO, "tools/audiopaso.py", a.id], [f"{ev}/medidas/audio-mejorado.md"]))
    if not a.sin_gemini:
        testigo_gemini(a.id, ev)
    print(f"{sum(res)}/{len(res)} pasos listos. Falta LEER: partitura, ventanas (rellenar verif/ventanas.md), audio mejorado y gemini.md.")
    sys.exit(0 if all(res) else 1)


if __name__ == "__main__":
    main()
