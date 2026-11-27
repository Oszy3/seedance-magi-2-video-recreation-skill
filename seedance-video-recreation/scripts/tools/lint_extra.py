#!/usr/bin/env python3
"""Avisos extra del lint (R96): lo que el auditor Fable encontraba una y otra vez y que se puede comprobar por código.

Todos son AVISOS (no bloquean): W6 jerga y contradicciones, W7 audio sin respaldo, W8 notas desactualizadas,
W9 pronombres ambiguos, W10 entorno (R70). Los llama lint_prompt.lint() con el bloque del prompt, el .md completo
y la carpeta de evidencia; también se pueden probar solos: python3 tools/lint_extra.py <id>.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Etiquetas YAMNet que respaldan cada familia de sonido de fuente nombrada en la sección Audio.
FUENTES = [
    (r"\b(?:crowd|audience|spectators?|fans?|cheer\w*|applaus\w*|clap\w*|roar\w*)\b",
     r"applause|cheering|crowd|clapping|hubbub|chatter|whoop", "multitud/aplauso/vítores"),
    (r"\b(?:laugh\w*|giggl\w*|chuckl\w*|snicker\w*)\b", r"laugh|giggle|chuckle|snicker", "risa"),
    (r"\b(?:shout\w*|yell\w*|scream\w*|cry|cries|crying)\b", r"shout|yell|scream|bellow|whoop", "grito"),
    (r"\b(?:other|nearby|neighbou?ring|far-off|distant|off-camera|off-screen)\s+(?:players?|people|voices?|shots?|golfers?|"
     r"skaters?|runners?|kids|children|friends?|cars?|traffic|dogs?|birds?)\b",
     r"speech|conversation|crowd|bird|dog|vehicle|traffic|car", "otras personas/animales/vehículos fuera de escena"),
    (r"\b(?:traffic|sirens?|dogs? bark\w*|birds?|chirp\w*|helicopter|thunder)\b",
     r"traffic|vehicle|car|siren|dog|bark|bird|chirp|helicopter|thunder|rain|wind", "fuente ambiental"),
]
ROTACION = re.compile(r"\b(?:spinning|spins?|twirl\w*|whirr\w*|rotating|revolving)\b", re.I)

# Jerga o giros que Seedance puede leer distinto a lo que se quiso: (regex, sugerencia)
JERGA_BASE = [
    (r"\b(?:back|rear|trailing) (?:foot|leg)\b", "«the foot lower in the frame / nearer the camera» (o la del lado del encuadre)"),
    (r"\b(?:front|leading|lead) (?:foot|leg)\b", "«the foot higher in the frame / farther from the camera»"),
    (r"\b(?:far|near) (?:hand|arm|foot|leg|shoulder|side)\b", "el lado del encuadre («the hand on the right side of the frame»)"),
    (r"\b(?:strong|weak|off|dominant|lead) (?:hand|arm|side)\b", "la mano concreta (izquierda/derecha de la persona o del encuadre)"),
    (r"\bface[- ]to[- ]face\b", "«facing each other at arm's length» (E45: se lee como beso)"),
    (r"\b(?:a few|a couple of|several|some) (?:small |short |quick )?steps\b", "número exacto de pasos y desplazamiento en % del ancho"),
]


def _lineas(path):
    try:
        return [l.strip() for l in open(path, encoding="utf-8").read().splitlines()
                if l.strip() and not l.strip().startswith("#")]
    except OSError:
        return []


def _ln(texto, pos):
    return texto[:pos].count("\n") + 1


def _seccion(block, nombre):
    """Texto de un apartado «Nombre: …» hasta la siguiente línea en blanco."""
    m = re.search(rf"(?m)^{nombre}:(.*?)(?:\n\s*\n|\Z)", block, re.S)
    return m.group(1) if m else ""


def jerga(block, ev):
    out = []
    pats = list(JERGA_BASE)
    for l in _lineas(os.path.join(ROOT, "jerga.txt")) + _lineas(os.path.join(ev, "jerga.txt")):
        if "=>" in l:
            a, b = l.split("=>", 1)
            pats.append((a.strip(), b.strip()))
    for rx, sug in pats:
        for mt in re.finditer(rx, block, re.I):
            out.append(("W6", "AVISO", f"Jerga/giro ambiguo «{mt[0]}» (línea {_ln(block, mt.start())} del bloque): usa {sug}"))
    return out


def contradicciones(block, wins):
    """Perfil frente a mirada hacia el fondo; «sin moverse» frente a pasos; mismo apartado con dos lados opuestos."""
    out = []
    gaze_rx = re.compile(r"\blook(?:s|ing)?\s+(?:straight\s+)?(?:down|toward|towards|at|out over|across)\s+(?:the\s+)?"
                         r"(?:range|distance|background|horizon|far|back of|end of|field|court|street|water)", re.I)
    unidades = [(f"{a:g}-{b:g}s", t) for (a, b, t, _) in wins]
    for nombre in ("Gaze", "Order"):
        s = _seccion(block, nombre)
        if s:
            unidades.append((nombre, s))
    for nombre, t in unidades:
        if re.search(r"\bin profile\b", t, re.I) and gaze_rx.search(t):
            out.append(("W6", "AVISO", f"Posible contradicción en {nombre}: «in profile» y mirada hacia el fondo («{gaze_rx.search(t)[0]}») en el mismo "
                                       "texto; el modelo debe elegir entre cara de perfil y cara hacia el fondo"))
        if re.search(r"\b(?:almost )?on the same spot\b|\bstays? in place\b", t, re.I) and \
                re.search(r"\b(?:a few|several|two|three|\d+) (?:small |short |quick )?steps\b", t, re.I):
            out.append(("W6", "AVISO", f"Posible contradicción en {nombre}: «en el mismo sitio» junto a varios pasos"))
    return out


NEG_OK = re.compile(r"no skin|no rings|no logo|no brand|no readable|no music|no cuts?|no scene change|not frozen|not muscular|"
                    r"not exaggerated|nothing exaggerated|never loud|no text|no visible|no sound|no other|never (?:opening|exaggerated|"
                    r"look\w* (?:into|at) the (?:lens|camera)|into the (?:lens|camera))|not cartoonish|without a sound", re.I)


def negaciones(block, wins):
    """R54/R16: una negación en el Timeline/Order/Gaze nombra justo lo que no se quiere («she does not look at the camera»)."""
    out = []
    unidades = [(f"{a:g}-{b:g}s", t) for (a, b, t, _) in wins]
    for nombre in ("Order", "Gaze"):
        s = _seccion(block, nombre)
        if s:
            unidades.append((nombre, s))
    for nombre, t in unidades:
        for mt in re.finditer(r"\b(?:does not|doesn't|do not|don't|never|without|not)\b[^.;,]{0,50}|\bno (?!more\b)[a-z]+[^.;,]{0,30}", t, re.I):
            frag = mt[0].strip()
            if NEG_OK.search(frag) or re.match(r"not (?:until|before|yet|only|quite|too|all|a |an |the same)", frag, re.I):
                continue
            out.append(("W11", "AVISO", f"Negación en {nombre}: «{frag[:60]}» (R54/R16: nombra lo que no se quiere; descríbelo en positivo)"))
    return out


def audio(block, ev):
    out = []
    s = _seccion(block, "Audio")
    if not s:
        return out
    am = ""
    try:
        am = open(os.path.join(ev, "medidas", "audio-mejorado.md"), encoding="utf-8").read().lower()
    except OSError:
        pass
    etiquetas = " ".join(re.findall(r"^[\d.]+ s: (.*)$", am, re.M)) if am else ""
    resumen = ", ".join(sorted({x.strip() for x in re.findall(r"([a-z][a-z ,&'-]*?)\s+\d\.\d\d", etiquetas)})) or "sin etiquetas claras"
    permitido = " ".join(_lineas(os.path.join(ev, "audio-permitido.txt"))).lower()  # sonidos ordenados por el usuario (p. ej. risas)
    transcript = ""
    try:
        transcript = open(os.path.join(ev, "transcript.txt"), encoding="utf-8").read().lower()
    except OSError:
        pass
    for rx, rx_lab, nombre in FUENTES:
        for mt in re.finditer(rx, s, re.I):
            ctx = s[max(0, mt.start() - 25):mt.start()].lower()
            if re.search(r"\bno\s+$|\bnor\s+$|\bwithout\s+$|\bnever\s+$|\bsilent\b", ctx) or mt[0].lower() in permitido:
                continue  # «no crowd» etc. no inventa nada; audio-permitido.txt: lo pidió el usuario
            if not am:
                out.append(("W7", "AVISO", f"Audio nombra {nombre} («{mt[0]}») y no hay medidas/audio-mejorado.md para cotejarlo (corre preparar.py)"))
            elif not re.search(rx_lab, etiquetas):
                out.append(("W7", "AVISO", f"Audio nombra {nombre} («{mt[0]}») que la pista no respalda (YAMNet: {resumen}): "
                                           "si es invento, quítalo (R83: solo sonidos de escena); si lo pidió el usuario, anótalo en audio-permitido.txt"))
    for mt in ROTACION.finditer(s):
        if mt[0].lower() in permitido:
            continue
        out.append(("W7", "AVISO", f"Audio con verbo de giro «{mt[0]}»: comprueba que el objeto realmente gira (si solo sube y cae, usa «rising», «tipping over»)"))
    return out


def notas_ev(md, block, wins, ev):
    out = []
    # (a) cabecera «Versión N» frente a las versiones guardadas por snapshot
    mv = re.search(r"^Versi[oó]n (\d+)", md, re.M)
    vdir = os.path.join(ev, "versiones")
    if mv and os.path.isdir(vdir):
        vs = [int(m[1]) for f in os.listdir(vdir) if (m := re.match(r"v(\d+)\.sha$", f))]
        if vs and int(mv[1]) < max(vs):
            out.append(("W8", "AVISO", f"La cabecera dice «Versión {mv[1]}» pero el último snapshot es v{max(vs)}: actualiza las notas"))
    resto = md.replace(block, "")
    nblock = re.sub(r"\s+", " ", block.lower())
    # (b) citas en inglés de «Decisiones del generador» (entre «» o comillas) que ya no existen en el bloque
    deci = re.search(r"## Decisiones del generador.*?(?=\n## )", resto, re.S)
    if deci:
        for q in re.findall(r"[«\"]([A-Za-z][^«»\"\n]{18,})[»\"]", deci[0]):
            if "…" in q or "..." in q:
                continue
            if not re.search(r"\b(?:the|her|his|she|he|a|an|and|with|at|of|in|on)\b", q, re.I):
                continue
            if re.sub(r"\s+", " ", q.lower().strip(" .,;")) not in nblock and \
                    re.sub(r"\s+", " ", q.lower().strip(" .,;")).rsplit(" ", 1)[0] not in nblock:
                out.append(("W8", "AVISO", f"Las notas citan «{q[:70]}» y ya no está en el bloque del prompt (¿corregido sin actualizar la nota?)"))
    # (c) tiempos de los planes B de la tabla de riesgos que no coinciden con ningún tiempo del bloque
    tiempos = [float(x) for x in re.findall(r"\b(\d+(?:\.\d+)?)s\b", block)]
    tabla = re.search(r"\| Riesgo \|.*?(?=\n\n|\Z)", resto, re.S)
    if tabla and tiempos:
        for fila in tabla[0].splitlines()[2:]:
            celdas = [c.strip() for c in fila.strip("|").split("|")]
            if len(celdas) < 2:
                continue
            for t in re.findall(r"\b(\d+(?:\.\d+)?)s\b", celdas[1]):
                if min(abs(float(t) - x) for x in tiempos) > 0.3:
                    out.append(("W8", "AVISO", f"Tabla de riesgos: el plan B usa «{t}s» y el prompt no tiene ningún tiempo cercano (fila «{celdas[0][:45]}…»)"))
    return out


def _es_mujer(rol, texto):
    """Género por la primera pista del párrafo (la más cercana al inicio), no por cualquier «her» posterior."""
    cand = []
    for rx, val in ((r"\b(?:woman|girl|lady|female|nurse|waitress|mother|grandmother|she|her)\b", True),
                    (r"\b(?:man|boy|male|guy|gentleman|father|he|his|him)\b", False)):
        m = re.search(rx, rol + ". " + texto[:160], re.I)
        if m:
            cand.append((m.start(), val))
    return min(cand)[1] if cand else False


def _personajes(block):
    """Párrafos «Rol: descripción» entre Reference images y Critical blocking; devuelve (rol, texto, es_mujer)."""
    ini = block.find("Reference images:")
    fin = block.find("Critical blocking:")
    if ini < 0 or fin < 0:
        return []
    res = []
    for p in re.split(r"\n\s*\n", block[ini:fin]):
        m = re.match(r"\s*([A-Z][A-Za-z' -]{1,40}):\s*(.*)", p, re.S)
        if not m or m[1] in ("Reference images", "Setting"):
            continue
        t = m[2]
        res.append((m[1].strip(), t, _es_mujer(m[1], t)))
    return res


def pronombres(block, wins):
    out = []
    mujeres = [p for p in _personajes(block) if p[2]]
    if len(mujeres) < 2:
        return out
    roles = [r for r, _, _ in mujeres]
    unidades = [(f"{a:g}-{b:g}s", t) for (a, b, t, _) in wins]
    for nombre in ("Order", "Gaze", "Expression"):
        s = _seccion(block, nombre)
        if s:
            unidades.append((nombre, s))
    for nombre, t in unidades:
        pron = len(re.findall(r"\b(?:she|her|hers|herself)\b", t, re.I))
        if not pron:
            continue
        presentes = [r for r in roles if re.search(rf"\b{re.escape(r.lower())}\b", t.lower())]
        if len(presentes) != 1:
            out.append(("W9", "AVISO", f"{nombre}: {pron} «she/her» con {len(mujeres)} mujeres definidas ({', '.join(roles)}) y "
                                       f"{'ninguna' if not presentes else 'varias'} nombrada(s) por rol en el texto: nombra a quién se refiere cada vez"))
    return out


def entorno(block, ev):
    """R70: cada objeto de evidencia/<id>/entorno.txt («objeto => palabra en inglés») debe aparecer en Setting o estar en omisiones.txt."""
    ruta = os.path.join(ev, "entorno.txt")
    if not os.path.exists(ruta):
        return [("W10", "AVISO", "Sin inventario del entorno (R70): crea evidencia/<id>/entorno.txt con un objeto por línea "
                                 "(«objeto => palabra clave en inglés») por cada zona del encuadre; el lint comprueba que estén en Setting")]
    setting = (_seccion(block, "Setting") + " " + _seccion(block, "Camera")).lower()
    om = " ".join(l.lower() for l in _lineas(os.path.join(ev, "omisiones.txt")))
    out = []
    for l in _lineas(ruta):
        obj, _, kw = l.partition("=>")
        kw = (kw or obj).strip().lower()
        if kw not in setting and obj.strip().lower() not in om:
            out.append(("W10", "AVISO", f"Objeto del entorno «{obj.strip()}» (entorno.txt) no aparece en Setting («{kw}»): "
                                        "añádelo o declara su omisión en omisiones.txt con el motivo (R70)"))
    return out


def reglas_literales(block, md):
    """Reglas del usuario que el generador se saltó y Fable encontró: R85 (largo del cabello) y R33/R35 (CapCut sin texto ni música)."""
    out = []
    for mt in re.finditer(r"\b(?:long|short|shoulder-length|waist-length|cropped)\s+(?:(?:blonde|dark|brown|black|wavy|straight|curly|loose|silky)\s+)?(?:hair|ponytail|braids?)\b", block, re.I):
        out.append(("W12", "AVISO", f"R85: «{mt[0]}» menciona el largo del cabello (línea {_ln(block, mt.start())} del bloque); di solo cómo lo lleva "
                                    "(suelto, recogido, trenzas…) para que el modelo use las referencias"))
    resto = md.replace(block, "")
    for mt in re.finditer(r"\*\*CapCut:\*\*[^\n]*", resto):
        if re.search(r"m[uú]sica a elecci[oó]n|texto del recuadro|poner(?:lo)? en capcut|capcut lo pone|a[nñ]ade(?:r)? (?:el )?texto", mt[0], re.I):
            out.append(("W12", "AVISO", f"R33/R35: la nota CapCut propone texto o música («{mt[0][:70]}…»); debe decir «nada que añadir» salvo petición del usuario"))
    return out


# Palabras que Seedance exagera o lee distinto (R124; v6 lote 16: «shoves» = lanzar, «a few» = duplicar, «from beside» = otra cocina).
RIESGO = [
    (r"\b(?:shov\w+|hurl\w*|fling\w*|flings|slam\w*|smash\w*|yank\w*|rip\w*|knock\w*)\b",
     "verbo de fuerza/intención: el modelo lo exagera; describe lo que se VE (roce, caída, empuje suave) y si es accidental o deliberado"),
    (r"\b(?:a few|a couple of|several|some|many|numerous|various|multiple|a bunch of)\b(?! steps)",
     "cantidad vaga: puede duplicar objetos; di el número exacto («one», «two») y marca lo único como «the only …»"),
    (r"\b(?:large|huge|big|giant|small)\b",
     "tamaño sin referencia: ancla con algo del encuadre («as tall as the table», «the size of her hand»)"),
    (r"\bfrom (?:beside|the side|a side|one side|the side of)\b|\b(?:on|to) the side of\b|\bover there\b",
     "posición de cámara/objeto ambigua: ancla a un mueble concreto y a qué lado del encuadre queda"),
    (r"\b(?:small|tiny|little) (?:figure|person|man|woman|human)\b|\bsmall in the (?:background|distance)\b",
     "persona lejana descrita como «pequeña»: el modelo la dibuja enana o niña; escribe «an adult man/woman of normal height who looks small only because he/she is far away» (R127)"),
    (r"\b(?:brisk\w*|springy|bouncy|energetic|lively)\b",
     "ritmo: en escenas cotidianas pide «natural, real-life pace» (R123a); solo en deporte vale la rapidez"),
]


ACCION_LIMITE = re.compile(r"\b(?:dunk\w*|hangs?|hanging|hung|grips?|gripping|grabs?|grabbing|swings? from)\b[^.;]{0,80}\b(?:rim|hoop|bar|ledge|branch)\b|"
                           r"\b(?:rim|hoop|bar|ledge|branch)\b[^.;]{0,80}\b(?:dunk\w*|hangs?|hanging|grips?|grabs?)\b|pushes the (?:orange |basket)?ball down through the rim", re.I)
ANCLA_VERTICAL = re.compile(r"\b(?:hands?|fingers?|head|feet|rim|hoop)\b[^.;]{0,60}\d+\s*(?:-\s*\d+\s*)?%\s*down", re.I)


def accion_limite(block):
    """W16 (R130): salto/agarre/colgarse sin anclas verticales ni verbo de contacto: el modelo deja a la persona baja o el aro alto."""
    out = []
    m = ACCION_LIMITE.search(block)
    if not m:
        return out
    if not ANCLA_VERTICAL.search(block):
        out.append(("W16", "AVISO", "Acción límite («" + m.group(0)[:50] + "…») sin anclas verticales: da en % del alto (rejilla) dónde quedan aro, cabeza, mano y pies en el pico y el cuelgue, y cuántos cuerpos sube del suelo (R130)"))
    if not re.search(r"\b(?:grips?|grabs?|hangs? from|hanging from|holds? (?:on to )?the (?:rim|bar|ledge|branch))\b", block, re.I):
        out.append(("W16", "AVISO", "Acción límite sin verbo de contacto: ¿la mano AGARRA/se CUELGA o solo roza? escribe «her hand grips the rim and her body hangs from it, feet off the floor» si el original lo hace (R130)"))
    return out


def riesgo(block):
    """W13: palabras de riesgo (R124). Aviso, no error: pueden ser correctas si respaldan algo visto; se decide con la ficha."""
    out, vistos = [], set()
    for rx, msg in RIESGO:
        for m in re.finditer(rx, block, re.I):
            clave = (rx, m.group(0).lower())
            if clave in vistos:
                continue
            vistos.add(clave)
            ctx = block[max(0, m.start() - 25):m.end() + 35].replace("\n", " ")
            out.append(("W13", "AVISO", f"Palabra de riesgo «{m.group(0)}» (línea {_ln(block, m.start())}: …{ctx}…): {msg} (R124)"))
    cam = _seccion(block, "Camera")
    if cam and not re.search(r"\b(?:waist|chest|eye|shoulder|hip|knee|floor|ground|ceiling|tripod|mounted|propped|resting|held|handheld|pressed|against|"
                             r"corner|edge|inside|on top of)\b", cam, re.I):
        out.append(("W13", "AVISO", "Camera sin posición física (altura y a qué mueble/persona está pegada): copia A1 de la ficha de escena (R124)"))
    return out


def efectos(block, ev=None):
    """W15 (R126): audio y movimiento sin «efectos de película». Demasiados sonidos de impacto con tiempo invitan al foley; los
    negativos nombrados («no whooshes») pueden cebarlos; el ritmo rápido/«brisk» invita a rampas de velocidad."""
    out = []
    aud = _seccion(block, "Audio")
    if aud:
        marcados = re.findall(r"\bat about \d+(?:\.\d+)?s\b", aud)
        impactos = re.findall(r"\b(?:thump\w*|tap\w*|pats?|slap\w*|clink\w*|thud\w*|crack\w*|click\w*|snap\w*|bang\w*|slam\w*)\b", aud, re.I)
        if len(marcados) >= 4 and len(impactos) >= 3:
            out.append(("W15", "AVISO", f"Audio con {len(marcados)} sonidos puntuales con tiempo ({len(impactos)} de impacto): el modelo los dramatiza con efectos; deja solo los que el "
                                        "original oye con claridad (audio-mejorado.md) y el resto como ambiente continuo (R126)"))
        if re.search(r"\b(?:whoosh\w*|swoosh\w*|cartoon|comic sound)\b", aud, re.I):
            out.append(("W15", "AVISO", "Audio nombra «whoosh/cartoon» aunque sea en negativo: puede cebarlos; usa la fórmula positiva de R126 "
                                        "(«raw, unprocessed phone-microphone sound… no added sound design»)"))
        if not re.search(r"unprocessed|unedited|raw", aud, re.I):
            out.append(("W15", "AVISO", "Audio sin la fórmula de sonido natural de R126 («raw, unprocessed phone-microphone sound, only the real sounds of the scene at natural volume, with no added sound design. No music.»)"))
    # ¿el original tiene cortes? (scenes.txt: «ninguno» = toma continua). Con cortes, «one continuous take» sería falso (R126).
    cortes = False
    if ev:
        try:
            sc = open(os.path.join(ev, "scenes.txt"), encoding="utf-8").read()
            cortes = bool(sc.strip()) and "ninguno" not in sc.lower()
        except OSError:
            pass
    continua = re.search(r"\bone continuous\b|\bsingle continuous\b|\bcontinuous, unedited\b", block, re.I)
    natural = re.search(r"\bunedited\b[^.\n]{0,60}\bnatural speed\b", block, re.I)
    if cortes:
        if continua:
            out.append(("W15", "AVISO", "El original TIENE cortes (scenes.txt) y el prompt dice «one continuous take»: contradice los cortes; usa la variante con cortes de R126"))
        if not natural:
            out.append(("W15", "AVISO", "Sin la frase de velocidad natural con cortes de R126 («Unedited real-time phone footage at natural speed, with the cuts exactly where the timeline places them and no other transitions, speed ramps or effects.»)"))
    elif not continua:
        out.append(("W15", "AVISO", "Sin la frase de toma continua en tiempo real («One continuous, unedited real-time phone take at natural speed…»): evita rampas de velocidad y efectos de película (R126)"))
    return out


def ficha(ev):
    """W14: ficha de escena (R124) obligatoria desde el lote 17; si existe, debe estar completa."""
    pid = os.path.basename(os.path.normpath(ev))
    p = os.path.join(ev, "ficha-escena.md")
    m = re.search(r"lote(\d+)", pid)
    if not os.path.exists(p):
        if m and int(m.group(1)) >= 17:
            return [("W14", "AVISO", f"Sin ficha de escena (R124): py tools/ficha.py plantilla {pid}, rellénala con medidas y redacta el prompt desde ella")]
        return []
    import ficha as FI
    return [("W14", "AVISO", f"Ficha de escena: {x} (R124)") for x in FI.validar(pid)]


def extra(block, md, ev, wins, D):
    res = []
    res += riesgo(block)
    res += accion_limite(block)
    res += efectos(block, ev)
    res += ficha(ev)
    res += reglas_literales(block, md)
    res += jerga(block, ev)
    res += contradicciones(block, wins)
    res += negaciones(block, wins)
    res += audio(block, ev)
    res += notas_ev(md, block, wins, ev)
    res += pronombres(block, wins)
    res += entorno(block, ev)
    return res


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    import lint_prompt as LP
    pid = sys.argv[1]
    md = open(os.path.join(ROOT, "prompts", f"{pid}.md"), encoding="utf-8").read()
    block = LP.extract_block(md)
    wins = []
    for i, l in enumerate(block.splitlines()):
        mw = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", l)
        if mw:
            wins.append((float(mw[1]), float(mw[2]), mw[3], i))
    for c, l, m in extra(block, md, os.path.join(ROOT, "evidencia", pid), wins, 7):
        print(f"{c} · {l} · {m}")
