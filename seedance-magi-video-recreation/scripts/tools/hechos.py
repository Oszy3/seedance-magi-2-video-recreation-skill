"""Version guard: fixed facts, repetitions and a diff against the previous version.

`ciclo.py snapshot` calls it (no need to run it by hand). Standalone use:
    py -X utf8 tools/hechos.py <id>            # checks the current block
    py -X utf8 tools/hechos.py <id> --diff     # also prints the diff against the last saved version

FIXED FACTS: `evidencia/<id>/hechos-fijos.txt`, one LITERAL phrase (in English, exactly as in the prompt)
per line; lines starting with `#` are comments. A phrase may have alternatives separated by ` || `.
What is there was confirmed by the original or by a generated video that came out right. If one is missing from the
block it is a lint ERROR: it cannot be changed without declaring it (edit hechos-fijos.txt with the reason).
"""
import difflib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# two or more words repeated back to back: «at about 1.95s at about 1.95s», «the woman the woman»
REPETIDO = re.compile(r"\b((?:\S+\s+){1,6}?\S+)\s+\1\b", re.I)


def _ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def _leer(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def repeticiones(block):
    """[(code, level, message)] for each fragment repeated literally and immediately."""
    out = []
    for i, line in enumerate(block.splitlines(), 1):
        for m in REPETIDO.finditer(line):
            frag = m.group(1)
            if len(frag.split()) < 2 or re.fullmatch(r"[\d\W]+", frag):
                continue
            # ERROR if it carries a time/number (typical editing duplicate); AVISO otherwise (it may be dialogue: «come on, come on»)
            nivel = "ERROR" if re.search(r"\d", frag) else "AVISO"
            out.append(("H2", nivel, f"Text repeated back to back on line {i}: «{frag} {frag}» (delete one of the two copies unless it is dialogue)"))
    return out


def hechos_fijos(pid, block):
    """Phrases from hechos-fijos.txt that are no longer in the block."""
    out = []
    for raw in _leer(_ev(pid, "hechos-fijos.txt")).splitlines():
        linea = raw.strip()
        if not linea or linea.startswith("#"):
            continue
        opciones = [o.strip() for o in linea.split("||") if o.strip()]
        if not any(o in block for o in opciones):
            out.append(("H1", "ERROR", f"FIXED FACT missing (HECHO FIJO): «{opciones[0][:110]}» (confirmed by the original or by a video that came out right; "
                                       "if the change is deliberate, state the reason and edit hechos-fijos.txt)"))
    return out


def _cláusulas(texto):
    partes = re.split(r"(?<=[.;:])\s+|\n+", texto)
    return [p.strip() for p in partes if p.strip()]


def diff(old, new, tope=40):
    """Readable lines with what was removed (-) and added (+), clause by clause."""
    a, b = _cláusulas(old), _cláusulas(new)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        for x in a[i1:i2]:
            out.append("  - " + x[:230])
        for x in b[j1:j2]:
            out.append("  + " + x[:230])
    if len(out) > tope:
        out = out[:tope] + [f"  … and {len(out) - tope} more change(s)"]
    return out


def revisar(pid, block):
    """For the ciclo.py lint: returns the list (code, level, message)."""
    return hechos_fijos(pid, block) + repeticiones(block)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    pid = sys.argv[1]
    p = os.path.join(ROOT, "prompts", pid + ".md")
    s = _leer(p)
    i = s.find("```\n")
    j = s.find("\n```\n", i + 5)
    block = s[i + 4:j] if i >= 0 and j > i else s
    res = revisar(pid, block)
    for c, l, m in res:
        print(f"{c} · {l} · {m}")
    print(f"HECHOS: {len([r for r in res if r[1] == 'ERROR'])} error(s)")
    if "--diff" in sys.argv:
        vs = sorted(int(re.match(r"v(\d+)\.md", f)[1]) for f in os.listdir(_ev(pid, "versiones")) if re.match(r"v\d+\.md", f))
        if vs:
            print(f"CAMBIOS contra v{vs[-1]} (changes against v{vs[-1]}):")
            print("\n".join(diff(_leer(_ev(pid, "versiones", f"v{vs[-1]}.md")), block)) or "  (no changes)")


if __name__ == "__main__":
    main()
