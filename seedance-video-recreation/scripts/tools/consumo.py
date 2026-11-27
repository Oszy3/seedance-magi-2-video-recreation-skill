#!/usr/bin/env python3
"""Consumo REAL por subagente, leído de las transcripciones locales de la sesión (solo lectura; no lanza nada ni consume tokens).

Uso:  python3 tools/consumo.py [--dir <carpeta subagents>] [--ultimos N] [--csv metricas/consumo-agentes.csv]
Por agente: tipo, descripción, mensajes del modelo, llamadas a herramientas y tokens (entrada nueva, caché creada, caché leída, salida).
Fuente: campo `usage` de cada mensaje en  ~/.claude/projects/<proyecto>/<sesión>/subagents/agent-*.jsonl  (+ .meta.json).
LÍMITES: (1) solo existen mientras vive el contenedor/sesión (no se guardan en el repo salvo con --csv); (2) `output_tokens` puede
quedar corto en mensajes en streaming; (3) no cubre el contexto del agente principal; (4) son recuentos de tokens, no coste:
la caché leída se factura mucho más barata que la entrada nueva. Sin esas transcripciones la herramienta no inventa cifras.
"""
import argparse, csv, glob, json, os, sys


def default_dir():
    c = sorted(glob.glob(os.path.expanduser("~/.claude/projects/*/*/subagents")), key=os.path.getmtime)
    return c[-1] if c else None


def resumen(path):
    msgs, tools = {}, set()
    for l in open(path, encoding="utf-8", errors="replace"):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        m = d.get("message")
        if not isinstance(m, dict) or m.get("role") != "assistant":
            continue
        mid = m.get("id") or d.get("uuid")
        u = m.get("usage") or {}
        if mid not in msgs or u.get("output_tokens", 0) >= msgs[mid].get("output_tokens", 0):
            msgs[mid] = u
        for b in m.get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                tools.add(b.get("id"))
    s = lambda k: sum(u.get(k, 0) or 0 for u in msgs.values())  # noqa: E731
    return {"mensajes": len(msgs), "herramientas": len(tools), "entrada": s("input_tokens"),
            "cache_creada": s("cache_creation_input_tokens"), "cache_leida": s("cache_read_input_tokens"), "salida": s("output_tokens")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir")
    ap.add_argument("--ultimos", type=int, default=0)
    ap.add_argument("--csv")
    a = ap.parse_args()
    d = a.dir or default_dir()
    if not d or not os.path.isdir(d):
        sys.exit("No hay transcripciones de subagentes disponibles: no se puede medir el consumo real (no se inventan cifras).")
    files = sorted(glob.glob(os.path.join(d, "agent-*.jsonl")), key=os.path.getmtime)
    if a.ultimos:
        files = files[-a.ultimos:]
    rows = []
    for f in files:
        meta = {}
        try:
            meta = json.load(open(f[:-6] + ".meta.json"))
        except Exception:  # noqa: BLE001
            pass
        r = resumen(f)
        r.update({"agente": os.path.basename(f)[6:-6], "tipo": meta.get("agentType", "?"), "descripcion": meta.get("description", "")[:50]})
        rows.append(r)
    cols = ["agente", "tipo", "descripcion", "mensajes", "herramientas", "entrada", "cache_creada", "cache_leida", "salida"]
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(r[c]) for c in cols))
    tot = {k: sum(r[k] for r in rows) for k in ("mensajes", "herramientas", "entrada", "cache_creada", "cache_leida", "salida")}
    print(f"TOTAL ({len(rows)} agentes): " + ", ".join(f"{k}={v}" for k, v in tot.items()))
    if a.csv:
        new = not os.path.exists(a.csv)
        with open(a.csv, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            if new:
                w.writeheader()
            w.writerows(rows)
        print(f"→ añadido a {a.csv}")


if __name__ == "__main__":
    main()
