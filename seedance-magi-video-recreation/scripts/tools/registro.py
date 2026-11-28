#!/usr/bin/env python3
"""VISUAL EVIDENCE log (generator and auditor) + validation + comparison against the measurements.

Each important action (movement of people/objects/camera, entries and exits of the frame) is logged as an entry with
the facts kept apart from interpretations and spatial inferences. The generator writes
evidencia/<id>/registro-visual.json; the auditor, blind and without seeing the prompt, writes auditor/registro-<n>.json.
(The JSON keys and values below are Spanish identifiers and stay as they are; the glosses are in English.)

Format (JSON):  {"fuente": "generador|auditor", "entradas": [ {...}, ... ]}
Entry:
  id            "R1"…
  t0, t1        approximate interval (s)
  sujeto        who/what acts ("modelo", "carrito", "cámara"…)
  hechos        [str]   observable, uninterpreted ("head turned toward the left of the frame")
  inicio, fin   position in the frame ("center, feet at 80 % of the height")
  desplazamiento_encuadre   "izq" | "der" | "arriba" | "abajo" | "ninguno" | combination with "+" ("der+abajo")
                (left | right | up | down | none)
  orientacion   {"rostro": str, "torso": str, "extremidades": str}   (optional; NEVER used to deduce trajectory)
  trayectoria   {"lateral": izq|der|ninguno|indeterminado, "profundidad": acerca|aleja|estable|indeterminada,
                 "indicios": [str] (>=2 distinct for acerca/aleja/lateral), "medicion": "T3" (id in trayectorias.jsonl) | null,
                 "referencias": [str], "confianza": alta|media|baja|insuficiente}
                (depth: acerca = toward the camera, aleja = away from it, estable = steady, indeterminada = undetermined)
  nivel         HECHO | INTERPRETACION | INFERENCIA_ESPACIAL | AMBIGUO    (level of the spatial part)
  interpretaciones  [str]   likely readings
  ambiguo       [str]   what can NOT be determined (mandatory if depth is indeterminate or confidence insufficient)

Subcommands:  validar <id> [--auditor n]   ·   comparar <id> <n>   ·   plantilla
"""
import json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LATERAL = {"izq", "der", "ninguno", "indeterminado"}
PROF = {"acerca", "aleja", "estable", "indeterminada"}
CONF = {"alta", "media", "baja", "insuficiente"}
NIVEL = {"HECHO", "INTERPRETACION", "INFERENCIA_ESPACIAL", "AMBIGUO"}
MOV = {"izq", "der", "arriba", "abajo", "ninguno"}
CONF_ORD = {"insuficiente": 0, "baja": 1, "media": 2, "alta": 3}


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def cargar(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def medidas(pid, root=None):
    """Measurements from trayectoria.py: the generator's (medidas/trayectorias.jsonl, ids T#) and the auditor's
    (auditor/trayectorias-<n>.jsonl, ids TA#). They are stored separately so the auditor does not see the generator's in phase A."""
    import glob
    base = os.path.join(root, "evidencia", pid) if root else ev(pid)
    out = {}
    for p in [os.path.join(base, "medidas", "trayectorias.jsonl")] + sorted(glob.glob(os.path.join(base, "auditor", "trayectorias-*.jsonl"))):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                for l in fh:
                    if l.strip():
                        d = json.loads(l)
                        out[d["id"]] = d
    return out


COBERTURA_MIN = 0.8


def cobertura(t0, t1, m):
    """Fraction of the interval [t0,t1] covered by a measurement's measured window (t0/t1 of trayectorias.jsonl)."""
    a, b = m.get("t0"), m.get("t1")
    if a is None or b is None or t1 <= t0:
        return 1.0  # manual measurement with no declared window: cannot be checked
    return max(0.0, min(t1, b) - max(t0, a)) / (t1 - t0)


def validar_entrada(e, med=None):
    """Return a list of errors (str) for one log entry."""
    errs = []
    for k in ("id", "t0", "t1", "sujeto", "hechos", "nivel"):
        if k not in e:
            errs.append(f"missing \"{k}\"")
    if errs:
        return errs
    if e["nivel"] not in NIVEL:
        errs.append(f"nivel \"{e['nivel']}\" is not valid ({'|'.join(sorted(NIVEL))})")
    if not isinstance(e["hechos"], list) or not e["hechos"]:
        errs.append("\"hechos\" must be a non-empty list")
    if e["t1"] < e["t0"]:
        errs.append("t1 < t0")
    d = e.get("desplazamiento_encuadre")
    if d is not None and not all(x in MOV for x in str(d).split("+")):
        errs.append(f"desplazamiento_encuadre \"{d}\" is not valid (izq|der|arriba|abajo|ninguno, joined with \"+\")")
    tr = e.get("trayectoria")
    if tr:
        if tr.get("lateral") not in LATERAL:
            errs.append(f"trayectoria.lateral \"{tr.get('lateral')}\" is not valid")
        if tr.get("profundidad") not in PROF:
            errs.append(f"trayectoria.profundidad \"{tr.get('profundidad')}\" is not valid")
        if tr.get("confianza") not in CONF:
            errs.append(f"trayectoria.confianza \"{tr.get('confianza')}\" is not valid")
        categorico = tr.get("profundidad") in ("acerca", "aleja") or tr.get("lateral") in ("izq", "der")
        ind = {str(i).strip().lower() for i in tr.get("indicios", [])}
        if tr.get("profundidad") in ("acerca", "aleja") and not tr.get("medicion"):
            errs.append("a direction relative to the camera (acerca/aleja) requires a measurement (T# from trayectoria.py, automatic or with "
                        "hand-annotated --muestras); without a measurement use \"indeterminada\"")
        elif categorico and len(ind) < 2 and not tr.get("medicion"):
            errs.append("categorical spatial claim with a single cue and no measurement: use \"indeterminada\" or provide another cue/measurement")
        if tr.get("profundidad") == "indeterminada" or tr.get("confianza") == "insuficiente" or tr.get("lateral") == "indeterminado":
            if not e.get("ambiguo"):
                errs.append("indeterminate/insufficient trajectory: \"ambiguo\" must say what cannot be determined")
            if e["nivel"] not in ("AMBIGUO", "HECHO"):
                errs.append("indeterminate trajectory: the nivel must be AMBIGUO")
        if categorico and e["nivel"] in ("HECHO", "INTERPRETACION"):
            errs.append("a direction relative to the camera is INFERENCIA_ESPACIAL, not a fact (HECHO) or an interpretation")
        m = tr.get("medicion")
        if m:
            if med is not None and m not in med:
                errs.append(f"medicion \"{m}\" does not exist in medidas/trayectorias.jsonl")
            elif med is not None:
                cov = cobertura(e["t0"], e["t1"], med[m])
                if cov < COBERTURA_MIN:
                    errs.append(f"measurement {m} (window {med[m].get('t0')}-{med[m].get('t1')} s) covers only {cov*100:.0f} % of the entry's "
                                f"interval {e['t0']:g}-{e['t1']:g} s: measure the whole window or shorten the entry")
    elif e["nivel"] == "INFERENCIA_ESPACIAL":
        errs.append("nivel INFERENCIA_ESPACIAL without \"trayectoria\"")
    return errs


def validar(pid, path=None):
    path = path or ev(pid, "registro-visual.json")
    d = cargar(path)
    if d is None:
        return [f"{path} does not exist"], None
    med = medidas(pid)
    errs = []
    ids = set()
    for e in d.get("entradas", []):
        if e.get("id") in ids:
            errs.append(f"{e.get('id')}: duplicate id")
        ids.add(e.get("id"))
        errs += [f"{e.get('id','?')}: {x}" for x in validar_entrada(e, med)]
    return errs, d


def solapan(a, b, minimo=0.2):
    """Two entries are compared only if their windows share at least `minimo` s: two contiguous windows (movement changing exactly at the
    boundary, e.g. 0-1.5 and 1.5-2.7) are not a disagreement."""
    return min(a["t1"], b["t1"]) - max(a["t0"], b["t0"]) >= minimo


def _sujeto_id(e, med):
    """Subject identity for comparing logs: the measured track (p1…) if the entry cites a measurement; otherwise the normalized name."""
    m = med.get((e.get("trayectoria") or {}).get("medicion")) if (e.get("trayectoria") or {}).get("medicion") else None
    if m and m.get("sujeto") and m["sujeto"] != "manual":
        return ("pista", m["sujeto"])
    return ("nombre", str(e.get("sujeto", "")).strip().lower())


def _mismo_sujeto(g, a, med):
    ig, ia = _sujeto_id(g, med), _sujeto_id(a, med)
    if ig == ia:
        return True
    return ig[0] != ia[0] and False  # name vs track: not comparable


def comparar(gen, aud, med=None):
    """Compare the generator's and the auditor's logs, and both against the measurement.
    Returns a list of dicts {tipo, nivel, ids, msg}. Levels: BLOQUEANTE | AVISO.
      DESACUERDO          generator and auditor disagree on lateral/depth
      CONFLICTO_MEDIDA    the measurement contradicts what they claim (even if they agree with each other)
      ACUERDO_SIN_MEDIDA  they agree on a categorical trajectory without an independent measurement: agreement is not evidence
    """
    med = med or {}
    out = []
    for g in gen.get("entradas", []):
        tg = g.get("trayectoria") or {}
        for a in aud.get("entradas", []):
            ta = a.get("trayectoria") or {}
            if not _mismo_sujeto(g, a, med) or not solapan(g, a):
                continue
            for eje in ("lateral", "profundidad"):
                vg, va = tg.get(eje), ta.get(eje)
                if vg and va and vg != va:
                    out.append({"tipo": "DESACUERDO", "nivel": "BLOQUEANTE" if _cat(vg) or _cat(va) else "AVISO",
                                "ids": [g["id"], a["id"]],
                                "msg": f"{g['sujeto']} {g['t0']:g}-{g['t1']:g}s, axis {eje}: generator \"{vg}\" vs auditor \"{va}\""})
            for eje in ("lateral", "profundidad"):
                vg, va = tg.get(eje), ta.get(eje)
                if vg and vg == va and _cat(vg):
                    mid = ta.get("medicion") or tg.get("medicion")
                    if not mid or mid not in med:
                        out.append({"tipo": "ACUERDO_SIN_MEDIDA", "nivel": "BLOQUEANTE", "ids": [g["id"], a["id"]],
                                    "msg": (f"{g['sujeto']} {g['t0']:g}-{g['t1']:g}s: both claim {eje}=\"{vg}\" without an independent "
                                            "measurement. Agreement is not evidence: measure (trayectoria.py) or downgrade to indeterminada.")})
    # against the measurement, even if they agree
    for fuente, reg in (("generador", gen), ("auditor", aud)):
        for e in reg.get("entradas", []):
            tr = e.get("trayectoria") or {}
            m = med.get(tr.get("medicion")) if tr.get("medicion") else None
            if not m:
                continue
            for eje in ("lateral", "profundidad"):
                ve, vm = tr.get(eje), m.get(eje)
                if ve and vm and ve != vm and (_cat(ve) or _cat(vm)):
                    out.append({"tipo": "CONFLICTO_MEDIDA", "nivel": "BLOQUEANTE", "ids": [e["id"], m["id"]],
                                "msg": (f"{fuente} {e['id']} ({e['sujeto']} {e['t0']:g}-{e['t1']:g}s): claims {eje}=\"{ve}\" but "
                                        f"measurement {m['id']} gives \"{vm}\" (confianza {m.get('confianza')}; {'; '.join(m.get('avisos', [])[:2])})")})
    return out


def conflictos_con_medidas(reg, med):
    """Entries of ONE log whose claimed trajectory contradicts the measurement they cite."""
    out = []
    for e in (reg or {}).get("entradas", []):
        tr = e.get("trayectoria") or {}
        m = med.get(tr.get("medicion")) if tr.get("medicion") else None
        if not m:
            continue
        for eje in ("lateral", "profundidad"):
            ve, vm = tr.get(eje), m.get(eje)
            if ve and vm and ve != vm and (_cat(ve) or _cat(vm)):
                out.append(f"{e['id']} ({e['sujeto']} {e['t0']:g}-{e['t1']:g}s) claims {eje}=\"{ve}\" but measurement {m['id']} gives \"{vm}\" "
                           f"(confianza {m.get('confianza')}; {'; '.join(m.get('avisos', [])[:2])})")
    return out


def _cat(v):
    return v in ("acerca", "aleja", "izq", "der")


# ---- support of the prompt's claims by the log (used by the lint)
FRASE_PROF = re.compile(r"\b(?:(?:toward|towards)\s+(?:the\s+)?camera|(?:walk\w*|step\w*|stepp\w*|com\w*|ran|runs?|running|approach\w*|"
                        r"advanc\w*|go|goes|going)\s+(?:\w+\s+){0,3}?(?:up\s+)?(?:to|into)\s+(?:the\s+)?camera|"
                        r"closer to (?:the )?camera(?!\s+than)|(?:away from|farther from|further from)\s+(?:the\s+)?camera)\b", re.I)
VERBO_MOV = re.compile(r"\b(?:walk\w*|step\w*|mov(?:e|es|ed|ing)|com(?:e|es|ing)|ran|runs?|running|roll\w*|approach\w*|advanc\w*|"
                       r"go(?:es|ing)?|head(?:s|ed|ing)|drift\w*|slid\w*|stride\w*|march\w*|stroll\w*|creep\w*|keep\w* (?:walking|moving))\b", re.I)
VERBO_ORIENT = re.compile(r"\b(?:look\w*|gaz\w*|glanc\w*|stare\w*|fac(?:e|es|ed|ing)|turn\w*|point\w*|angled|tilt\w*|eyes?|"
                          r"seat panel|panel|screen|close)\b", re.I)


def afirmaciones_profundidad(block):
    """Prompt phrases that declare a DISPLACEMENT of the subject toward/away from the camera (depth). Gaze and orientation
    ("looks toward the camera", "its seat panel toward the camera"), position relations ("closer to the camera than the golfer")
    and movements of the camera itself ("the camera moves toward her") are excluded. Heuristic: a safety net, not a grammar
    parser; whatever escapes it is covered by the auditor's claims table."""
    out = []
    for i, l in enumerate(block.splitlines()):
        t = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:", l)
        for frag in re.split(r"[;]", l):
            for hit in profundidad_en_texto(frag):
                hit.update({"linea": i + 1, "t0": float(t[1]) if t else None, "t1": float(t[2]) if t else None})
                out.append(hit)
    return out


def profundidad_en_texto(frag):
    """Depth claims inside ONE text fragment (see afirmaciones_profundidad)."""
    out = []
    if True:
        if True:
            for m in FRASE_PROF.finditer(frag):
                pre = frag[max(0, m.start() - 70):m.start()]
                if m[0].lower().startswith(("toward", "away", "farther", "further", "closer")):
                    mv = list(VERBO_MOV.finditer(pre))
                    if not mv:
                        continue
                    if VERBO_ORIENT.search(pre[mv[-1].end():]):
                        continue
                kind = "aleja" if re.search(r"away|farther|further", m[0], re.I) else "acerca"
                out.append({"texto": frag.strip()[:160], "tipo": kind, "cita": m[0]})
    return out


def soporte(afirm, reg, med):
    """Does the log support this depth claim? → (ok, reason)."""
    if reg is None:
        return False, "there is no registro-visual.json"
    cand = []
    for e in reg.get("entradas", []):
        if afirm["t0"] is None or (e["t0"] <= afirm["t1"] + 0.3 and afirm["t0"] <= e["t1"] + 0.3):
            cand.append(e)
    if not cand:
        return False, "no log entry covers that window"
    if afirm["t0"] is not None and afirm["t1"] > afirm["t0"] and any((e.get("trayectoria") or {}).get("profundidad") == afirm["tipo"] for e in cand):
        cubierto = 0.0
        for a_, b_ in sorted((max(e["t0"], afirm["t0"]), min(e["t1"], afirm["t1"])) for e in cand if (e.get("trayectoria") or {}).get("profundidad") == afirm["tipo"]):
            cubierto += max(0.0, b_ - a_)
        if cubierto / (afirm["t1"] - afirm["t0"]) < COBERTURA_MIN and cand:
            return False, (f"the log only supports {cubierto:.1f} s of the {afirm['t1'] - afirm['t0']:.1f} s of the claim's window "
                           f"{afirm['t0']:g}-{afirm['t1']:g} s (minimum {COBERTURA_MIN*100:.0f} %)")
    for e in cand:
        tr = e.get("trayectoria") or {}
        if tr.get("profundidad") == afirm["tipo"] and CONF_ORD.get(tr.get("confianza", "insuficiente"), 0) >= 2:
            if tr.get("lateral") in ("izq", "der"):
                return False, (f"{e['id']} also indicates lateral movement ({tr['lateral']}): it is a diagonal trajectory, "
                               "not \"directly toward/away from the camera\"; describe it with both components")
            m = med.get(tr.get("medicion")) if tr.get("medicion") else None
            if m and m.get("profundidad") != afirm["tipo"]:
                return False, f"{e['id']}: measurement {m['id']} gives profundidad \"{m.get('profundidad')}\""
            if not tr.get("medicion"):
                return False, f"{e['id']}: a categorical profundidad requires a measurement (T#) and it has none"
            if m is None:
                return False, f"{e['id']}: measurement {tr['medicion']} does not exist in medidas/trayectorias.jsonl"
            return True, f"{e['id']} ({tr.get('confianza')}; measurement {m['id']})"
    e = cand[0]
    tr = e.get("trayectoria") or {}
    return False, (f"{e['id']} gives profundidad \"{tr.get('profundidad','no trayectoria')}\" with confianza \"{tr.get('confianza','-')}\"; "
                   "it does not support a categorical direction relative to the camera")


PLANTILLA = {"fuente": "generador", "entradas": [{
    "id": "R1", "t0": 2.0, "t1": 4.0, "sujeto": "modelo",
    "hechos": ["enters from the left edge and ends at the center", "looks straight ahead"],
    "inicio": "left edge, feet at 85 % of the height", "fin": "center, feet at 85 % of the height",
    "desplazamiento_encuadre": "der",
    "orientacion": {"rostro": "toward the camera", "torso": "toward the camera", "extremidades": "arms hanging"},
    "trayectoria": {"lateral": "der", "profundidad": "estable", "indicios": ["cx +0.30 compensated", "scale 1.02"],
                    "medicion": "T1", "referencias": ["tee marker"], "confianza": "media"},
    "nivel": "INFERENCIA_ESPACIAL", "interpretaciones": ["walks parallel to the bottom edge"], "ambiguo": []}]}


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("validar", "comparar", "plantilla"):
        print(__doc__)
        sys.exit(1)
    if a[0] == "plantilla":
        print(json.dumps(PLANTILLA, ensure_ascii=False, indent=1))
        return
    pid = a[1]
    if a[0] == "validar":
        path = ev(pid, "auditor", f"registro-{a[3]}.json") if len(a) > 3 and a[2] == "--auditor" else None
        errs, d = validar(pid, path)
        for e in errs:
            print("ERROR ·", e)
        print(f"log {path or 'of the generator'}: {len(errs)} error(s), {len((d or {}).get('entradas', []))} entry(ies)")
        sys.exit(1 if errs else 0)
    n = a[2]
    gen, aud = cargar(ev(pid, "registro-visual.json")), cargar(ev(pid, "auditor", f"registro-{n}.json"))
    if gen is None or aud is None:
        sys.exit("Missing logs (generator and/or auditor).")
    res = comparar(gen, aud, medidas(pid))
    for r in res:
        print(f"{r['nivel']} · {r['tipo']} · {r['msg']}")
    print(f"comparar {pid} #{n}: {len(res)} finding(s), {sum(1 for r in res if r['nivel']=='BLOQUEANTE')} blocking (BLOQUEANTE)")
    sys.exit(1 if any(r["nivel"] == "BLOQUEANTE" for r in res) else 0)


if __name__ == "__main__":
    main()
