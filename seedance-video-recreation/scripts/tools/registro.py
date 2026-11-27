#!/usr/bin/env python3
"""Registro de EVIDENCIA VISUAL (generador y auditor) + validación + comparación contra las medidas.

Cada acción importante (desplazamiento de personas/objetos/cámara, entradas y salidas del encuadre) se registra como una
entrada con los hechos separados de las interpretaciones y de las inferencias espaciales. El generador escribe
evidencia/<id>/registro-visual.json; el auditor, a ciegas y sin ver el prompt, auditor/registro-<n>.json.

Formato (JSON):  {"fuente": "generador|auditor", "entradas": [ {...}, ... ]}
Entrada:
  id            "R1"…
  t0, t1        intervalo aproximado (s)
  sujeto        quién/qué actúa («modelo», «carrito», «cámara»…)
  hechos        [str]   observable, sin interpretar («cabeza girada hacia la izquierda del encuadre»)
  inicio, fin   posición en el encuadre («centro, pies al 80 % del alto»)
  desplazamiento_encuadre   «izq» | «der» | «arriba» | «abajo» | «ninguno» | combinación con «+» («der+abajo»)
  orientacion   {"rostro": str, "torso": str, "extremidades": str}   (opcional; NUNCA se usa para deducir trayectoria)
  trayectoria   {"lateral": izq|der|ninguno|indeterminado, "profundidad": acerca|aleja|estable|indeterminada,
                 "indicios": [str] (>=2 distintos para acerca/aleja/lateral), "medicion": "T3" (id de trayectorias.jsonl) | null,
                 "referencias": [str], "confianza": alta|media|baja|insuficiente}
  nivel         HECHO | INTERPRETACION | INFERENCIA_ESPACIAL | AMBIGUO    (nivel de la parte espacial)
  interpretaciones  [str]   lecturas probables
  ambiguo       [str]   lo que NO se puede determinar (obligatorio si profundidad indeterminada o confianza insuficiente)

Subcomandos:  validar <id> [--auditor n]   ·   comparar <id> <n>   ·   plantilla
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
    """Mediciones de trayectoria.py: las del generador (medidas/trayectorias.jsonl, ids T#) y las del auditor
    (auditor/trayectorias-<n>.jsonl, ids TA#). Se guardan por separado para que el auditor no vea las del generador en la fase A."""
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
    """Fracción del intervalo [t0,t1] que cubre la ventana medida de una medición (t0/t1 de trayectorias.jsonl)."""
    a, b = m.get("t0"), m.get("t1")
    if a is None or b is None or t1 <= t0:
        return 1.0  # medición manual sin ventana declarada: no se puede comprobar
    return max(0.0, min(t1, b) - max(t0, a)) / (t1 - t0)


def validar_entrada(e, med=None):
    """Devuelve lista de errores (str) de una entrada del registro."""
    errs = []
    for k in ("id", "t0", "t1", "sujeto", "hechos", "nivel"):
        if k not in e:
            errs.append(f"falta «{k}»")
    if errs:
        return errs
    if e["nivel"] not in NIVEL:
        errs.append(f"nivel «{e['nivel']}» no válido ({'|'.join(sorted(NIVEL))})")
    if not isinstance(e["hechos"], list) or not e["hechos"]:
        errs.append("«hechos» debe ser una lista no vacía")
    if e["t1"] < e["t0"]:
        errs.append("t1 < t0")
    d = e.get("desplazamiento_encuadre")
    if d is not None and not all(x in MOV for x in str(d).split("+")):
        errs.append(f"desplazamiento_encuadre «{d}» no válido (izq|der|arriba|abajo|ninguno, con «+»)")
    tr = e.get("trayectoria")
    if tr:
        if tr.get("lateral") not in LATERAL:
            errs.append(f"trayectoria.lateral «{tr.get('lateral')}» no válido")
        if tr.get("profundidad") not in PROF:
            errs.append(f"trayectoria.profundidad «{tr.get('profundidad')}» no válido")
        if tr.get("confianza") not in CONF:
            errs.append(f"trayectoria.confianza «{tr.get('confianza')}» no válido")
        categorico = tr.get("profundidad") in ("acerca", "aleja") or tr.get("lateral") in ("izq", "der")
        ind = {str(i).strip().lower() for i in tr.get("indicios", [])}
        if tr.get("profundidad") in ("acerca", "aleja") and not tr.get("medicion"):
            errs.append("la dirección respecto a la cámara (acerca/aleja) exige una medición (T# de trayectoria.py, automática o con --muestras "
                        "anotadas a mano); sin medición usa «indeterminada»")
        elif categorico and len(ind) < 2 and not tr.get("medicion"):
            errs.append("afirmación espacial categórica con un solo indicio y sin medición: usa «indeterminada» o aporta otro indicio/medición")
        if tr.get("profundidad") == "indeterminada" or tr.get("confianza") == "insuficiente" or tr.get("lateral") == "indeterminado":
            if not e.get("ambiguo"):
                errs.append("trayectoria indeterminada/insuficiente: «ambiguo» debe decir qué no se puede determinar")
            if e["nivel"] not in ("AMBIGUO", "HECHO"):
                errs.append("trayectoria indeterminada: el nivel debe ser AMBIGUO")
        if categorico and e["nivel"] in ("HECHO", "INTERPRETACION"):
            errs.append("la dirección respecto a la cámara es INFERENCIA_ESPACIAL, no un hecho ni una interpretación")
        m = tr.get("medicion")
        if m:
            if med is not None and m not in med:
                errs.append(f"medicion «{m}» no existe en medidas/trayectorias.jsonl")
            elif med is not None:
                cov = cobertura(e["t0"], e["t1"], med[m])
                if cov < COBERTURA_MIN:
                    errs.append(f"la medición {m} (ventana {med[m].get('t0')}-{med[m].get('t1')} s) cubre solo el {cov*100:.0f} % del intervalo "
                                f"{e['t0']:g}-{e['t1']:g} s de la entrada: mide la ventana completa o acorta la entrada")
    elif e["nivel"] == "INFERENCIA_ESPACIAL":
        errs.append("nivel INFERENCIA_ESPACIAL sin «trayectoria»")
    return errs


def validar(pid, path=None):
    path = path or ev(pid, "registro-visual.json")
    d = cargar(path)
    if d is None:
        return [f"No existe {path}"], None
    med = medidas(pid)
    errs = []
    ids = set()
    for e in d.get("entradas", []):
        if e.get("id") in ids:
            errs.append(f"{e.get('id')}: id repetido")
        ids.add(e.get("id"))
        errs += [f"{e.get('id','?')}: {x}" for x in validar_entrada(e, med)]
    return errs, d


def solapan(a, b, minimo=0.2):
    """Dos entradas se comparan solo si sus ventanas comparten al menos `minimo` s: dos ventanas contiguas (el movimiento cambia justo en el
    límite, p. ej. 0-1.5 y 1.5-2.7) no son un desacuerdo."""
    return min(a["t1"], b["t1"]) - max(a["t0"], b["t0"]) >= minimo


def _sujeto_id(e, med):
    """Identidad del sujeto para comparar registros: la pista medida (p1…) si la entrada cita una medición; si no, el nombre normalizado."""
    m = med.get((e.get("trayectoria") or {}).get("medicion")) if (e.get("trayectoria") or {}).get("medicion") else None
    if m and m.get("sujeto") and m["sujeto"] != "manual":
        return ("pista", m["sujeto"])
    return ("nombre", str(e.get("sujeto", "")).strip().lower())


def _mismo_sujeto(g, a, med):
    ig, ia = _sujeto_id(g, med), _sujeto_id(a, med)
    if ig == ia:
        return True
    return ig[0] != ia[0] and False  # nombre vs pista: no comparables


def comparar(gen, aud, med=None):
    """Compara registro del generador y del auditor y contra la medición.
    Devuelve lista de dicts {tipo, nivel, ids, msg}. Niveles: BLOQUEANTE | AVISO.
      DESACUERDO          generador y auditor discrepan en lateral/profundidad
      CONFLICTO_MEDIDA    la medición contradice lo que afirman (aunque coincidan entre sí)
      ACUERDO_SIN_MEDIDA  coinciden en una trayectoria categórica sin medición independiente: el acuerdo no es evidencia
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
                                "msg": f"{g['sujeto']} {g['t0']:g}-{g['t1']:g}s, eje {eje}: generador «{vg}» vs auditor «{va}»"})
            for eje in ("lateral", "profundidad"):
                vg, va = tg.get(eje), ta.get(eje)
                if vg and vg == va and _cat(vg):
                    mid = ta.get("medicion") or tg.get("medicion")
                    if not mid or mid not in med:
                        out.append({"tipo": "ACUERDO_SIN_MEDIDA", "nivel": "BLOQUEANTE", "ids": [g["id"], a["id"]],
                                    "msg": (f"{g['sujeto']} {g['t0']:g}-{g['t1']:g}s: ambos afirman {eje}=«{vg}» sin medición "
                                            "independiente. La coincidencia no es evidencia: mide (trayectoria.py) o rebaja a indeterminada.")})
    # contra la medición, aunque coincidan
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
                                "msg": (f"{fuente} {e['id']} ({e['sujeto']} {e['t0']:g}-{e['t1']:g}s): afirma {eje}=«{ve}» pero la "
                                        f"medición {m['id']} da «{vm}» (confianza {m.get('confianza')}; {'; '.join(m.get('avisos', [])[:2])})")})
    return out


def conflictos_con_medidas(reg, med):
    """Entradas de UN registro cuya trayectoria afirmada contradice la medición que citan."""
    out = []
    for e in (reg or {}).get("entradas", []):
        tr = e.get("trayectoria") or {}
        m = med.get(tr.get("medicion")) if tr.get("medicion") else None
        if not m:
            continue
        for eje in ("lateral", "profundidad"):
            ve, vm = tr.get(eje), m.get(eje)
            if ve and vm and ve != vm and (_cat(ve) or _cat(vm)):
                out.append(f"{e['id']} ({e['sujeto']} {e['t0']:g}-{e['t1']:g}s) afirma {eje}=«{ve}» pero la medición {m['id']} da «{vm}» "
                           f"(confianza {m.get('confianza')}; {'; '.join(m.get('avisos', [])[:2])})")
    return out


def _cat(v):
    return v in ("acerca", "aleja", "izq", "der")


# ---- soporte de afirmaciones del prompt por el registro (lo usa el lint)
FRASE_PROF = re.compile(r"\b(?:(?:toward|towards)\s+(?:the\s+)?camera|(?:walk\w*|step\w*|stepp\w*|com\w*|ran|runs?|running|approach\w*|"
                        r"advanc\w*|go|goes|going)\s+(?:\w+\s+){0,3}?(?:up\s+)?(?:to|into)\s+(?:the\s+)?camera|"
                        r"closer to (?:the )?camera(?!\s+than)|(?:away from|farther from|further from)\s+(?:the\s+)?camera)\b", re.I)
VERBO_MOV = re.compile(r"\b(?:walk\w*|step\w*|mov(?:e|es|ed|ing)|com(?:e|es|ing)|ran|runs?|running|roll\w*|approach\w*|advanc\w*|"
                       r"go(?:es|ing)?|head(?:s|ed|ing)|drift\w*|slid\w*|stride\w*|march\w*|stroll\w*|creep\w*|keep\w* (?:walking|moving))\b", re.I)
VERBO_ORIENT = re.compile(r"\b(?:look\w*|gaz\w*|glanc\w*|stare\w*|fac(?:e|es|ed|ing)|turn\w*|point\w*|angled|tilt\w*|eyes?|"
                          r"seat panel|panel|screen|close)\b", re.I)


def afirmaciones_profundidad(block):
    """Frases del prompt que declaran un DESPLAZAMIENTO del sujeto hacia/desde la cámara (profundidad). Se excluyen la mirada y la
    orientación («looks toward the camera», «its seat panel toward the camera»), las relaciones de posición («closer to the camera
    than the golfer») y los movimientos de la propia cámara («the camera moves toward her»). Heurístico: red de seguridad, no
    analizador gramatical; lo que se le escape lo cubre la tabla de afirmaciones del auditor."""
    out = []
    for i, l in enumerate(block.splitlines()):
        t = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:", l)
        for frag in re.split(r"[;]", l):
            for hit in profundidad_en_texto(frag):
                hit.update({"linea": i + 1, "t0": float(t[1]) if t else None, "t1": float(t[2]) if t else None})
                out.append(hit)
    return out


def profundidad_en_texto(frag):
    """Afirmaciones de profundidad dentro de UN fragmento de texto (ver afirmaciones_profundidad)."""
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
    """¿Respalda el registro esta afirmación de profundidad? → (ok, motivo)."""
    if reg is None:
        return False, "no hay registro-visual.json"
    cand = []
    for e in reg.get("entradas", []):
        if afirm["t0"] is None or (e["t0"] <= afirm["t1"] + 0.3 and afirm["t0"] <= e["t1"] + 0.3):
            cand.append(e)
    if not cand:
        return False, "ninguna entrada del registro cubre esa ventana"
    if afirm["t0"] is not None and afirm["t1"] > afirm["t0"] and any((e.get("trayectoria") or {}).get("profundidad") == afirm["tipo"] for e in cand):
        cubierto = 0.0
        for a_, b_ in sorted((max(e["t0"], afirm["t0"]), min(e["t1"], afirm["t1"])) for e in cand if (e.get("trayectoria") or {}).get("profundidad") == afirm["tipo"]):
            cubierto += max(0.0, b_ - a_)
        if cubierto / (afirm["t1"] - afirm["t0"]) < COBERTURA_MIN and cand:
            return False, (f"el registro solo respalda {cubierto:.1f} s de los {afirm['t1'] - afirm['t0']:.1f} s de la ventana "
                           f"{afirm['t0']:g}-{afirm['t1']:g} s de la afirmación (mínimo {COBERTURA_MIN*100:.0f} %)")
    for e in cand:
        tr = e.get("trayectoria") or {}
        if tr.get("profundidad") == afirm["tipo"] and CONF_ORD.get(tr.get("confianza", "insuficiente"), 0) >= 2:
            if tr.get("lateral") in ("izq", "der"):
                return False, (f"{e['id']} indica además desplazamiento lateral ({tr['lateral']}): es una trayectoria diagonal, "
                               "no «directamente hacia/desde la cámara»; descríbela con ambos componentes")
            m = med.get(tr.get("medicion")) if tr.get("medicion") else None
            if m and m.get("profundidad") != afirm["tipo"]:
                return False, f"{e['id']}: la medición {m['id']} da profundidad «{m.get('profundidad')}»"
            if not tr.get("medicion"):
                return False, f"{e['id']}: la profundidad categórica exige una medición (T#) y no la tiene"
            if m is None:
                return False, f"{e['id']}: la medición {tr['medicion']} no existe en medidas/trayectorias.jsonl"
            return True, f"{e['id']} ({tr.get('confianza')}; medición {m['id']})"
    e = cand[0]
    tr = e.get("trayectoria") or {}
    return False, (f"{e['id']} da profundidad «{tr.get('profundidad','sin trayectoria')}» con confianza «{tr.get('confianza','-')}»; "
                   "no respalda una dirección categórica respecto a la cámara")


PLANTILLA = {"fuente": "generador", "entradas": [{
    "id": "R1", "t0": 2.0, "t1": 4.0, "sujeto": "modelo",
    "hechos": ["entra por el borde izquierdo y termina en el centro", "mira al frente"],
    "inicio": "borde izquierdo, pies al 85 % del alto", "fin": "centro, pies al 85 % del alto",
    "desplazamiento_encuadre": "der",
    "orientacion": {"rostro": "hacia la cámara", "torso": "hacia la cámara", "extremidades": "brazos sueltos"},
    "trayectoria": {"lateral": "der", "profundidad": "estable", "indicios": ["cx +0.30 compensado", "escala 1.02"],
                    "medicion": "T1", "referencias": ["marcador del tee"], "confianza": "media"},
    "nivel": "INFERENCIA_ESPACIAL", "interpretaciones": ["camina en paralelo al borde inferior"], "ambiguo": []}]}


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
        print(f"registro {path or 'del generador'}: {len(errs)} error(es), {len((d or {}).get('entradas', []))} entrada(s)")
        sys.exit(1 if errs else 0)
    n = a[2]
    gen, aud = cargar(ev(pid, "registro-visual.json")), cargar(ev(pid, "auditor", f"registro-{n}.json"))
    if gen is None or aud is None:
        sys.exit("Faltan registros (generador y/o auditor).")
    res = comparar(gen, aud, medidas(pid))
    for r in res:
        print(f"{r['nivel']} · {r['tipo']} · {r['msg']}")
    print(f"comparar {pid} #{n}: {len(res)} hallazgo(s), {sum(1 for r in res if r['nivel']=='BLOQUEANTE')} bloqueante(s)")
    sys.exit(1 if any(r["nivel"] == "BLOQUEANTE" for r in res) else 0)


if __name__ == "__main__":
    main()
