#!/usr/bin/env python3
"""REAL consumption per subagent, read from the session's local transcripts (read-only; launches nothing and uses no tokens).

Usage:  python3 tools/consumo.py [--dir <subagents folder>] [--ultimos N] [--csv metricas/consumo-agentes.csv]
Per agent: type, description, model messages, tool calls and tokens (new input, cache created, cache read, output).
Source: the `usage` field of each message in  ~/.claude/projects/<project>/<session>/subagents/agent-*.jsonl  (+ .meta.json).
LIMITS: (1) they only exist while the container/session lives (not saved in the repo unless --csv is used); (2) `output_tokens` can
come up short on streaming messages; (3) it does not cover the main agent's context; (4) these are token counts, not cost:
cache reads are billed much cheaper than new input. Without those transcripts the tool does not invent figures.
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
        sys.exit("No subagent transcripts available: real consumption cannot be measured (figures are not invented).")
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
    print(f"TOTAL ({len(rows)} agents): " + ", ".join(f"{k}={v}" for k, v in tot.items()))
    if a.csv:
        new = not os.path.exists(a.csv)
        with open(a.csv, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            if new:
                w.writeheader()
            w.writerows(rows)
        print(f"-> appended to {a.csv}")


if __name__ == "__main__":
    main()
