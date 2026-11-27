#!/usr/bin/env python3
"""Validador DETERMINISTA de prompts de recreación (no sustituye a la auditoría visual).

Uso:  python3 tools/lint_prompt.py <id> [--prompt ruta.md] [--json]
Lee  prompts/<id>.md  (bloque entre ``` del apartado "## Prompt" y el resto del archivo),
     evidencia/<id>/meta.json, transcript.txt y, si existen, estos archivos de apoyo:
       forbid.txt           regex (una por línea) que NO deben aparecer en todo el .md (restos tras un cambio)
       adaptaciones.txt     «original => adaptado»  (diálogo adaptado por R14, p. ej. fucking => seriously)
       palabras-permitidas.txt palabras de filtro que el usuario ordena dejar (E8 pasa a aviso)
       citas-permitidas.txt textos entre comillas permitidos que no son diálogo (p. ej. el título de una diapositiva)
       ignorar-transcripcion.txt frases de la transcripción que son alucinaciones de Whisper (una por línea; no se modifica transcript.txt)
Sale con código 1 si hay ERRORES. Solo comprueba lo verificable por reglas; NO evalúa fidelidad visual.
"""
import argparse, json, os, re, sys, difflib

def _modelo():
    """Lead model data (model.json in the project root; see references/model-guide.md)."""
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "model.json")
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


MODELO = _modelo()
FORMULA = MODELO.get("body_formula", "")   # literal R9 body sentence; empty = not required
NAILS = MODELO.get("nails", "")             # literal R8 nails sentence; empty = not required
EDAD = str(MODELO.get("age", ""))           # R8 age («about N»); empty = not checked
STYLE = "Natural color grading, no filter, consistent lighting."
AVOID = ("Avoid: no text overlay, no subtitles, no watermark, no brand logos, no readable text, no scene change, "
         "no distorted hands or fingers, no extra fingers, no warping background")
AVOID_ALT = AVOID.replace("no readable text", "no other readable text")
# Variante con corte duro pedido por el usuario (lote 14, 7-nov): «no change of location» en vez de «no scene change»
AVOID_CORTE = AVOID.replace("no scene change", "no change of location")
AVOID_CORTE_ALT = AVOID_CORTE.replace("no readable text", "no other readable text")
# Variante sin cambio de lugar prohibido (lote 19, 14-nov): el usuario pide que el video cambie de sitio; se quita «no scene change»
AVOID_SINCAMBIO = AVOID.replace("no scene change, ", "")
AVOID_SINCAMBIO_ALT = AVOID_SINCAMBIO.replace("no readable text", "no other readable text")
# Variante con marcas pedidas por el usuario (lote 18, 12-nov): «no other brand logos» (se conserva la marca/logo visible del original)
AVOID_MARCA = AVOID.replace("no brand logos", "no other brand logos")
AVOID_MARCA_ALT = AVOID_MARCA.replace("no readable text", "no other readable text")
# Variante marca + corte duro (lote 18 v10, 14-nov): «no other brand logos» y «no change of location»
AVOID_MARCA_CORTE = AVOID_MARCA.replace("no scene change", "no change of location")
AVOID_MARCA_CORTE_ALT = AVOID_MARCA_CORTE.replace("no readable text", "no other readable text")
# Variante con texto en pantalla pedido por el usuario (lote 19 v74, 20-nov): se quita «no text overlay, no subtitles» y queda «no other readable text»
AVOID_TEXTO = AVOID.replace("no text overlay, no subtitles, ", "").replace("no readable text", "no other readable text")
MARKERS = ["Vertical 9:16", "Reference images:", "Setting:", "Critical blocking:", "Order:", "Gaze:",
           "Expression:", "Tone:", "Timeline:", "Camera:", "Audio:", "Natural color grading", "Avoid:"]
BAD_WORDS = [r"\bfuck\w*", r"\bshit\w*", r"\bbuttocks?\b", r"\bfleshy\b", r"\bthrust\w*", r"\bnaked\b",
             r"\bnipples?\b", r"\berotic\b", r"\bporn\w*", r"\bnude\b(?!-pink)", r"\bpowerpoint\b"]
BRANDS = [r"\bnike\b", r"\badidas\b", r"\biphone\b", r"\bsamsung\b", r"\blouboutin\b", r"\bchanel\b", r"\bgucci\b",
          r"\bprada\b", r"\binstagram\b", r"\btiktok\b", r"\bsnapchat\b", r"\bwhatsapp\b", r"\byoutube\b",
          r"\bcoca-?cola\b", r"\bstarbucks\b", r"\bmcdonald", r"\bapple\b", r"\bgoogle\b", r"\bzara\b", r"\bgap\b"]


def norm(t):
    t = t.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def load(path, default=""):
    return open(path, encoding="utf-8").read() if os.path.exists(path) else default


def lines_of(path):
    return [l.strip() for l in load(path).splitlines() if l.strip() and not l.strip().startswith("#")]


def extract_block(md):
    m = re.search(r"## Prompt\s*\n+```[^\n]*\n(.*?)\n```", md, re.S)
    if m:
        return m.group(1)
    m = re.search(r"```[^\n]*\n(.*?)\n```", md, re.S)
    return m.group(1) if m else md


def sentences(transcript):
    words = []
    for l in transcript.splitlines():
        m = re.match(r"^\s+(\d+\.\d+)-(\d+\.\d+)\s+(.*\S)\s*$", l)
        if m:
            words.append((float(m[1]), float(m[2]), m[3]))
    out, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.?!]$", w[2]):
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    def join(c):
        t = ""
        for x in c:
            t += x[2] if (not t or x[2].startswith("'") or x[2].startswith("\u2019")) else " " + x[2]
        return t
    return [(c[0][0], c[-1][1], join(c)) for c in out]


def lint(pid, prompt_path=None, root="."):
    res = []  # (code, level, msg)
    add = lambda c, l, m: res.append((c, l, m))
    pp = prompt_path or os.path.join(root, "prompts", f"{pid}.md")
    md = load(pp)
    if not md:
        return [("E0", "ERROR", f"No existe {pp}")]
    block = extract_block(md)
    ev = os.path.join(root, "evidencia", pid)
    meta = json.loads(load(os.path.join(ev, "meta.json"), "{}") or "{}")
    dur_src = float(meta.get("duration_s", 0) or 0)

    # --- estructura (R7, R24)
    pos, last = [], -1
    for mk in MARKERS:
        i = block.find(mk, last + 1)
        if i < 0:
            add("E1", "ERROR", f"Falta o está fuera de orden la sección «{mk}» (R7)")
        else:
            last = i
    if STYLE not in block:
        add("E1", "ERROR", f"Falta la línea de estilo «{STYLE}» (R24)")
    final = [l for l in block.strip().splitlines() if l.strip()][-1].strip()
    if final not in (AVOID, AVOID_ALT, AVOID_CORTE, AVOID_CORTE_ALT, AVOID_MARCA, AVOID_MARCA_ALT, AVOID_SINCAMBIO, AVOID_SINCAMBIO_ALT, AVOID_MARCA_CORTE, AVOID_MARCA_CORTE_ALT, AVOID_TEXTO):
        add("E1", "ERROR", "La última línea no es el «Avoid:» estándar (R24)")
    elif final in (AVOID_CORTE, AVOID_CORTE_ALT):
        add("E1", "AVISO", "Avoid con «no change of location» en vez de «no scene change» (corte duro pedido por el usuario, lote 14)")
    elif final in (AVOID_SINCAMBIO, AVOID_SINCAMBIO_ALT):
        add("E1", "AVISO", "Avoid sin «no scene change» (el usuario pide un cambio de lugar, lote 19)")
    elif final == AVOID_TEXTO:
        add("E1", "AVISO", "Avoid sin «no text overlay, no subtitles» (el usuario pide que el texto en pantalla se genere en este video)")
    elif final == AVOID_ALT:
        add("E1", "AVISO", "Avoid con «no other readable text» (excepción del usuario a R14)")
    elif final in (AVOID_MARCA_CORTE, AVOID_MARCA_CORTE_ALT):
        add("E1", "AVISO", "Avoid con «no other brand logos» y «no change of location» (marcas y cortes duros pedidos por el usuario)")
    elif final in (AVOID_MARCA, AVOID_MARCA_ALT):
        add("E1", "AVISO", "Avoid con «no other brand logos» (marcas pedidas por el usuario, lote 18)")

    # --- duración (R5)
    m = re.search(r"(\d+(?:\.\d+)?) seconds long", block)
    declared = float(m[1]) if m else None
    expected = None
    import config as _cfg
    tope = int(_cfg.video("max_clip_seconds"))  # R5: longest clip (project.json, default 30 s); evidencia/<id>/duracion-autorizada.txt can set another limit for one video
    try:
        tope = int(float(open(os.path.join(root, "evidencia", pid, "duracion-autorizada.txt")).read().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    if dur_src:
        expected = min(tope, int(dur_src + 0.5)) if dur_src < tope else tope
    if declared is None:
        add("E2", "ERROR", "No dice «N seconds long» (R5)")
    else:
        if declared > tope:
            add("E2", "ERROR", f"Duración declarada {declared:g} s > {tope} s (R5)")
        redondeo_arriba = dur_src and declared == tope and int(dur_src) + 1 == tope  # duracion-autorizada.txt = duración redondeada hacia arriba, por orden expresa del usuario (lote21-v8-r, 26-nov)
        if expected and abs(declared - expected) > 0.01 and not redondeo_arriba:
            add("E2", "ERROR", f"Duración declarada {declared:g} s; el original dura {dur_src:.2f} s (se espera {expected} s) (R5)")
    D = declared or expected or 7

    # --- referencias temporales fuera de la duración
    for mt in re.finditer(r"\b(\d+(?:\.\d+)?)s\b", block):
        if re.search(r"(their |mid-|late |early |his |her |in the )$", block[max(0, mt.start() - 8):mt.start()], re.I):
            continue  # décadas de edad («in their 20s», «mid-20s»)
        if float(mt[1]) > D + 0.05:
            ln = block[:mt.start()].count("\n") + 1
            add("E3", "ERROR", f"Tiempo «{mt[0]}» (línea {ln} del bloque) excede la duración de {D:g} s")

    # --- ventanas de la línea de tiempo
    wins = []
    for i, l in enumerate(block.splitlines()):
        mw = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", l)
        if mw:
            wins.append((float(mw[1]), float(mw[2]), mw[3], i))
    if not wins:
        add("E4", "ERROR", "No se encontraron ventanas «a-bs:» en el Timeline")
    else:
        if abs(wins[0][0]) > 0.01:
            add("E4", "ERROR", f"El Timeline empieza en {wins[0][0]:g} s, no en 0.0")
        if abs(wins[-1][1] - D) > 0.05:
            add("E4", "ERROR", f"El Timeline termina en {wins[-1][1]:g} s; la duración es {D:g} s")
        for a, b in zip(wins, wins[1:]):
            if b[0] < a[0]:
                add("E4", "ERROR", f"Ventanas fuera de orden: {a[0]:g}-{a[1]:g} y {b[0]:g}-{b[1]:g}")
            elif b[0] - a[1] > 0.05:
                add("E4", "AVISO", f"Hueco sin cubrir entre {a[1]:g} s y {b[0]:g} s")
            elif a[1] - b[0] > 0.25:
                add("E4", "AVISO", f"Ventanas solapadas {a[0]:g}-{a[1]:g} / {b[0]:g}-{b[1]:g} ({a[1]-b[0]:.2f} s)")
        for a in wins:
            if a[1] <= a[0]:
                add("E4", "ERROR", f"Ventana invertida {a[0]:g}-{a[1]:g}")

    # --- diálogo vs transcripción
    sents = sentences(load(os.path.join(ev, "transcript.txt")))
    # alucinaciones de Whisper declaradas por el generador (ignorar-transcripcion.txt: una frase por línea; la evidencia NO se toca)
    ign = [norm(x) for x in lines_of(os.path.join(ev, "ignorar-transcripcion.txt"))]
    if ign:
        sents = [x for x in sents if norm(x[2]) not in ign]
    adapt = []
    for l in lines_of(os.path.join(ev, "adaptaciones.txt")):
        if "=>" in l:
            a, b = l.split("=>", 1)
            adapt.append((norm(a), norm(b)))
    allowed = [norm(x) for x in lines_of(os.path.join(ev, "citas-permitidas.txt"))]
    def adapted(t):
        t = norm(t)
        for a, b in adapt:
            t = t.replace(a, b)
        return t
    wquotes = []
    for (s, e, body, ln) in wins:
        for q in re.findall(r'"([^"]{3,})"', body):
            wquotes.append((s, e, q))
    if sents:
        for (ss, se, text) in sents:
            t = adapted(text)
            hit = [q for q in wquotes if t in norm(q[2]) or difflib.SequenceMatcher(None, t, norm(q[2])).ratio() >= 0.85]
            if not hit:
                add("E5", "ERROR", f"Frase del audio sin tratar en el Timeline: «{text}» ({ss:.2f}-{se:.2f} s)")
                continue
            if not any(q[0] - 0.35 <= ss <= q[1] + 0.35 for q in hit):
                w = ", ".join(f"{q[0]:g}-{q[1]:g}" for q in hit)
                add("E5", "ERROR", f"La frase «{text}» empieza a {ss:.2f} s pero está en la(s) ventana(s) {w} s")
        for (s, e, q) in wquotes:
            nq = norm(q)
            if nq in allowed:
                continue
            if not any(adapted(t[2]) in nq or nq in adapted(t[2]) or
                       difflib.SequenceMatcher(None, adapted(t[2]), nq).ratio() >= 0.75 for t in sents):
                add("E5", "ERROR", f"Cita en {s:g}-{e:g} s que no está en la transcripción (¿diálogo inventado?): «{q}»")
    else:
        for (s, e, q) in wquotes:
            if norm(q) not in allowed:
                add("E5", "AVISO", f"Hay texto entre comillas en {s:g}-{e:g} s pero la transcripción no tiene diálogo: «{q}»")

    # --- reglas literales
    paras = [p for p in re.split(r"\n\s*\n", block)]
    mp = [p for p in paras if FORMULA and FORMULA[:24] in p]
    suave = load(os.path.join(ev, "formula-suave.txt"), "").strip()  # excepción del usuario a R9 para este video (E31)
    if suave:
        mp = [p for p in paras if suave in p]
        add("E6", "AVISO", "R9: fórmula corporal suave de E31 permitida por excepción del usuario (formula-suave.txt)")
        if suave not in block:
            add("E6", "ERROR", "Falta la fórmula corporal suave declarada en formula-suave.txt")
    elif FORMULA and FORMULA not in block:
        add("E6", "ERROR", "Falta la fórmula corporal literal (R9)")
    if FORMULA and not mp:
        add("E6", "ERROR", "No hay párrafo de la modelo con la fórmula (R8/R9)")
    elif mp:
        age = re.search(r"about (\d+)", mp[0])
        if EDAD and (not age or age[1] != EDAD):
            add("E6", "ERROR", f"Edad de la modelo: «{age[0] if age else 'no indicada'}»; debe ser «about {EDAD}» (R8)")
    if NAILS and NAILS not in block:
        add("E6", "ERROR", f"Falta «{NAILS}» (R8)")
    if re.search(r"tattoo|tatuaj", md, re.I):
        add("E7", "ERROR", "Se menciona «tattoo/tatuaje» (R12: nunca mencionar tatuajes)")
    audio = [p for p in paras if p.strip().startswith("Audio:")]
    musica_ok = os.path.exists(os.path.join(ev, "musica-permitida.txt"))  # R146: el usuario ordena música (sin letra) en el video
    if musica_ok:
        add("E7", "AVISO", "Música pedida por el usuario (musica-permitida.txt, R146): sin letra ni canción con derechos")
    else:
        if not audio or "No music" not in audio[0]:
            add("E7", "ERROR", "El apartado Audio no dice «No music» (R13)")
        for mt in re.finditer(r"\bmusic\b", block, re.I):
            ctx = block[max(0, mt.start() - 4):mt.end()]
            if not re.search(r"no music", ctx, re.I):
                add("E7", "AVISO", f"«music» fuera de «No music» (línea {block[:mt.start()].count(chr(10))+1} del bloque)")
    permitidas = [x.lower() for x in lines_of(os.path.join(ev, "palabras-permitidas.txt"))]  # palabras que el usuario ordena dejar (se avisan, no se rechazan)
    for rx in BAD_WORDS:
        for mt in re.finditer(rx, block, re.I):
            if mt[0].lower() in permitidas:
                add("E8", "AVISO", f"Palabra «{mt[0]}» permitida por orden del usuario (palabras-permitidas.txt); si Higgsfield la marca, se cambia")
                continue
            add("E8", "ERROR", f"Palabra de filtro/marca/explícita «{mt[0]}» (R14/R15) en la línea {block[:mt.start()].count(chr(10))+1} del bloque")
    for rx in BRANDS:
        for mt in re.finditer(rx, block, re.I):
            add("E8", "AVISO", f"Posible marca «{mt[0]}» (R14), revisar")
    for mt in re.finditer(r"mouth (?:wide )?(?:wide )?open(?:ed)? wide|wide[- ]open mouth|mouth wide open|mouth agape|bursts? (?:out )?(?:into|laughing)|"
                          r"laughs? hard|laughing hard|hard laugh\w*|open laughter|howl\w*|cackl\w*|hysteric\w*|uncontrollabl\w*|doubles? over|"
                          r"head thrown back|tears? of laughter|laughs? (?:openly )?with (?:her|his) mouth wide", block, re.I):
        add("W2", "AVISO", f"Risa posiblemente exagerada «{mt[0]}» (R38): suaviza (boca entreabierta, dientes, mejillas arriba, ojos entornados; intensidad ≤3/4) en la línea {block[:mt.start()].count(chr(10))+1} del bloque")

    for mt in re.finditer(r"young woman of about \d+\b[^.:;]{0,40}\b(?:blonde|brunette|black|dark|brown|red|ginger|auburn|platinum)\b[^.;:]{0,15}\bhair", block, re.I):
        add("E13", "ERROR", f"Se describe el color de pelo de la modelo «{mt[0]}» (R8): la identidad (cara, pelo) viene de las imágenes de referencia; quítalo")
    for mt in re.finditer(r"shallow depth of field|\bbokeh\b|\bcinematic\b(?! zoom)|golden[- ]hour|film grain|anamorphic|bright warm[^.,;]*light|warm golden", block, re.I):
        add("W3", "AVISO", f"Pista de cine «{mt[0]}» (R43): el video debe verse como celular en mano espontáneo; quítala o usa luz «ordinary …» y «slightly out of focus»")
    for mt in re.finditer(r"\(([^()]{25,})\)", block):
        t = mt[1]
        if re.search(r"\b(?:the original|original video|the user|user's|instruction|this prompt|the prompt|reference video|note:)", t, re.I) \
                or len(re.findall(r"\b(?:no|not|never|without)\b", t, re.I)) >= 2:
            add("W5", "AVISO", f"Paréntesis que parece nota para el lector, no escena (R81): «({t[:80]}…)»; descríbelo como escena o quítalo")
    # --- E2: no describir a quien graba; R10: largo de falda/shorts
    for mt in re.finditer(r"(held by|someone (?:standing|holding|filming)|a (?:friend|bystander|spectator|passer-?by|person) (?:who )?(?:is )?(?:holding|filming)|filmed (?:on a phone )?by)\b", block.split("Reference images:")[0], re.I):
        add("E10", "ERROR", f"E2: se describe a quien graba («{mt[0]}»): usa «filmed handheld from a position/seat»")
    for mt in re.finditer(r"\b(?:skirt|shorts|dress)\b[^.;]{0,80}?\bends?\b[^.;]{0,25}?\b(?:mid-?thigh|upper thigh|high on the thigh|at the thigh|micro)", block, re.I):
        if os.path.exists(os.path.join(ev, "vestuario-original.txt")):  # excepción del usuario a R10 para este video (R42)
            add("E10", "AVISO", f"R10: falda corta permitida por excepción del usuario (vestuario-original.txt): «{mt[0][:70]}»")
        else:
            add("E10", "ERROR", f"R10: falda/shorts/vestido demasiado corto («{mt[0][:70]}»): debe llegar justo encima de la rodilla como mínimo")

    # --- evidencia visual: afirmaciones categóricas de profundidad (hacia/desde la cámara) y patrones de error conocidos
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import registro as RG
        import errores as ER
    except Exception as ex:  # noqa: BLE001
        RG = ER = None
        add("E11", "AVISO", f"No se pudo cargar registro/errores ({ex}); comprobación de evidencia visual omitida")
    if RG:
        regp = os.path.join(ev, "registro-visual.json")
        reg = RG.cargar(regp)
        med = RG.medidas(pid, root)
        legacy = os.path.exists(os.path.join(ev, "sin-registro.txt"))
        if reg is not None:
            rerrs, _ = RG.validar(pid, regp) if root in (".", None, RG.ROOT) else ([], None)
            if root not in (".", None, RG.ROOT):
                for e in reg.get("entradas", []):
                    rerrs += [f"{e.get('id','?')}: {x}" for x in RG.validar_entrada(e, med)]
            for x in rerrs:
                add("E12", "ERROR", f"registro-visual.json: {x}")
            for x in RG.conflictos_con_medidas(reg, med):
                add("E12", "ERROR", f"registro-visual.json contradice su propia medición: {x}")
        for af in RG.afirmaciones_profundidad(block):
            ok, motivo = RG.soporte(af, reg, med)
            if not ok:
                lvl = "AVISO" if legacy else "ERROR"
                extra = (" (prompt anterior al registro visual: solo aviso)" if legacy else
                         " Aporta el registro con medición (tools/trayectoria.py) o usa redacción neutra: describe el desplazamiento en el "
                         "encuadre y la orientación sin declarar la dirección respecto a la cámara.")
                add("E11", lvl, f"Afirmación categórica de profundidad «{af['cita']}» (línea {af['linea']} del bloque) sin respaldo: {motivo}.{extra}")
        # R51/R102 (4-nov): palabras de expresión exagerada = ERROR (antes solo aviso W1 y el auditor las repetía)
        ok51 = set(x.lower() for x in lines_of(os.path.join(ev, "r51-permitido.txt")))
        for mt in re.finditer(r"\b(wide-eyed|eyes? (?:wide|widen\w*)|grins?|grinning|laughs|laughing|bursts?|mouth wide open|cheeks? (?:lifted|raised)|jaw drop(?:ped|s))\b", block, re.I):
            if mt[0].lower() not in ok51:
                add("E14", "ERROR", f"R51: «{mt[0]}» exagera la expresión (el modelo amplifica): un nivel por debajo («eyebrows raised», «a big amused smile», «a short, light laugh»); si el usuario lo ordenó, ponlo en r51-permitido.txt")
        for e, frag in ER.coincidencias(block, os.path.join(root, "metricas", "errores-interpretacion.jsonl")):
            add("W1", "AVISO", f"Patrón de error conocido «{frag}»: {ER.resumen(e)}")

    # --- restos de palabras tras un cambio (archivo forbid.txt)
    for rx in lines_of(os.path.join(ev, "forbid.txt")):
        for mt in re.finditer(rx, md, re.I):
            add("E9", "ERROR", f"Resto prohibido «{mt[0]}» (forbid.txt) en la línea {md[:mt.start()].count(chr(10))+1} del archivo")
    w4 = aviso_ventanas(ev)
    if w4:
        add("W4", "AVISO", w4)
    # --- avisos extra (R96): jerga, contradicciones, audio sin respaldo, notas desactualizadas, pronombres, entorno
    try:
        import lint_extra
        res += lint_extra.extra(block, md, ev, wins, D)
    except Exception as ex:  # noqa: BLE001
        add("W6", "AVISO", f"No se pudieron calcular los avisos extra ({ex})")
    return res


def aviso_ventanas(ev):
    """W4 (R79): None si el registro por ventanas (tools/inicio.py --todo) está completo; si no, el texto del aviso."""
    pid = os.path.basename(ev)
    ruta = os.path.join(ev, "verif", "ventanas.md")
    if not os.path.exists(ruta):
        return (f"Sin registro por ventanas (R79): ejecuta `python3 tools/inicio.py {pid} --todo`, lee las hojas y "
                f"rellena evidencia/{pid}/verif/ventanas.md antes de escribir el prompt")
    pend = re.findall(r"## ([\d.]+-[\d.]+) s\n- Estado: PENDIENTE", open(ruta, encoding="utf-8").read())
    if pend:
        return "Ventanas sin leer en verif/ventanas.md (R79): " + ", ".join(pend)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id"); ap.add_argument("--prompt"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=".")
    a = ap.parse_args()
    res = lint(a.id, a.prompt, a.root)
    errs = [r for r in res if r[1] == "ERROR"]
    if a.json:
        print(json.dumps([{"code": c, "level": l, "msg": m} for c, l, m in res], ensure_ascii=False, indent=1))
    else:
        for c, l, m in res:
            print(f"{c} · {l} · {m}")
        print(f"\nLINT {a.id}: {len(errs)} errores, {len(res)-len(errs)} avisos")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
