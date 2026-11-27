#!/usr/bin/env python3
"""Orquestación del ciclo generar → validar → auditar → corregir → sellar (sin IA; solo bookkeeping fiable).

Subcomandos (todos: python3 tools/ciclo.py <cmd> <id> ...):
  snapshot <id>                guarda la versión actual del bloque del prompt (versiones/vN.md + sha) y ejecuta el lint
  brief <id> <n>               genera los ENCARGOS del auditor: fase A ciega (encargo-<n>a.txt, sin prompt) y fase B (encargo-<n>.txt) + afirmaciones-<n>.md
  consolidar <id> <n>          fusiona lint + informe del auditor (auditor/informe-<n>.md) en correcciones-<n>.md; acumula observaciones.md
  sello <id> <n>               sella la versión aprobada SOLO si el informe aprobó EXACTAMENTE este texto (sha) y el lint no tiene errores
  verificar <id>               comprueba antes de entregar que el prompt actual es el sellado
  autorizar-edicion <id> "m"   registra una edición pedida por el usuario DESPUÉS de la aprobación (queda marcada como NO re-auditada)
  sello-legado <id> <n> "nota"  sella un prompt aprobado antes de existir el control de sha (marcado como legado)\n  registrar <id> <fase> <s>    añade una fila a metricas/ciclos.csv
  medir <id>                   medición objetiva de personas (detector) + trayectorias automáticas orientativas → evidencia/<id>/medidas/
  comparar <id> <n>            compara el registro visual del generador con el del auditor (a ciegas) y con las medidas
  hash <id|ruta.md>            muestra el sha256 del bloque del prompt
  cola [agregar|iniciar|terminar|entregar|fallo <id> [429]|reanudar|estado] [ids]  cola: 1 video activo; con 3 listos se espera a que se pida el último; un 429 detiene todo
  importar <id> <n> <salida>   extrae el informe final de un subagente (archivo .output) a auditor/informe-<n>.md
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
            print(f"Sin cambios: igual que v{v} (sha {h[:12]})")
            n = v
            break
    else:
        n = (vs[-1] if vs else 0) + 1
        previo = read(ev(pid, "versiones", f"v{vs[-1]}.md")) if vs else ""
        open(ev(pid, "versiones", f"v{n}.md"), "w").write(b + "\n")
        open(ev(pid, "versiones", f"v{n}.sha"), "w").write(h + "\n")
        print(f"Guardada v{n} (sha {h[:12]})")
        if previo:
            cambios = HF.diff(previo, b)
            print(f"CAMBIOS contra v{vs[-1]} (revisa que sea justo lo que querías cambiar):")
            print("\n".join(cambios) or "  (solo cabecera o espacios)")
    res = LP.lint(pid, root=ROOT) + HF.revisar(pid, b)
    errs = [r for r in res if r[1] == "ERROR"]
    out = "\n".join(f"{c} · {l} · {m}" for c, l, m in res)
    open(ev(pid, f"lint-v{n}.txt"), "w").write(out + "\n")
    print(out or "Lint limpio")
    print(f"LINT: {len(errs)} errores, {len(res)-len(errs)} avisos")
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
        return "camera.txt tiene confianza media baja: mide la cámara tú con un objeto fijo (no te fíes de la tabla)."
    return ""


MODE_TXT = {
    "COMPLETA": ("Observa el video SIN leer aún el prompt y haz tus notas independientes (tiempos, lados, manos, cámara, audio) antes de comparar. "
                 "Mide la cámara con un objeto fijo."),
    "DELTA": ("Modo DELTA: (1) observa el video para TODO lo que cambió (ver CAMBIOS), para todo lo que el usuario corrigió (ver SOLICITUD) y para los "
              "elementos marcados NO VERIFICABLE o 'solo generador' en observaciones.md; (2) de observaciones.md reutiliza solo lo marcado como "
              "verificado por un auditor con evidencia, pero REVERIFICA con fotogramas propios al menos 3 afirmaciones elegidas por ti (distintas de "
              "las cambiadas) y TODAS las que contradigan lo que ves; si una reverificación falla, NO pases a COMPLETA: repórtalo como hallazgo, detente y el agente principal decide; (3) pasada completa del prompt "
              "contra tus observaciones. Los recortes de rondas anteriores (auditor/…) solo valen tras comprobarlos con la imagen."),
    "PUNTUAL": ("Modo PUNTUAL: observa el video SOLO en los tramos y afirmaciones que el agente principal indica en su encargo (y las que contradigan lo que "
                "veas en esos tramos); mide con fotogramas propios; lo demás queda fuera de alcance, sin marcarlo como fallo."),
}


def timeline_windows(block):
    out = []
    for l in block.splitlines():
        m = re.match(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$", l)
        if m:
            out.append((float(m[1]), float(m[2]), m[3].strip()))
    return out


def ventanas_fase_a(pid, block, mode, la):
    """Ventanas (t0,t1) que el auditor debe observar a ciegas. COMPLETA: todas. DELTA: las cambiadas desde la última versión
    auditada + las que contienen afirmaciones críticas de profundidad/entrada-salida que no tienen medición previa del auditor."""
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
        # un cambio de redacción que no toca movimiento/orientación/cámara/entradas no exige re-observar a ciegas (auditoría puntual)
        nuevos_esp = any(it["ventana"] == (a_, b_) and it["texto"] not in antes and set(it["categorias"]) & ESPACIALES for it in items)
        cambiada = (a_, b_) not in old or (old.get((a_, b_)) != t_ and nuevos_esp)
        cubierta = any(e0 <= a_ + 0.3 and b_ - 0.3 <= e1 for (e0, e1) in medidas_prev)
        if cambiada or (crit_esp and not cubierta):
            obs.append((a_, b_))
        else:
            reus.append((a_, b_))
    return obs, reus


FASE_A = """FASE A — OBSERVACIÓN CIEGA (todavía NO leas el prompt)
VIDEO: {video}
EVIDENCIA: {evd}/ (sheets/, frames/, scenes.txt, camera.txt, transcript.txt, pitch.txt{medidas})
ITERACIÓN: {n}   MODO: {mode}
HERRAMIENTAS (usa las que necesites; el código mide, tú interpretas con sus indicios):
  python3 tools/fotogramas.py {pid} --t 2.0:4.0 --paso 0.25 [--recorte x1,y1,x2,y2] [--cajas] --salida {aud}/tira-X.jpg
        → fotogramas a resolución completa con rejilla en % del encuadre (lee posiciones, no las estimes a ojo) y cajas de personas.
  python3 tools/medir_personas.py {pid}                       (si no existe ya medidas/personas.json)
  python3 tools/trayectoria.py {pid} --pista pN --t0 A --t1 B [--camara-estatica | --ref referencias.json:nombre] --auditor {n}
        → reglas de decisión: lateral / profundidad / indicios / confianza (guarda TA# en auditor/trayectorias-{n}.jsonl). Descarta cajas
          recortadas por el borde. Para una referencia fija a otra profundidad añade --horizonte Y (y del horizonte, 0-1).
PROHIBIDO en esta fase: abrir prompts/, afirmaciones-*, analisis.md, solicitud.md, correcciones-*, informes anteriores,
observaciones*.md, registro-visual.json y medidas/trayectorias.jsonl (son del generador). Sí puedes usar medidas/personas.json y
medidas/auto-trayectorias.md (los produce el código a partir del video). Solo cuentas con el video y la evidencia objetiva. En DELTA puedes releer tu propio auditor/registro-*.json
(son mediciones tuyas, no el análisis del generador) y reutilizar las entradas con medición y confianza media/alta de ventanas
sin cambios.
VENTANAS A OBSERVAR (tiempos; no se te dice qué ocurre en ellas):
{ventanas}
{reutilizadas}
PARA CADA VENTANA identifica TÚ qué sujetos, objetos y movimientos de cámara son relevantes y registra una entrada por acción
importante (plantilla: python3 tools/registro.py plantilla). Reglas de observación:
 1. Separa HECHO (lo que se ve: posición inicial/final en el encuadre con la rejilla, desplazamiento en el encuadre, orientación de
    rostro/torso/extremidades) de INTERPRETACION (lectura probable), INFERENCIA_ESPACIAL (dirección respecto a la cámara) y AMBIGUO.
 2. Desplazamiento de personas/objetos: analiza por separado (a) desplazamiento en el encuadre, (b) orientación del cuerpo, (c) cambio
    de tamaño aparente, (d) posición de los pies y del suelo, (e) distancia al fondo/objetos fijos, (f) movimiento de cámara
    (camera.txt + un objeto fijo), (g) posiciones inicial, intermedia(s) y final. La orientación del cuerpo y «parece que viene hacia
    mí» NO son indicios de trayectoria.
 3. Una dirección categórica respecto a la cámara (acerca/aleja/lateral) exige ≥2 indicios distintos y, si hay desplazamiento, una
    medición de trayectoria.py (TA#). Si no hay evidencia suficiente: profundidad «indeterminada», nivel AMBIGUO y di qué falta.
 4. Mira al menos inicio, mitad y final de cada acción; añade fotogramas intermedios (cada 0.1-0.2 s) si hay ambigüedad. Si la cámara
    se mueve, no confundas su movimiento con el del sujeto (compensa con camera.txt o con una referencia fija a profundidad similar).
 5. Verifica izquierda/derecha del ENCUADRE en la imagen, no por deducción.
 6. ESCENA GLOBAL (R124; lo que hasta ahora no se auditaba y el usuario encontraba en el video generado). ANTES de las ventanas, y en una
    sección «ESCENA GLOBAL» de auditor/observaciones-ciegas-{n}.md, anota: (a) posición FÍSICA de la cámara (pegada a qué mueble o persona,
    altura, ángulo, qué queda casi sobre el lente), (b) plano cenital en ASCII, (c) cuántas unidades hay de cada objeto, (d) para cada acción
    física: ¿accidente, deliberada o reacción? y ¿quién la causa?, (e) qué ya está en movimiento en el primer fotograma y a qué ritmo.
PRESUPUESTO TOTAL DE LA AUDITORÍA (fases A+B): máx. {calls} llamadas a herramientas y {imgs} imágenes/tiras; la fase A gasta como mucho la mitad (recorta a la zona útil, --ancho 300, paso >=0.25 s; mira primero lo que ya exista en {aud}/ y en sheets/). Reutiliza mediciones previas. Si llegas al límite: DETENTE, marca lo pendiente NO_AUDITADA y repórtalo (ver LÍMITES en la fase B).
SALIDA FASE A: {aud}/registro-{n}.json (valida con: python3 tools/registro.py validar {pid} --auditor {n}) y
{aud}/observaciones-ciegas-{n}.md (línea de tiempo breve: expresiones con intensidad 0-4, miradas, audio, cámara). Responde SOLO
«FASE A LISTA: <n entradas>». Después recibirás la fase B; hasta entonces no leas el prompt.
"""

MODE_B = {
    "COMPLETA": ("Con tu registro ciego terminado, lee SOLICITUD, REGLAS y PROMPT y audita. En modo COMPLETA el resto de la observación "
                 "(expresiones, miradas, manos, cámara, audio) ya lo hiciste en la fase A."),
    "DELTA": ("Modo DELTA: de observaciones.md reutiliza solo lo marcado como verificado, pero REVERIFICA con fotogramas propios al menos "
              "3 afirmaciones elegidas por ti (distintas de las cambiadas) y TODAS las que contradigan lo que ves; si una falla, NO amplíes a COMPLETA: repórtalo y detente. "
              "Lo espacial crítico NO se reutiliza sin medición (ver fase A)."),
    "PUNTUAL": ("Modo PUNTUAL: con tu registro ciego de los tramos indicados, lee SOLICITUD, REGLAS y PROMPT y audita SOLO las afirmaciones del alcance "
                "que fija el agente principal; lo demás va como fuera de alcance (no NO_AUDITADA crítica). Lo espacial se mide, no se reutiliza."),
}


import config as _cfg  # project.json (see config.py)

MAX_ITER = int(_cfg.audit("max_audits"))  # audits per video; default 1 (one full Opus audit). CICLO_FORZAR=1 allows one more if the user asks
MAX_ITER_LOTE = {}  # optional per-batch override, e.g. {"batch3": 2}
EXTRA_ITER = {}     # optional per-video override, e.g. {"batch3-v4-r": 1}


def max_iter(pid):
    return MAX_ITER_LOTE.get(pid.split("-")[0], MAX_ITER) + EXTRA_ITER.get(pid, 0)


PRESUPUESTO = {  # (llamadas a herramientas, imágenes) POR AUDITORÍA completa (fase A + fase B); se declara en el encargo y se comprueba en consolidar/sello
    # R102 (4-nov): auditor Opus por defecto → COMPLETA 45/12 (R98 la había subido a 55/16 para Fable; consumo)
    "COMPLETA": (45, 12), "DELTA": (25, 8), "PUNTUAL": (12, 4)}
MAX_VENTANAS_DELTA = int(os.environ.get("CICLO_MAX_VENTANAS", 3))   # ventanas que una auditoría DELTA puede re-observar a ciegas; las demás quedan NO_AUDITADA (no se amplía sola)
MAX_AFIRM_PUNTUAL = int(os.environ.get("CICLO_MAX_AFIRM", 10))   # afirmaciones críticas que una auditoría DELTA/puntual puede revisar; el resto queda NO_AUDITADA
COLA_MAX = int(_cfg.audit("max_parallel"))  # videos audited at the same time (project.json; 1-2 on a Pro plan)
LISTOS_MAX = 3           # prompts ready but not yet delivered before the queue waits for the user (keeps usage in check)
EVID_RX = re.compile(r"\bTA?\d+\b|\bR\d+\b|\b\d+(?:\.\d+)?\s*s\b|fotogramas?|\bframes?\b|\bt=|\btiras?[-\s]?[A-Za-z][\w-]*\b|\bsheet_\d", re.I)


def estados_previos(pid, la, n):
    """{texto de la afirmación: (estado, evidencia)} tomado del informe MÁS RECIENTE que tuvo fila para esa afirmación, siempre que el texto sea idéntico
    en todas las versiones desde la que ese informe auditó (por su sha) hasta la última auditada v{la}: encadena auditorías puntuales sin perder lo ya verificado."""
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
    """Una afirmación crítica solo se hereda si el auditor la dio RESPALDADA con evidencia concreta (la profundidad exige medición TA#/T#)."""
    if estado != "RESPALDADA" or len(resto) < 20 or not EVID_RX.search(resto):
        return False
    return "PROFUNDIDAD" not in categorias or bool(re.search(r"\bTA?\d+\b", resto))


# ---- cola de trabajo (máx. COLA_MAX videos activos; el primer 429 detiene los lanzamientos y no se relanza solo)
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
    """Mensaje de rechazo o None. Orden del usuario: un video a la vez; con LISTOS_MAX listos sin entregar se espera a que pida el último listo."""
    if c["detenida"]:
        return (f"COLA DETENIDA por 429 ({c['detenida']['id']}, {c['detenida']['fecha']}): no se lanzan tareas nuevas ni se relanzan las fallidas. "
                "Informa al usuario (ciclo.py cola estado); solo él autoriza  ciclo.py cola reanudar.")
    if pid in c["activos"] or pid in c["listos"]:
        return None
    if c["espera_ultimo"]:
        return (f"EN ESPERA: hay {LISTOS_MAX} videos listos sin entregar ({', '.join(c['listos'])}). No se empieza {pid} hasta que el usuario pida el último "
                f"listo ({c['espera_ultimo']}); entonces  ciclo.py cola entregar {c['espera_ultimo']}.")
    if len(c["activos"]) >= COLA_MAX:
        return f"COLA LLENA: se trabaja de un video a la vez y ya está activo {', '.join(c['activos'])}. Termínalo (ciclo.py cola terminar <id>) antes de empezar {pid}."
    return None


def cola_guardia(pid):
    """Se llama desde brief: aplica las reglas de la cola y registra el video como activo si es nuevo."""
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
    elif sub == "terminar":  # el prompt queda LISTO (sellado o NO APROBADO) esperando a que el usuario lo pida
        for i in ids:
            c["activos"] = [x for x in c["activos"] if x != i]
            if i not in c["listos"] and i not in c["terminados"]:
                c["listos"].append(i)
            if len(c["listos"]) >= LISTOS_MAX and not c["espera_ultimo"]:
                c["espera_ultimo"] = c["listos"][-1]
    elif sub == "entregar":  # el usuario pidió este video; si era el último listo en espera, se puede seguir con los siguientes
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
    elif sub == "reanudar":  # solo si el usuario lo autoriza
        c["detenida"] = None
    elif sub != "estado":
        sys.exit("uso: ciclo.py cola [agregar|iniciar|terminar|entregar|fallo <id> [429]|reanudar|estado] [ids…]")
    _cola_guardar(c)
    print(f"ACTIVO ({len(c['activos'])}/{COLA_MAX}): {c['activos']}\nLISTOS sin entregar ({len(c['listos'])}/{LISTOS_MAX}): {c['listos']}"
          f"{'  → EN ESPERA hasta que el usuario pida ' + c['espera_ultimo'] if c['espera_ultimo'] else ''}\nENTREGADOS: {c['terminados']}\n"
          f"FALLIDOS: {c['fallidos']}\nPENDIENTES: {c['pendientes']}\nDETENIDA POR 429: {c['detenida'] or 'no'}")


def cmd_brief(pid, n):
    n = int(n)
    if n > max_iter(pid) and not os.environ.get("CICLO_FORZAR"):
        sys.exit(f"LÍMITE: la iteración {n} supera el máximo ({max_iter(pid)} auditorías, R47/R147). No se audita más: "
                 "entrega el último prompt como NO APROBADO con los puntos pendientes del último informe, o pregunta al usuario.")
    cola_guardia(pid)
    b = block_of(pid)
    h = sha(b)
    meta = json.loads(read(ev(pid, "meta.json"), "{}") or "{}")
    prev = sorted(glob.glob(ev(pid, "auditor", "informe-*.md")) + glob.glob(ev(pid, "informe-*.md")))
    mode = os.environ.get("CICLO_MODO", "").upper() or ("COMPLETA" if not prev or n == 1 else "DELTA")  # CICLO_MODO=COMPLETA: auditoría completa pedida por el usuario en una iteración >1
    if mode not in ("COMPLETA", "DELTA", "PUNTUAL"):
        sys.exit(f"CICLO_MODO «{mode}» no válido (COMPLETA, DELTA o PUNTUAL)")
    la = last_audited(pid)
    diff = ""
    if la:
        old = read(ev(pid, "versiones", f"v{la}.md")).splitlines()
        d = list(difflib.unified_diff(old, b.splitlines(), f"v{la} (última auditada)", "actual", lineterm="", n=0))
        diff = "\n".join(d[:150])
    lint = [f"{c} · {l} · {m}" for c, l, m in LP.lint(pid, root=ROOT) if l == "AVISO"]
    rg = sorted(glob.glob(ev(pid, "versiones", "reglas-*.md")), key=os.path.getmtime)
    rules_diff = ""
    if rg:
        d = [l for l in difflib.unified_diff(read(rg[-1]).splitlines(), read(P("reglas-vigentes.md")).splitlines(), "reglas auditadas", "reglas actuales", lineterm="", n=0)
             if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        if d:
            rules_diff = ("REGLAS_NUEVAS_O_CAMBIADAS desde tu última auditoría (verifica CADA UNA contra TODO el prompt, no solo contra lo cambiado):\n" + "\n".join(d[:40]))
    # ---- afirmaciones verificables (lista de control) y ventanas de la fase A
    items = AF.extraer(b)
    antes, hered_sin_tabla, no_hered = set(), 0, 0
    if mode == "DELTA" and la:  # auditoría PUNTUAL: se hereda solo lo que el informe anterior dio RESPALDADA con evidencia concreta
        antes = {it["texto"] for it in AF.extraer(read(ev(pid, "versiones", f"v{la}.md")))}
        prev_est = estados_previos(pid, la, n)
        for it in items:
            if it["texto"] not in antes:
                continue
            if not it["critica"]:
                it["critica"], it["heredada"] = False, True  # no crítica: no cambia la escena; consta como heredada sin tabla
                hered_sin_tabla += 1
            elif it["texto"] in prev_est and evidencia_suficiente(*prev_est[it["texto"]], it["categorias"]):
                it["critica"], it["heredada"] = False, True
            else:
                it["sin_evidencia_previa"] = True  # texto sin cambios, pero sin evidencia suficiente: NO se da por cubierta
                no_hered += 1
    obs_all, reus = ventanas_fase_a(pid, b, mode, la)
    obs, fuera = (obs_all[:MAX_VENTANAS_DELTA], obs_all[MAX_VENTANAS_DELTA:]) if mode == "DELTA" else (obs_all, [])
    sin_fase_a = (mode == "DELTA" and not obs_all)
    visibles = [it for it in items if not it.get("heredada")]
    if mode == "DELTA":  # alcance acotado: cambiadas primero; lo que excede el tope queda NO_AUDITADA (no se amplía sola)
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
                       ventanas=("\n".join(f"  - {a:g}-{b_:g} s" for a, b_ in obs) or "  (ninguna: todo se reutiliza)") +
                                ("\nFUERA DE ALCANCE (tope de ventanas; NO las observes, quedan NO_AUDITADA): " + ", ".join(f"{a:g}-{b_:g}" for a, b_ in fuera) if fuera else ""),
                       reutilizadas=("VENTANAS REUTILIZADAS de tu registro anterior (sin cambios y ya medidas): " +
                                     ", ".join(f"{a:g}-{b_:g}" for a, b_ in reus) + "\n") if reus else "")
    if sin_fase_a:  # nada espacial ni de tiempos cambió: se omite la fase ciega (una sola llamada al auditor)
        if os.path.exists(ev(pid, f"encargo-{n}a.txt")):
            os.remove(ev(pid, f"encargo-{n}a.txt"))
    else:
        open(ev(pid, f"encargo-{n}a.txt"), "w", encoding="utf-8").write(fa)
    conocidos = ER.coincidencias(b, P("metricas", "errores-interpretacion.jsonl"))
    crit = AF.criticas(items)
    cab = ("AUDITORÍA PUNTUAL (iteración >=2, sin fase A: no cambió nada espacial ni de ventanas). Audita SOLO las afirmaciones de la lista (las "
           "modificadas o sin evidencia previa suficiente) contra el video y lo cambiado en CAMBIOS; el resto está heredado de la ronda anterior CON evidencia. No amplíes el alcance."
           if sin_fase_a else
           f"FASE B — AUDITORÍA CONTRA EL PROMPT (tu registro ciego de la fase A ya está escrito: {ev(pid,'auditor','registro-'+str(n)+'.json')})")
    t = f"""{cab}
VIDEO: {meta.get('source','?')}
EVIDENCIA: {ev(pid)}/ (sheets/, frames/, transcript.txt, pitch.txt, scenes.txt, camera.txt{', medidas/' if med else ''})
REGLAS: {P('reglas-vigentes.md')}
SOLICITUD: {ev(pid,'solicitud.md')} (las afirmaciones del usuario son datos a contrastar con el video, no verdades)
HISTORIAL_PETICIONES (R98): {ev(pid,'observaciones-historial.md') if os.path.exists(ev(pid,'observaciones-historial.md')) else 'sin observaciones-historial.md'}; sección superior de {P('traspaso-sesion.md')} (hasta «HISTÓRICO») y las líneas de {pid}; ediciones del usuario sin re-auditar: python3 {P('tools','ciclo.py')} verificar {pid} (empieza por ellas). Lista las peticiones aplicables (fuente → CUMPLIDA | INCUMPLIDA | PARCIAL, cita del prompt); una INCUMPLIDA es BLOQUEANTE.
PROMPT: {P('prompts',pid+'.md')} (audita solo el bloque ``` de «## Prompt»)
PROMPT_SHA256: {h}
ITERACIÓN: {n}
MODO: {mode}
INFORMES_ANTERIORES: {', '.join(prev) or 'ninguno'}
OBSERVACIONES: {ev(pid,'observaciones.md') if os.path.exists(ev(pid,'observaciones.md')) else 'ninguna todavía'}
LINT_PREVIO: el generador ya pasó tools/lint_prompt.py sin errores (estructura, duración, citas del diálogo vs transcripción, R8/R9/R12/R13/R14, respaldo de afirmaciones de profundidad). NO repitas esas comprobaciones; céntrate en fidelidad visual. Avisos del lint: {'; '.join(lint) or 'ninguno'}
{('CÁMARA: '+cam_note(pid)) if cam_note(pid) else ''}
INSTRUCCIONES DEL ENCARGO: {MODE_B[mode]}
PRESUPUESTO: herramientas={calls} imagenes={imgs}   (modo {modo_pres}; total de la auditoría, fase A incluida)
LÍMITES (duros): no superes ese presupuesto ni salgas del alcance (ventanas y afirmaciones de este encargo; no conviertas la auditoría en COMPLETA). Si llegas a un límite o a una afirmación que no puedes verificar dentro de él: DETENTE, asigna NO_AUDITADA a lo pendiente (o INSUFICIENTE/NO_VERIFICABLE si el video no basta), NO apruebes, y en el informe pon la línea exacta «USO: herramientas=<n> imagenes=<m> limite_alcanzado=SI|NO» y la sección NO VERIFICABLE con lo que quedó sin comprobar. Una afirmación visual dudosa o imprecisa NO se da por buena porque su texto no cambió.
INDEPENDENCIA: la coincidencia entre generador y auditor NO es evidencia. El generador tiene su propio registro (evidencia/{pid}/registro-visual.json): léelo DESPUÉS de comparar tu registro ciego con el prompt, y solo para localizar discrepancias; puedes y debes contradecirlo. Toda afirmación crítica de movimiento/profundidad/entrada-salida se respalda con TU medición o fotogramas, no con el registro del generador.
PUNTOS_PARA_EL_USUARIO (R98): lo que no puedas dar por cierto (no medible, ambiguo, dos lecturas, preferencia) NO se aprueba por defecto ni se rechaza: sección «PUNTOS PARA EL USUARIO» con qué/dónde, lo que se ve, opciones A/B con texto en inglés, recomendación y riesgo. No bloquean el veredicto. OMISIONES (modo COMPLETA): recorre las ventanas de verif/ventanas.md una a una y pregunta «¿esto aparece en el prompt?» (personas de fondo, objetos y gestos pequeños, sonidos, entradas/salidas; R70).
AFIRMACIONES: {ev(pid,f'afirmaciones-{n}.md')}  ({len(items)} afirmaciones, {len(crit)} críticas). Asigna a CADA fila crítica un estado: RESPALDADA · CONTRADICHA · INSUFICIENTE · NO_VERIFICABLE con evidencia (fotograma/tiempo/T#/R#). Añade las afirmaciones del prompt que la lista no recoja como A+1… Un prompt no se aprueba con críticas CONTRADICHA o INSUFICIENTE.
"""
    if conocidos:
        t += "PATRONES_DE_ERROR_CONOCIDOS que aparecen en este prompt (pistas para mirar con más cuidado; puedes contradecirlas):\n" + "\n".join(
            f"  - «{frag}»: {ER.resumen(e)}" for e, frag in conocidos) + "\n"
    t += ("COMPROBACIONES_R96 (familias que se repetían; compruébalas en el video, no en el texto): (1) contradicciones internas (perfil vs mirada al fondo, nº de pasos vs desplazamiento medido); "
          "(2) pronombres ambiguos si hay dos o más mujeres; (3) sonidos que la pista no tiene (otras personas, multitud, giros); (4) notas/tabla de riesgos que ya no coinciden con el texto; "
          "(5) objetos del entorno omitidos (R70); (6) jerga que se lea distinto (back foot, far hand).\n")
    fi, lec = ev(pid, "ficha-escena.md"), ev(pid, "lector", "respuestas.md")
    t += ("ESCENA_GLOBAL (R124, PRIMERO y antes del detalle de porcentajes/tiempos): compara tu sección «ESCENA GLOBAL» de la fase A con el prompt: "
          "(1) posición física de la cámara, (2) plano de la escena, (3) recuento de cada objeto y que lo único sea único, (4) causa y mano de cada acción "
          "(accidente ≠ empujar/lanzar), (5) primer fotograma con la acción ya en marcha y ritmo natural, (6) palabras de riesgo (W13 del lint: «shoves», «a few», "
          "«large», «from beside», «brisk») y su lectura literal. Una diferencia en cualquiera de las seis es BLOQUEANTE aunque los % y los tiempos sean exactos.\n")
    if os.path.exists(fi):
        t += f"FICHA_DE_ESCENA (capa A, medida por el generador; es un dato a contrastar, NO evidencia): {fi}\n"
    if os.path.exists(lec):
        t += f"LECTOR_CIEGO (lo que entendería un generador que solo lee el prompt): {lec}. Toda 'palabra dudosa' o 'tuve que inventar' del lector es un posible hallazgo.\n"
    t += f"""FUERA_DE_ALCANCE: {n_fuera} afirmación(es) crítica(s) marcada(s) como tal en la lista por tope de alcance → NO_AUDITADA, sin mirar el video.
SIN_EVIDENCIA_PREVIA: {no_hered} afirmación(es) con texto sin cambios pero sin evidencia suficiente en la auditoría anterior (se auditan dentro del presupuesto).
HEREDADAS_SIN_TABLA: {hered_sin_tabla} afirmación(es) no críticas sin cambios, no verificadas individualmente (constarán así en la entrega).
SALIDA: sigue el formato de tu definición (incluye la sección AFIRMACIONES y, en cada hallazgo, los 5 campos de corrección) EN EL ARCHIVO; tu respuesta final al agente principal son ≤10 líneas (veredicto, sha, nº de hallazgos por severidad, nº de afirmaciones por estado y ruta del informe), sin repetir el informe. Escribe el informe COMPLETO también en {ev(pid,'auditor','informe-'+str(n)+'.md')} (con Bash, heredoc) y añade en él una línea exacta «SHA256_AUDITADO: <sha>» con el sha del bloque que auditaste (compruébalo con: python3 {P('tools','ciclo.py')} hash {pid}). Si el sha no coincide con PROMPT_SHA256, RECHAZADO (versión equivocada). Escribe solo en {aud}/. Mismo criterio de aprobación en toda iteración; NOTAS DE OBSERVACIÓN breves (máx. 25 líneas en modo DELTA).
"""
    if rules_diff:
        t += "\n" + rules_diff + "\n"
    if diff:
        t += f"\nCAMBIOS respecto a la última versión auditada (v{la}):\n{diff}\n"
    open(ev(pid, f"encargo-{n}.txt"), "w", encoding="utf-8").write(t)
    print((f"SIN FASE A (puntual): una sola llamada al auditor con encargo-{n}.txt" if sin_fase_a else
           f"FASE A → {ev(pid, f'encargo-{n}a.txt')}  ({len(obs)} ventana(s) a observar a ciegas, {len(reus)} reutilizada(s))"))
    print(f"FASE B → {ev(pid, f'encargo-{n}.txt')}  ({len(items)} afirmaciones, {len(crit)} críticas; {len(conocidos)} patrón(es) conocido(s))")
    print(f"Invocation: Agent(subagent_type=prompt-auditor, model={_cfg.audit('auditor_model')}, effort={_cfg.audit('auditor_effort')}) "
          "with «Your brief (phase A) is in …a.txt; when done, do phase B with …/encargo-<n>.txt». "
          f"Spot audit: model={_cfg.audit('spot_model')}, effort={_cfg.audit('spot_effort')} (project.json).")


def cmd_medir(pid):
    r = subprocess.run([sys.executable, P("tools", "medir_personas.py"), pid], capture_output=True, text=True)
    print((r.stdout or "").strip())
    if r.returncode:
        print("Medición automática NO disponible:", (r.stderr or "").strip().splitlines()[-1] if r.stderr else "error",
              "\n→ El flujo sigue con anotación manual (fotogramas.py + trayectoria.py --muestras). Declara esta limitación en el informe.")
        sys.exit(0)
    TJ = __import__("trayectoria")
    d = json.load(open(ev(pid, "medidas", "personas.json")))
    cam = TJ.leer_camera(ev(pid, "camera.txt"))
    L = ["# Trayectorias automáticas (ORIENTATIVO: medición por código; verifica con fotogramas.py --cajas)",
         "Ventanas de 1.0 s (paso 0.5 s) por pista. Clase = lateral/profundidad compensadas con camera.txt; «indeterminada» = evidencia insuficiente o "
         "cámara que contamina la profundidad. Nada de esto sustituye a mirar el video.", ""]
    for pk, info in d["pistas"].items():
        if info["n"] < 4:
            continue
        ms = TJ.muestras_de_pista(pid, pk)
        L.append(f"## {pk}  ({info['t_ini']:.2f}-{info['t_fin']:.2f} s, {info['n']} muestras)")
        t = info["t_ini"]
        while t + 0.9 <= info["t_fin"] + 1e-6:
            r = TJ.clasificar(ms, None, cam or None, False, t, t + 1.0)
            L.append(f"- {t:.1f}-{t+1.0:.1f}s: **{r['clase']}** (lateral={r['lateral']}, profundidad={r['profundidad']}, confianza={r['confianza']}) "
                     f"{'; '.join(r['avisos'][:1])}")
            t += 0.5
        L.append("")
    open(ev(pid, "medidas", "auto-trayectorias.md"), "w", encoding="utf-8").write("\n".join(L))
    print(f"→ {ev(pid,'medidas','auto-trayectorias.md')}")


def protocolo_v2(pid, n):
    return os.path.exists(ev(pid, f"afirmaciones-{n}.json"))


def comprobar_presupuesto(pid, n, informe):
    """Límites de consumo declarados en el encargo (PRESUPUESTO: herramientas=N imagenes=M) frente a lo declarado por el auditor («USO: …») y a las
    imágenes que realmente dejó en auditor/. Lo verificable en código: el informe debe declarar el uso, no excederlo, y no haber llegado al límite.
    Lo NO verificable en código: que el recuento de llamadas sea veraz (lo informa el propio auditor)."""
    enc = read(ev(pid, f"encargo-{n}.txt"))
    m = re.search(r"^PRESUPUESTO:\s*herramientas=(\d+)\s+imagenes=(\d+)", enc, re.M)
    if not m:
        return [], ["Encargo sin PRESUPUESTO (generado antes de los límites duros): consumo no comprobado"]
    lim_h, lim_i = int(m[1]), int(m[2])
    u = re.search(r"^\W*USO:\s*herramientas=(\d+)\s+imagenes=(\d+)\s+limite_alcanzado=(SI|NO)", informe, re.M | re.I)
    errs, avs = [], []
    if not u:
        errs.append(f"[PRESUPUESTO] El informe no declara «USO: herramientas=<n> imagenes=<m> limite_alcanzado=SI|NO» (límites: {lim_h} / {lim_i}); consumo sin comprobar")
    else:
        if int(u[1]) > lim_h or int(u[2]) > lim_i:
            errs.append(f"[PRESUPUESTO EXCEDIDO] herramientas {u[1]}/{lim_h}, imágenes {u[2]}/{lim_i}: la auditoría rebasó su límite")
        if u[3].upper() == "SI":
            errs.append("[AUDITORÍA INCOMPLETA] el auditor alcanzó el límite y detuvo la auditoría: lo pendiente consta como NO_AUDITADA/NO VERIFICABLE; no se declara satisfactoria")
    t0 = min(os.path.getmtime(f) for f in (ev(pid, f"encargo-{n}.txt"), ev(pid, f"encargo-{n}a.txt")) if os.path.exists(f))
    hechas = [f for f in glob.glob(ev(pid, "auditor", "*")) if f.lower().endswith((".jpg", ".jpeg", ".png")) and os.path.getmtime(f) >= t0 - 2]
    if len(hechas) > lim_i:
        errs.append(f"[PRESUPUESTO EXCEDIDO] {len(hechas)} imágenes generadas en auditor/ para esta iteración (límite {lim_i})")
    return errs, avs


def comprobar_protocolo(pid, n, informe):
    """(errores, avisos) del protocolo v2: tabla de afirmaciones completa, sin críticas contradichas/insuficientes, registro ciego válido
    y sin conflictos bloqueantes entre registros y medidas."""
    errs, avs = [], []
    items = json.loads(read(ev(pid, f"afirmaciones-{n}.json"), "[]") or "[]")
    crit = [it["id"] for it in items if it["critica"]]
    tabla = AF.leer_tabla_auditor(informe)
    faltan = [i for i in crit if i not in tabla]
    if faltan:
        errs.append(f"[PROTOCOLO] El informe no asigna estado a {len(faltan)} afirmación(es) crítica(s): {', '.join(faltan[:12])}{'…' if len(faltan) > 12 else ''}")
    for i in crit:
        if i in tabla and tabla[i][0] in ("CONTRADICHA", "INSUFICIENTE"):
            texto = next((it["texto"] for it in items if it["id"] == i), "")
            errs.append(f"[AFIRMACIÓN {tabla[i][0]}] {i}: «{texto[:140]}» — {tabla[i][1][:200]}")
        elif i in tabla and tabla[i][0] == "NO_AUDITADA":
            texto = next((it["texto"] for it in items if it["id"] == i), "")
            errs.append(f"[AUDITORÍA INCOMPLETA] {i} NO_AUDITADA: «{texto[:140]}» (no se miró por límite o alcance; no se da por verificada)")
        elif i in tabla and tabla[i][0] == "NO_VERIFICABLE":
            avs.append(f"{i} NO_VERIFICABLE (debe constar en la sección NO VERIFICABLE)")
    e3, a3 = comprobar_presupuesto(pid, n, informe)
    errs += e3
    avs += a3
    pa = ev(pid, "auditor", f"registro-{n}.json")
    if not os.path.exists(ev(pid, f"encargo-{n}a.txt")):
        return errs, avs  # auditoría puntual (sin fase A): solo la tabla de afirmaciones modificadas
    if not os.path.exists(pa):
        errs.append(f"[PROTOCOLO] Falta el registro ciego del auditor ({pa}): la fase A no se hizo")
    else:
        e2, _ = RG.validar(pid, pa)
        errs += [f"[REGISTRO AUDITOR] {x}" for x in e2]
        gen = RG.cargar(ev(pid, "registro-visual.json"))
        if gen is not None:
            for r in RG.comparar(gen, RG.cargar(pa), RG.medidas(pid)):
                (errs if r["nivel"] == "BLOQUEANTE" else avs).append(f"[{r['tipo']}] {r['msg']}")
        else:
            avs.append("No hay registro-visual.json del generador: no se pudo comparar registros")
    return errs, avs


def cmd_comparar(pid, n):
    errs, avs = comprobar_protocolo(pid, n, read(report_path(pid, n)) if glob.glob(ev(pid, "auditor", f"informe-{n}.md")) else "")
    for x in errs:
        print("ERROR ·", x)
    for x in avs:
        print("AVISO ·", x)
    print(f"comparar {pid} #{n}: {len(errs)} error(es), {len(avs)} aviso(s)")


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
    sys.exit(f"No hay informe del auditor para la iteración {n} (esperado: {ev(pid,'auditor','informe-'+str(n)+'.md')})")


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
    out = [f"# Correcciones consolidadas — {pid} — iteración {n}", "",
           (f"**AUDITORÍA INCOMPLETA / FUERA DE PRESUPUESTO: no se declara satisfactoria ni se sella.** {len(incompleta)} punto(s) sin verificar (sección «NO VERIFICADO»). "
            "No se amplía sola: decide el agente principal o el usuario.") if incompleta else "",
           f"Veredicto del auditor: **{veredicto}**  ·  sha auditado: {shaa[1][:12] if shaa else 'NO INDICADO'}  ·  sha actual: {cur[:12]}",
           "" if (shaa and shaa[1] == cur) else "**AVISO: el texto actual no es el que auditó el auditor.**", "",
           "## A corregir (todo en UNA sola pasada; conserva «LO QUE ESTÁ BIEN»)", ""]
    n_i = 0
    for e in lint:
        n_i += 1
        out.append(f"{n_i}. [LINT] {e}")
    for g in graves:
        n_i += 1
        out.append(f"{n_i}. [AUDITOR] {g.strip()}")
    n_lit = sum(1 for g in graves if LITERAL_RX.search(g))
    if graves:
        out.insert(out.index("## A corregir (todo en UNA sola pasada; conserva «LO QUE ESTÁ BIEN»)") + 1,
                   f"_Hallazgos del auditor con instrucción literal («X» por «Y» / quitar «X»): {n_lit} de {len(graves)} → aplícalos con Edit el agente principal, sin reanudar al generador. "
                   "Solo los que exigen reobservar el video justifican reanudarlo._")
    for e in proto_errs:
        n_i += 1
        out.append(f"{n_i}. {e}")
    if not n_i:
        out.append("(nada obligatorio)")
    out += ["", "## Menores (opcionales; aplícalos si no riesgan regresiones)", ""] + ([m.strip() + "\n" for m in menores] or ["(ninguno)"])
    if incompleta:
        out += ["", "## NO VERIFICADO (límite de consumo o alcance)", ""] + [f"- {x}" for x in incompleta]
    if proto_avs:
        out += ["", "## Avisos del protocolo", ""] + [f"- {x}" for x in proto_avs]
    if graves or proto_errs:
        out += ["", "## Aprendizaje", "", "Cada hallazgo confirmado como error de interpretación debe registrarse (y, si es un patrón, con su disparador) con "
                "`python3 tools/errores.py add --json '{…}'` (campos en tools/errores.py) una vez comprobado en fotogramas (R18)."]
    out += ["", "## NO TOCAR", "", parts.get("LO QUE", "(no indicado)"), "", "## NO VERIFICABLE", "", parts.get("NO VER", "(no indicado)")]
    puntos = "\n".join(parts.get("PUNTOS", "").splitlines()[1:]).strip()  # sin la línea de cabecera
    if puntos:  # R98: el agente principal los pregunta al usuario antes de entregar (R82e/R94); no bloquean el sello
        out += ["", "## PUNTOS PARA EL USUARIO (preguntar antes de entregar; no bloquean)", "", puntos]
    pet = parts.get("PETICI", "")
    incum = [l for l in pet.splitlines() if re.search(r"INCUMPLIDA", l)]
    if incum:
        out += ["", "## PETICIONES DEL USUARIO INCUMPLIDAS (bloqueantes)", ""] + incum
    open(ev(pid, f"correcciones-{n}.md"), "w").write("\n".join(out) + "\n")
    notas = f"<!-- Iteración {n}, sha {shaa[1][:12] if shaa else '?'} · notas del auditor: afirmaciones con evidencia propia; reutilizables solo con las reglas del MODO DELTA -->\n" + parts.get("NOTAS ", "") + "\n"
    open(ev(pid, "observaciones.md"), "w").write(notas)  # solo la última; el resto va al historial
    with open(ev(pid, "observaciones-historial.md"), "a") as f:
        f.write("\n\n" + notas)
    import shutil
    shutil.copy(P("reglas-vigentes.md"), ev(pid, "versiones", f"reglas-{n}.md"))  # reglas vigentes cuando se auditó
    if shaa:
        v = None
        for x in versions(pid):
            if read(ev(pid, "versiones", f"v{x}.sha")).strip() == shaa[1]:
                v = x
        if v:
            open(ev(pid, "versiones", f"auditado-v{v}"), "w").write(f"iteración {n}\n")
    print("\n".join(out))
    print(f"\n→ guardado en {ev(pid,f'correcciones-{n}.md')}  (graves: {len(graves)}, lint: {len(lint)}, protocolo: {len(proto_errs)}, menores: {len(menores)})")


def cmd_sello(pid, n):
    txt = read(report_path(pid, n))
    if not re.search(r"VEREDICTO:\s*APROBADO\b", txt):
        sys.exit("El informe no es APROBADO: no se sella.")
    shaa = re.search(r"SHA256_AUDITADO:\s*([0-9a-f]{64})", txt)
    cur = sha(block_of(pid))
    if not shaa or shaa[1] != cur:
        sys.exit(f"NO SE SELLA: el auditor aprobó {shaa[1][:12] if shaa else 'sin indicar sha'} y el texto actual es {cur[:12]}. "
                 "Re-audita esta versión (o usa autorizar-edicion si es un cambio pedido por el usuario).")
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("NO SE SELLA: el lint tiene errores:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    proto = "protocolo v2 (fase A ciega + tabla de afirmaciones)" if protocolo_v2(pid, n) else "protocolo anterior (sin fase ciega ni tabla de afirmaciones)"
    if protocolo_v2(pid, n):
        pe, _pa = comprobar_protocolo(pid, n, txt)
        if pe:
            sys.exit("NO SE SELLA: el protocolo de auditoría no se cumple:\n" + "\n".join(pe))
    cmd_snapshot_quiet(pid)
    seal = {"protocolo": proto, "sha": cur, "iteracion": int(n), "fecha": datetime.datetime.now().isoformat(timespec="seconds"), "ediciones": []}
    json.dump(seal, open(ev(pid, "sello.json"), "w"), indent=1)
    body = f"# Auditoría {pid} — APROBADO por el auditor (iteración {n}) · sha {cur[:12]}\n\n" + txt + "\n\n---\n\n" + read(P("prompts", pid + ".md"))
    open(P("auditorias", pid + ".md"), "w").write(body)
    print(f"SELLADO {pid}: sha {cur[:12]} (iteración {n}; {proto}) → auditorias/{pid}.md")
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
        sys.exit(f"{pid}: SIN SELLO (no aprobado por el auditor). No lo entregues como aprobado.")
    if cur == s["sha"]:
        ed = s.get("ediciones", [])
        print(f"{pid}: OK, el prompt coincide con el sellado (sha {cur[:12]})." + (f" OJO: {len(ed)} edición(es) del usuario NO re-auditadas: {'; '.join(e['motivo'] for e in ed)}" if ed else ""))
        return
    old = None
    for v in versions(pid):
        if read(ev(pid, "versiones", f"v{v}.sha")).strip() == s["sha"]:
            old = read(ev(pid, "versiones", f"v{v}.md")).splitlines()
    print(f"{pid}: ¡DISTINTO del sellado! sellado {s['sha'][:12]} vs actual {cur[:12]}")
    if old:
        print("\n".join(list(difflib.unified_diff(old, block_of(pid).splitlines(), "sellado", "actual", lineterm="", n=0))[:60]))
    sys.exit(1)


def cmd_autorizar(pid, motivo):
    s = json.loads(read(ev(pid, "sello.json"), "{}") or "{}")
    if not s:
        sys.exit("No hay sello previo: audita y sella primero.")
    cmd_snapshot_quiet(pid)
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("Lint con errores:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    cur = sha(block_of(pid))
    s.setdefault("ediciones", []).append({"motivo": motivo, "sha_anterior": s["sha"], "sha": cur,
                                          "fecha": datetime.datetime.now().isoformat(timespec="seconds"), "re_auditado": False})
    s["sha"] = cur
    json.dump(s, open(ev(pid, "sello.json"), "w"), indent=1)
    print(f"Edición registrada (NO re-auditada): {motivo}  sha {cur[:12]}")


def cmd_sello_legado(pid, n, nota):
    """Sella un prompt aprobado ANTES de existir el control de sha (sin SHA256_AUDITADO en el informe). Queda marcado como legado."""
    cmd_snapshot_quiet(pid)
    errs = [r for r in LP.lint(pid, root=ROOT) if r[1] == "ERROR"]
    if errs:
        sys.exit("Lint con errores:\n" + "\n".join(f"{c} {m}" for c, l, m in errs))
    cur = sha(block_of(pid))
    seal = {"sha": cur, "iteracion": int(n), "legado": True, "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
            "ediciones": [{"motivo": nota, "re_auditado": False}]}
    json.dump(seal, open(ev(pid, "sello.json"), "w"), indent=1)
    print(f"Sello LEGADO {pid}: sha {cur[:12]}; {nota}")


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
    print(f"Importado informe {n}: {len(last)} caracteres")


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
