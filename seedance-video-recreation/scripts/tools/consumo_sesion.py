#!/usr/bin/env python3
"""Consumo del AGENTE PRINCIPAL de una sesión (lo que consumo.py no cubre), leído de su transcripción local. Solo lectura.

Uso:  py tools/consumo_sesion.py [--sesion <id>] [--desde <ISO>] [--hasta <ISO>]
Sin --sesion toma la transcripción más reciente del proyecto. Suma por mensaje del modelo (sin duplicar ids):
llamadas, entrada nueva, caché creada, caché leída y salida. --desde/--hasta (p. ej. 2026-11-01T21:30:00Z) acotan un tramo
para comparar un ensayo con una línea base.
"""
import argparse, glob, json, os


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sesion"); ap.add_argument("--desde", default=""); ap.add_argument("--hasta", default="9")
    a = ap.parse_args()
    base = os.path.expanduser("~/.claude/projects/*seedance*/")
    fs = glob.glob(base + (a.sesion + "*.jsonl" if a.sesion else "*.jsonl"))
    if not fs:
        raise SystemExit("sin transcripción")
    f = max(fs, key=os.path.getmtime)
    msgs = {}
    for l in open(f, encoding="utf-8", errors="replace"):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        m = d.get("message")
        ts = d.get("timestamp", "")
        if not isinstance(m, dict) or m.get("role") != "assistant" or not (a.desde <= ts <= a.hasta):
            continue
        mid = m.get("id") or d.get("uuid")
        u = m.get("usage") or {}
        if mid not in msgs or u.get("output_tokens", 0) >= msgs[mid].get("output_tokens", 0):
            msgs[mid] = u
    s = lambda k: sum(u.get(k, 0) or 0 for u in msgs.values())  # noqa: E731
    print(f"{os.path.basename(f)}: llamadas={len(msgs)} entrada={s('input_tokens')} cache_creada={s('cache_creation_input_tokens')} "
          f"cache_leida={s('cache_read_input_tokens')} salida={s('output_tokens')}")


if __name__ == "__main__":
    main()
