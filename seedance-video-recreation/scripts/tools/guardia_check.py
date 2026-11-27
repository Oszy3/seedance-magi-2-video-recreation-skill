"""Comprobación rápida tras editar un prompt (la llama el mod seedance-guardia).

Uso:  py -X utf8 tools/guardia_check.py <id> [<id> ...]
Para cada prompt: lint (errores y avisos) y frases con negación dentro del bloque que pueden ser
reacciones a un resultado anterior (R54). Imprime un resumen corto; código 1 si algún lint tiene errores.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lint_prompt as LP  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEG = re.compile(r"\b(not|never|no|without|nothing|nobody)\b", re.I)
# negaciones que son plantilla del proyecto, no reacciones a un resultado anterior
OK = re.compile(r"no cuts|No music|No dialogue|no rings|no logos?|no letters|no readable|nothing exaggerated|not muscular|"
                r"no filter|No one speaks|no zoom|not frozen|never opening wide|never into empty space|never seen|"
                r"no stabilization|no cinematic", re.I)


def r54(block):
    out = []
    for i, line in enumerate(block.splitlines(), 1):
        if line.lstrip().startswith(("Avoid:", "Natural color grading")):
            continue
        rest = OK.sub("", line)
        for m in NEG.finditer(rest):
            frag = rest[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
            out.append(f"  línea {i}: …{frag.strip()}…")
    return out


FULL = "--completo" in sys.argv
CACHE_F = os.path.join(ROOT, "metricas", ".guardia-cache.json")
try:
    CACHE = json.load(open(CACHE_F, encoding="utf-8"))
except (OSError, ValueError):
    CACHE = {}


def main():
    ids = [a for a in sys.argv[1:] if a != "--completo"]
    bad = False
    for pid in ids:
        path = os.path.join(ROOT, "prompts", pid + ".md")
        if not os.path.exists(path):
            continue
        try:
            res = LP.lint(pid, root=ROOT)
        except Exception as ex:  # noqa: BLE001
            print(f"[{pid}] lint no se pudo ejecutar: {ex}")
            continue
        errs = [r for r in res if r[1] == "ERROR"]
        warns = [r for r in res if r[1] != "ERROR"]
        bad |= bool(errs)
        seen = CACHE.get(pid, {})
        wkeys = [f"{c}|{m[:70]}" for c, lvl, m in warns]
        block = LP.extract_block(open(path, encoding="utf-8").read())
        neg = r54(block)
        news = [(c, m) for (c, lvl, m), k in zip(warns, wkeys) if k not in seen.get("w", [])]
        neg_changed = len(neg) != seen.get("neg", -1)
        CACHE[pid] = {"w": wkeys, "neg": len(neg)}
        if not (errs or news or neg_changed or FULL):  # consumo: sin novedades = una línea
            print(f"[{pid}] LINT: 0 errores, {len(warns)} avisos (sin novedades)")
            continue
        print(f"[{pid}] LINT: {len(errs)} errores, {len(warns)} avisos ({len(news)} nuevos)")
        for c, lvl, m in errs:
            print(f"  {c} · {lvl} · {m}")
        for c, m in (news if not FULL else [(c, m) for c, lvl, m in warns]):
            print(f"  {c} · {m if FULL else m[:90]}")
        if neg and (neg_changed or FULL):
            print(f"[{pid}] R54: {len(neg)} negación(es) en el bloque (revisa si reaccionan a un resultado anterior)")
            if FULL:
                print("\n".join(neg[:3]) + ("\n  …" if len(neg) > 3 else ""))
    try:
        json.dump(CACHE, open(CACHE_F, "w", encoding="utf-8"))
    except OSError:
        pass
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
