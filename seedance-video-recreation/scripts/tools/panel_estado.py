"""Estado del proyecto en JSON para el panel de Claude Code (mod seedance-panel).

Uso:  py -X utf8 tools/panel_estado.py [--lote N] [--con-prompt] | --lint <id>...   (por defecto el texto del prompt va vacío: pesa ~13 KB por video;
      el panel lo pide aparte con  --prompt <id>  cuando se abre o se copia un video)
      --entrega <id>          texto de evidencia/<id>/entrega.md (el resumen en español de la entrega)
      --copiado <id>          guarda el texto actual como «lo que copiaste» (evidencia/<id>/copia-panel.txt)
      --cambios <id> [sha12]  JSON con las frases que cambiaron respecto a tu copia (o a la versión guardada con ese sha, o a la
                              versión anterior), cada una con su traducción al español si está el traductor de la hoja de revisión
Sale por stdout: {"lote", "lotes", "cola", "videos": [...]}. Solo escribe cachés en evidencia/<id>/ (lint, copia, traducciones).
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ciclo as C  # noqa: E402

ID_RX = re.compile(r"^lote(\d+)-v(\d+)(-r\d*)?$")


def _catalogo():
    """{id: entrada} de catalogo/catalogo.json. Una entrada puede traer «lote» y «num» propios (R136: campaña del sábado,
    videos de los lotes 17 y 18 reagrupados en el 19 sin renombrar ids); si no, vale el lote y número del id."""
    try:
        with open(C.P("catalogo", "catalogo.json"), encoding="utf-8") as f:
            return {e["id"]: e for e in json.load(f)}
    except (OSError, ValueError, KeyError):
        return {}


CAT = _catalogo()


def lote_num(pid):
    lm = ID_RX.match(pid)
    e = CAT.get(pid, {})
    return int(e.get("lote") or lm[1]), int(e.get("num") or lm[2])


def etapa(pid, sello, entregado):
    """Progreso del ciclo de auditoría según los archivos que existen (máx. C.MAX_ITER auditorías)."""
    e = lambda *a: os.path.exists(C.ev(pid, *a))  # noqa: E731
    mx = C.max_iter(pid) if hasattr(C, "max_iter") else C.MAX_ITER
    if sello:
        it = sello.get("iteracion", mx)
        mx = max(mx, it)  # auditorías forzadas por el usuario (CICLO_FORZAR) superan el máximo
        return {"iter": it, "max": mx, "pct": 100, "etapa": f"Sellado en la auditoría {it} de {mx}"}
    n = 0
    for k in range(1, 10):
        if e(f"encargo-{k}.txt") or e(f"encargo-{k}a.txt") or e("auditor", f"informe-{k}.md"):
            n = k
    if n == 0:
        if entregado:
            return {"iter": 0, "max": mx, "pct": 100, "etapa": "Entregado sin auditoría"}
        hay_prompt = os.path.exists(C.P("prompts", pid + ".md"))
        return {"iter": 0, "max": mx, "pct": 10 if hay_prompt else 0, "etapa": "Borrador (sin auditar)" if hay_prompt else "Preparando"}
    mx = max(mx, n)
    base = (n - 1) / mx * 100
    tramo = 100 / mx
    if e(f"correcciones-{n}.md"):
        frac, txt = 0.9, "consolidada"
    elif e("auditor", f"informe-{n}.md"):
        frac, txt = 0.75, "informe listo"
    elif e("auditor", f"registro-{n}.json"):
        frac, txt = 0.45, "fase B (con el prompt)"
    else:
        frac, txt = 0.15, "fase A (ciega)"
    pct = round(base + tramo * frac)
    if entregado:
        return {"iter": n, "max": mx, "pct": 100, "etapa": f"Entregado tras la auditoría {n} de {mx}"}
    return {"iter": n, "max": mx, "pct": pct, "etapa": f"Auditoría {n} de {mx} · {txt}"}


AFIRM_RX = re.compile(r"^\|\s*(A\+?\d+)\s*\|\s*(?:(?:S[ÍI]|NO)\s*\|\s*)?([A-Z_]+)\s*(?:\([^)]*\))?\s*\|", re.M)  # tabla Opus (A|estado) y Fable (A|crítica|estado (matiz))


def fidelidad(pid, cur_sha):
    """Fidelidad al video según la tabla AFIRMACIONES del último informe del auditor (protocolo v2).

    pct = respaldadas / (respaldadas + contradichas + insuficientes). Si el prompt cambió después de esa auditoría
    (sha distinto), las contradichas e insuficientes cuentan como «corregidas sin re-auditar» (parte rayada de la barra).
    Sin informe o sin tabla: None (la barra queda vacía con «—»)."""
    informes = glob.glob(C.ev(pid, "auditor", "informe-[0-9]*.md"))
    if not informes:
        return None
    num = lambda p: int(re.search(r"informe-(\d+)\.md$", p)[1])  # noqa: E731
    path = max(informes, key=num)
    txt = C.read(path)
    m = re.search(r"SHA256_AUDITADO:\s*([0-9a-f]{64})", txt)
    auditada = bool(m and cur_sha and m[1] == cur_sha)
    cnt = {}
    for row in AFIRM_RX.finditer(txt):
        cnt[row[2]] = cnt.get(row[2], 0) + 1
    resp, contr, insuf = cnt.get("RESPALDADA", 0), cnt.get("CONTRADICHA", 0), cnt.get("INSUFICIENTE", 0)
    evaluadas = resp + contr + insuf
    return {
        "pct": round(100 * resp / evaluadas) if evaluadas else None,
        "auditada": auditada, "iter": num(path), "evaluadas": evaluadas,
        "respaldadas": resp, "contradichas": contr, "insuficientes": insuf,
        "no_verificables": cnt.get("NO_VERIFICABLE", 0), "no_auditadas": cnt.get("NO_AUDITADA", 0),
        "corregidas": 0 if auditada else contr + insuf,
    }


def lint_cache(pid, cur12):
    """Resultado del lint guardado para este texto exacto (evidencia/<id>/lint-panel.json) o None si falta o está viejo."""
    try:
        with open(C.ev(pid, "lint-panel.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("sha") == cur12 else None
    except (OSError, ValueError):
        return None


def lintear(pid):
    """Corre el lint (~0,5 s) y lo guarda por sha. Devuelve el resumen."""
    import lint_prompt as LP
    try:
        block = C.block_of(pid)
    except Exception:  # noqa: BLE001
        block = ""
    cur12 = C.sha(block)[:12] if block else ""
    d = lint_cache(pid, cur12)
    if d:
        return d
    try:
        res = LP.lint(pid, root=C.ROOT)
    except Exception as err:  # noqa: BLE001
        res = [("LINT", "ERROR", f"el lint falló: {err}")]
    errs = [r for r in res if r[1] == "ERROR"]
    d = {"sha": cur12, "errores": len(errs), "avisos": len(res) - len(errs), "items": [f"{c}: {m}"[:160] for c, l, m in errs][:6]}
    try:
        with open(C.ev(pid, "lint-panel.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass
    return d


def veredictos():
    """{id: {"veredicto", "corregido"}} del último intento de cada video en catalogo/resultados.json (el registro del panel
    Resultados; tools/resultados.py). Solo lectura."""
    try:
        with open(C.P("catalogo", "resultados.json"), encoding="utf-8") as f:
            d = json.load(f)
        out = {}
        for vid, e in (d.get("videos") or {}).items():
            its = e.get("intentos") or []
            if its and its[-1].get("veredicto"):
                out[vid] = {"veredicto": its[-1]["veredicto"], "corregido": bool(its[-1].get("corregido"))}
        return out
    except (OSError, ValueError, AttributeError):
        return {}


VER = veredictos()


def original(pid):
    """Ruta del video original (meta.json → source) si el archivo sigue ahí; si no, cadena vacía."""
    try:
        src = json.loads(C.read(C.ev(pid, "meta.json"), "{}") or "{}").get("source", "")
        return src if src and os.path.exists(src) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def _norm(texto):
    """El texto como lo deja C.block_of: sin espacios al final de cada línea ni líneas vacías en los extremos."""
    return "\n".join(l.rstrip() for l in texto.strip().splitlines())


def frases(texto):
    """Las frases de un bloque, línea por línea (mismo corte que la hoja de revisión)."""
    import revision as RV
    out = []
    for l in texto.splitlines():
        if l.strip():
            out.extend(RV.split_sentences(l.strip()))
    return out


def base_de_cambios(pid, actual, sha12=""):
    """(texto, etiqueta) contra el que se compara el prompt actual, o ("", motivo) si no hay con qué.
    1) lo que copiaste desde el panel (copia-panel.txt); 2) la versión guardada cuyo sha empieza por sha12 (lo que el panel
    recuerda que copiaste antes de existir la copia); 3) la última versión guardada distinta del texto actual."""
    copia = _norm(C.read(C.ev(pid, "copia-panel.txt")))
    if copia:
        return copia, "tu última copia"
    vs = C.versions(pid) if os.path.isdir(C.ev(pid)) else []
    textos = {n: _norm(C.read(C.ev(pid, "versiones", f"v{n}.md"))) for n in vs}
    if sha12:
        for n in reversed(vs):
            guardado = C.read(C.ev(pid, "versiones", f"v{n}.sha")).strip()
            if textos[n] and (C.sha(textos[n]).startswith(sha12) or guardado.startswith(sha12)):
                return textos[n], f"tu copia (versión {n})"
    for n in reversed(vs):
        if textos[n] and textos[n] != actual:
            return textos[n], f"la versión anterior guardada (v{n})"
    return "", "No hay una versión anterior con la que comparar."


def comparar(antes, ahora):
    """Grupos de frases que cambiaron entre dos textos: [{"antes": [...], "ahora": [...]}] en el orden del texto."""
    import difflib
    a, b = frases(antes), frases(ahora)
    return [{"antes": a[i1:i2], "ahora": b[j1:j2]}
            for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]


MAX_GRUPOS = 30


def cambios(pid, sha12=""):
    """Qué cambió en el prompt respecto a lo que copiaste. Las frases van en inglés (literales) y en español (traductor de la
    hoja de revisión, misma caché); sin traductor, «es» va vacío y el panel muestra el inglés."""
    try:
        actual = C.block_of(pid)
    except Exception:  # noqa: BLE001
        return {"base": "", "cambios": [], "total": 0, "aviso": "No se pudo leer el prompt."}
    base, etq = base_de_cambios(pid, actual, sha12)
    if not base:
        return {"base": "", "cambios": [], "total": 0, "aviso": etq}
    grupos = comparar(base, actual)
    aviso, trad = "", {}
    todas = [f for g in grupos[:MAX_GRUPOS] for f in g["antes"] + g["ahora"]]
    if todas:
        try:
            import revision as RV
            trad, av = RV.traducir(todas, C.ev(pid, "revision-cache.json"))
            aviso = "Sin traductor: las frases van en inglés." if av else ""
        except Exception:  # noqa: BLE001
            aviso = "Sin traductor: las frases van en inglés."
    par = lambda f: {"en": f, "es": trad.get(f, "")}  # noqa: E731
    return {"base": etq, "total": len(grupos), "aviso": aviso,
            "cambios": [{"antes": [par(f) for f in g["antes"]], "ahora": [par(f) for f in g["ahora"]]} for g in grupos[:MAX_GRUPOS]]}


def pendientes():
    try:
        import pendientes as PE
        out = []
        for e in PE.cargar():
            if not (e["estado"] == "abierto" or (e["estado"] == "resuelto" and not e.get("aplicado"))):
                continue
            pid = e["video"]
            try:
                lote, num = lote_num(pid)
                m = re.match(r"#\s*(.+)", C.read(C.P("prompts", pid + ".md")))
                e = {**e, "lote": lote, "num": num, "codigo": CAT.get(pid, {}).get("codigo", ""), "titulo": m[1].strip() if m else "", "original": original(pid)}
            except Exception:  # noqa: BLE001
                pass
            out.append(e)
        return out
    except Exception:  # noqa: BLE001
        return []


def _tema_windows():
    """Tema de aplicaciones de Windows: «claro» u «oscuro» (sin dato: oscuro)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "claro" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "oscuro"
    except Exception:  # noqa: BLE001
        return "oscuro"


def tema_de_config(texto):
    """El tema que dice el config.json de la app Claude: «claro», «oscuro» o None si sigue al sistema o no lo dice."""
    try:
        modo = str(json.loads(texto).get("userThemeMode", "")).lower()
    except (ValueError, AttributeError):
        return None
    return {"light": "claro", "dark": "oscuro"}.get(modo)


def tema_app():
    """«oscuro» o «claro»: el tema de la app Claude de escritorio (su config.json, clave userThemeMode) y, si la app sigue
    al sistema o no se encuentra su configuración, el de Windows. El vidrio del panel es transparente y elige la letra
    (blanca u oscura) con este dato; el usuario puede fijarlo a mano en el panel. Solo lectura.
    (15-nov: se guiaba solo por Windows; el usuario tiene Windows en oscuro y la app en claro, y el panel salió en blanco
    sobre blanco.)"""
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    rutas = glob.glob(os.path.join(local, "Claude-Data", "*", "config.json")) + [os.path.join(roaming, "Claude", "config.json")]
    rutas = sorted((r for r in rutas if os.path.isfile(r)), key=os.path.getmtime, reverse=True)
    for r in rutas:
        try:
            with open(r, encoding="utf-8", errors="replace") as f:
                t = tema_de_config(f.read())
        except OSError:
            continue
        if t:
            return t
    return _tema_windows()


def consumo():
    """Resumen del consumo del agente principal en la transcripción más reciente del proyecto (solo lectura)."""
    try:
        fs = glob.glob(os.path.expanduser("~/.claude/projects/*seedance*/*.jsonl"))
        f = max(fs, key=os.path.getmtime)
        msgs = {}
        with open(f, encoding="utf-8", errors="replace") as fh:
            for l in fh:
                if '"role":"assistant"' not in l:
                    continue
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                m = d.get("message")
                if not isinstance(m, dict):
                    continue
                u = m.get("usage") or {}
                k = m.get("id") or d.get("uuid")
                if k not in msgs or u.get("output_tokens", 0) >= msgs[k].get("output_tokens", 0):
                    msgs[k] = u
        t = lambda k: sum(u.get(k, 0) or 0 for u in msgs.values())  # noqa: E731
        return {"llamadas": len(msgs), "salida": t("output_tokens"), "nueva": t("input_tokens") + t("cache_creation_input_tokens"),
                "cache": t("cache_read_input_tokens")}
    except Exception:  # noqa: BLE001
        return None


DUR_RX = re.compile(r"(\d+(?:\.\d+)?) seconds long")


def duracion(pid, txt):
    """Segundos del video que se va a generar: lo que declara el prompt («N seconds long»); si no lo dice, la duración del
    catálogo y, en último caso, la del original. El panel ordena con esto los videos que faltan por generar (15-nov: con la
    cola de Higgsfield a ~6 h por video, el usuario genera primero los más largos)."""
    m = DUR_RX.search(txt)
    if m:
        return float(m[1])
    try:
        d = CAT.get(pid, {}).get("duracion_s") or json.loads(C.read(C.ev(pid, "meta.json"), "{}") or "{}").get("duration_s") or 0
        return round(float(d), 1)
    except (ValueError, TypeError, AttributeError):
        return 0


def video(pid, cola):
    path = C.P("prompts", pid + ".md")
    txt = C.read(path)
    m = re.match(r"#\s*(.+)", txt)
    titulo = m[1].strip() if m else pid
    try:
        block = C.block_of(pid)
    except Exception:  # noqa: BLE001
        block = ""
    cur = C.sha(block) if block else ""
    sello = json.loads(C.read(C.ev(pid, "sello.json"), "{}") or "{}")
    entregado = pid in cola.get("terminados", [])
    ediciones = len(sello.get("ediciones", [])) if sello else 0
    informes = sorted(glob.glob(C.ev(pid, "auditor", "informe-*.md")))
    if sello and sello.get("sha") == cur:
        estado = "APROBADO"
        sello_txt = "Coincide con su sello" + (f" · {ediciones} edición(es) tuyas sin re-auditar" if ediciones else "")
    elif sello:
        estado = "APROBADO*"
        sello_txt = "Cambió después del sello (no registrado como edición)"
    elif informes:
        estado = "NO APROBADO"
        sello_txt = "Sin sello"
    else:
        estado = "SIN AUDITAR"
        sello_txt = "Sin sello · sin auditoría"
    if pid in cola.get("activos", []):
        cola_txt = "activo"
    elif pid in cola.get("listos", []):
        cola_txt = "listo"
    elif entregado:
        cola_txt = "entregado"
    else:
        cola_txt = ""
    lm = ID_RX.match(pid)
    vs = C.versions(pid) if os.path.isdir(C.ev(pid)) else []
    return {
        "id": pid, "lote": lote_num(pid)[0], "num": lote_num(pid)[1], "codigo": CAT.get(pid, {}).get("codigo", ""), "titulo": titulo,
        "estado": estado, "sello": sello_txt, "ediciones": ediciones, "cola": cola_txt,
        "progreso": etapa(pid, sello, entregado), "fidelidad": fidelidad(pid, cur), "sha": cur[:12], "version": vs[-1] if vs else 0,
        "mtime": int(os.path.getmtime(path) * 1000) if os.path.exists(path) else 0,
        "prompt": block,
        "lint": lint_cache(pid, cur[:12]),
        "entrega": os.path.exists(C.ev(pid, "entrega.md")), "original": original(pid), "dur": duracion(pid, txt),
        "resultado": VER.get(pid, {}).get("veredicto", ""), "resultado_corregido": VER.get(pid, {}).get("corregido", False),
    }


def main():
    a = sys.argv[1:]
    cola = C._cola()
    if "--prompt" in a:
        sys.stdout.write(video(a[a.index("--prompt") + 1], cola)["prompt"])
        return
    if "--entrega" in a:
        sys.stdout.write(C.read(C.ev(a[a.index("--entrega") + 1], "entrega.md")))
        return
    if "--copiado" in a:
        pid = a[a.index("--copiado") + 1]
        if ID_RX.match(pid) and os.path.isdir(C.ev(pid)):
            with open(C.ev(pid, "copia-panel.txt"), "w", encoding="utf-8") as f:
                f.write(C.block_of(pid))
        sys.stdout.write("ok")
        return
    if "--cambios" in a:
        i = a.index("--cambios")
        sha12 = a[i + 2] if len(a) > i + 2 and re.fullmatch(r"[0-9a-f]{6,64}", a[i + 2]) else ""
        sys.stdout.write(json.dumps(cambios(a[i + 1], sha12), ensure_ascii=False))
        return
    if "--lint" in a:
        i = a.index("--lint") + 1
        out = {pid: lintear(pid) for pid in a[i:] if ID_RX.match(pid)}
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
        return
    ids = []
    for f in glob.glob(C.P("prompts", "lote*-v*.md")):
        pid = os.path.basename(f)[:-3]
        if ID_RX.match(pid):
            ids.append(pid)
    lotes = sorted({lote_num(i)[0] for i in ids})
    lote = int(a[a.index("--lote") + 1]) if "--lote" in a else (lotes[-1] if lotes else 0)
    # un video por número: si hay varias versiones (p. ej. -r y -r2), la más reciente
    elegidos = {}
    for pid in ids:
        l, n = lote_num(pid)
        if l != lote:
            continue
        if n not in elegidos or os.path.getmtime(C.P("prompts", pid + ".md")) > os.path.getmtime(C.P("prompts", elegidos[n] + ".md")):
            elegidos[n] = pid
    videos = [video(elegidos[n], cola) for n in sorted(elegidos)]
    if "--con-prompt" not in a:
        for v in videos:
            v["prompt"] = ""
    out = {
        "lote": lote, "lotes": lotes, "max_iter": C.MAX_ITER,
        "cola": {"activos": cola["activos"], "listos": cola["listos"], "entregados": cola["terminados"],
                 "fallidos": cola["fallidos"], "detenida": cola["detenida"]},
        "videos": videos, "pendientes": pendientes(), "consumo": consumo(), "tema_app": tema_app(),
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
