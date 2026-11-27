#!/usr/bin/env python3
"""DETERMINISTIC validator for recreation prompts (it does not replace the visual audit).

Usage:  python3 tools/lint_prompt.py <id> [--prompt path.md] [--json]
Reads  prompts/<id>.md  (the block between ``` in the "## Prompt" section, plus the rest of the file),
       evidencia/<id>/meta.json, transcript.txt and, if present, these support files:
       forbid.txt              regexes (one per line) that must NOT appear anywhere in the .md (leftovers after a change)
       adaptaciones.txt        "original => adapted" (dialogue adapted per R14, e.g. fucking => seriously)
       palabras-permitidas.txt filter words the user orders to keep (E8 becomes a warning)
       citas-permitidas.txt    quoted texts that are allowed and are not dialogue (e.g. a slide title)
       ignorar-transcripcion.txt transcript phrases that are Whisper hallucinations (one per line; transcript.txt is not modified)
Exits with code 1 if there are ERRORS. It only checks what rules can verify; it does NOT judge visual fidelity.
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
# Variant with a hard cut ordered by the user: "no change of location" instead of "no scene change"
AVOID_CORTE = AVOID.replace("no scene change", "no change of location")
AVOID_CORTE_ALT = AVOID_CORTE.replace("no readable text", "no other readable text")
# Variant without the scene-change ban: the user wants the video to change location, so "no scene change" is removed
AVOID_SINCAMBIO = AVOID.replace("no scene change, ", "")
AVOID_SINCAMBIO_ALT = AVOID_SINCAMBIO.replace("no readable text", "no other readable text")
# Variant with brands ordered by the user: "no other brand logos" (the original's visible brand/logo is kept)
AVOID_MARCA = AVOID.replace("no brand logos", "no other brand logos")
AVOID_MARCA_ALT = AVOID_MARCA.replace("no readable text", "no other readable text")
# Variant brand + hard cut: "no other brand logos" and "no change of location"
AVOID_MARCA_CORTE = AVOID_MARCA.replace("no scene change", "no change of location")
AVOID_MARCA_CORTE_ALT = AVOID_MARCA_CORTE.replace("no readable text", "no other readable text")
# Variant with on-screen text ordered by the user: "no text overlay, no subtitles" is removed and "no other readable text" remains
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
        return [("E0", "ERROR", f"{pp} does not exist")]
    block = extract_block(md)
    ev = os.path.join(root, "evidencia", pid)
    meta = json.loads(load(os.path.join(ev, "meta.json"), "{}") or "{}")
    dur_src = float(meta.get("duration_s", 0) or 0)

    # --- structure (R7, R24)
    pos, last = [], -1
    for mk in MARKERS:
        i = block.find(mk, last + 1)
        if i < 0:
            add("E1", "ERROR", f"Section «{mk}» is missing or out of order (R7)")
        else:
            last = i
    if STYLE not in block:
        add("E1", "ERROR", f"The style line «{STYLE}» is missing (R24)")
    final = [l for l in block.strip().splitlines() if l.strip()][-1].strip()
    if final not in (AVOID, AVOID_ALT, AVOID_CORTE, AVOID_CORTE_ALT, AVOID_MARCA, AVOID_MARCA_ALT, AVOID_SINCAMBIO, AVOID_SINCAMBIO_ALT, AVOID_MARCA_CORTE, AVOID_MARCA_CORTE_ALT, AVOID_TEXTO):
        add("E1", "ERROR", "The last line is not the standard «Avoid:» line (R24)")
    elif final in (AVOID_CORTE, AVOID_CORTE_ALT):
        add("E1", "AVISO", "Avoid uses «no change of location» instead of «no scene change» (hard cut ordered by the user)")
    elif final in (AVOID_SINCAMBIO, AVOID_SINCAMBIO_ALT):
        add("E1", "AVISO", "Avoid without «no scene change» (the user asks for a change of location)")
    elif final == AVOID_TEXTO:
        add("E1", "AVISO", "Avoid without «no text overlay, no subtitles» (the user wants on-screen text generated in this video)")
    elif final == AVOID_ALT:
        add("E1", "AVISO", "Avoid with «no other readable text» (user exception to R14)")
    elif final in (AVOID_MARCA_CORTE, AVOID_MARCA_CORTE_ALT):
        add("E1", "AVISO", "Avoid with «no other brand logos» and «no change of location» (brands and hard cuts ordered by the user)")
    elif final in (AVOID_MARCA, AVOID_MARCA_ALT):
        add("E1", "AVISO", "Avoid with «no other brand logos» (brands ordered by the user)")

    # --- duration (R5)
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
        add("E2", "ERROR", "It does not say «N seconds long» (R5)")
    else:
        if declared > tope:
            add("E2", "ERROR", f"Declared duration {declared:g} s > {tope} s (R5)")
        redondeo_arriba = dur_src and declared == tope and int(dur_src) + 1 == tope  # duracion-autorizada.txt = duration rounded up, by the user's express order
        if expected and abs(declared - expected) > 0.01 and not redondeo_arriba:
            add("E2", "ERROR", f"Declared duration {declared:g} s; the original lasts {dur_src:.2f} s ({expected} s expected) (R5)")
    D = declared or expected or 7

    # --- time references beyond the duration
    for mt in re.finditer(r"\b(\d+(?:\.\d+)?)s\b", block):
        if re.search(r"(their |mid-|late |early |his |her |in the )$", block[max(0, mt.start() - 8):mt.start()], re.I):
            continue  # age decades ("in their 20s", "mid-20s")
        if float(mt[1]) > D + 0.05:
            ln = block[:mt.start()].count("\n") + 1
            add("E3", "ERROR", f"Time «{mt[0]}» (block line {ln}) exceeds the duration of {D:g} s")

    # --- timeline windows
    wins = []
    for i, l in enumerate(block.splitlines()):
        mw = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", l)
        if mw:
            wins.append((float(mw[1]), float(mw[2]), mw[3], i))
    if not wins:
        add("E4", "ERROR", "No «a-bs:» windows found in the Timeline")
    else:
        if abs(wins[0][0]) > 0.01:
            add("E4", "ERROR", f"The Timeline starts at {wins[0][0]:g} s, not at 0.0")
        if abs(wins[-1][1] - D) > 0.05:
            add("E4", "ERROR", f"The Timeline ends at {wins[-1][1]:g} s; the duration is {D:g} s")
        for a, b in zip(wins, wins[1:]):
            if b[0] < a[0]:
                add("E4", "ERROR", f"Windows out of order: {a[0]:g}-{a[1]:g} and {b[0]:g}-{b[1]:g}")
            elif b[0] - a[1] > 0.05:
                add("E4", "AVISO", f"Uncovered gap between {a[1]:g} s and {b[0]:g} s")
            elif a[1] - b[0] > 0.25:
                add("E4", "AVISO", f"Overlapping windows {a[0]:g}-{a[1]:g} / {b[0]:g}-{b[1]:g} ({a[1]-b[0]:.2f} s)")
        for a in wins:
            if a[1] <= a[0]:
                add("E4", "ERROR", f"Inverted window {a[0]:g}-{a[1]:g}")

    # --- dialogue vs transcript
    sents = sentences(load(os.path.join(ev, "transcript.txt")))
    # Whisper hallucinations declared by the generator (ignorar-transcripcion.txt: one phrase per line; the evidence is NOT touched)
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
                add("E5", "ERROR", f"Audio phrase not handled in the Timeline: «{text}» ({ss:.2f}-{se:.2f} s)")
                continue
            if not any(q[0] - 0.35 <= ss <= q[1] + 0.35 for q in hit):
                w = ", ".join(f"{q[0]:g}-{q[1]:g}" for q in hit)
                add("E5", "ERROR", f"The phrase «{text}» starts at {ss:.2f} s but is in window(s) {w} s")
        for (s, e, q) in wquotes:
            nq = norm(q)
            if nq in allowed:
                continue
            if not any(adapted(t[2]) in nq or nq in adapted(t[2]) or
                       difflib.SequenceMatcher(None, adapted(t[2]), nq).ratio() >= 0.75 for t in sents):
                add("E5", "ERROR", f"Quote at {s:g}-{e:g} s that is not in the transcript (invented dialogue?): «{q}»")
    else:
        for (s, e, q) in wquotes:
            if norm(q) not in allowed:
                add("E5", "AVISO", f"There is quoted text at {s:g}-{e:g} s but the transcript has no dialogue: «{q}»")

    # --- literal rules
    paras = [p for p in re.split(r"\n\s*\n", block)]
    mp = [p for p in paras if FORMULA and FORMULA[:24] in p]
    suave = load(os.path.join(ev, "formula-suave.txt"), "").strip()  # per-video body sentence chosen by the user (replaces model.json body_formula for this video; must be non-sexual, R148)
    if suave:
        mp = [p for p in paras if suave in p]
        add("E6", "AVISO", "R9: this video uses the body sentence the user chose for it (formula-suave.txt)")
        if suave not in block:
            add("E6", "ERROR", "The body sentence declared in formula-suave.txt is missing")
    elif FORMULA and FORMULA not in block:
        add("E6", "ERROR", "The literal body formula is missing (R9)")
    if FORMULA and not mp:
        add("E6", "ERROR", "There is no model paragraph with the formula (R8/R9)")
    elif mp:
        age = re.search(r"about (\d+)", mp[0])
        if EDAD and (not age or age[1] != EDAD):
            add("E6", "ERROR", f"Model age: «{age[0] if age else 'not given'}»; it must be «about {EDAD}» (R8)")
    if NAILS and NAILS not in block:
        add("E6", "ERROR", f"«{NAILS}» is missing (R8)")
    if re.search(r"tattoo|tatuaj", md, re.I):
        add("E7", "ERROR", "«tattoo/tatuaje» is mentioned (R12: never mention tattoos)")
    audio = [p for p in paras if p.strip().startswith("Audio:")]
    musica_ok = os.path.exists(os.path.join(ev, "musica-permitida.txt"))  # R146: the user orders music (no lyrics) in the video
    if musica_ok:
        add("E7", "AVISO", "Music ordered by the user (musica-permitida.txt, R146): no lyrics and no copyrighted song")
    else:
        if not audio or "No music" not in audio[0]:
            add("E7", "ERROR", "The Audio section does not say «No music» (R13)")
        for mt in re.finditer(r"\bmusic\b", block, re.I):
            ctx = block[max(0, mt.start() - 4):mt.end()]
            if not re.search(r"no music", ctx, re.I):
                add("E7", "AVISO", f"«music» outside «No music» (block line {block[:mt.start()].count(chr(10))+1})")
    permitidas = [x.lower() for x in lines_of(os.path.join(ev, "palabras-permitidas.txt"))]  # words the user orders to keep (warned, not rejected)
    for rx in BAD_WORDS:
        for mt in re.finditer(rx, block, re.I):
            if mt[0].lower() in permitidas:
                add("E8", "AVISO", f"Word «{mt[0]}» allowed by user order (palabras-permitidas.txt); if Higgsfield flags it, change it")
                continue
            add("E8", "ERROR", f"Filter/brand/explicit word «{mt[0]}» (R14/R15) on block line {block[:mt.start()].count(chr(10))+1}")
    for rx in BRANDS:
        for mt in re.finditer(rx, block, re.I):
            add("E8", "AVISO", f"Possible brand «{mt[0]}» (R14), review")
    for mt in re.finditer(r"mouth (?:wide )?(?:wide )?open(?:ed)? wide|wide[- ]open mouth|mouth wide open|mouth agape|bursts? (?:out )?(?:into|laughing)|"
                          r"laughs? hard|laughing hard|hard laugh\w*|open laughter|howl\w*|cackl\w*|hysteric\w*|uncontrollabl\w*|doubles? over|"
                          r"head thrown back|tears? of laughter|laughs? (?:openly )?with (?:her|his) mouth wide", block, re.I):
        add("W2", "AVISO", f"Possibly exaggerated laugh «{mt[0]}» (R38): tone it down (mouth slightly open, teeth, cheeks up, eyes narrowed; intensity ≤3/4) on block line {block[:mt.start()].count(chr(10))+1}")

    for mt in re.finditer(r"young woman of about \d+\b[^.:;]{0,40}\b(?:blonde|brunette|black|dark|brown|red|ginger|auburn|platinum)\b[^.;:]{0,15}\bhair", block, re.I):
        add("E13", "ERROR", f"The model's hair color is described «{mt[0]}» (R8): identity (face, hair) comes from the reference images; remove it")
    for mt in re.finditer(r"shallow depth of field|\bbokeh\b|\bcinematic\b(?! zoom)|golden[- ]hour|film grain|anamorphic|bright warm[^.,;]*light|warm golden", block, re.I):
        add("W3", "AVISO", f"Cinema cue «{mt[0]}» (R43): the video must look like spontaneous handheld phone footage; remove it or use «ordinary …» light and «slightly out of focus»")
    for mt in re.finditer(r"\(([^()]{25,})\)", block):
        t = mt[1]
        if re.search(r"\b(?:the original|original video|the user|user's|instruction|this prompt|the prompt|reference video|note:)", t, re.I) \
                or len(re.findall(r"\b(?:no|not|never|without)\b", t, re.I)) >= 2:
            add("W5", "AVISO", f"Parenthesis that looks like a note to the reader, not scene (R81): «({t[:80]}…)»; describe it as scene or remove it")
    # --- E2: do not describe the person filming; R10: skirt/shorts length
    for mt in re.finditer(r"(held by|someone (?:standing|holding|filming)|a (?:friend|bystander|spectator|passer-?by|person) (?:who )?(?:is )?(?:holding|filming)|filmed (?:on a phone )?by)\b", block.split("Reference images:")[0], re.I):
        add("E10", "ERROR", f"E2: the person filming is described («{mt[0]}»): use «filmed handheld from a position/seat»")
    for mt in re.finditer(r"\b(?:skirt|shorts|dress)\b[^.;]{0,80}?\bends?\b[^.;]{0,25}?\b(?:mid-?thigh|upper thigh|high on the thigh|at the thigh|micro)", block, re.I):
        if os.path.exists(os.path.join(ev, "vestuario-original.txt")):  # user exception to R10 for this video (R42)
            add("E10", "AVISO", f"R10: short skirt allowed by user exception (vestuario-original.txt): «{mt[0][:70]}»")
        else:
            add("E10", "ERROR", f"R10: skirt/shorts/dress too short («{mt[0][:70]}»): it must reach at least just above the knee")

    # --- visual evidence: categorical depth claims (toward/away from the camera) and known error patterns
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import registro as RG
        import errores as ER
    except Exception as ex:  # noqa: BLE001
        RG = ER = None
        add("E11", "AVISO", f"Could not load registro/errores ({ex}); visual evidence check skipped")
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
                add("E12", "ERROR", f"registro-visual.json contradicts its own measurement: {x}")
        for af in RG.afirmaciones_profundidad(block):
            ok, motivo = RG.soporte(af, reg, med)
            if not ok:
                lvl = "AVISO" if legacy else "ERROR"
                extra = (" (prompt predates the visual register: warning only)" if legacy else
                         " Provide the register with measurement (tools/trayectoria.py) or use neutral wording: describe the displacement in the "
                         "frame and the orientation without stating the direction relative to the camera.")
                add("E11", lvl, f"Categorical depth claim «{af['cita']}» (block line {af['linea']}) without support: {motivo}.{extra}")
        # R51/R102: exaggerated-expression words = ERROR
        ok51 = set(x.lower() for x in lines_of(os.path.join(ev, "r51-permitido.txt")))
        for mt in re.finditer(r"\b(wide-eyed|eyes? (?:wide|widen\w*)|grins?|grinning|laughs|laughing|bursts?|mouth wide open|cheeks? (?:lifted|raised)|jaw drop(?:ped|s))\b", block, re.I):
            if mt[0].lower() not in ok51:
                add("E14", "ERROR", f"R51: «{mt[0]}» exaggerates the expression (the model amplifies): go one level lower («eyebrows raised», «a big amused smile», «a short, light laugh»); if the user ordered it, put it in r51-permitido.txt")
        for e, frag in ER.coincidencias(block, os.path.join(root, "metricas", "errores-interpretacion.jsonl")):
            add("W1", "AVISO", f"Known error pattern «{frag}»: {ER.resumen(e)}")

    # --- word leftovers after a change (forbid.txt)
    for rx in lines_of(os.path.join(ev, "forbid.txt")):
        for mt in re.finditer(rx, md, re.I):
            add("E9", "ERROR", f"Forbidden leftover «{mt[0]}» (forbid.txt) on file line {md[:mt.start()].count(chr(10))+1}")
    w4 = aviso_ventanas(ev)
    if w4:
        add("W4", "AVISO", w4)
    # --- extra warnings (R96): jargon, contradictions, unsupported audio, outdated notes, pronouns, environment
    try:
        import lint_extra
        res += lint_extra.extra(block, md, ev, wins, D)
    except Exception as ex:  # noqa: BLE001
        add("W6", "AVISO", f"Could not compute the extra warnings ({ex})")
    return res


def aviso_ventanas(ev):
    """W4 (R79): None if the per-window register (tools/inicio.py --todo) is complete; otherwise the warning text."""
    pid = os.path.basename(ev)
    ruta = os.path.join(ev, "verif", "ventanas.md")
    if not os.path.exists(ruta):
        return (f"No per-window register (R79): run `python3 tools/inicio.py {pid} --todo`, read the sheets and "
                f"fill in evidencia/{pid}/verif/ventanas.md before writing the prompt")
    pend = re.findall(r"## ([\d.]+-[\d.]+) s\n- Estado: PENDIENTE", open(ruta, encoding="utf-8").read())
    if pend:
        return "Unread windows in verif/ventanas.md (R79): " + ", ".join(pend)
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
        print(f"\nLINT {a.id}: {len(errs)} errors, {len(res)-len(errs)} warnings")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
