#!/usr/bin/env python3
"""Registro estructurado de ERRORES DE INTERPRETACIÓN detectados (aprendizaje a partir de errores reales).

Archivo: metricas/errores-interpretacion.jsonl (una entrada JSON por línea; sin base de datos).
Campos: id, fecha, video, tipo, afirmacion_incorrecta, interpretacion_equivocada, evidencia, correccion, regla_preventiva,
        detectado_por (usuario|auditor|medicion|principal), compartido_generador_auditor (bool: ambos dieron por buena la
        interpretación equivocada), disparador (regex en inglés para reconocer el patrón en un prompt), notas.
Tipos: profundidad · lado · orientacion · camara · objeto · entrada_salida · atribucion_movimiento · secuencia · magnitud · expresion · otro

Uso:
  python3 tools/errores.py list [--tipo T]
  python3 tools/errores.py add --json '{"video":"…","tipo":"…",…}'      (id y fecha se rellenan solos)
  python3 tools/errores.py coincidencias <id>     patrones conocidos que aparecen en prompts/<id>.md (los usa ciclo.py brief y el lint)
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
    errs = [f"falta «{k}»" for k in REQ if k not in e]
    if e.get("tipo") and e["tipo"] not in TIPOS:
        errs.append(f"tipo «{e['tipo']}» no válido ({', '.join(sorted(TIPOS))})")
    if e.get("disparador"):
        try:
            re.compile(e["disparador"])
        except re.error as x:
            errs.append(f"disparador no es una regex válida: {x}")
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
    return (f"{e['id']} [{e['tipo']}, {e['video']}] interpretación equivocada: {e['interpretacion_equivocada']} → "
            f"regla preventiva: {e['regla_preventiva']}" + (" (error COMPARTIDO por generador y auditor)" if e.get("compartido_generador_auditor") else ""))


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
        print("Añadido", e["id"])
    elif a[0] == "por-lote":  # R124: ¿bajan los errores que se escapan hasta el usuario? (métrica de éxito de la ficha + lector ciego)
        import collections
        tot, usr, comp = collections.Counter(), collections.Counter(), collections.Counter()
        for e in cargar():
            m = re.search(r"lote(\d+)", e.get("video") or "")
            L = int(m.group(1)) if m else 0
            tot[L] += 1
            usr[L] += str(e.get("detectado_por", "")).startswith("usuario")
            comp[L] += bool(e.get("compartido_generador_auditor"))
        print("lote | errores | los vio el usuario (escaparon) | generador y auditor coincidieron")
        for L in sorted(tot):
            print(f"{L:>4} | {tot[L]:>7} | {usr[L]:>30} | {comp[L]:>8}")
    elif a[0] == "coincidencias":
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import lint_prompt as LP
        block = LP.extract_block(open(os.path.join(ROOT, "prompts", a[1] + ".md"), encoding="utf-8").read())
        res = coincidencias(block)
        for e, frag in res:
            print(f"«{frag}» → {resumen(e)}")
        print(f"{len(res)} patrón(es) conocido(s)")
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
