#!/usr/bin/env python3
"""Structured log of detected INTERPRETATION ERRORS (learning from real mistakes).

File: metricas/errores-interpretacion.jsonl (one JSON entry per line; no database).
Fields: id, fecha (date), video, tipo (type), afirmacion_incorrecta (wrong claim), interpretacion_equivocada (wrong interpretation),
        evidencia (evidence), correccion (fix), regla_preventiva (preventive rule),
        detectado_por (usuario|auditor|medicion|principal) (who caught it), compartido_generador_auditor (bool: both generator and
        auditor accepted the wrong interpretation), disparador (English regex that recognizes the pattern in a prompt), notas (notes).
Types: profundidad (depth) · lado (side) · orientacion · camara · objeto · entrada_salida · atribucion_movimiento · secuencia · magnitud · expresion · otro

Usage:
  python3 tools/errores.py list [--tipo T]
  python3 tools/errores.py add --json '{"video":"…","tipo":"…",…}'      (id and date are filled in automatically)
  python3 tools/errores.py coincidencias <id>     known patterns that appear in prompts/<id>.md (used by ciclo.py brief and the lint)
"""
import datetime, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUTA = os.path.join(ROOT, "metricas", "errores-interpretacion.jsonl")
REQ = ["video", "tipo", "afirmacion_incorrecta", "interpretacion_equivocada", "evidencia", "correccion", "regla_preventiva",
       "detectado_por", "compartido_generador_auditor"]
TIPOS = {"profundidad", "lado", "orientacion", "camara", "objeto", "entrada_salida", "atribucion_movimiento", "secuencia",
         "magnitud", "expresion", "otro"}


def cargar(ruta=None):
    ruta = ruta or RUTA
    if not os.path.exists(ruta):
        return []
    return [json.loads(l) for l in open(ruta, encoding="utf-8") if l.strip()]


def validar(e):
    errs = [f"missing «{k}»" for k in REQ if k not in e]
    if e.get("tipo") and e["tipo"] not in TIPOS:
        errs.append(f"type «{e['tipo']}» not valid ({', '.join(sorted(TIPOS))})")
    if e.get("disparador"):
        try:
            re.compile(e["disparador"])
        except re.error as x:
            errs.append(f"disparador is not a valid regex: {x}")
    return errs


def agregar(e, ruta=None):
    ruta = ruta or RUTA
    errs = validar(e)
    if errs:
        raise ValueError("; ".join(errs))
    cur = cargar(ruta)
    e = dict(e)
    e.setdefault("id", f"ERR{len(cur) + 1}")
    e.setdefault("fecha", datetime.date.today().isoformat())
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    return e


def coincidencias(block, ruta=None):
    out = []
    for e in cargar(ruta):
        rx = e.get("disparador")
        if not rx:
            continue
        m = re.search(rx, block, re.I)
        if m:
            out.append((e, m[0]))
    return out


def resumen(e):
    return (f"{e['id']} [{e['tipo']}, {e['video']}] wrong interpretation: {e['interpretacion_equivocada']} → "
            f"preventive rule: {e['regla_preventiva']}" + (" (error SHARED by generator and auditor)" if e.get("compartido_generador_auditor") else ""))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(1)
    if a[0] == "list":
        t = a[a.index("--tipo") + 1] if "--tipo" in a else None
        for e in cargar():
            if not t or e["tipo"] == t:
                print(resumen(e))
    elif a[0] == "add":
        e = agregar(json.loads(a[a.index("--json") + 1]))
        print("Added", e["id"])
    elif a[0] == "por-lote":  # R124: are the errors that slip through to the user going down? (success metric for the scene sheet + blind reader)
        import collections
        tot, usr, comp = collections.Counter(), collections.Counter(), collections.Counter()
        for e in cargar():
            m = re.search(r"lote(\d+)", e.get("video") or "")
            L = int(m.group(1)) if m else 0
            tot[L] += 1
            usr[L] += str(e.get("detectado_por", "")).startswith("usuario")
            comp[L] += bool(e.get("compartido_generador_auditor"))
        print("batch | errors | user saw them (escaped) | generator and auditor agreed")
        for L in sorted(tot):
            print(f"{L:>4} | {tot[L]:>7} | {usr[L]:>30} | {comp[L]:>8}")
    elif a[0] == "coincidencias":
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import lint_prompt as LP
        block = LP.extract_block(open(os.path.join(ROOT, "prompts", a[1] + ".md"), encoding="utf-8").read())
        res = coincidencias(block)
        for e, frag in res:
            print(f"«{frag}» → {resumen(e)}")
        print(f"{len(res)} known pattern(s)")
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
