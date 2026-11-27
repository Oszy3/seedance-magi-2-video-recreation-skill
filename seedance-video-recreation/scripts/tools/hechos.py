"""Guardia de versiones: hechos fijos, repeticiones y diff contra la versión anterior.

Lo llama `ciclo.py snapshot` (no hace falta ejecutarlo a mano). Uso suelto:
    py -X utf8 tools/hechos.py <id>            # revisa el bloque actual
    py -X utf8 tools/hechos.py <id> --diff     # además imprime el diff contra la última versión guardada

HECHOS FIJOS: `evidencia/<id>/hechos-fijos.txt`, una frase LITERAL (en inglés, tal como está en el prompt)
por línea; las líneas que empiezan por `#` son comentarios. Una frase puede tener alternativas con ` || `.
Lo que está ahí lo confirmó el original o un video generado que salió bien. Si falta una en el bloque, es un
ERROR de lint: no se puede cambiar sin declararlo (se edita hechos-fijos.txt con el motivo).
"""
import difflib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# dos o más palabras repetidas seguidas: «at about 1.95s at about 1.95s», «the woman the woman»
REPETIDO = re.compile(r"\b((?:\S+\s+){1,6}?\S+)\s+\1\b", re.I)


def _ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def _leer(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def repeticiones(block):
    """[(código, nivel, mensaje)] por cada fragmento repetido de forma literal e inmediata."""
    out = []
    for i, line in enumerate(block.splitlines(), 1):
        for m in REPETIDO.finditer(line):
            frag = m.group(1)
            if len(frag.split()) < 2 or re.fullmatch(r"[\d\W]+", frag):
                continue
            # ERROR si lleva un tiempo/cifra (duplicado de edición típico); AVISO si no (puede ser un diálogo: «come on, come on»)
            nivel = "ERROR" if re.search(r"\d", frag) else "AVISO"
            out.append(("H2", nivel, f"Texto repetido seguido en la línea {i}: «{frag} {frag}» (borra una de las dos copias si no es un diálogo)"))
    return out


def hechos_fijos(pid, block):
    """Frases de hechos-fijos.txt que ya no están en el bloque."""
    out = []
    for raw in _leer(_ev(pid, "hechos-fijos.txt")).splitlines():
        linea = raw.strip()
        if not linea or linea.startswith("#"):
            continue
        opciones = [o.strip() for o in linea.split("||") if o.strip()]
        if not any(o in block for o in opciones):
            out.append(("H1", "ERROR", f"HECHO FIJO ausente: «{opciones[0][:110]}» (lo confirmó el original o un video que salió bien; "
                                       "si el cambio es deliberado, declara el motivo y edita hechos-fijos.txt)"))
    return out


def _cláusulas(texto):
    partes = re.split(r"(?<=[.;:])\s+|\n+", texto)
    return [p.strip() for p in partes if p.strip()]


def diff(old, new, tope=40):
    """Líneas legibles con lo que se quitó (-) y lo que se añadió (+), cláusula a cláusula."""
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
        out = out[:tope] + [f"  … y {len(out) - tope} cambio(s) más"]
    return out


def revisar(pid, block):
    """Para el lint de ciclo.py: devuelve la lista (código, nivel, mensaje)."""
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
    print(f"HECHOS: {len([r for r in res if r[1] == 'ERROR'])} error(es)")
    if "--diff" in sys.argv:
        vs = sorted(int(re.match(r"v(\d+)\.md", f)[1]) for f in os.listdir(_ev(pid, "versiones")) if re.match(r"v\d+\.md", f))
        if vs:
            print(f"CAMBIOS contra v{vs[-1]}:")
            print("\n".join(diff(_leer(_ev(pid, "versiones", f"v{vs[-1]}.md")), block)) or "  (sin cambios)")


if __name__ == "__main__":
    main()
