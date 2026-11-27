#!/usr/bin/env python3
"""Resultados de los videos GENERADOS en Higgsfield: veredicto del usuario, video generado y comparación con el original.

El resto del proyecto cuida que el prompt se parezca al original; esto registra cómo salió el video que el prompt produjo.
Lo usa el mod seedance-resultados (panel «Resultados», /resultados) y también se puede llamar a mano.

Uso (el video se nombra por código ROL-014 o por id interno lote19-v37-r):
  py tools/resultados.py estado                              # JSON para el panel
  py tools/resultados.py veredicto <video> bien|regular|mal|ninguno [--fallos camara,manos] [--nota "…"]
  py tools/resultados.py fallo <video> <etiqueta>            # pone o quita una etiqueta de fallo
  py tools/resultados.py nota <video> "texto"
  py tools/resultados.py adjuntar <video> <ruta.mp4>|--ultimo # copia el generado a evidencia/<id>/generado/ y arma la hoja
  py tools/resultados.py quitar <video>                      # deshace el último «adjuntar» (asignación equivocada)
  py tools/resultados.py hoja <video>                        # (re)hace la comparación; imprime la ruta del HTML
  py tools/resultados.py ignorar <ruta>|--todos              # una descarga que no es de este proyecto
  py tools/resultados.py fallos                              # lista para Claude: lo que falta corregir
  py tools/resultados.py corregido <video> [--nota "qué cambió"]
  py tools/resultados.py resumen                             # estadísticas: qué falla más y dónde
  py tools/resultados.py carpeta <ruta>                      # dónde caen las descargas (por defecto ~/Downloads, hf_*.mp4)

Datos: catalogo/resultados.json (un «intento» por video generado). Los archivos pesados (copia del generado, tiras de
fotogramas, comparacion.html) van en evidencia/<id>/generado/, que no se versiona.
Etiquetas de fallo: camara, manos, cara, movimiento, personas, audio, bloqueado, otro.
"""
import argparse, datetime, fnmatch, hashlib, html, json, os, pathlib, re, shutil, subprocess, sys, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VEREDICTOS = ("bien", "regular", "mal")
ETIQUETAS = [("camara", "Cámara"), ("manos", "Manos y objetos"), ("cara", "Cara y expresión"), ("movimiento", "Movimiento"),
             ("personas", "Personas y vestuario"), ("audio", "Audio y diálogo"), ("bloqueado", "Bloqueado"), ("otro", "Otro")]
NOMBRE = dict(ETIQUETAS)
PATRONES = ["hf_*.mp4", "hf_*.mov", "hf_*.webm"]  # así nombra Higgsfield sus descargas (hf_<fecha>_<hora>_<uuid>)
N = 8  # instantes de la comparación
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
    d.setdefault("desde", time.time() - 2 * 86400)  # las descargas anteriores a la instalación no se ofrecen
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
    sys.exit(f"No encuentro el video «{ref}» en el catálogo (usa el código ROL-014 o el id lote19-v37-r).")


def estado_catalogo(vid, estado):
    """Cambia el estado del video en el catálogo y devuelve el que tenía."""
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


# ---------- intentos ----------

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
    """El intento en curso: el último si aún no se corrigió su prompt; si no, uno nuevo."""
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
    """(duración, ancho, alto) con ffprobe; None si no se puede leer."""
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
            return None  # puede estar a medio descargar: se reintenta en la próxima lectura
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
    """Arma evidencia/<id>/generado/comparacion.html con el último generado adjunto. Devuelve la ruta del HTML."""
    vid = e["id"]
    its = [it for it in d["videos"].get(vid, {}).get("intentos", []) if it.get("archivo")]
    if not its:
        sys.exit(f"{e.get('codigo', vid)}: todavía no tiene un video generado adjunto.")
    it = its[-1]
    gen = p(*it["archivo"].split("/"))
    orig = original_de(e)
    sg = sonda(gen)
    if sg is None:
        sys.exit(f"No se pudo leer el video generado: {gen}")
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
        aviso = (f'<p class="av">El original dura {it["dur_original"]:.1f} s y el generado {it["dur_generado"]:.1f} s: '
                 "se comparan los mismos segundos desde el inicio.</p>")
    bloque_orig = (f'<figure><figcaption>Original</figcaption><video id="o" src="{esc(orig_uri)}" muted playsinline></video></figure>'
                   if orig_uri else '<figure><figcaption>Original</figcaption><p class="av">No encuentro el archivo original.</p></figure>')
    tira_orig = f'<div class="fila"><b>Original</b><img src="original-{n}.jpg" alt="Original"></div>' if orig_uri else ""
    return f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(e.get('codigo', e['id']))} · comparación</title>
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
<p class="m">{esc(e['id'])} · intento {n} · generado de {it['dur_generado']:.1f} s. {esc(e.get('descripcion', ''))}</p>
{aviso}
<div class="dos">{bloque_orig}
<figure><figcaption>Generado</figcaption><video id="g" src="{esc(gen_nombre)}" playsinline></video></figure></div>
<div class="ctl"><button class="p" id="play">▶ Reproducir los dos</button><button id="ini">⏮ Inicio</button>
<input type="range" id="barra" min="0" max="{it['dur_generado']:.2f}" step="0.01" value="0"><span id="tt">0.0 s</span>
<select id="vel"><option value="1">Velocidad normal</option><option value="0.5">A la mitad</option><option value="0.25">A un cuarto</option></select>
<select id="son"><option value="g">Sonido: generado</option><option value="o">Sonido: original</option><option value="n">Sin sonido</option></select></div>
<p class="m">Los mismos {N} momentos de cada video. El veredicto se marca en el panel «Resultados» de Claude.</p>
<div class="sc"><div>{tira_orig}
<div class="fila"><b>Generado</b><img src="generado-{n}.jpg" alt="Generado"></div><div class="ts">{tiempos}</div></div></div>
<script>
const g=document.getElementById('g'),o=document.getElementById('o'),vs=[g,o].filter(Boolean);
const play=document.getElementById('play'),barra=document.getElementById('barra'),tt=document.getElementById('tt');
function ir(t){{vs.forEach(v=>{{v.currentTime=Math.min(t,(v.duration||t)-0.05)}});tt.textContent=t.toFixed(1)+' s'}}
play.onclick=()=>{{if(g.paused){{if(g.ended)ir(0);vs.forEach(v=>v.play());play.textContent='⏸ Pausa'}}else{{vs.forEach(v=>v.pause());play.textContent='▶ Reproducir los dos'}}}};
document.getElementById('ini').onclick=()=>{{vs.forEach(v=>v.pause());ir(0);barra.value=0;play.textContent='▶ Reproducir los dos'}};
barra.oninput=()=>ir(+barra.value);
g.ontimeupdate=()=>{{barra.value=g.currentTime;tt.textContent=g.currentTime.toFixed(1)+' s';if(o&&Math.abs(o.currentTime-g.currentTime)>0.15&&!o.ended)o.currentTime=g.currentTime}};
g.onended=()=>{{vs.forEach(v=>v.pause());play.textContent='▶ Reproducir los dos'}};
document.getElementById('vel').onchange=ev=>vs.forEach(v=>v.playbackRate=+ev.target.value);
document.getElementById('son').onchange=ev=>{{g.muted=ev.target.value!=='g';if(o)o.muted=ev.target.value!=='o'}};
</script></html>"""


# ---------- órdenes ----------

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
        return print(f"{e.get('codigo', vid)}: veredicto quitado")
    if it["veredicto"] and it["veredicto"] != a.veredicto:
        it["historial"].append([it["fecha"], it["veredicto"]])
    it["veredicto"], it["fecha"], it["sha"] = a.veredicto, ahora(), sha_prompt(vid)
    if a.veredicto == "bien":
        it["fallos"] = []
    for k in [x.strip() for x in (a.fallos or "").split(",") if x.strip()]:
        if k not in NOMBRE:
            sys.exit("etiqueta válida: " + ", ".join(NOMBRE))
        if k not in it["fallos"]:
            it["fallos"].append(k)
    if a.nota is not None:
        it["nota"] = a.nota.strip()
    previo = estado_catalogo(vid, ESTADO_CATALOGO[a.veredicto])
    it.setdefault("estado_previo", previo)
    guardar(d)
    print(f"{e.get('codigo', vid)}: {a.veredicto} (intento {it['n']})")


def cmd_fallo(a):
    d, e = cargar(), entrada(a.video)
    it = ultimo(d, e["id"])
    if not it or it.get("corregido") or it.get("veredicto") not in ("regular", "mal"):
        sys.exit("Primero marca el video como regular o mal.")
    if a.etiqueta not in NOMBRE:
        sys.exit("etiqueta válida: " + ", ".join(NOMBRE))
    if a.etiqueta in it["fallos"]:
        it["fallos"].remove(a.etiqueta)
    else:
        it["fallos"].append(a.etiqueta)
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: falla en {', '.join(NOMBRE[k] for k in it['fallos']) or '(sin etiquetas)'}")


def cmd_nota(a):
    d, e = cargar(), entrada(a.video)
    it = abierto(d, e["id"])
    it["nota"] = a.texto.strip()
    limpiar_vacio(d, e["id"])
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: nota guardada")


def cmd_adjuntar(a):
    d, e = cargar(), entrada(a.video)
    vid = e["id"]
    if a.ultimo:
        sueltos = sin_asignar(d, con_duracion=False)
        if not sueltos:
            sys.exit("No hay descargas nuevas sin asignar en " + ", ".join(d["carpetas"]))
        ruta = sueltos[0]["ruta"]
    else:
        ruta = a.ruta
    if not ruta or not os.path.isfile(ruta):
        sys.exit(f"No existe el archivo: {ruta}")
    it = ultimo(d, vid)
    if not it or it.get("corregido") or it.get("archivo"):
        it = nuevo_intento(d, vid)  # otro video generado = otro intento
    carpeta = p("evidencia", vid, "generado")
    os.makedirs(carpeta, exist_ok=True)
    destino = os.path.join(carpeta, f"intento-{it['n']}{os.path.splitext(ruta)[1].lower() or '.mp4'}")
    shutil.copy2(ruta, destino)
    it["archivo"] = os.path.relpath(destino, ROOT).replace(os.sep, "/")
    it["origen"] = os.path.abspath(ruta)
    guardar(d)
    print(f"{e.get('codigo', vid)}: adjuntado {os.path.basename(ruta)} (intento {it['n']})")
    try:
        print(hoja(d, e))
        guardar(d)
    except subprocess.SubprocessError as err:
        print(f"AVISO: no se pudo armar la comparación ({err})", file=sys.stderr)


def cmd_quitar(a):
    d, e = cargar(), entrada(a.video)
    vid = e["id"]
    it = ultimo(d, vid)
    if not it or not it.get("archivo"):
        sys.exit(f"{e.get('codigo', vid)}: no tiene un video generado adjunto en su último intento.")
    carpeta = p("evidencia", vid, "generado")
    for nombre in (os.path.basename(it["archivo"]), f"generado-{it['n']}.jpg", f"original-{it['n']}.jpg", f"comparacion-{it['n']}.jpg"):
        try:
            os.remove(os.path.join(carpeta, nombre))
        except OSError:
            pass
    it["archivo"], it["origen"] = "", ""
    limpiar_vacio(d, vid)
    guardar(d)
    print(f"{e.get('codigo', vid)}: video generado quitado (la descarga vuelve a «sin asignar»)")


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
    print(f"{len(rutas)} descarga(s) ignorada(s)")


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
        return print("No hay videos generados por corregir.")
    print(f"VIDEOS GENERADOS POR CORREGIR ({len(lista)}): veredicto del usuario tras generar en Higgsfield.")
    print("Es lo que VIO el usuario en el resultado: contrástalo con la comparación y con el prompt antes de cambiar nada.\n")
    for e, it in lista:
        vid = e["id"]
        print(f"- {e.get('codigo', '')} · {vid} · «{e.get('titulo', '')}» · intento {it['n']} · {it['veredicto'].upper()}"
              f" · falla en: {', '.join(NOMBRE[k] for k in it['fallos']) or '(sin etiquetar)'}")
        if it.get("nota"):
            print(f"  nota del usuario: «{it['nota']}»")
        cambio = it.get("sha") and it["sha"] != sha_prompt(vid)
        print(f"  prompt: prompts/{vid}.md ({'CAMBIÓ después del veredicto' if cambio else 'sin cambios desde el veredicto'})")
        if it.get("archivo"):
            base = f"evidencia/{vid}/generado"
            if it.get("con_original"):
                print(f"  comparación (fila de arriba = original, abajo = generado; instantes "
                      f"{', '.join(str(t) for t in it.get('instantes', []))} s): {base}/comparacion-{it['n']}.jpg")
            else:
                print(f"  fotogramas del generado: {base}/generado-{it['n']}.jpg (no se encontró el original)")
            print(f"  video generado: {it['archivo']} ({it.get('dur_generado', '?')} s; original {it.get('dur_original', '?')} s)")
        else:
            print("  sin video generado adjunto: solo hay el veredicto y la nota (pídele el video si hace falta verlo)")
    print("\nAl corregir cada prompt: py tools/resultados.py corregido <codigo> --nota \"qué cambiaste\"")


def cmd_corregido(a):
    d, e = cargar(), entrada(a.video)
    it = ultimo(d, e["id"])
    if not it or it.get("veredicto") not in ("regular", "mal"):
        sys.exit(f"{e.get('codigo', e['id'])}: no tiene un veredicto regular o mal por corregir.")
    it["corregido"] = ahora()
    it["correccion"] = (a.nota or "").strip()
    it["sha_corregido"] = sha_prompt(e["id"])
    guardar(d)
    print(f"{e.get('codigo', e['id'])}: prompt corregido; queda por volver a generar")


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
        tramo = "hasta 8 s" if dur <= 8 else "9 a 15 s" if dur <= 15 else "más de 15 s"
        for grupo, k in ((por_cat, e.get("categoria", "?")), (por_dur, tramo)):
            grupo.setdefault(k, {"bien": 0, "regular": 0, "mal": 0})[fin] += 1
        for it in vistos:
            for k in it["fallos"]:
                por_fallo[k] = por_fallo.get(k, 0) + 1
    n = sum(tot.values())
    if not n:
        return print("Todavía no hay veredictos de videos generados.")
    print(f"Videos con veredicto: {n} de {len(cat)} · bien {tot['bien']} · regular {tot['regular']} · mal {tot['mal']}")
    print(f"Salieron bien al primer intento: {primera[0]} de {primera[1]}")
    for titulo, grupo in (("Por categoría", por_cat), ("Por duración", por_dur)):
        print(titulo + ": " + " · ".join(f"{k}: {g['bien']} bien, {g['regular']} regular, {g['mal']} mal" for k, g in sorted(grupo.items())))
    if por_fallo:
        print("Lo que más falla: " + " · ".join(f"{NOMBRE.get(k, k)} {c}" for k, c in sorted(por_fallo.items(), key=lambda x: -x[1])))


def cmd_carpeta(a):
    d = cargar()
    ruta = os.path.abspath(a.ruta)
    if not os.path.isdir(ruta):
        sys.exit(f"No existe la carpeta: {ruta}")
    d["carpetas"] = [ruta]
    guardar(d)
    print(f"Las descargas se buscan en {ruta} ({', '.join(d['patrones'])})")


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
