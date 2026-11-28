#!/usr/bin/env python3
"""Break the prompt down into verifiable CLAIMS (a checklist for the auditor).

Usage:  python3 tools/afirmaciones.py <id> [--n 3]     -> evidencia/<id>/afirmaciones-<n>.md  (and prints it)
Extraction is HEURISTIC (by clauses of Order, Gaze, Timeline, Camera): it is a safety net so that no critical claim
goes unchecked; the auditor can (and must) add any missing ones as "A+1...". Each claim carries: id, time window,
category(ies), whether it is CRITICAL (it could make the video generator produce a different scene), and the status the auditor must assign:
  RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE      (+ evidence: frame/time/measurement/record)
Critical claims do not allow "INSUFICIENTE" or "CONTRADICHA" in an approved prompt (see ciclo.py sello).
"""
import argparse, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lint_prompt as LP  # noqa: E402
import registro as RG  # noqa: E402

DIREC = r"\b(?:left|right|toward|towards|away|up|down|forward|backward|behind|in front|edge|center|centre|out of|into|off the|past|across|over)\b"
CATS = [  # (category, regex, always_critical) - depth is detected separately with finer rules (registro.py)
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
    """Split a line into clauses at ';' and ', and ' / ', then '."""
    out = []
    for frag in re.split(r";|, and then | and then |, then ", l):
        frag = frag.strip(" .")
        if len(frag) > 150:  # long clauses: split at ", and " / ", as " / ", while " so that each claim is checkable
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
    # depth claims detected with finer rules (registro.py): high priority
    for it in items:
        if RG.profundidad_en_texto(it["texto"]):
            it["profundidad_categorica"] = True
            it["categorias"].insert(0, "PROFUNDIDAD")
            it["critica"] = True
    for k, it in enumerate(items, 1):
        it["id"] = f"A{k}"
    return items


def a_markdown(pid, n, items):
    L = [f"# Prompt claims - {pid} - iteration {n}", "",
         "Checklist generated by code (heuristic). For EACH row the auditor assigns a status: "
         "RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE, with evidence (frame/time/measurement T#/record R#). "
         "CRITICAL rows cannot be left without a status or as CONTRADICHA/INSUFICIENTE in an approved prompt. "
         "Add any missing claims as A+1, A+2...", "",
         "Priority: PROFUNDIDAD (direction relative to the camera) > ENTRADA_SALIDA > MOVIMIENTO > ORIENTACION > INTERACCION_FISICA > CAMARA > the rest. "
         "Dialogue, literal times and format rules are covered by the lint; expressions and intensity are evaluated in the normal audit (R3).", "",
         "| ID | Window | Categories | Critical | Prompt claim |", "|---|---|---|---|---|"]
    orden = {"PROFUNDIDAD": 0, "ENTRADA_SALIDA": 1, "MOVIMIENTO": 2, "ORIENTACION": 3, "INTERACCION_FISICA": 4, "CAMARA": 5}
    for it in sorted(items, key=lambda x: (min(orden.get(c, 9) for c in x["categorias"]), int(x["id"][1:]))):
        w = f"{it['ventana'][0]:g}-{it['ventana'][1]:g}s" if it["ventana"] else it["seccion"]
        L.append(f"| {it['id']} | {w} | {', '.join(it['categorias'])} | {'YES' if it['critica'] else 'no'} | "
                 f"{it['texto'].replace('|', '/')}{' [FUERA DE ALCANCE → NO_AUDITADA]' if it.get('fuera_de_alcance') else ''} |")
    return "\n".join(L) + "\n"


def criticas(items):
    return [it["id"] for it in items if it["critica"]]


ESTADOS = ("RESPALDADA", "CONTRADICHA", "INSUFICIENTE", "NO_VERIFICABLE", "NO_AUDITADA")  # NO_AUDITADA: not looked at (limit or scope)


def leer_tabla_auditor(texto):
    """Status per claim in the auditor's report -> {id: (status, rest)}. Tolerates table rows ("| A3 | RESPALDADA | ...") and free
    lines ("A3 RESPALDADA - ...", "A3: CONTRADICHA ..."); the FIRST status that appears after the id wins."""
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
    print(f"{len(items)} claims, {len(criticas(items))} critical")


if __name__ == "__main__":
    main()
