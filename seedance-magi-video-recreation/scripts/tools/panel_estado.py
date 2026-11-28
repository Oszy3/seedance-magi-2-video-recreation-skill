"""Project state as JSON for the optional Claude Code panel (seedance-panel mod).

Usage:  py -X utf8 tools/panel_estado.py [--lote N] [--con-prompt] | --lint <id>...   (by default the prompt text is left empty: it weighs ~13 KB per video;
      the panel asks for it separately with  --prompt <id>  when a video is opened or copied)
      --entrega <id>          text of evidencia/<id>/entrega.md (the delivery summary in the user's language)
      --copiado <id>          saves the current text as "what you copied" (evidencia/<id>/copia-panel.txt)
      --cambios <id> [sha12]  JSON with the sentences that changed compared with your copy (or with the saved version with that sha, or
                              with the previous version), each with its translation if the review sheet's translator is installed
Writes to stdout: {"lote", "lotes", "cola", "videos": [...]}. Only writes caches in evidencia/<id>/ (lint, copy, translations).
The panel UI is Spanish, so the human-readable values it displays (stage text, "claro"/"oscuro", seal states) stay in Spanish.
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
    """{id: entry} from catalogo/catalogo.json. An entry may carry its own "lote" and "num" (videos regrouped into another batch
    without renaming ids); otherwise the batch and number come from the id."""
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
    """Progress of the audit cycle according to the files that exist (at most C.MAX_ITER audits)."""
    e = lambda *a: os.path.exists(C.ev(pid, *a))  # noqa: E731
    mx = C.max_iter(pid) if hasattr(C, "max_iter") else C.MAX_ITER
    if sello:
        it = sello.get("iteracion", mx)
        mx = max(mx, it)  # audits forced by the user (CICLO_FORZAR) exceed the maximum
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


AFIRM_RX = re.compile(r"^\|\s*(A\+?\d+)\s*\|\s*(?:(?:S[ÍI]|NO)\s*\|\s*)?([A-Z_]+)\s*(?:\([^)]*\))?\s*\|", re.M)  # Opus table (A|state) and Fable table (A|critical|state (nuance))


def fidelidad(pid, cur_sha):
    """Fidelity to the video according to the AFIRMACIONES table of the auditor's last report.

    pct = supported / (supported + contradicted + insufficient). If the prompt changed after that audit (different sha),
    the contradicted and insufficient ones count as "fixed without re-audit" (the hatched part of the bar).
    No report or no table: None (the bar stays empty with a dash)."""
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
    """Lint result saved for this exact text (evidencia/<id>/lint-panel.json), or None if missing or stale."""
    try:
        with open(C.ev(pid, "lint-panel.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("sha") == cur12 else None
    except (OSError, ValueError):
        return None


def lintear(pid):
    """Runs the lint (~0.5 s) and caches it by sha. Returns the summary."""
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
        res = [("LINT", "ERROR", f"the lint failed: {err}")]
    errs = [r for r in res if r[1] == "ERROR"]
    d = {"sha": cur12, "errores": len(errs), "avisos": len(res) - len(errs), "items": [f"{c}: {m}"[:160] for c, l, m in errs][:6]}
    try:
        with open(C.ev(pid, "lint-panel.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass
    return d


def veredictos():
    """{id: {"veredicto", "corregido"}} of each video's last attempt in catalogo/resultados.json (the Results panel's record;
    tools/resultados.py). Read-only."""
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
    """Path of the original video (meta.json -> source) if the file is still there; otherwise an empty string."""
    try:
        src = json.loads(C.read(C.ev(pid, "meta.json"), "{}") or "{}").get("source", "")
        return src if src and os.path.exists(src) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def _norm(texto):
    """The text as C.block_of leaves it: no trailing spaces on each line and no empty lines at the ends."""
    return "\n".join(l.rstrip() for l in texto.strip().splitlines())


def frases(texto):
    """The sentences of a block, line by line (same splitting as the review sheet)."""
    import revision as RV
    out = []
    for l in texto.splitlines():
        if l.strip():
            out.extend(RV.split_sentences(l.strip()))
    return out


def base_de_cambios(pid, actual, sha12=""):
    """(text, label) the current prompt is compared against, or ("", reason) if there is nothing to compare with.
    1) what you copied from the panel (copia-panel.txt); 2) the saved version whose sha starts with sha12 (what the panel
    remembers you copied before the copy file existed); 3) the latest saved version that differs from the current text."""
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
    """Groups of sentences that changed between two texts: [{"antes": [...], "ahora": [...]}] in text order."""
    import difflib
    a, b = frases(antes), frases(ahora)
    return [{"antes": a[i1:i2], "ahora": b[j1:j2]}
            for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]


MAX_GRUPOS = 30


def cambios(pid, sha12=""):
    """What changed in the prompt compared with what you copied. Sentences go in English (literal) and translated (the review
    sheet's translator, same cache); without a translator "es" is empty and the panel shows the English."""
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
    """Windows apps theme: "claro" (light) or "oscuro" (dark); no data: oscuro."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "claro" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "oscuro"
    except Exception:  # noqa: BLE001
        return "oscuro"


def tema_de_config(texto):
    """The theme stated by the Claude app's config.json: "claro", "oscuro", or None if it follows the system or does not say."""
    try:
        modo = str(json.loads(texto).get("userThemeMode", "")).lower()
    except (ValueError, AttributeError):
        return None
    return {"light": "claro", "dark": "oscuro"}.get(modo)


def tema_app():
    """'oscuro' or 'claro': the theme of the Claude desktop app (its config.json, key userThemeMode) and, if the app follows
    the system or its configuration is not found, the Windows one. The panel's glass is transparent and picks the text
    colour (white or dark) from this value; the user can also set it by hand in the panel. Read-only. (Windows alone is
    not enough: Windows can be dark while the app is light.)"""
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
    """Summary of the main agent's consumption in the project's most recent transcript (read-only)."""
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
    """Seconds of the video to be generated: what the prompt declares ("N seconds long"); if it does not say, the catalog's
    duration and, as a last resort, the original's. The panel sorts the videos still to generate with this."""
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
    # one video per number: if there are several versions (e.g. -r and -r2), the most recent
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
