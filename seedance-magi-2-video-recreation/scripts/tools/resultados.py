#!/usr/bin/env python3
"""Results of the videos GENERATED in Higgsfield: the user's verdict, the generated video and a comparison with the original.

The rest of the project makes sure the prompt resembles the original; this records how the video the prompt produced turned out.
It is used by the optional results panel mod and can also be called by hand.

Usage (a video is named by its code ROL-014 or by its internal id lote19-v37-r):
  py tools/resultados.py estado                              # JSON for the panel
  py tools/resultados.py veredicto <video> bien|regular|mal|ninguno [--fallos camara,manos] [--nota "..."]   # good|fair|bad|none
  py tools/resultados.py fallo <video> <label>               # adds or removes a failure label
  py tools/resultados.py nota <video> "text"
  py tools/resultados.py adjuntar <video> <path.mp4>|--ultimo # copies the generated video to evidencia/<id>/generado/ and builds the sheet
  py tools/resultados.py quitar <video>                      # undoes the last "adjuntar" (wrong assignment)
  py tools/resultados.py hoja <video>                        # (re)builds the comparison; prints the HTML path
  py tools/resultados.py ignorar <path>|--todos              # a download that does not belong to this project
  py tools/resultados.py fallos                              # list for Claude: what is left to fix
  py tools/resultados.py corregido <video> [--nota "what changed"]
  py tools/resultados.py resumen                             # statistics: what fails most and where
  py tools/resultados.py carpeta <path>                      # where downloads land (default ~/Downloads, hf_*.mp4)

Data: catalogo/resultados.json (one "attempt" per generated video). The heavy files (copy of the generated video, frame
strips, comparacion.html) go in evidencia/<id>/generado/, which is not versioned.
Failure labels: camara, manos, cara, movimiento, personas, audio, bloqueado, otro.
"""
import argparse, datetime, fnmatch, hashlib, html, json, os, pathlib, re, shutil, subprocess, sys, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VEREDICTOS = ("bien", "regular", "mal")
ETIQUETAS = [("camara", "Camera"), ("manos", "Hands and objects"), ("cara", "Face and expression"), ("movimiento", "Movement"),
             ("personas", "People and wardrobe"), ("audio", "Audio and dialogue"), ("bloqueado", "Blocked"), ("otro", "Other")]
NOMBRE = dict(ETIQUETAS)
PATRONES = ["hf_*.mp4", "hf_*.mov", "hf_*.webm"]  # how Higgsfield names its downloads (hf_<date>_<time>_<uuid>)
N = 8  # instants of the comparison
ESTADO_CATALOGO = {"bien": "generado", "regular": "generado", "mal": "rehacer"}


def p(*partes):
    return os.path.join(ROOT, *partes)


def ahora():
    return datetime.datetime.now().isoformat(timespec="seconds")


def leer_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def escribir_json(ruta, data):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def cargar():
    ruta = p("catalogo", "resultados.json")
    d = leer_json(ruta, None)
    nuevo = d is None
    d = d or {}
    d.setdefault("carpetas", [os.path.join(os.path.expanduser("~"), "Downloads")])
    d.setdefault("patrones", list(PATRONES))
    d.setdefault("desde", time.time() - 2 * 86400)  # downloads older than the installation are not offered
    d.setdefault("ignorados", [])
    d.setdefault("videos", {})
    if nuevo:
        guardar(d)
    return d


def guardar(d):
    escribir_json(p("catalogo", "resultados.json"), d)


def catalogo():
    return leer_json(p("catalogo", "catalogo.json"), [])


def entrada(ref):
    r = ref.strip().lower()
    for e in catalogo():
        if e.get("id", "").lower() == r or e.get("codigo", "").lower() == r:
            return e
    sys.exit(f"Video \"{ref}\" not found in the catalog (use the code ROL-014 or the id lote19-v37-r).")


def estado_catalogo(vid, estado):
    """Changes the video's state in the catalog and returns the one it had."""
    cat = catalogo()
    previo = ""
    for e in cat:
        if e.get("id") == vid:
            previo = e.get("estado", "")
            if estado and estado != previo:
                e["estado"] = estado
                escribir_json(p("catalogo", "catalogo.json"), cat)
    return previo


def sha_prompt(vid):
    try:
        with open(p("prompts", vid + ".md"), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return ""


def clave(ruta):
    return os.path.normcase(os.path.abspath(ruta))


# ---------- attempts ----------

def ultimo(d, vid):
    its = d["videos"].get(vid, {}).get("intentos", [])
    return its[-1] if its else None


def nuevo_intento(d, vid):
    its = d["videos"].setdefault(vid, {"intentos": []})["intentos"]
    it = {"n": len(its) + 1, "fecha": ahora(), "veredicto": None, "fallos": [], "nota": "", "archivo": "", "origen": "",
          "sha": "", "corregido": None, "historial": []}
    its.append(it)
    return it


def abierto(d, vid):
    """The attempt in progress: the last one if its prompt has not been corrected yet; otherwise a new one."""
    it = ultimo(d, vid)
    return it if it and not it.get("corregido") else nuevo_intento(d, vid)


def limpiar_vacio(d, vid):
    its = d["videos"].get(vid, {}).get("intentos", [])
    if its and not its[-1].get("veredicto") and not its[-1].get("archivo") and not its[-1].get("nota"):
        its.pop()
    if vid in d["videos"] and not its:
        del d["videos"][vid]


# ---------- video ----------

def sonda(ruta):
    """(duration, width, height) with ffprobe; None if it cannot be read."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", ruta], capture_output=True, text=True, timeout=30)
        j = json.loads(r.stdout)
        s = j["streams"][0]
        return float(j["format"]["duration"]), int(s["width"]), int(s["height"])
    except Exception:
        return None


def duracion_cache(ruta, st):
    cache_ruta = p("evidencia", "_resultados-cache.json")
    cache = leer_json(cache_ruta, {})
    k = f"{clave(ruta)}|{int(st.st_mtime)}|{st.st_size}"
    if k not in cache:
        s = sonda(ruta)
        if s is None:
            return None  # it may be half-downloaded: retried on the next read
        cache[k] = round(s[0], 2)
        escribir_json(cache_ruta, cache)
    return cache[k]


def sin_asignar(d, con_duracion=True):
    usados = {clave(it["origen"]) for v in d["videos"].values() for it in v["intentos"] if it.get("origen")}
    usados |= {clave(x) for x in d["ignorados"]}
    out = []
    for carpeta in d["carpetas"]:
        try:
            nombres = os.listdir(carpeta)
        except OSError:
            continue
        for nombre in nombres:
            if not any(fnmatch.fnmatch(nombre.lower(), pat.lower()) for pat in d["patrones"]):
                continue
            ruta = os.path.join(carpeta, nombre)
            try:
                st = os.stat(ruta)
            except OSError:
                continue
            if st.st_mtime < d["desde"] or clave(ruta) in usados:
                continue
            out.append({"ruta": ruta, "nombre": nombre, "mtime": int(st.st_mtime * 1000),
                        "dur": duracion_cache(ruta, st) if con_duracion else None})
    out.sort(key=lambda x: -x["mtime"])
    return out


def original_de(e):
    ruta = e.get("original") or leer_json(p("evidencia", e["id"], "meta.json"), {}).get("source", "")
    return ruta if ruta and os.path.exists(ruta) else ""


def tira(video, instantes, caja, salida):
    w, h = caja
    args = ["ffmpeg", "-v", "error", "-y"]
    for t in instantes:
        args += ["-ss", f"{t:.3f}", "-i", video]
    pasos = [f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[a{i}]"
             for i in range(len(instantes))]
    pasos.append("".join(f"[a{i}]" for i in range(len(instantes))) + f"hstack=inputs={len(instantes)}[o]")
    args += ["-filter_complex", ";".join(pasos), "-map", "[o]", "-frames:v", "1", "-q:v", "3", salida]
    subprocess.run(args, check=True, capture_output=True, timeout=180)


def hoja(d, e):
    """Builds evidencia/<id>/generado/comparacion.html with the latest attached generated video. Returns the HTML path."""
    vid = e["id"]
    its = [it for it in d["videos"].get(vid, {}).get("intentos", []) if it.get("archivo")]
    if not its:
        sys.exit(f"{e.get('codigo', vid)}: has no generated video attached yet.")
    it = its[-1]
    gen = p(*it["archivo"].split("/"))
    orig = original_de(e)
    sg = sonda(gen)
    if sg is None:
        sys.exit(f"Could not read the generated video: {gen}")
    carpeta = os.path.dirname(gen)
    dg, w, h = sg
    caja = (180, 320) if h >= w else (320, 180)
    inst = [round(dg * (i + 0.5) / N, 2) for i in range(N)]
    n = it["n"]
    tira(gen, inst, caja, os.path.join(carpeta, f"generado-{n}.jpg"))
    so = sonda(orig) if orig else None
    if so:
        tira(orig, [min(t, max(0.0, so[0] - 0.1)) for t in inst], caja, os.path.join(carpeta, f"original-{n}.jpg"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(carpeta, f"original-{n}.jpg"), "-i",
                        os.path.join(carpeta, f"generado-{n}.jpg"), "-filter_complex", "vstack=inputs=2", "-q:v", "3",
                        os.path.join(carpeta, f"comparacion-{n}.jpg")], check=True, capture_output=True, timeout=60)
    it["instantes"] = inst
    it["dur_generado"] = round(dg, 2)
    it["dur_original"] = round(so[0], 2) if so else None
    it["con_original"] = bool(so)
    salida = os.path.join(carpeta, "comparacion.html")
    with open(salida, "w", encoding="utf-8") as f:
        f.write(pagina(e, it, os.path.basename(gen), pathlib.Path(orig).as_uri() if so else "", caja))
    return salida


def pagina(e, it, gen_nombre, orig_uri, caja):
    n = it["n"]
    esc = html.escape
    tiempos = "".join(f"<span>{t:.1f} s</span>" for t in it["instantes"])
    aviso = ""
    if it.get("dur_original") and abs(it["dur_original"] - it["dur_generado"]) > 0.6:
        aviso = (f'<p class="av">The original lasts {it["dur_original"]:.1f} s and the generated one {it["dur_generado"]:.1f} s: '
                 "the same seconds from the start are compared.</p>")
    bloque_orig = (f'<figure><figcaption>Original</figcaption><video id="o" src="{esc(orig_uri)}" muted playsinline></video></figure>'
                   if orig_uri else '<figure><figcaption>Original</figcaption><p class="av">The original file was not found.</p></figure>')
    tira_orig = f'<div class="fila"><b>Original</b><img src="original-{n}.jpg" alt="Original"></div>' if orig_uri else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(e.get('codigo', e['id']))} · comparison</title>
<style>
:root{{color-scheme:light dark;--b:#d8d2c8;--f:#faf8f4;--t:#2a2622;--m:#7a7167;--a:#6b4fbb}}
@media(prefers-color-scheme:dark){{:root{{--b:#3a352f;--f:#1b1917;--t:#ece7df;--m:#a39688;--a:#b9a4f5}}}}
body{{margin:0;padding:16px;background:var(--f);color:var(--t);font:15px/1.45 system-ui,Segoe UI,sans-serif}}
h1{{font-size:20px;margin:0 0 2px}} .m{{color:var(--m);margin:0 0 12px}} .av{{color:#b8860b}}
.dos{{display:flex;gap:12px;flex-wrap:wrap;justify-content:center}} figure{{margin:0;flex:1 1 240px;max-width:{'360px' if caja[0] < caja[1] else '640px'}}}
figcaption{{font-weight:600;margin-bottom:4px}} video{{width:100%;border:1px solid var(--b);border-radius:8px;background:#000}}
.ctl{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:center;margin:12px 0}}
button,select{{font:inherit;padding:6px 12px;border:1px solid var(--b);border-radius:8px;background:transparent;color:inherit;cursor:pointer}}
button.p{{background:var(--a);color:#fff;border-color:var(--a)}} input[type=range]{{flex:1 1 200px}}
.fila{{margin:10px 0}} .fila img{{display:block;width:100%;border:1px solid var(--b);border-radius:6px}}
.ts{{display:grid;grid-template-columns:repeat({N},1fr);text-align:center;color:var(--m);font-size:12px}}
.sc{{overflow-x:auto}} .sc>div{{min-width:720px}}
</style>
<h1>{esc(e.get('codigo', ''))} · {esc(e.get('titulo', e['id']))}</h1>
<p class="m">{esc(e['id'])} · attempt {n} · generated video of {it['dur_generado']:.1f} s. {esc(e.get('descripcion', ''))}</p>
{aviso}
<div class="dos">{bloque_orig}
<figure><figcaption>Generated</figcaption><video id="g" src="{esc(gen_nombre)}" playsinline></video></figure></div>
<div class="ctl"><button class="p" id="play">▶ Play both</button><button id="ini">⏮ Start</button>
<input type="range" id="barra" min="0" max="{it['dur_generado']:.2f}" step="0.01" value="0"><span id="tt">0.0 s</span>
<select id="vel"><option value="1">Normal speed</option><option value="0.5">Half speed</option><option value="0.25">Quarter speed</option></select>
<select id="son"><option value="g">Sound: generated</option><option value="o">Sound: original</option><option value="n">No sound</option></select></div>
<p class="m">The same {N} moments of each video. The verdict is marked in the Results panel (or with tools/resultados.py veredicto).</p>
<div class="sc"><div>{tira_orig}
<div class="fila"><b>Generated</b><img src="generado-{n}.jpg" alt="Generated"></div><div class="ts">{tiempos}</div></div></div>
<script>
const g=document.getElementById('g'),o=document.getElementById('o'),vs=[g,o].filter(Boolean);
const play=document.getElementById('play'),barra=document.getElementById('barra'),tt=document.getElementById('tt');
function ir(t){{vs.forEach(v=>{{v.currentTime=Math.min(t,(v.duration||t)-0.05)}});tt.textContent=t.toFixed(1)+' s'}}
play.onclick=()=>{{if(g.paused){{if(g.ended)ir(0);vs.forEach(v=>v.play());play.textContent='⏸ Pause'}}else{{vs.forEach(v=>v.pause());play.textContent='▶ Play both'}}}};
document.getElementById('ini').onclick=()=>{{vs.forEach(v=>v.pause());ir(0);barra.value=0;play.textContent='▶ Play both'}};
barra.oninput=()=>ir(+barra.value);
g.ontimeupdate=()=>{{barra.value=g.currentTime;tt.textContent=g.currentTime.toFixed(1)+' s';if(o&&Math.abs(o.currentTime-g.currentTime)>0.15&&!o.ended)o.currentTime=g.currentTime}};
g.onended=()=>{{vs.forEach(v=>v.pause());play.textContent='▶ Play both'}};
document.getElementById('vel').onchange=ev=>vs.forEach(v=>v.playbackRate=+ev.target.value);
document.getElementById('son').onchange=ev=>{{g.muted=ev.target.value!=='g';if(o)o.muted=ev.target.value!=='o'}};
</script></html>"""


# ---------- commands ----------

def cmd_estado(_):
    d = cargar()
    filas, cuenta, por_fallo = [], {"bien": 0, "regular": 0, "mal": 0, "sin": 0, "por_corregir": 0, "por_regenerar": 0}, {}
    for e in catalogo():
        vid = e.get("id", "")
        m = re.match(r"lote(\d+)-v(\d+)", vid)
        it = ultimo(d, vid)
        v = it.get("veredicto") if it else None
        corregido = bool(it and it.get("corregido"))
        cuenta[v or "sin"] += 1
        if v in ("regular", "mal"):
            cuenta["por_regenerar" if corregido else "por_corregir"] += 1
            for k in it["fallos"]:
                por_fallo[k] = por_fallo.get(k, 0) + 1
        filas.append({
            "id": vid, "lote": int(m[1]) if m else 0, "num": int(m[2]) if m else 0, "codigo": e.get("codigo", ""),
            "titulo": e.get("titulo", ""), "dur": e.get("duracion_s"), "intento": it["n"] if it else 0, "veredicto": v,
            "fallos": it["fallos"] if it else [], "nota": it.get("nota", "") if it else "",
            "archivo": bool(it and it.get("archivo")), "corregido": corregido,
            "prompt_cambio": bool(it and v and it.get("sha") and it["sha"] != sha_prompt(vid)),
        })
    filas.sort(key=lambda f: (f["lote"], f["num"]))
    sueltos = sin_asignar(d)
    json.dump({"carpetas": d["carpetas"], "resumen": cuenta,
               "fallos": sorted(([k, NOMBRE.get(k, k), n] for k, n in por_fallo.items()), key=lambda x: -x[2]),
               "etiquetas": [list(x) for x in ETIQUETAS], "sin_asignar": sueltos[:30], "sin_asignar_total": len(sueltos),
               "videos": filas}, sys.stdout, ensure_ascii=False)


def cmd_veredicto(a):
    d, e = cargar(), entrada(a.video)
    vid = e["id"]
    it = abierto(d, vid)
    if a.veredicto == "ninguno":
        it["veredicto"], it["fallos"] = None, []
        estado_catalogo(vid, it.pop("estado_previo", ""))
        limpiar_vacio(d, vid)
        guardar(d)
        return print(f"{e.get('codigo', vid)}: verdict removed")
    if it["veredicto"] and it["veredicto"] != a.veredicto:
        it["historial"].append([it["fecha"], it["veredicto"]])
    it["veredicto"], it["fecha"], it["sha"] = a.veredicto, ahora(), sha_prompt(vid)
    if a.veredicto == "bien":
        it["fallos"] = []
    for k in [x.strip() for x in (a.fallos or "").split(",") if x.strip()]:
        if k not in NOMBRE:
            sys.exit("valid label: " + ", ".join(NOMBRE))
        if k not in it["fallos"]:
            it["fallos"].append(k)
    if a.nota is not None:
        it["nota"] = a.nota.strip()
    previo = estado_catalogo(vid, ESTADO_CATALOGO[a.veredicto])
    it.setdefault("estado_previo", previo)
    guardar(d)
    print(f"{e.get('codigo', vid)}: {a.veredicto} (attempt {it['n']})")


def cmd_fallo(a):
    d, e = cargar(), entrada(a.video)
    it = ultimo(d, e["id"])
    if not it or it.get("corregido") or it.get("veredicto") not in ("regular", "mal"):
        sys.exit("First mark the video as regular or mal.")
    if a.etiqueta not in NOMBRE:
        sys.exit("valid label: " + ", ".join(NOMBRE))
    if a.etiqueta in it["fallos"]:
        it["fallos"].remove(a.etiqueta)
    else:
        it["fallos"].append(a.etiqueta)
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: fails in {', '.join(NOMBRE[k] for k in it['fallos']) or '(no labels)'}")


def cmd_nota(a):
    d, e = cargar(), entrada(a.video)
    it = abierto(d, e["id"])
    it["nota"] = a.texto.strip()
    limpiar_vacio(d, e["id"])
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: note saved")


def cmd_adjuntar(a):
    d, e = cargar(), entrada(a.video)
    vid = e["id"]
    if a.ultimo:
        sueltos = sin_asignar(d, con_duracion=False)
        if not sueltos:
            sys.exit("There are no new unassigned downloads in " + ", ".join(d["carpetas"]))
        ruta = sueltos[0]["ruta"]
    else:
        ruta = a.ruta
    if not ruta or not os.path.isfile(ruta):
        sys.exit(f"File does not exist: {ruta}")
    it = ultimo(d, vid)
    if not it or it.get("corregido") or it.get("archivo"):
        it = nuevo_intento(d, vid)  # another generated video = another attempt
    carpeta = p("evidencia", vid, "generado")
    os.makedirs(carpeta, exist_ok=True)
    destino = os.path.join(carpeta, f"intento-{it['n']}{os.path.splitext(ruta)[1].lower() or '.mp4'}")
    shutil.copy2(ruta, destino)
    it["archivo"] = os.path.relpath(destino, ROOT).replace(os.sep, "/")
    it["origen"] = os.path.abspath(ruta)
    guardar(d)
    print(f"{e.get('codigo', vid)}: attached {os.path.basename(ruta)} (attempt {it['n']})")
    try:
        print(hoja(d, e))
        guardar(d)
    except subprocess.SubprocessError as err:
        print(f"WARNING: could not build the comparison ({err})", file=sys.stderr)


def cmd_quitar(a):
    d, e = cargar(), entrada(a.video)
    vid = e["id"]
    it = ultimo(d, vid)
    if not it or not it.get("archivo"):
        sys.exit(f"{e.get('codigo', vid)}: has no generated video attached in its last attempt.")
    carpeta = p("evidencia", vid, "generado")
    for nombre in (os.path.basename(it["archivo"]), f"generado-{it['n']}.jpg", f"original-{it['n']}.jpg", f"comparacion-{it['n']}.jpg"):
        try:
            os.remove(os.path.join(carpeta, nombre))
        except OSError:
            pass
    it["archivo"], it["origen"] = "", ""
    limpiar_vacio(d, vid)
    guardar(d)
    print(f"{e.get('codigo', vid)}: generated video removed (the download goes back to unassigned)")


def cmd_hoja(a):
    d, e = cargar(), entrada(a.video)
    print(hoja(d, e))
    guardar(d)


def cmd_ignorar(a):
    d = cargar()
    if a.todos:
        rutas = [s["ruta"] for s in sin_asignar(d, con_duracion=False)]
    else:
        rutas = [a.ruta] if a.ruta else []
    d["ignorados"] += [os.path.abspath(r) for r in rutas if clave(r) not in {clave(x) for x in d["ignorados"]}]
    guardar(d)
    print(f"{len(rutas)} download(s) ignored")


def por_corregir(d):
    out = []
    for e in catalogo():
        it = ultimo(d, e.get("id", ""))
        if it and it.get("veredicto") in ("regular", "mal") and not it.get("corregido"):
            out.append((e, it))
    return out


def cmd_fallos(_):
    d = cargar()
    lista = por_corregir(d)
    if not lista:
        return print("There are no generated videos to fix.")
    print(f"GENERATED VIDEOS TO FIX ({len(lista)}): the user's verdict after generating in Higgsfield.")
    print("This is what the user SAW in the result: check it against the comparison and the prompt before changing anything.\n")
    for e, it in lista:
        vid = e["id"]
        print(f"- {e.get('codigo', '')} · {vid} · «{e.get('titulo', '')}» · attempt {it['n']} · {it['veredicto'].upper()}"
              f" · fails in: {', '.join(NOMBRE[k] for k in it['fallos']) or '(no labels)'}")
        if it.get("nota"):
            print(f"  user note: \"{it['nota']}\"")
        cambio = it.get("sha") and it["sha"] != sha_prompt(vid)
        print(f"  prompt: prompts/{vid}.md ({'CHANGED after the verdict' if cambio else 'unchanged since the verdict'})")
        if it.get("archivo"):
            base = f"evidencia/{vid}/generado"
            if it.get("con_original"):
                print(f"  comparison (top row = original, bottom = generated; instants "
                      f"{', '.join(str(t) for t in it.get('instantes', []))} s): {base}/comparacion-{it['n']}.jpg")
            else:
                print(f"  frames of the generated video: {base}/generado-{it['n']}.jpg (the original was not found)")
            print(f"  generated video: {it['archivo']} ({it.get('dur_generado', '?')} s; original {it.get('dur_original', '?')} s)")
        else:
            print("  no generated video attached: only the verdict and note exist (ask the user for the video if you need to see it)")
    print("\nWhen you fix each prompt: py tools/resultados.py corregido <code> --nota \"what you changed\"")


def cmd_corregido(a):
    d, e = cargar(), entrada(a.video)
    it = ultimo(d, e["id"])
    if not it or it.get("veredicto") not in ("regular", "mal"):
        sys.exit(f"{e.get('codigo', e['id'])}: has no regular or mal verdict to fix.")
    it["corregido"] = ahora()
    it["correccion"] = (a.nota or "").strip()
    it["sha_corregido"] = sha_prompt(e["id"])
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: prompt fixed; it still has to be regenerated")


def cmd_resumen(_):
    d = cargar()
    cat = {e["id"]: e for e in catalogo() if e.get("id")}
    tot = {"bien": 0, "regular": 0, "mal": 0}
    por_cat, por_fallo, por_dur, primera = {}, {}, {}, [0, 0]
    for vid, v in d["videos"].items():
        e = cat.get(vid, {})
        vistos = [it for it in v["intentos"] if it.get("veredicto")]
        if not vistos:
            continue
        primero = vistos[0]["historial"][0][1] if vistos[0].get("historial") else vistos[0]["veredicto"]
        primera[0] += primero == "bien"
        primera[1] += 1
        fin = vistos[-1]["veredicto"]
        tot[fin] += 1
        dur = e.get("duracion_s") or 0
        tramo = "up to 8 s" if dur <= 8 else "9 to 15 s" if dur <= 15 else "over 15 s"
        for grupo, k in ((por_cat, e.get("categoria", "?")), (por_dur, tramo)):
            grupo.setdefault(k, {"bien": 0, "regular": 0, "mal": 0})[fin] += 1
        for it in vistos:
            for k in it["fallos"]:
                por_fallo[k] = por_fallo.get(k, 0) + 1
    n = sum(tot.values())
    if not n:
        return print("There are no verdicts on generated videos yet.")
    print(f"Videos with a verdict: {n} of {len(cat)} · bien {tot['bien']} · regular {tot['regular']} · mal {tot['mal']}")
    print(f"Turned out well on the first attempt: {primera[0]} of {primera[1]}")
    for titulo, grupo in (("By category", por_cat), ("By duration", por_dur)):
        print(titulo + ": " + " · ".join(f"{k}: {g['bien']} bien, {g['regular']} regular, {g['mal']} mal" for k, g in sorted(grupo.items())))
    if por_fallo:
        print("What fails most: " + " · ".join(f"{NOMBRE.get(k, k)} {c}" for k, c in sorted(por_fallo.items(), key=lambda x: -x[1])))


def cmd_carpeta(a):
    d = cargar()
    ruta = os.path.abspath(a.ruta)
    if not os.path.isdir(ruta):
        sys.exit(f"Folder does not exist: {ruta}")
    d["carpetas"] = [ruta]
    guardar(d)
    print(f"Downloads are searched for in {ruta} ({', '.join(d['patrones'])})")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    s.add_parser("estado").set_defaults(f=cmd_estado)
    x = s.add_parser("veredicto"); x.add_argument("video"); x.add_argument("veredicto", choices=VEREDICTOS + ("ninguno",))
    x.add_argument("--fallos"); x.add_argument("--nota"); x.set_defaults(f=cmd_veredicto)
    x = s.add_parser("fallo"); x.add_argument("video"); x.add_argument("etiqueta"); x.set_defaults(f=cmd_fallo)
    x = s.add_parser("nota"); x.add_argument("video"); x.add_argument("texto"); x.set_defaults(f=cmd_nota)
    x = s.add_parser("adjuntar"); x.add_argument("video"); x.add_argument("ruta", nargs="?"); x.add_argument("--ultimo", action="store_true")
    x.set_defaults(f=cmd_adjuntar)
    x = s.add_parser("quitar"); x.add_argument("video"); x.set_defaults(f=cmd_quitar)
    x = s.add_parser("hoja"); x.add_argument("video"); x.set_defaults(f=cmd_hoja)
    x = s.add_parser("ignorar"); x.add_argument("ruta", nargs="?"); x.add_argument("--todos", action="store_true"); x.set_defaults(f=cmd_ignorar)
    s.add_parser("fallos").set_defaults(f=cmd_fallos)
    x = s.add_parser("corregido"); x.add_argument("video"); x.add_argument("--nota"); x.set_defaults(f=cmd_corregido)
    s.add_parser("resumen").set_defaults(f=cmd_resumen)
    x = s.add_parser("carpeta"); x.add_argument("ruta"); x.set_defaults(f=cmd_carpeta)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
