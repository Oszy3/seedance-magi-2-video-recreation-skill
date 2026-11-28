#!/usr/bin/env python3
"""Extra lint warnings (R96): things the auditor kept finding again and again that code can check.

All are WARNINGS (they do not block): W6 jargon and contradictions, W7 unsupported audio, W8 outdated notes,
W9 ambiguous pronouns, W10 environment (R70). They are called by lint_prompt.lint() with the prompt block, the full .md
and the evidence folder; they can also be tried on their own: python3 tools/lint_extra.py <id>.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# YAMNet labels that back each family of named-source sound in the Audio section.
FUENTES = [
    (r"\b(?:crowd|audience|spectators?|fans?|cheer\w*|applaus\w*|clap\w*|roar\w*)\b",
     r"applause|cheering|crowd|clapping|hubbub|chatter|whoop", "crowd/applause/cheering"),
    (r"\b(?:laugh\w*|giggl\w*|chuckl\w*|snicker\w*)\b", r"laugh|giggle|chuckle|snicker", "laughter"),
    (r"\b(?:shout\w*|yell\w*|scream\w*|cry|cries|crying)\b", r"shout|yell|scream|bellow|whoop", "shouting"),
    (r"\b(?:other|nearby|neighbou?ring|far-off|distant|off-camera|off-screen)\s+(?:players?|people|voices?|shots?|golfers?|"
     r"skaters?|runners?|kids|children|friends?|cars?|traffic|dogs?|birds?)\b",
     r"speech|conversation|crowd|bird|dog|vehicle|traffic|car", "other people/animals/vehicles off-scene"),
    (r"\b(?:traffic|sirens?|dogs? bark\w*|birds?|chirp\w*|helicopter|thunder)\b",
     r"traffic|vehicle|car|siren|dog|bark|bird|chirp|helicopter|thunder|rain|wind", "ambient source"),
]
ROTACION = re.compile(r"\b(?:spinning|spins?|twirl\w*|whirr\w*|rotating|revolving)\b", re.I)

# Jargon or phrasings the video engine may read differently from what was meant: (regex, suggestion)
JERGA_BASE = [
    (r"\b(?:back|rear|trailing) (?:foot|leg)\b", "«the foot lower in the frame / nearer the camera» (or the one on that side of the frame)"),
    (r"\b(?:front|leading|lead) (?:foot|leg)\b", "«the foot higher in the frame / farther from the camera»"),
    (r"\b(?:far|near) (?:hand|arm|foot|leg|shoulder|side)\b", "the side of the frame («the hand on the right side of the frame»)"),
    (r"\b(?:strong|weak|off|dominant|lead) (?:hand|arm|side)\b", "the specific hand (left/right of the person or of the frame)"),
    (r"\bface[- ]to[- ]face\b", "«facing each other at arm's length» (E45: it reads as a kiss)"),
    (r"\b(?:a few|a couple of|several|some) (?:small |short |quick )?steps\b", "an exact number of steps and the displacement as a % of the width"),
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
    """Text of a «Name: …» section up to the next blank line."""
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
            out.append(("W6", "AVISO", f"Ambiguous jargon/phrasing «{mt[0]}» (block line {_ln(block, mt.start())}): use {sug}"))
    return out


def contradicciones(block, wins):
    """Profile vs gaze toward the background; «stays in place» vs steps; the same section with two opposite sides."""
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
            out.append(("W6", "AVISO", f"Possible contradiction in {nombre}: «in profile» and a gaze toward the background («{gaze_rx.search(t)[0]}») in the same "
                                       "text; the model has to choose between a profile face and a face toward the background"))
        if re.search(r"\b(?:almost )?on the same spot\b|\bstays? in place\b", t, re.I) and \
                re.search(r"\b(?:a few|several|two|three|\d+) (?:small |short |quick )?steps\b", t, re.I):
            out.append(("W6", "AVISO", f"Possible contradiction in {nombre}: «on the same spot» together with several steps"))
    return out


NEG_OK = re.compile(r"no skin|no rings|no logo|no brand|no readable|no music|no cuts?|no scene change|not frozen|not muscular|"
                    r"not exaggerated|nothing exaggerated|never loud|no text|no visible|no sound|no other|never (?:opening|exaggerated|"
                    r"look\w* (?:into|at) the (?:lens|camera)|into the (?:lens|camera))|not cartoonish|without a sound", re.I)


def negaciones(block, wins):
    """R54/R16: a negation in the Timeline/Order/Gaze names exactly what is not wanted («she does not look at the camera»)."""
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
            out.append(("W11", "AVISO", f"Negation in {nombre}: «{frag[:60]}» (R54/R16: it names what is not wanted; describe it positively)"))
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
    resumen = ", ".join(sorted({x.strip() for x in re.findall(r"([a-z][a-z ,&'-]*?)\s+\d\.\d\d", etiquetas)})) or "no clear labels"
    permitido = " ".join(_lineas(os.path.join(ev, "audio-permitido.txt"))).lower()  # sounds ordered by the user (e.g. laughter)
    transcript = ""
    try:
        transcript = open(os.path.join(ev, "transcript.txt"), encoding="utf-8").read().lower()
    except OSError:
        pass
    for rx, rx_lab, nombre in FUENTES:
        for mt in re.finditer(rx, s, re.I):
            ctx = s[max(0, mt.start() - 25):mt.start()].lower()
            if re.search(r"\bno\s+$|\bnor\s+$|\bwithout\s+$|\bnever\s+$|\bsilent\b", ctx) or mt[0].lower() in permitido:
                continue  # «no crowd» etc. invents nothing; audio-permitido.txt: the user asked for it
            if not am:
                out.append(("W7", "AVISO", f"Audio names {nombre} («{mt[0]}») and there is no medidas/audio-mejorado.md to check it against (run preparar.py)"))
            elif not re.search(rx_lab, etiquetas):
                out.append(("W7", "AVISO", f"Audio names {nombre} («{mt[0]}») that the track does not support (YAMNet: {resumen}): "
                                           "if invented, remove it (R83: scene sounds only); if the user asked for it, note it in audio-permitido.txt"))
    for mt in ROTACION.finditer(s):
        if mt[0].lower() in permitido:
            continue
        out.append(("W7", "AVISO", f"Audio with a spinning verb «{mt[0]}»: check that the object really spins (if it only rises and falls, use «rising», «tipping over»)"))
    return out


def notas_ev(md, block, wins, ev):
    out = []
    # (a) "Versión N" header vs the versions saved by snapshot
    mv = re.search(r"^Versi[oó]n (\d+)", md, re.M)
    vdir = os.path.join(ev, "versiones")
    if mv and os.path.isdir(vdir):
        vs = [int(m[1]) for f in os.listdir(vdir) if (m := re.match(r"v(\d+)\.sha$", f))]
        if vs and int(mv[1]) < max(vs):
            out.append(("W8", "AVISO", f"The header says «Versión {mv[1]}» but the last snapshot is v{max(vs)}: update the notes"))
    resto = md.replace(block, "")
    nblock = re.sub(r"\s+", " ", block.lower())
    # (b) English quotes in «Decisiones del generador» (inside «» or quotes) that no longer exist in the block
    deci = re.search(r"## Decisiones del generador.*?(?=\n## )", resto, re.S)
    if deci:
        for q in re.findall(r"[«\"]([A-Za-z][^«»\"\n]{18,})[»\"]", deci[0]):
            if "…" in q or "..." in q:
                continue
            if not re.search(r"\b(?:the|her|his|she|he|a|an|and|with|at|of|in|on)\b", q, re.I):
                continue
            if re.sub(r"\s+", " ", q.lower().strip(" .,;")) not in nblock and \
                    re.sub(r"\s+", " ", q.lower().strip(" .,;")).rsplit(" ", 1)[0] not in nblock:
                out.append(("W8", "AVISO", f"The notes quote «{q[:70]}» and it is no longer in the prompt block (corrected without updating the note?)"))
    # (c) times in the risk table's plan B entries that match no time in the block
    tiempos = [float(x) for x in re.findall(r"\b(\d+(?:\.\d+)?)s\b", block)]
    tabla = re.search(r"\| Riesgo \|.*?(?=\n\n|\Z)", resto, re.S)
    if tabla and tiempos:
        for fila in tabla[0].splitlines()[2:]:
            celdas = [c.strip() for c in fila.strip("|").split("|")]
            if len(celdas) < 2:
                continue
            for t in re.findall(r"\b(\d+(?:\.\d+)?)s\b", celdas[1]):
                if min(abs(float(t) - x) for x in tiempos) > 0.3:
                    out.append(("W8", "AVISO", f"Risk table: plan B uses «{t}s» and the prompt has no nearby time (row «{celdas[0][:45]}…»)"))
    return out


def _es_mujer(rol, texto):
    """Gender by the first cue in the paragraph (the one closest to the start), not by any later «her»."""
    cand = []
    for rx, val in ((r"\b(?:woman|girl|lady|female|nurse|waitress|mother|grandmother|she|her)\b", True),
                    (r"\b(?:man|boy|male|guy|gentleman|father|he|his|him)\b", False)):
        m = re.search(rx, rol + ". " + texto[:160], re.I)
        if m:
            cand.append((m.start(), val))
    return min(cand)[1] if cand else False


def _personajes(block):
    """«Role: description» paragraphs between Reference images and Critical blocking; returns (role, text, is_woman)."""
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
            out.append(("W9", "AVISO", f"{nombre}: {pron} «she/her» with {len(mujeres)} women defined ({', '.join(roles)}) and "
                                       f"{'none' if not presentes else 'several'} named by role in the text: name who each one refers to every time"))
    return out


def entorno(block, ev):
    """R70: each object in evidencia/<id>/entorno.txt («object => English word») must appear in Setting or be in omisiones.txt."""
    ruta = os.path.join(ev, "entorno.txt")
    if not os.path.exists(ruta):
        return [("W10", "AVISO", "No environment inventory (R70): create evidencia/<id>/entorno.txt with one object per line "
                                 "(«object => English keyword») for each zone of the frame; the lint checks they are in Setting")]
    setting = (_seccion(block, "Setting") + " " + _seccion(block, "Camera")).lower()
    om = " ".join(l.lower() for l in _lineas(os.path.join(ev, "omisiones.txt")))
    out = []
    for l in _lineas(ruta):
        obj, _, kw = l.partition("=>")
        kw = (kw or obj).strip().lower()
        if kw not in setting and obj.strip().lower() not in om:
            out.append(("W10", "AVISO", f"Environment object «{obj.strip()}» (entorno.txt) does not appear in Setting («{kw}»): "
                                        "add it or declare its omission in omisiones.txt with the reason (R70)"))
    return out


def reglas_literales(block, md):
    """User rules the generator skipped and the auditor found: R85 (hair length) and R33/R35 (CapCut without text or music)."""
    out = []
    for mt in re.finditer(r"\b(?:long|short|shoulder-length|waist-length|cropped)\s+(?:(?:blonde|dark|brown|black|wavy|straight|curly|loose|silky)\s+)?(?:hair|ponytail|braids?)\b", block, re.I):
        out.append(("W12", "AVISO", f"R85: «{mt[0]}» mentions hair length (block line {_ln(block, mt.start())}); say only how it is worn "
                                    "(loose, pulled back, braids…) so the model uses the references"))
    resto = md.replace(block, "")
    for mt in re.finditer(r"\*\*CapCut:\*\*[^\n]*", resto):
        if re.search(r"m[uú]sica a elecci[oó]n|texto del recuadro|poner(?:lo)? en capcut|capcut lo pone|a[nñ]ade(?:r)? (?:el )?texto", mt[0], re.I):
            out.append(("W12", "AVISO", f"R33/R35: the CapCut note proposes text or music («{mt[0][:70]}…»); it must say «nada que añadir» (nothing to add) unless the user asked"))
    return out


# Words the video engine exaggerates or reads differently (R124: «shoves» = throw, «a few» = duplicate, «from beside» = another kitchen).
RIESGO = [
    (r"\b(?:shov\w+|hurl\w*|fling\w*|flings|slam\w*|smash\w*|yank\w*|rip\w*|knock\w*)\b",
     "force/intent verb: the model exaggerates it; describe what is SEEN (brush, fall, gentle push) and whether it is accidental or deliberate"),
    (r"\b(?:a few|a couple of|several|some|many|numerous|various|multiple|a bunch of)\b(?! steps)",
     "vague quantity: it can duplicate objects; give the exact number («one», «two») and mark unique things as «the only …»"),
    (r"\b(?:large|huge|big|giant|small)\b",
     "size without reference: anchor it to something in the frame («as tall as the table», «the size of her hand»)"),
    (r"\bfrom (?:beside|the side|a side|one side|the side of)\b|\b(?:on|to) the side of\b|\bover there\b",
     "ambiguous camera/object position: anchor it to a specific piece of furniture and say which side of the frame it is on"),
    (r"\b(?:small|tiny|little) (?:figure|person|man|woman|human)\b|\bsmall in the (?:background|distance)\b",
     "distant person described as «small»: the model draws them as a dwarf or a child; write «an adult man/woman of normal height who looks small only because he/she is far away» (R127)"),
    (r"\b(?:brisk\w*|springy|bouncy|energetic|lively)\b",
     "pace: in everyday scenes ask for «natural, real-life pace» (R123a); speed is fine only in sports"),
]


ACCION_LIMITE = re.compile(r"\b(?:dunk\w*|hangs?|hanging|hung|grips?|gripping|grabs?|grabbing|swings? from)\b[^.;]{0,80}\b(?:rim|hoop|bar|ledge|branch)\b|"
                           r"\b(?:rim|hoop|bar|ledge|branch)\b[^.;]{0,80}\b(?:dunk\w*|hangs?|hanging|grips?|grabs?)\b|pushes the (?:orange |basket)?ball down through the rim", re.I)
ANCLA_VERTICAL = re.compile(r"\b(?:hands?|fingers?|head|feet|rim|hoop)\b[^.;]{0,60}\d+\s*(?:-\s*\d+\s*)?%\s*down", re.I)


def accion_limite(block):
    """W16 (R130): jump/grip/hanging without vertical anchors or a contact verb: the model leaves the person low or the hoop high."""
    out = []
    m = ACCION_LIMITE.search(block)
    if not m:
        return out
    if not ANCLA_VERTICAL.search(block):
        out.append(("W16", "AVISO", "Limit action («" + m.group(0)[:50] + "…») without vertical anchors: give, as a % of the height (grid), where the hoop, head, hand and feet are at the peak and the hang, and how many body-lengths it rises from the floor (R130)"))
    if not re.search(r"\b(?:grips?|grabs?|hangs? from|hanging from|holds? (?:on to )?the (?:rim|bar|ledge|branch))\b", block, re.I):
        out.append(("W16", "AVISO", "Limit action without a contact verb: does the hand GRIP/HANG or only brush? write «her hand grips the rim and her body hangs from it, feet off the floor» if the original does it (R130)"))
    return out


def riesgo(block):
    """W13: risk words (R124). Warning, not error: they can be right if they back something seen; decide with the scene sheet."""
    out, vistos = [], set()
    for rx, msg in RIESGO:
        for m in re.finditer(rx, block, re.I):
            clave = (rx, m.group(0).lower())
            if clave in vistos:
                continue
            vistos.add(clave)
            ctx = block[max(0, m.start() - 25):m.end() + 35].replace("\n", " ")
            out.append(("W13", "AVISO", f"Risk word «{m.group(0)}» (line {_ln(block, m.start())}: …{ctx}…): {msg} (R124)"))
    cam = _seccion(block, "Camera")
    if cam and not re.search(r"\b(?:waist|chest|eye|shoulder|hip|knee|floor|ground|ceiling|tripod|mounted|propped|resting|held|handheld|pressed|against|"
                             r"corner|edge|inside|on top of)\b", cam, re.I):
        out.append(("W13", "AVISO", "Camera without a physical position (height and which furniture/person it is attached to): copy A1 of the scene sheet (R124)"))
    return out


def efectos(block, ev=None):
    """W15 (R126): audio and motion without «movie effects». Too many timed impact sounds invite foley; named
    negatives («no whooshes») can prime them; fast/«brisk» pace invites speed ramps."""
    out = []
    aud = _seccion(block, "Audio")
    if aud:
        marcados = re.findall(r"\bat about \d+(?:\.\d+)?s\b", aud)
        impactos = re.findall(r"\b(?:thump\w*|tap\w*|pats?|slap\w*|clink\w*|thud\w*|crack\w*|click\w*|snap\w*|bang\w*|slam\w*)\b", aud, re.I)
        if len(marcados) >= 4 and len(impactos) >= 3:
            out.append(("W15", "AVISO", f"Audio with {len(marcados)} timed one-off sounds ({len(impactos)} impacts): the model dramatizes them with effects; keep only those the "
                                        "original clearly hears (audio-mejorado.md) and the rest as continuous ambience (R126)"))
        if re.search(r"\b(?:whoosh\w*|swoosh\w*|cartoon|comic sound)\b", aud, re.I):
            out.append(("W15", "AVISO", "Audio names «whoosh/cartoon» even as a negative: it can prime them; use the positive formula of R126 "
                                        "(«raw, unprocessed phone-microphone sound… no added sound design»)"))
        if not re.search(r"unprocessed|unedited|raw", aud, re.I):
            out.append(("W15", "AVISO", "Audio without the natural-sound formula of R126 («raw, unprocessed phone-microphone sound, only the real sounds of the scene at natural volume, with no added sound design. No music.»)"))
    # Does the original have cuts? (scenes.txt: «ninguno» = continuous take). With cuts, «one continuous take» would be false (R126).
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
            out.append(("W15", "AVISO", "The original HAS cuts (scenes.txt) and the prompt says «one continuous take»: it contradicts the cuts; use the R126 variant with cuts"))
        if not natural:
            out.append(("W15", "AVISO", "Missing the R126 natural-speed-with-cuts sentence («Unedited real-time phone footage at natural speed, with the cuts exactly where the timeline places them and no other transitions, speed ramps or effects.»)"))
    elif not continua:
        out.append(("W15", "AVISO", "Missing the continuous real-time take sentence («One continuous, unedited real-time phone take at natural speed…»): it avoids speed ramps and movie effects (R126)"))
    return out


def ficha(ev):
    """W14: scene sheet (R124), mandatory from batch 17 on; if it exists, it must be complete."""
    pid = os.path.basename(os.path.normpath(ev))
    p = os.path.join(ev, "ficha-escena.md")
    m = re.search(r"lote(\d+)", pid)
    if not os.path.exists(p):
        if m and int(m.group(1)) >= 17:
            return [("W14", "AVISO", f"No scene sheet (R124): py tools/ficha.py plantilla {pid}, fill it in with measurements and write the prompt from it")]
        return []
    import ficha as FI
    return [("W14", "AVISO", f"Scene sheet: {x} (R124)") for x in FI.validar(pid)]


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
