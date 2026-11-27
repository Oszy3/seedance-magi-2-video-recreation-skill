#!/usr/bin/env python3
"""Orchestration of the generate -> validate -> audit -> correct -> seal cycle (no AI; only reliable bookkeeping).

Subcommands (all: python3 tools/ciclo.py <cmd> <id> ...):
  snapshot <id>                saves the current version of the prompt block (versiones/vN.md + sha) and runs the lint
  brief <id> <n>               generates the auditor BRIEFS: blind phase A (encargo-<n>a.txt, without the prompt) and phase B (encargo-<n>.txt) + afirmaciones-<n>.md
  consolidar <id> <n>          merges lint + auditor report (auditor/informe-<n>.md) into correcciones-<n>.md; accumulates observaciones.md
  sello <id> <n>               seals the approved version ONLY if the report approved EXACTLY this text (sha) and the lint has no errors
  verificar <id>               checks before delivery that the current prompt is the sealed one
  autorizar-edicion <id> "m"   records an edit requested by the user AFTER approval (marked as NOT re-audited)
  sello-legado <id> <n> "note"  seals a prompt approved before the sha check existed (marked as legacy)
  registrar <id> <phase> <s>   appends a row to metricas/ciclos.csv
  medir <id>                   objective measurement of people (detector) + indicative automatic trajectories -> evidencia/<id>/medidas/
  comparar <id> <n>            compares the generator's visual record with the auditor's (blind) and with the measurements
  hash <id|path.md>            prints the sha256 of the prompt block
  cola [agregar|iniciar|terminar|entregar|fallo <id> [429]|reanudar|estado] [ids]  queue: 1 active video; with 3 ready, waits until the last one is requested; a 429 stops everything
  importar <id> <n> <output>   extracts a subagent's final report (.output file) into auditor/informe-<n>.md
"""
import sys, os, re, json, hashlib, difflib, datetime, subprocess, glob

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lint_prompt as LP  # noqa: E402
import registro as RG  # noqa: E402
import afirmaciones as AF  # noqa: E402
import errores as ER  # noqa: E402
import hechos as HF  # noqa: E402


def P(*a):
    return os.path.join(ROOT, *a)


def block_of(pid_or_path):
    path = pid_or_path if pid_or_path.endswith(".md") else P("prompts", pid_or_path + ".md")
    return "\n".join(l.rstrip() for l in LP.extract_block(open(path, encoding="utf-8").read()).strip().splitlines())


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ev(pid, *a):
    return P("evidencia", pid, *a)


def versions(pid):
    d = ev(pid, "versiones")
    os.makedirs(d, exist_ok=True)
    return sorted(int(re.match(r"v(\d+)\.md", os.path.basename(f))[1]) for f in glob.glob(d + "/v*.md"))


def read(p, d=""):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else d


def cmd_snapshot(pid):
    b = block_of(pid)
    h = sha(b)
    vs = versions(pid)
    for v in vs:
        if read(ev(pid, "versiones", f"v{v}.sha")).strip() == h:
            print(f"No changes: same as v{v} (sha {h[:12]})")
            n = v
            break
    else:
        n = (vs[-1] if vs else 0) + 1
        previo = read(ev(pid, "versiones", f"v{vs[-1]}.md")) if vs else ""
        open(ev(pid, "versiones", f"v{n}.md"), "w").write(b + "\n")
        open(ev(pid, "versiones", f"v{n}.sha"), "w").write(h + "\n")
        print(f"Saved v{n} (sha {h[:12]})")
        if previo:
            cambios = HF.diff(previo, b)
            print(f"CHANGES against v{vs[-1]} (check that this is exactly what you meant to change):")
            print("\n".join(cambios) or "  (header or whitespace only)")
    res = LP.lint(pid, root=ROOT) + HF.revisar(pid, b)
    errs = [r for r in res if r[1] == "ERROR"]
    out = "\n".join(f"{c} · {l} · {m}" for c, l, m in res)
    open(ev(pid, f"lint-v{n}.txt"), "w").write(out + "\n")
    print(out or "Lint clean")
    print(f"LINT: {len(errs)} errors, {len(res)-len(errs)} warnings")
    sys.exit(1 if errs else 0)


def last_audited(pid):
    best = None
    for f in glob.glob(ev(pid, "versiones", "auditado-v*")):
        best = max(best or 0, int(re.search(r"auditado-v(\d+)", f)[1]))
    return best


def cam_note(pid):
    t = read(ev(pid, "camera.txt"))
    cs = [float(m[1]) for m in re.finditer(r"\s(\d\.\d\d)\s*$", t, re.M)]
    if cs and sum(cs) / len(cs) < 0.45:
        return "camera.txt has low average confidence: measure the camera yourself with a fixed object (do not trust the table)."
    return ""


MODE_TXT = {
    "COMPLETA": ("Observe the video WITHOUT reading the prompt yet and make your independent notes (times, sides, hands, camera, audio) before comparing. "
                 "Measure the camera with a fixed object."),
    "DELTA": ("DELTA mode: (1) observe the video for EVERYTHING that changed (see CAMBIOS), for everything the user corrected (see SOLICITUD) and for the "
              "items marked NO VERIFICABLE or 'generator only' in observaciones.md; (2) from observaciones.md reuse only what is marked as "
              "verified by an auditor with evidence, but RE-VERIFY with your own frames at least 3 claims of your choosing (different from "
              "the changed ones) and ALL those that contradict what you see; if a re-verification fails, do NOT switch to COMPLETA: report it as a finding, stop, and the main agent decides; (3) full pass of the prompt "
              "against your observations. Crops from earlier rounds (auditor/...) are only valid after checking them against the image."),
    "PUNTUAL": ("PUNTUAL mode: observe the video ONLY in the stretches and claims the main agent indicates in its brief (and those that contradict what you "
                "see in those stretches); measure with your own frames; everything else is out of scope, without marking it as a failure."),
}


def timeline_windows(block):
    out = []
    for l in block.splitlines():
        m = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", l)
        if m:
            out.append((float(m[1]), float(m[2]), m[3].strip()))
    return out


def ventanas_fase_a(pid, block, mode, la):
    """Windows (t0,t1) the auditor must observe blind. COMPLETA: all of them. DELTA: those changed since the last audited
    version + those holding critical depth/entry-exit claims that have no previous measurement by the auditor."""
    wins = timeline_windows(block)
    if mode == "COMPLETA" or not la:
        return [(a, b) for a, b, _ in wins], []
    old_block = read(ev(pid, "versiones", f"v{la}.md"))
    old = {(a, b): t for a, b, t in timeline_windows(old_block)}
    antes = {it["texto"] for it in AF.extraer(old_block)}
    ESPACIALES = {"PROFUNDIDAD", "ENTRADA_SALIDA", "ORIENTACION", "CAMARA", "MOVIMIENTO", "INTERACCION_FISICA"}
    items = AF.extraer(block)
    prev = None
    for f in sorted(glob.glob(ev(pid, "auditor", "registro-*.json"))):
        prev = RG.cargar(f)
    medidas_prev = {(e["t0"], e["t1"]) for e in (prev or {}).get("entradas", [])
                    if (e.get("trayectoria") or {}).get("medicion") and (e["trayectoria"].get("confianza") in ("media", "alta"))}
    obs, reus = [], []
    for a_, b_, t_ in wins:
        crit_esp = any(it["ventana"] == (a_, b_) and any(c in it["categorias"] for c in ("PROFUNDIDAD", "ENTRADA_SALIDA")) for it in items)
        # a wording change that does not touch movement/orientation/camera/entries does not require blind re-observation (spot audit)
        nuevos_esp = any(it["ventana"] == (a_, b_) and it["texto"] not in antes and set(it["categorias"]) & ESPACIALES for it in items)
        cambiada = (a_, b_) not in old or (old.get((a_, b_)) != t_ and nuevos_esp)
        cubierta = any(e0 <= a_ + 0.3 and b_ - 0.3 <= e1 for (e0, e1) in medidas_prev)
        if cambiada or (crit_esp and not cubierta):
            obs.append((a_, b_))
        else:
            reus.append((a_, b_))
    return obs, reus


FASE_A = """FASE A - BLIND OBSERVATION (do NOT read the prompt yet)
VIDEO: {video}
EVIDENCIA: {evd}/ (sheets/, frames/, scenes.txt, camera.txt, transcript.txt, pitch.txt{medidas})
ITERACIÓN: {n}   MODO: {mode}
TOOLS (use the ones you need; the code measures, you interpret with its indicators):
  python3 tools/fotogramas.py {pid} --t 2.0:4.0 --paso 0.25 [--recorte x1,y1,x2,y2] [--cajas] --salida {aud}/tira-X.jpg
        -> full-resolution frames with a % grid over the frame (read positions, do not eyeball them) and person boxes.
  python3 tools/medir_personas.py {pid}                       (if medidas/personas.json does not exist yet)
  python3 tools/trayectoria.py {pid} --pista pN --t0 A --t1 B [--camara-estatica | --ref referencias.json:name] --auditor {n}
        -> decision rules: lateral / depth / indicators / confidence (saves TA# in auditor/trayectorias-{n}.jsonl). Discards boxes
          cut off by the edge. For a fixed reference at a different depth add --horizonte Y (y of the horizon, 0-1).
FORBIDDEN in this phase: opening prompts/, afirmaciones-*, analisis.md, solicitud.md, correcciones-*, earlier reports,
observaciones*.md, registro-visual.json and medidas/trayectorias.jsonl (they belong to the generator). You MAY use medidas/personas.json and
medidas/auto-trayectorias.md (the code produces them from the video). You only have the video and the objective evidence. In DELTA you may re-read your own auditor/registro-*.json
(they are your measurements, not the generator's analysis) and reuse the entries with measurement and medium/high confidence for windows
without changes.
WINDOWS TO OBSERVE (times; you are not told what happens in them):
{ventanas}
{reutilizadas}
FOR EACH WINDOW identify YOURSELF which subjects, objects and camera movements are relevant and record one entry per important
action (template: python3 tools/registro.py plantilla). Observation rules:
 1. Separate HECHO (what is seen: start/end position in the frame using the grid, displacement in the frame, orientation of
    face/torso/limbs) from INTERPRETACION (probable reading), INFERENCIA_ESPACIAL (direction relative to the camera) and AMBIGUO.
 2. Displacement of people/objects: analyze separately (a) displacement in the frame, (b) body orientation, (c) change
    of apparent size, (d) position of the feet and the floor, (e) distance to the background/fixed objects, (f) camera movement
    (camera.txt + a fixed object), (g) start, intermediate and end positions. Body orientation and "looks like it is coming toward
    me" are NOT trajectory indicators.
 3. A categorical direction relative to the camera (approaching/receding/lateral) requires >=2 distinct indicators and, if there is displacement, a
    trajectory measurement from trayectoria.py (TA#). If there is not enough evidence: depth "indeterminada", level AMBIGUO, and say what is missing.
 4. Look at least at the start, middle and end of each action; add intermediate frames (every 0.1-0.2 s) if there is ambiguity. If the camera
    moves, do not confuse its movement with the subject's (compensate with camera.txt or with a fixed reference at a similar depth).
 5. Verify left/right of the FRAME in the image, not by deduction.
 6. ESCENA GLOBAL (R124; what used not to be audited and the user kept finding in the generated video). BEFORE the windows, and in a
    section "ESCENA GLOBAL" of auditor/observaciones-ciegas-{n}.md, note: (a) PHYSICAL position of the camera (attached to which piece of furniture or person,
    height, angle, what sits almost on the lens), (b) overhead ASCII plan, (c) how many units there are of each object, (d) for each physical
    action: accident, deliberate or reaction? and who causes it?, (e) what is already moving in the first frame and at what pace.
TOTAL AUDIT BUDGET (phases A+B): max. {calls} tool calls and {imgs} images/strips; phase A spends at most half (crop to the useful area, --ancho 300, step >=0.25 s; first look at what already exists in {aud}/ and in sheets/). Reuse earlier measurements. If you reach the limit: STOP, mark what is pending NO_AUDITADA and report it (see LIMITS in phase B).
PHASE A OUTPUT: {aud}/registro-{n}.json (validate with: python3 tools/registro.py validar {pid} --auditor {n}) and
{aud}/observaciones-ciegas-{n}.md (short timeline: expressions with intensity 0-4, gazes, audio, camera). Reply ONLY
"FASE A LISTA: <n entries>". You will then receive phase B; until then do not read the prompt.
"""

MODE_B = {
    "COMPLETA": ("With your blind record finished, read SOLICITUD, REGLAS and PROMPT and audit. In COMPLETA mode the rest of the observation "
                 "(expressions, gazes, hands, camera, audio) you already did in phase A."),
    "DELTA": ("DELTA mode: from observaciones.md reuse only what is marked as verified, but RE-VERIFY with your own frames at least "
              "3 claims of your choosing (different from the changed ones) and ALL those that contradict what you see; if one fails, do NOT widen to COMPLETA: report it and stop. "
              "Critical spatial claims are NOT reused without a measurement (see phase A)."),
    "PUNTUAL": ("PUNTUAL mode: with your blind record of the indicated stretches, read SOLICITUD, REGLAS and PROMPT and audit ONLY the claims in the scope "
                "set by the main agent; everything else goes as out of scope (not a critical NO_AUDITADA). Spatial claims are measured, not reused."),
}


import config as _cfg  # project.json (see config.py)

MAX_ITER = int(_cfg.audit("max_audits"))  # audits per video; default 1 (one full Opus audit). CICLO_FORZAR=1 allows one more if the user asks
MAX_ITER_LOTE = {}  # optional per-batch override, e.g. {"batch3": 2}
EXTRA_ITER = {}     # optional per-video override, e.g. {"batch3-v4-r": 1}


def max_iter(pid):
    return MAX_ITER_LOTE.get(pid.split("-")[0], MAX_ITER) + EXTRA_ITER.get(pid, 0)


PRESUPUESTO = {  # (tool calls, images) PER full audit (phase A + phase B); declared in the brief and checked in consolidar/sello
    # Opus auditor by default -> COMPLETA 45/12 (cost control)
    "COMPLETA": (45, 12), "DELTA": (25, 8), "PUNTUAL": (12, 4)}
MAX_VENTANAS_DELTA = int(os.environ.get("CICLO_MAX_VENTANAS", 3))   # windows a DELTA audit may re-observe blind; the rest stay NO_AUDITADA (it does not widen itself)
MAX_AFIRM_PUNTUAL = int(os.environ.get("CICLO_MAX_AFIRM", 10))   # critical claims a DELTA/spot audit may review; the rest stay NO_AUDITADA
COLA_MAX = int(_cfg.audit("max_parallel"))  # videos audited at the same time (project.json; 1-2 on a Pro plan)
LISTOS_MAX = 3           # prompts ready but not yet delivered before the queue waits for the user (keeps usage in check)
EVID_RX = re.compile(r"\bTA?\d+\b|\bR\d+\b|\b\d+(?:\.\d+)?\s*s\b|fotogramas?|\bframes?\b|\bt=|\btiras?[-\s]?[A-Za-z][\w-]*\b|\bsheet_\d", re.I)


def estados_previos(pid, la, n):
    """{claim text: (status, evidence)} taken from the MOST RECENT report that had a row for that claim, provided the text is identical
    in all versions from the one that report audited (by its sha) up to the last audited v{la}: chains spot audits without losing what was already verified."""
    shas = {x: read(ev(pid, "versiones", f"v{x}.sha")).strip() for x in versions(pid)}
    sha2v = {v: k for k, v in shas.items()}
    out = {}
    for k in range(int(n) - 1, 0, -1):
        rep, js = report_path(pid, k), ev(pid, f"afirmaciones-{k}.json")
        if not (os.path.exists(rep) and os.path.exists(js)):
            continue
        txt = read(rep)
        m = re.search(r"SHA256_AUDITADO:\s*([0-9a-f]{64})", txt)
        vk = sha2v.get(m[1]) if m else None
        if vk is None or vk > int(la):
            continue
        tabla = AF.leer_tabla_auditor(txt)
        bloques = [read(ev(pid, "versiones", f"v{x}.md")) for x in sorted(shas) if vk <= x <= int(la)]
        for it in json.loads(read(js, "[]") or "[]"):
            if it["id"] in tabla and tabla[it["id"]][0] != "NO_AUDITADA" and it["texto"] not in out and all(it["texto"] in b for b in bloques):
                out[it["texto"]] = tabla[it["id"]]
    return out


def evidencia_suficiente(estado, resto, categorias):
    """A critical claim is only inherited if the auditor marked it RESPALDADA with concrete evidence (depth requires a TA#/T# measurement)."""
    if estado != "RESPALDADA" or len(resto) < 20 or not EVID_RX.search(resto):
        return False
    return "PROFUNDIDAD" not in categorias or bool(re.search(r"\bTA?\d+\b", resto))


# ---- work queue (max COLA_MAX active videos; the first 429 stops launches and does not restart by itself)
def _cola_f():
    return ev("_cola.json")


def _cola():
    base = {"pendientes": [], "activos": [], "listos": [], "terminados": [], "fallidos": {}, "detenida": None, "espera_ultimo": None}
    try:
        base.update(json.load(open(_cola_f())))
    except Exception:  # noqa: BLE001
        pass
    return base


def _cola_guardar(c):
    os.makedirs(os.path.dirname(_cola_f()), exist_ok=True)
    json.dump(c, open(_cola_f(), "w"), indent=1)


def _cola_puede_empezar(c, pid):
    """Rejection message or None. One video at a time; with LISTOS_MAX ready-but-undelivered videos, it waits until the user asks for the last ready one."""
    if c["detenida"]:
        return (f"QUEUE STOPPED by 429 ({c['detenida']['id']}, {c['detenida']['fecha']}): no new tasks are launched and failed ones are not retried. "
                "Tell the user (ciclo.py cola estado); only the user authorizes  ciclo.py cola reanudar.")
    if pid in c["activos"] or pid in c["listos"]:
        return None
    if c["espera_ultimo"]:
        return (f"WAITING: there are {LISTOS_MAX} ready videos not yet delivered ({', '.join(c['listos'])}). {pid} is not started until the user asks for the last "
                f"ready one ({c['espera_ultimo']}); then  ciclo.py cola entregar {c['espera_ultimo']}.")
    if len(c["activos"]) >= COLA_MAX:
        return f"QUEUE FULL: one video is worked at a time and {', '.join(c['activos'])} is already active. Finish it (ciclo.py cola terminar <id>) before starting {pid}."
    return None


def cola_guardia(pid):
    """Called from brief: applies the queue rules and registers the video as active if it is new."""
    c = _cola()
    msg = _cola_puede_empezar(c, pid)
    if msg:
        sys.exit(msg)
    if pid not in c["activos"] and pid not in c["listos"]:
        c["activos"].append(pid)
        c["pendientes"] = [x for x in c["pendientes"] if x != pid]
        _cola_guardar(c)


def cmd_cola(a):
    sub, ids = (a[0] if a else "estado"), a[1:]
    c = _cola()
    if sub == "agregar":
        for i in ids:
            if i not in c["pendientes"] + c["activos"] + c["listos"] + c["terminados"]:
                c["pendientes"].append(i)
    elif sub == "iniciar":
        for i in ids:
            msg = _cola_puede_empezar(c, i)
            if msg:
                sys.exit(msg)
            if i not in c["activos"] and i not in c["listos"]:
                c["activos"].append(i)
            c["pendientes"] = [x for x in c["pendientes"] if x != i]
    elif sub == "terminar":  # the prompt becomes READY (sealed or NO APROBADO), waiting for the user to ask for it
        for i in ids:
            c["activos"] = [x for x in c["activos"] if x != i]
            if i not in c["listos"] and i not in c["terminados"]:
                c["listos"].append(i)
            if len(c["listos"]) >= LISTOS_MAX and not c["espera_ultimo"]:
                c["espera_ultimo"] = c["listos"][-1]
    elif sub == "entregar":  # the user asked for this video; if it was the last ready one being waited on, the next ones can proceed
        for i in ids:
            c["listos"] = [x for x in c["listos"] if x != i]
            if i not in c["terminados"]:
                c["terminados"].append(i)
            if c["espera_ultimo"] == i:
                c["espera_ultimo"] = None
    elif sub == "fallo":
        i, causa = ids[0], (ids[1] if len(ids) > 1 else "error")
        c["activos"] = [x for x in c["activos"] if x != i]
        c["fallidos"][i] = causa
        if causa == "429" and not c["detenida"]:
            c["detenida"] = {"id": i, "fecha": datetime.datetime.now().isoformat(timespec="seconds")}
    elif sub == "reanudar":  # only if the user authorizes it
        c["detenida"] = None
    elif sub != "estado":
        sys.exit("usage: ciclo.py cola [agregar|iniciar|terminar|entregar|fallo <id> [429]|reanudar|estado] [ids...]")
    _cola_guardar(c)
    print(f"ACTIVE ({len(c['activos'])}/{COLA_MAX}): {c['activos']}\nREADY, not delivered ({len(c['listos'])}/{LISTOS_MAX}): {c['listos']}"
          f"{'  -> WAITING until the user asks for ' + c['espera_ultimo'] if c['espera_ultimo'] else ''}\nDELIVERED: {c['terminados']}\n"
          f"FAILED: {c['fallidos']}\nPENDING: {c['pendientes']}\nSTOPPED BY 429: {c['detenida'] or 'no'}")


def cmd_brief(pid, n):
    n = int(n)
    if n > max_iter(pid) and not os.environ.get("CICLO_FORZAR"):
        sys.exit(f"LIMIT: iteration {n} exceeds the maximum ({max_iter(pid)} audits, R47/R147). No more auditing: "
                 "deliver the last prompt as NO APROBADO with the pending points from the last report, or ask the user.")
    cola_guardia(pid)
    b = block_of(pid)
    h = sha(b)
    meta = json.loads(read(ev(pid, "meta.json"), "{}") or "{}")
    prev = sorted(glob.glob(ev(pid, "auditor", "informe-*.md")) + glob.glob(ev(pid, "informe-*.md")))
    mode = os.environ.get("CICLO_MODO", "").upper() or ("COMPLETA" if not prev or n == 1 else "DELTA")  # CICLO_MODO=COMPLETA: full audit requested by the user in an iteration >1
    if mode not in ("COMPLETA", "DELTA", "PUNTUAL"):
        sys.exit(f"CICLO_MODO \"{mode}\" is not valid (COMPLETA, DELTA or PUNTUAL)")
    la = last_audited(pid)
    diff = ""
    if la:
        old = read(ev(pid, "versiones", f"v{la}.md")).splitlines()
        d = list(difflib.unified_diff(old, b.splitlines(), f"v{la} (last audited)", "current", lineterm="", n=0))
        diff = "\n".join(d[:150])
    lint = [f"{c} · {l} · {m}" for c, l, m in LP.lint(pid, root=ROOT) if l == "AVISO"]
    rg = sorted(glob.glob(ev(pid, "versiones", "reglas-*.md")), key=os.path.getmtime)
    rules_diff = ""
    if rg:
        d = [l for l in difflib.unified_diff(read(rg[-1]).splitlines(), read(P("reglas-vigentes.md")).splitlines(), "audited rules", "current rules", lineterm="", n=0)
             if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        if d:
            rules_diff = ("REGLAS_NUEVAS_O_CAMBIADAS since your last audit (verify EACH ONE against the WHOLE prompt, not only against what changed):\n" + "\n".join(d[:40]))
    # ---- verifiable claims (checklist) and phase A windows
    items = AF.extraer(b)
    antes, hered_sin_tabla, no_hered = set(), 0, 0
    if mode == "DELTA" and la:  # PUNTUAL audit: only what the previous report marked RESPALDADA with concrete evidence is inherited
        antes = {it["texto"] for it in AF.extraer(read(ev(pid, "versiones", f"v{la}.md")))}
        prev_est = estados_previos(pid, la, n)
        for it in items:
            if it["texto"] not in antes:
                continue
            if not it["critica"]:
                it["critica"], it["heredada"] = False, True  # not critical: does not change the scene; recorded as inherited without a table
                hered_sin_tabla += 1
            elif it["texto"] in prev_est and evidencia_suficiente(*prev_est[it["texto"]], it["categorias"]):
                it["critica"], it["heredada"] = False, True
            else:
                it["sin_evidencia_previa"] = True  # text unchanged, but without enough evidence: NOT taken as covered
                no_hered += 1
    obs_all, reus = ventanas_fase_a(pid, b, mode, la)
    obs, fuera = (obs_all[:MAX_VENTANAS_DELTA], obs_all[MAX_VENTANAS_DELTA:]) if mode == "DELTA" else (obs_all, [])
    sin_fase_a = (mode == "DELTA" and not obs_all)
    visibles = [it for it in items if not it.get("heredada")]
    if mode == "DELTA":  # bounded scope: changed ones first; whatever exceeds the cap stays NO_AUDITADA (it does not widen itself)
        orden = {"PROFUNDIDAD": 0, "ENTRADA_SALIDA": 1, "MOVIMIENTO": 2, "ORIENTACION": 3, "INTERACCION_FISICA": 4, "CAMARA": 5}
        crit_v = sorted([it for it in visibles if it["critica"]],
                        key=lambda x: (x["texto"] in antes, min(orden.get(c, 9) for c in x["categorias"]), int(x["id"][1:])))
        for k, it in enumerate(crit_v):
            if k >= MAX_AFIRM_PUNTUAL or (it["ventana"] in fuera):
                it["fuera_de_alcance"] = True
    n_fuera = sum(1 for it in items if it.get("fuera_de_alcance"))
    open(ev(pid, f"afirmaciones-{n}.md"), "w", encoding="utf-8").write(AF.a_markdown(pid, n, visibles))
    json.dump(items, open(ev(pid, f"afirmaciones-{n}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    modo_pres = "PUNTUAL" if sin_fase_a else mode
    calls, imgs = PRESUPUESTO[modo_pres]
    med = os.path.exists(ev(pid, "medidas", "personas.json"))
    aud = ev(pid, "auditor")
    fa = FASE_A.format(video=meta.get("source", "?"), evd=ev(pid), medidas=(", medidas/personas.json, medidas/auto-trayectorias.md" if med else ""),
                       n=n, mode=mode, pid=pid, aud=aud, imgs=imgs, calls=calls,
                       ventanas=("\n".join(f"  - {a:g}-{b_:g} s" for a, b_ in obs) or "  (none: everything is reused)") +
                                ("\nFUERA DE ALCANCE (window cap; do NOT observe them, they stay NO_AUDITADA): " + ", ".join(f"{a:g}-{b_:g}" for a, b_ in fuera) if fuera else ""),
                       reutilizadas=("REUSED WINDOWS from your previous record (unchanged and already measured): " +
                                     ", ".join(f"{a:g}-{b_:g}" for a, b_ in reus) + "\n") if reus else "")
    if sin_fase_a:  # nothing spatial or in the timings changed: the blind phase is skipped (a single call to the auditor)
        if os.path.exists(ev(pid, f"encargo-{n}a.txt")):
            os.remove(ev(pid, f"encargo-{n}a.txt"))
    else:
        open(ev(pid, f"encargo-{n}a.txt"), "w", encoding="utf-8").write(fa)
    conocidos = ER.coincidencias(b, P("metricas", "errores-interpretacion.jsonl"))
    crit = AF.criticas(items)
    cab = ("AUDITORÍA PUNTUAL (iteration >=2, no phase A: nothing spatial or in the windows changed). Audit ONLY the claims on the list (those "
           "modified or without enough previous evidence) against the video and what changed in CAMBIOS; the rest is inherited from the previous round WITH evidence. Do not widen the scope."
           if sin_fase_a else
           f"FASE B - AUDIT AGAINST THE PROMPT (your blind phase A record is already written: {ev(pid,'auditor','registro-'+str(n)+'.json')})")
    t = f"""{cab}
VIDEO: {meta.get('source','?')}
EVIDENCIA: {ev(pid)}/ (sheets/, frames/, transcript.txt, pitch.txt, scenes.txt, camera.txt{', medidas/' if med else ''})
REGLAS: {P('reglas-vigentes.md')}
SOLICITUD: {ev(pid,'solicitud.md')} (the user's statements are data to contrast with the video, not truths)
HISTORIAL_PETICIONES (R98): {ev(pid,'observaciones-historial.md') if os.path.exists(ev(pid,'observaciones-historial.md')) else 'no observaciones-historial.md'}; top section of {P('traspaso-sesion.md')} (up to "HISTÓRICO") and the lines for {pid}; user edits not re-audited: python3 {P('tools','ciclo.py')} verificar {pid} (start with them). List the applicable requests (source -> CUMPLIDA | INCUMPLIDA | PARCIAL, quote from the prompt); an INCUMPLIDA is BLOQUEANTE.
PROMPT: {P('prompts',pid+'.md')} (audit only the ``` block under "## Prompt")
PROMPT_SHA256: {h}
ITERACIÓN: {n}
MODO: {mode}
INFORMES_ANTERIORES: {', '.join(prev) or 'none'}
OBSERVACIONES: {ev(pid,'observaciones.md') if os.path.exists(ev(pid,'observaciones.md')) else 'none yet'}
LINT_PREVIO: the generator already passed tools/lint_prompt.py without errors (structure, duration, dialogue quotes vs transcript, R8/R9/R12/R13/R14, backing for depth claims). Do NOT repeat those checks; focus on visual fidelity. Lint warnings: {'; '.join(lint) or 'none'}
{('CÁMARA: '+cam_note(pid)) if cam_note(pid) else ''}
INSTRUCCIONES DEL ENCARGO: {MODE_B[mode]}
PRESUPUESTO: herramientas={calls} imagenes={imgs}   (mode {modo_pres}; total of the audit, phase A included)
LÍMITES (hard): do not exceed that budget or leave the scope (windows and claims of this brief; do not turn the audit into a COMPLETA one). If you reach a limit or a claim you cannot verify within it: STOP, assign NO_AUDITADA to what is pending (or INSUFICIENTE/NO_VERIFICABLE if the video is not enough), do NOT approve, and in the report put the exact line "USO: herramientas=<n> imagenes=<m> limite_alcanzado=SI|NO" and the section NO VERIFICABLE with what was left unchecked. A doubtful or imprecise visual claim is NOT taken as good because its text did not change.
INDEPENDENCIA: agreement between generator and auditor is NOT evidence. The generator has its own record (evidencia/{pid}/registro-visual.json): read it AFTER comparing your blind record with the prompt, and only to locate discrepancies; you can and must contradict it. Every critical movement/depth/entry-exit claim is backed by YOUR measurement or frames, not by the generator's record.
PUNTOS_PARA_EL_USUARIO (R98): whatever you cannot take as certain (not measurable, ambiguous, two readings, preference) is NOT approved by default nor rejected: section "PUNTOS PARA EL USUARIO" with what/where, what is seen, options A/B with text in English, recommendation and risk. They do not block the verdict. OMISIONES (COMPLETA mode): go through the windows of verif/ventanas.md one by one and ask "does this appear in the prompt?" (background people, small objects and gestures, sounds, entries/exits; R70).
AFIRMACIONES: {ev(pid,f'afirmaciones-{n}.md')}  ({len(items)} claims, {len(crit)} critical). Assign to EACH critical row a status: RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE with evidence (frame/time/T#/R#). Add the prompt claims the list does not pick up as A+1... A prompt is not approved with CONTRADICHA or INSUFICIENTE critical claims.
"""
    if conocidos:
        t += "PATRONES_DE_ERROR_CONOCIDOS appearing in this prompt (hints to look at more carefully; you may contradict them):\n" + "\n".join(
            f"  - \"{frag}\": {ER.resumen(e)}" for e, frag in conocidos) + "\n"
    t += ("COMPROBACIONES_R96 (families that kept recurring; check them in the video, not in the text): (1) internal contradictions (profile vs looking at the background, number of steps vs measured displacement); "
          "(2) ambiguous pronouns if there are two or more women; (3) sounds the track does not have (other people, crowd, spins); (4) notes/risk table that no longer match the text; "
          "(5) omitted environment objects (R70); (6) jargon that reads differently (back foot, far hand).\n")
    fi, lec = ev(pid, "ficha-escena.md"), ev(pid, "lector", "respuestas.md")
    t += ("ESCENA_GLOBAL (R124, FIRST and before the detail of percentages/times): compare your \"ESCENA GLOBAL\" section from phase A with the prompt: "
          "(1) physical position of the camera, (2) layout of the scene, (3) count of each object and that anything unique stays unique, (4) cause and hand of each action "
          "(accident != push/throw), (5) first frame with the action already under way and a natural pace, (6) risk words (lint W13: \"shoves\", \"a few\", "
          "\"large\", \"from beside\", \"brisk\") and their literal reading. A difference in any of the six is BLOQUEANTE even if the percentages and times are exact.\n")
    if os.path.exists(fi):
        t += f"FICHA_DE_ESCENA (layer A, measured by the generator; it is data to contrast, NOT evidence): {fi}\n"
    if os.path.exists(lec):
        t += f"LECTOR_CIEGO (what a generator that only reads the prompt would understand): {lec}. Every 'doubtful word' or 'had to invent' from the reader is a possible finding.\n"
    t += f"""FUERA_DE_ALCANCE: {n_fuera} critical claim(s) marked as such in the list because of the scope cap -> NO_AUDITADA, without looking at the video.
SIN_EVIDENCIA_PREVIA: {no_hered} claim(s) with unchanged text but without enough evidence in the previous audit (they are audited within the budget).
HEREDADAS_SIN_TABLA: {hered_sin_tabla} non-critical claim(s) unchanged, not individually verified (they will be recorded as such in the delivery).
SALIDA: follow the format of your definition (include the AFIRMACIONES section and, in each finding, the 5 correction fields) IN THE FILE; your final reply to the main agent is <=10 lines (verdict, sha, number of findings by severity, number of claims by status and the report path), without repeating the report. Write the COMPLETE report also to {ev(pid,'auditor','informe-'+str(n)+'.md')} (with Bash, heredoc) and add to it an exact line "SHA256_AUDITADO: <sha>" with the sha of the block you audited (check it with: python3 {P('tools','ciclo.py')} hash {pid}). If the sha does not match PROMPT_SHA256, RECHAZADO (wrong version). Write only in {aud}/. Same approval criterion in every iteration; short NOTAS DE OBSERVACIÓN (max. 25 lines in DELTA mode).
"""
    if rules_diff:
        t += "\n" + rules_diff + "\n"
    if diff:
        t += f"\nCAMBIOS relative to the last audited version (v{la}):\n{diff}\n"
    open(ev(pid, f"encargo-{n}.txt"), "w", encoding="utf-8").write(t)
    print((f"NO PHASE A (spot): a single call to the auditor with encargo-{n}.txt" if sin_fase_a else
           f"FASE A -> {ev(pid, f'encargo-{n}a.txt')}  ({len(obs)} window(s) to observe blind, {len(reus)} reused)"))
    print(f"FASE B -> {ev(pid, f'encargo-{n}.txt')}  ({len(items)} claims, {len(crit)} critical; {len(conocidos)} known pattern(s))")
    print(f"Invocation: Agent(subagent_type=prompt-auditor, model={_cfg.audit('auditor_model')}, effort={_cfg.audit('auditor_effort')}) "
          "with \"Your brief (phase A) is in ...a.txt; when done, do phase B with .../encargo-<n>.txt\". "
          f"Spot audit: model={_cfg.audit('spot_model')}, effort={_cfg.audit('spot_effort')} (project.json).")


def cmd_medir(pid):
    r = subprocess.run([sys.executable, P("tools", "medir_personas.py"), pid], capture_output=True, text=True)
    print((r.stdout or "").strip())
    if r.returncode:
        print("Automatic measurement NOT available:", (r.stderr or "").strip().splitlines()[-1] if r.stderr else "error",
              "\n-> The flow continues with manual annotation (fotogramas.py + trayectoria.py --muestras). State this limitation in the report.")
        sys.exit(0)
    TJ = __import__("trayectoria")
    d = json.load(open(ev(pid, "medidas", "personas.json")))
    cam = TJ.leer_camera(ev(pid, "camera.txt"))
    L = ["# Automatic trajectories (INDICATIVE: measured by code; verify with fotogramas.py --cajas)",
         "1.0 s windows (0.5 s step) per track. Class = lateral/depth compensated with camera.txt; \"indeterminada\" = insufficient evidence or "
         "a camera that contaminates depth. None of this replaces looking at the video.", ""]
    for pk, info in d["pistas"].items():
        if info["n"] < 4:
            continue
        ms = TJ.muestras_de_pista(pid, pk)
        L.append(f"## {pk}  ({info['t_ini']:.2f}-{info['t_fin']:.2f} s, {info['n']} samples)")
        t = info["t_ini"]
        while t + 0.9 <= info["t_fin"] + 1e-6:
            r = TJ.clasificar(ms, None, cam or None, False, t, t + 1.0)
            L.append(f"- {t:.1f}-{t+1.0:.1f}s: **{r['clase']}** (lateral={r['lateral']}, depth={r['profundidad']}, confidence={r['confianza']}) "
                     f"{'; '.join(r['avisos'][:1])}")
            t += 0.5
        L.append("")
    open(ev(pid, "medidas", "auto-trayectorias.md"), "w", encoding="utf-8").write("\n".join(L))
    print(f"-> {ev(pid,'medidas','auto-trayectorias.md')}")


def protocolo_v2(pid, n):
    return os.path.exists(ev(pid, f"afirmaciones-{n}.json"))


def comprobar_presupuesto(pid, n, informe):
    """Consumption limits declared in the brief (PRESUPUESTO: herramientas=N imagenes=M) against what the auditor declared ("USO: ...") and against the
    images it actually left in auditor/. What is verifiable in code: the report must declare its usage, not exceed it, and not have reached the limit.
    What is NOT verifiable in code: that the tool-call count is truthful (the auditor itself reports it)."""
    enc = read(ev(pid, f"encargo-{n}.txt"))
    m = re.search(r"^PRESUPUESTO:\s*herramientas=(\d+)\s+imagenes=(\d+)", enc, re.M)
    if not m:
        return [], ["Brief without PRESUPUESTO (generated before the hard limits): consumption not checked"]
    lim_h, lim_i = int(m[1]), int(m[2])
    u = re.search(r"^\W*USO:\s*herramientas=(\d+)\s+imagenes=(\d+)\s+limite_alcanzado=(SI|NO)", informe, re.M | re.I)
    errs, avs = [], []
    if not u:
        errs.append(f"[PRESUPUESTO] (budget) The report does not declare \"USO: herramientas=<n> imagenes=<m> limite_alcanzado=SI|NO\" (limits: {lim_h} / {lim_i}); consumption unchecked")
    else:
        if int(u[1]) > lim_h or int(u[2]) > lim_i:
            errs.append(f"[PRESUPUESTO EXCEDIDO] (budget exceeded) tools {u[1]}/{lim_h}, images {u[2]}/{lim_i}: the audit went over its limit")
        if u[3].upper() == "SI":
            errs.append("[AUDITORÍA INCOMPLETA] (incomplete audit) the auditor reached the limit and stopped the audit: what is pending is recorded as NO_AUDITADA/NO VERIFICABLE; it is not declared satisfactory")
    t0 = min(os.path.getmtime(f) for f in (ev(pid, f"encargo-{n}.txt"), ev(pid, f"encargo-{n}a.txt")) if os.path.exists(f))
    hechas = [f for f in glob.glob(ev(pid, "auditor", "*")) if f.lower().endswith((".jpg", ".jpeg", ".png")) and os.path.getmtime(f) >= t0 - 2]
    if len(hechas) > lim_i:
        errs.append(f"[PRESUPUESTO EXCEDIDO] (budget exceeded) {len(hechas)} images generated in auditor/ for this iteration (limit {lim_i})")
    return errs, avs


def comprobar_protocolo(pid, n, informe):
    """(errors, warnings) of protocol v2: complete claims table, no contradicted/insufficient critical claims, valid blind record
    and no blocking conflicts between records and measurements."""
    errs, avs = [], []
    items = json.loads(read(ev(pid, f"afirmaciones-{n}.json"), "[]") or "[]")
    crit = [it["id"] for it in items if it["critica"]]
    tabla = AF.leer_tabla_auditor(informe)
    faltan = [i for i in crit if i not in tabla]
    if faltan:
        errs.append(f"[PROTOCOLO] (protocol) The report assigns no status to {len(faltan)} critical claim(s): {', '.join(faltan[:12])}{'...' if len(faltan) > 12 else ''}")
    for i in crit:
        if i in tabla and tabla[i][0] in ("CONTRADICHA", "INSUFICIENTE"):
            texto = next((it["texto"] for it in items if it["id"] == i), "")
            errs.append(f"[AFIRMACIÓN {tabla[i][0]}] (claim) {i}: \"{texto[:140]}\" - {tabla[i][1][:200]}")
        elif i in tabla and tabla[i][0] == "NO_AUDITADA":
            texto = next((it["texto"] for it in items if it["id"] == i), "")
            errs.append(f"[AUDITORÍA INCOMPLETA] (incomplete audit) {i} NO_AUDITADA: \"{texto[:140]}\" (not looked at because of limit or scope; not taken as verified)")
        elif i in tabla and tabla[i][0] == "NO_VERIFICABLE":
            avs.append(f"{i} NO_VERIFICABLE (must appear in the NO VERIFICABLE section)")
    e3, a3 = comprobar_presupuesto(pid, n, informe)
    errs += e3
    avs += a3
    pa = ev(pid, "auditor", f"registro-{n}.json")
    if not os.path.exists(ev(pid, f"encargo-{n}a.txt")):
        return errs, avs  # spot audit (no phase A): only the table of modified claims
    if not os.path.exists(pa):
        errs.append(f"[PROTOCOLO] (protocol) The auditor's blind record is missing ({pa}): phase A was not done")
    else:
        e2, _ = RG.validar(pid, pa)
        errs += [f"[REGISTRO AUDITOR] {x}" for x in e2]
        gen = RG.cargar(ev(pid, "registro-visual.json"))
        if gen is not None:
            for r in RG.comparar(gen, RG.cargar(pa), RG.medidas(pid)):
                (errs if r["nivel"] == "BLOQUEANTE" else avs).append(f"[{r['tipo']}] {r['msg']}")
        else:
            avs.append("There is no registro-visual.json from the generator: records could not be compared")
    return errs, avs


def cmd_comparar(pid, n):
    errs, avs = comprobar_protocolo(pid, n, read(report_path(pid, n)) if glob.glob(ev(pid, "auditor", f"informe-{n}.md")) else "")
    for x in errs:
        print("ERROR ·", x)
    for x in avs:
        print("AVISO ·", x)
    print(f"comparar {pid} #{n}: {len(errs)} error(s), {len(avs)} warning(s)")


SEC = re.compile(r"^(VEREDICTO|ITERACI[ÓO]N|NOTAS DE OBSERVACI[ÓO]N|HALLAZGOS|AFIRMACIONES|PETICIONES DEL USUARIO|PUNTOS PARA EL USUARIO|NO VERIFICABLE|CORRECCIONES PREVIAS|LO QUE EST[ÁA] BIEN|COMPROBACIONES DE ACCESO|SHA256_AUDITADO)", re.M)


def split_report(txt):
    parts, cur, name = {}, [], "_"
    for l in txt.splitlines():
        m = SEC.match(l.strip())
        if m:
            parts[name] = "\n".join(cur).strip()
            name, cur = m[1].upper()[:6], [l]
        else:
            cur.append(l)
    parts[name] = "\n".join(cur).strip()
    return parts


def findings(sec):
    out, cur = [], []
    for l in sec.splitlines():
        if re.match(r"^\s{0,4}[A-Z]\d+\s*·\s*(BLOQUEANTE|MAYOR|MENOR)", l):
            if cur:
                out.append("\n".join(cur))
            cur = [l]
        elif cur:
            cur.append(l)
    if cur:
        out.append("\n".join(cur))
    return out


def report_path(pid, n):
    for p in (ev(pid, "auditor", f"informe-{n}.md"), ev(pid, f"informe-{n}.md")):
        if os.path.exists(p):
            return p
    sys.exit(f"There is no auditor report for iteration {n} (expected: {ev(pid,'auditor','informe-'+str(n)+'.md')})")


LITERAL_RX = re.compile(r"«[^»]+»\s*(?:por|→|->|to)\s*«|\b(?:quitar|eliminar|borrar|delete|remove)\s+«")


def cmd_consolidar(pid, n):
    txt = read(report_path(pid, n))
    parts = split_report(txt)
    ver = re.search(r"VEREDICTO:\s*([A-ZÁÉÍÓÚ ()a-z]+)", txt)
    veredicto = ver[1].strip() if ver else "?"
    shaa = re.search(r"SHA256_AUDITADO:\s*([0-9a-f]{64})", txt)
    fs = findings(parts.get("HALLAZ", ""))
    graves = [f for f in fs if re.search(r"·\s*(BLOQUEANTE|MAYOR)\b", f.splitlines()[0])]
    menores = [f for f in fs if f not in graves]
    lint = [f"{c} · {l} · {m}" for c, l, m in LP.lint(pid, root=ROOT) if l == "ERROR"]
    proto_errs, proto_avs = comprobar_protocolo(pid, n, txt) if protocolo_v2(pid, n) else ([], [])
    incompleta = [e for e in proto_errs if e.startswith(("[AUDITORÍA INCOMPLETA]", "[PRESUPUESTO"))]
    proto_errs = [e for e in proto_errs if e not in incompleta]
    cur = sha(block_of(pid))
    out = [f"# Consolidated corrections - {pid} - iteration {n}", "",
           (f"**INCOMPLETE AUDIT / OVER BUDGET: not declared satisfactory and not sealed.** {len(incompleta)} point(s) unverified (section \"NO VERIFICADO\"). "
            "It does not widen itself: the main agent or the user decides.") if incompleta else "",
           f"Auditor verdict: **{veredicto}**  ·  audited sha: {shaa[1][:12] if shaa else 'NOT INDICATED'}  ·  current sha: {cur[:12]}",
           "" if (shaa and shaa[1] == cur) else "**WARNING: the current text is not the one the auditor audited.**", "",
           "## To fix (all in ONE pass; keep \"LO QUE ESTÁ BIEN\")", ""]
    n_i = 0
    for e in lint:
        n_i += 1
        out.append(f"{n_i}. [LINT] {e}")
    for g in graves:
        n_i += 1
        out.append(f"{n_i}. [AUDITOR] {g.strip()}")
    n_lit = sum(1 for g in graves if LITERAL_RX.search(g))
    if graves:
        out.insert(out.index("## To fix (all in ONE pass; keep \"LO QUE ESTÁ BIEN\")") + 1,
                   f"_Auditor findings with a literal instruction (\"X\" to \"Y\" / remove \"X\"): {n_lit} of {len(graves)} -> the main agent applies them with Edit, without resuming the generator. "
                   "Only those that require re-observing the video justify resuming it._")
    for e in proto_errs:
        n_i += 1
        out.append(f"{n_i}. {e}")
    if not n_i:
        out.append("(nothing mandatory)")
    out += ["", "## Minor (optional; apply them if they do not risk regressions)", ""] + ([m.strip() + "\n" for m in menores] or ["(none)"])
    if incompleta:
        out += ["", "## NO VERIFICADO (not verified: consumption limit or scope)", ""] + [f"- {x}" for x in incompleta]
    if proto_avs:
        out += ["", "## Protocol warnings", ""] + [f"- {x}" for x in proto_avs]
    if graves or proto_errs:
        out += ["", "## Learning", "", "Every finding confirmed as an interpretation error must be recorded (and, if it is a pattern, with its trigger) with "
                "`python3 tools/errores.py add --json '{...}'` (fields in tools/errores.py) once checked against frames (R18)."]
    out += ["", "## DO NOT TOUCH", "", parts.get("LO QUE", "(not indicated)"), "", "## NO VERIFICABLE", "", parts.get("NO VER", "(not indicated)")]
    puntos = "\n".join(parts.get("PUNTOS", "").splitlines()[1:]).strip()  # without the header line
    if puntos:  # R98: the main agent asks the user before delivering (R82e/R94); they do not block the seal
        out += ["", "## PUNTOS PARA EL USUARIO (ask before delivering; they do not block)", "", puntos]
    pet = parts.get("PETICI", "")
    incum = [l for l in pet.splitlines() if re.search(r"INCUMPLIDA", l)]
    if incum:
        out += ["", "## PETICIONES DEL USUARIO INCUMPLIDAS (unfulfilled user requests; blocking)", ""] + incum
    open(ev(pid, f"correcciones-{n}.md"), "w").write("\n".join(out) + "\n")
    notas = f"<!-- Iteration {n}, sha {shaa[1][:12] if shaa else '?'} - auditor notes: claims with their own evidence; reusable only under the DELTA mode rules -->\n" + parts.get("NOTAS ", "") + "\n"
    open(ev(pid, "observaciones.md"), "w").write(notas)  # only the latest; the rest goes to the history
    with open(ev(pid, "observaciones-historial.md"), "a") as f:
        f.write("\n\n" + notas)
    import shutil
    shutil.copy(P("reglas-vigentes.md"), ev(pid, "versiones", f"reglas-{n}.md"))  # rules in force when it was audited
    if shaa:
        v = None
        for x in versions(pid):
            if read(ev(pid, "versiones", f"v{x}.sha")).strip() == shaa[1]:
                v = x
        if v:
            open(ev(pid, "versiones", f"auditado-v{v}"), "w").write(f"iteración {n}\n")
    print("\n".join(out))
    print(f"\n-> saved to {ev(pid,f'correcciones-{n}.md')}  (serious: {len(graves)}, lint: {len(lint)}, protocol: {len(proto_errs)}, minor: {len(menores)})")


def cmd_sello(pid, n):
    txt = read(report_path(pid, n))
    if not re.search(r"VEREDICTO:\s*APROBADO\b", txt):
        sys.exit("The report is not APROBADO: not sealing.")
    shaa = re.search(r"SHA256_AUDITADO:\s*([0-9a-f]{64})", txt)
    cur = sha(block_of(pid))
    if not shaa or shaa[1] != cur:
        sys.exit(f"NOT SEALED: the auditor approved {shaa[1][:12] if shaa else 'without indicating a sha'} and the current text is {cur[:12]}. "
                 "Re-audit this version (or use autorizar-edicion if it is a change requested by the user).")
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("NOT SEALED: the lint has errors:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    proto = "protocol v2 (blind phase A + claims table)" if protocolo_v2(pid, n) else "previous protocol (no blind phase or claims table)"
    if protocolo_v2(pid, n):
        pe, _pa = comprobar_protocolo(pid, n, txt)
        if pe:
            sys.exit("NOT SEALED: the audit protocol is not met:\n" + "\n".join(pe))
    cmd_snapshot_quiet(pid)
    seal = {"protocolo": proto, "sha": cur, "iteracion": int(n), "fecha": datetime.datetime.now().isoformat(timespec="seconds"), "ediciones": []}
    json.dump(seal, open(ev(pid, "sello.json"), "w"), indent=1)
    body = f"# Audit {pid} - APROBADO by the auditor (iteration {n}) · sha {cur[:12]}\n\n" + txt + "\n\n---\n\n" + read(P("prompts", pid + ".md"))
    open(P("auditorias", pid + ".md"), "w").write(body)
    print(f"SEALED {pid}: sha {cur[:12]} (iteration {n}; {proto}) -> auditorias/{pid}.md")
    c = _cola()
    if pid in c["activos"]:
        cmd_cola(["terminar", pid])


def cmd_snapshot_quiet(pid):
    b = block_of(pid)
    h = sha(b)
    for v in versions(pid):
        if read(ev(pid, "versiones", f"v{v}.sha")).strip() == h:
            return v
    n = (versions(pid) or [0])[-1] + 1
    open(ev(pid, "versiones", f"v{n}.md"), "w").write(b + "\n")
    open(ev(pid, "versiones", f"v{n}.sha"), "w").write(h + "\n")
    return n


def cmd_verificar(pid):
    s = json.loads(read(ev(pid, "sello.json"), "{}") or "{}")
    cur = sha(block_of(pid))
    if not s:
        sys.exit(f"{pid}: NO SEAL (not approved by the auditor). Do not deliver it as approved.")
    if cur == s["sha"]:
        ed = s.get("ediciones", [])
        print(f"{pid}: OK, the prompt matches the sealed one (sha {cur[:12]})." + (f" NOTE: {len(ed)} user edit(s) NOT re-audited: {'; '.join(e['motivo'] for e in ed)}" if ed else ""))
        return
    old = None
    for v in versions(pid):
        if read(ev(pid, "versiones", f"v{v}.sha")).strip() == s["sha"]:
            old = read(ev(pid, "versiones", f"v{v}.md")).splitlines()
    print(f"{pid}: DIFFERENT from the sealed one! sealed {s['sha'][:12]} vs current {cur[:12]}")
    if old:
        print("\n".join(list(difflib.unified_diff(old, block_of(pid).splitlines(), "sealed", "current", lineterm="", n=0))[:60]))
    sys.exit(1)


def cmd_autorizar(pid, motivo):
    s = json.loads(read(ev(pid, "sello.json"), "{}") or "{}")
    if not s:
        sys.exit("There is no previous seal: audit and seal first.")
    cmd_snapshot_quiet(pid)
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("Lint with errors:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    cur = sha(block_of(pid))
    s.setdefault("ediciones", []).append({"motivo": motivo, "sha_anterior": s["sha"], "sha": cur,
                                          "fecha": datetime.datetime.now().isoformat(timespec="seconds"), "re_auditado": False})
    s["sha"] = cur
    json.dump(s, open(ev(pid, "sello.json"), "w"), indent=1)
    print(f"Edit recorded (NOT re-audited): {motivo}  sha {cur[:12]}")


def cmd_sello_legado(pid, n, nota):
    """Seals a prompt approved BEFORE the sha check existed (no SHA256_AUDITADO in the report). It is marked as legacy."""
    cmd_snapshot_quiet(pid)
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("Lint with errors:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    cur = sha(block_of(pid))
    seal = {"sha": cur, "iteracion": int(n), "legado": True, "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
            "ediciones": [{"motivo": nota, "re_auditado": False}]}
    json.dump(seal, open(ev(pid, "sello.json"), "w"), indent=1)
    print(f"LEGACY seal {pid}: sha {cur[:12]}; {nota}")


def cmd_registrar(pid, fase, seg, nota=""):
    os.makedirs(P("metricas"), exist_ok=True)
    f = P("metricas", "ciclos.csv")
    new = not os.path.exists(f)
    with open(f, "a") as fh:
        if new:
            fh.write("fecha,video,fase,segundos,nota\n")
        fh.write(f"{datetime.datetime.now().isoformat(timespec='seconds')},{pid},{fase},{seg},{nota}\n")


def cmd_importar(pid, n, salida):
    last = ""
    for line in open(salida):
        try:
            d = json.loads(line)
        except Exception:
            continue
        m = d.get("message", {})
        if m.get("role") == "assistant" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if not isinstance(b, dict):
                    continue
                t = b.get("text", "") if b.get("type") == "text" else (b.get("input", {}) or {}).get("message", "") if b.get("type") == "tool_use" else ""
                if isinstance(t, str) and "VEREDICTO" in t:
                    last = t
    os.makedirs(ev(pid, "auditor"), exist_ok=True)
    open(ev(pid, "auditor", f"informe-{n}.md"), "w").write(last)
    print(f"Imported report {n}: {len(last)} characters")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(0)
    c = a[0]
    if c == "hash":
        print(sha(block_of(a[1])))
    elif c == "cola":
        cmd_cola(a[1:])
    elif c == "snapshot":
        cmd_snapshot(a[1])
    elif c == "medir":
        cmd_medir(a[1])
    elif c == "comparar":
        cmd_comparar(a[1], a[2])
    elif c == "brief":
        cmd_brief(a[1], a[2])
    elif c == "consolidar":
        cmd_consolidar(a[1], a[2])
    elif c == "sello":
        cmd_sello(a[1], a[2])
    elif c == "verificar":
        cmd_verificar(a[1])
    elif c == "autorizar-edicion":
        cmd_autorizar(a[1], a[2])
    elif c == "sello-legado":
        cmd_sello_legado(a[1], a[2], a[3])
    elif c == "registrar":
        cmd_registrar(a[1], a[2], a[3], a[4] if len(a) > 4 else "")
    elif c == "importar":
        cmd_importar(a[1], a[2], a[3])
    else:
        print(__doc__); sys.exit(1)
