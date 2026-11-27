#!/usr/bin/env python3
"""Descompone el prompt en AFIRMACIONES verificables (lista de control para el auditor).

Uso:  python3 tools/afirmaciones.py <id> [--n 3]     → evidencia/<id>/afirmaciones-<n>.md  (y la imprime)
La extracción es HEURÍSTICA (por cláusulas del Order, Gaze, Timeline, Camera): es una red para que ninguna afirmación crítica
quede sin comprobar; el auditor puede (y debe) añadir las que falten como «A+1…». Cada afirmación lleva: id, ventana temporal,
categoría(s), si es CRÍTICA (puede hacer que el generador de video produzca otra escena), y el estado que debe asignar el auditor:
  RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE      (+ evidencia: fotograma/tiempo/medición/registro)
Las críticas no admiten «INSUFICIENTE» ni «CONTRADICHA» en un prompt aprobado (ver ciclo.py sello).
"""
import argparse, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lint_prompt as LP  # noqa: E402
import registro as RG  # noqa: E402

DIREC = r"\b(?:left|right|toward|towards|away|up|down|forward|backward|behind|in front|edge|center|centre|out of|into|off the|past|across|over)\b"
CATS = [  # (categoría, regex, crítica_siempre)  — la profundidad se detecta aparte con reglas más finas (registro.py)
    ("ENTRADA_SALIDA", r"\b(?:enters?|exits?|comes? (?:back )?into (?:the )?(?:view|frame)|slides? (?:out|into)|leaves? the frame|cut by the|"
                       r"out of (?:the )?frame|at the (?:left|right) edge|reappears?|disappears?|walks? off|steps? off|comes? into view)\b", True),
    ("MOVIMIENTO", r"\b(?:walks?|walking|steps?|stepping|runs?|running|moves?|moving|rolls?|rolling|turns?|turning|leans?|lifts?|raises?|"
                  r"lowers?|swings?|drifts?|slides?|crosses?|approach\w*|pulls?|pushes?|tumbles?|lurches?|falls?|rises?|gets? up|flies|"
                  r"keeps walking)\b", False),
    ("ORIENTACION", r"\b(?:faces?|facing|gazes?|her back to|his back to|profile|three-quarter|head turned|turned toward|"
                    r"turns? (?:her|his) head|over (?:her|his) shoulder|looks? (?:toward|towards|at|to|down|up|away|back|over)|looking (?:toward|towards|at|to|down|up|away|back|over))\b", True),
    ("POSICION", r"\b(?:left of|right of|center of|centre of|left edge|right edge|behind|in front of|next to|beside|between|"
                 r"foreground|background|lower (?:left|right)|upper (?:left|right)|at the (?:left|right))\b", False),
    ("INTERACCION_FISICA", r"\b(?:hits?|grabs?|touches?|bumps?|lands?|throws?|catches?|picks? up|takes? the|"
                           r"hands? (?:over|him|her)|slaps?|hugs?|smashes?|covers? (?:his|her) mouth|lets go)\b", True),
    ("EXPRESION", r"\b(?:smil\w*|laugh\w*|surpris\w*|angry|exasperat\w*|frown\w*|eyebrows?|expression|grin\w*|smirk\w*|"
                  r"serious|worried|shocked|amused)\b", False),
    ("CAMARA", r"\b(?:pans?|panning|tilts?|tilting|zoom\w*|push(?:es)? in|rolls? slightly|jolt|swings? to the|steps? forward|"
               r"the camera (?:moves|returns|stays|pulls|follows)|full-length|head to (?:the )?(?:feet|ankles|calves|knees|waist|hips))\b", True),
    ("DIALOGO", r"\"[^\"]{3,}\"|off-camera|off camera", False),
    ("TIEMPO", r"\b(?:at|by|until|from|about)\s+(?:about\s+)?\d+(?:\.\d+)?s\b", False),
]


def clausulas(l):
    """Divide una línea en cláusulas por ';' y ', and ' / ', then '."""
    out = []
    for frag in re.split(r";|, and then | and then |, then ", l):
        frag = frag.strip(" .")
        if len(frag) > 150:  # cláusulas largas: separar por «, and » / «, as » / «, while » para que cada afirmación sea comprobable
            parts = re.split(r", and (?=[a-z]+s? )|, as (?=[a-z])|, while (?=[a-z])|, until (?=[a-z])", frag)
            out += [p.strip(" .") for p in parts if len(p.strip()) > 14]
        elif len(frag) > 14:
            out.append(frag)
    return out


def extraer(block):
    items = []
    seccion = None
    for i, l in enumerate(block.splitlines()):
        s = l.strip()
        if not s:
            continue
        if re.match(r"^(Order|Gaze|Expression|Camera|Audio|Tone):", s):
            seccion = s.split(":")[0]
        elif re.match(r"^Timeline:", s):
            seccion = "Timeline"
            continue
        elif re.match(r"^(Vertical|Reference|Setting|Golfer|Golf cart|Critical blocking|Natural|Avoid)", s) or re.match(r"^[A-Z][A-Za-z ]+:", s) and not re.match(r"^\d", s):
            if not re.match(r"^(Order|Gaze|Expression|Camera|Audio|Tone):", s):
                seccion = None
        mw = re.match(r"^(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", s)
        if mw:
            win, body, sec = (float(mw[1]), float(mw[2])), mw[3], "Timeline"
        elif seccion in ("Order", "Gaze", "Expression", "Camera"):
            win, body, sec = None, re.sub(r"^[A-Za-z]+:\s*", "", s), seccion
        else:
            continue
        for c in clausulas(body):
            cats, crit = [], False
            for name, rx, critica in CATS:
                if re.search(rx, c, re.I):
                    cats.append(name)
                    crit = crit or critica
            if "MOVIMIENTO" in cats and re.search(DIREC, c, re.I):
                crit = True
            if not cats or set(cats) <= {"TIEMPO", "POSICION", "DIALOGO"}:
                continue
            items.append({"seccion": sec, "ventana": win, "texto": c, "categorias": cats, "critica": crit,
                          "linea": i + 1})
    # afirmaciones de profundidad detectadas con reglas más finas (registro.py): prioridad alta
    for it in items:
        if RG.profundidad_en_texto(it["texto"]):
            it["profundidad_categorica"] = True
            it["categorias"].insert(0, "PROFUNDIDAD")
            it["critica"] = True
    for k, it in enumerate(items, 1):
        it["id"] = f"A{k}"
    return items


def a_markdown(pid, n, items):
    L = [f"# Afirmaciones del prompt — {pid} — iteración {n}", "",
         "Lista de control generada por código (heurística). Para CADA fila el auditor asigna un estado: "
         "RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE, con evidencia (fotograma/tiempo/medición T#/registro R#). "
         "Las filas CRÍTICAS no pueden quedar sin estado ni como CONTRADICHA/INSUFICIENTE en un prompt aprobado. "
         "Añade las afirmaciones que falten como A+1, A+2…", "",
         "Prioridad: PROFUNDIDAD (dirección respecto a la cámara) > ENTRADA_SALIDA > MOVIMIENTO > ORIENTACION > INTERACCION_FISICA > CAMARA > resto. "
         "Diálogo, tiempos literales y reglas de formato los cubre el lint; expresiones e intensidad se evalúan en la auditoría normal (R3).", "",
         "| ID | Ventana | Categorías | Crítica | Afirmación del prompt |", "|---|---|---|---|---|"]
    orden = {"PROFUNDIDAD": 0, "ENTRADA_SALIDA": 1, "MOVIMIENTO": 2, "ORIENTACION": 3, "INTERACCION_FISICA": 4, "CAMARA": 5}
    for it in sorted(items, key=lambda x: (min(orden.get(c, 9) for c in x["categorias"]), int(x["id"][1:]))):
        w = f"{it['ventana'][0]:g}-{it['ventana'][1]:g}s" if it["ventana"] else it["seccion"]
        L.append(f"| {it['id']} | {w} | {', '.join(it['categorias'])} | {'SÍ' if it['critica'] else 'no'} | "
                 f"{it['texto'].replace('|', '/')}{' [FUERA DE ALCANCE → NO_AUDITADA]' if it.get('fuera_de_alcance') else ''} |")
    return "\n".join(L) + "\n"


def criticas(items):
    return [it["id"] for it in items if it["critica"]]


ESTADOS = ("RESPALDADA", "CONTRADICHA", "INSUFICIENTE", "NO_VERIFICABLE", "NO_AUDITADA")  # NO_AUDITADA: no se miró (límite o alcance)


def leer_tabla_auditor(texto):
    """Estados por afirmación en el informe del auditor → {id: (estado, resto)}. Tolera filas de tabla («| A3 | RESPALDADA | …») y líneas
    libres («A3 RESPALDADA — …», «A3: CONTRADICHA …»); vale el PRIMER estado que aparece tras el id."""
    out = {}
    for l in texto.splitlines():
        m = re.match(r"^\s*[|\-*•]*\s*(A\+?\d+)\b[\s|:\-–—.]*(.*)$", l)
        if not m:
            continue
        resto = m[2]
        est = re.search(r"\b(RESPALDADA|CONTRADICHA|INSUFICIENTE|NO[_ ]VERIFICABLE|NO[_ ]AUDITADA)\b", resto)
        if est and est.start() <= 60:
            out.setdefault(m[1], (est[1].replace(" ", "_"), resto.strip()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--n", default="x")
    a = ap.parse_args()
    md = open(os.path.join(ROOT, "prompts", a.id + ".md"), encoding="utf-8").read()
    items = extraer(LP.extract_block(md))
    txt = a_markdown(a.id, a.n, items)
    d = os.path.join(ROOT, "evidencia", a.id)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, f"afirmaciones-{a.n}.md"), "w", encoding="utf-8").write(txt)
    json.dump(items, open(os.path.join(d, f"afirmaciones-{a.n}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(txt)
    print(f"{len(items)} afirmaciones, {len(criticas(items))} críticas")


if __name__ == "__main__":
    main()
