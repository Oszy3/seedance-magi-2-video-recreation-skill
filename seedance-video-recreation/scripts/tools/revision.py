#!/usr/bin/env python3
"""Hoja de revisión HTML por video: fotogramas del original junto a lo que el prompt afirma, en español, con casillas.

Uso:  py tools/revision.py <id> [--n N] [--paso 0.125] [--sin-traducir]
Salida: evidencia/<id>/revision.html  (+ evidencia/<id>/revision-frames/*.jpg, rutas relativas; + revision-cache.json)

Flujo: el agente genera la hoja → el usuario la abre, marca Incorrecto/Duda/Falta y pulsa «Exportar correcciones» →
descarga correcciones-usuario-<id>.md (una línea por marca, con la CITA LITERAL en inglés) → el agente principal aplica cada
línea con Edit buscando esa cita. Todo se genera por código; no interviene ningún modelo de Claude.

- Ventanas: se parsean del Timeline («a-bs: texto»); las de más de 1 s se dividen en tiras de ≤1 s.
- Frases: el texto se parte por «. », «; » y «: "» (sin romper lo que va entre comillas) y se traduce frase por frase con
  argostranslate (entorno ~/.cache/seedance-tools/venv-translate, ver tools/requirements-translate.txt). Caché:
  evidencia/<id>/revision-cache.json. Sin traductor, la hoja sale igual con el inglés como texto principal y un aviso.
- Afirmaciones críticas: las de tools/afirmaciones.py. Por defecto se extraen del bloque ACTUAL (así las citas coinciden); con --n N
  se leen de afirmaciones-N.json y se descartan las que ya no están literalmente en el bloque.
"""
import argparse, hashlib, html, json, math, os, re, shutil, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

VENV_TR = os.path.join(os.path.expanduser("~"), ".cache", "seedance-tools", "venv-translate", "Scripts", "python.exe")
WIN_RX = re.compile(r"^\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)s:\s*(.*)$")


# ----------------------------------------------------------------- parseo (puro, sin ffmpeg ni traductor)
def parse_windows(block):
    """[(a, b, texto)] de las líneas «a-bs: texto» del bloque (misma regex que el lint)."""
    out = []
    for l in block.splitlines():
        m = WIN_RX.match(l)
        if m:
            out.append((float(m[1]), float(m[2]), m[3].strip()))
    return out


def split_strips(a, b, max_len=1.0):
    """Tiras de ≤max_len s que cubren [a, b]: [(a0, b0), …]."""
    n = max(1, int(math.ceil((b - a) / max_len - 1e-9)))
    paso = (b - a) / n
    return [(round(a + i * paso, 3), round(a + (i + 1) * paso, 3)) for i in range(n)]


def split_sentences(text):
    """Frases de un texto: corta en «. » (el punto se queda), «; » y «: "» sin romper lo que va entre comillas.
    Cada frase es una subcadena EXACTA del texto (para citarla con Edit). Un punto solo corta si lo que sigue no empieza en minúscula."""
    out, start, inq, i, n = [], 0, False, 0, len(text)

    def push(a, b):
        s = text[a:b].strip()
        if s.endswith(";"):
            s = s[:-1].rstrip()
        if s:
            out.append(s)

    while i < n:
        c = text[i]
        if c == '"':
            inq = not inq
        elif not inq:
            nxt = text[i + 1] if i + 1 < n else ""
            if c == "." and (i + 1 == n or (nxt.isspace() and _sigue_mayus(text, i + 1)) ) and not _decimal(text, i):
                push(start, i + 1); start = i + 1
            elif c == ";" and (nxt.isspace() or i + 1 == n):
                push(start, i + 1); start = i + 1
            elif c == ":" and text[i + 1:i + 3] == ' "':
                push(start, i + 1); start = i + 1
        i += 1
    push(start, n)
    return out


def _sigue_mayus(text, i):
    j = i
    while j < len(text) and text[j].isspace():
        j += 1
    return j >= len(text) or not text[j].islower()


def _decimal(text, i):
    return i > 0 and text[i - 1].isdigit() and i + 1 < len(text) and text[i + 1].isdigit()


def parse_sections(block):
    """Divide el bloque en secciones: apertura (todo antes de Critical blocking), critical, timeline, camera, audio, avoid.
    Devuelve [(clave, [líneas no vacías])] en orden de aparición; los párrafos desconocidos se unen a la sección previa."""
    paras = [p for p in re.split(r"\n\s*\n", block.strip()) if p.strip()]
    secs, vistas_critical = [], False
    for p in paras:
        lineas = [l.rstrip() for l in p.splitlines() if l.strip()]
        h = lineas[0]
        if h.startswith("Critical blocking:"):
            key, vistas_critical = "critical", True
        elif h.startswith("Timeline:"):
            key = "timeline"
        elif h.startswith("Camera:"):
            key = "camera"
        elif h.startswith("Audio:"):
            key = "audio"
        elif h.startswith("Avoid:") or h.startswith("Natural color"):
            key = "avoid"
        elif not vistas_critical:
            key = "apertura"
        else:
            key = secs[-1][0] if secs else "apertura"
        if secs and secs[-1][0] == key:
            secs[-1][1].extend(lineas)
        else:
            secs.append((key, lineas))
    return secs


TIEMPO_RX = re.compile(r"\b(?:at|by|until|from|about|around|before|after)\s+(?:about\s+)?(\d+(?:\.\d+)?)\s*s\b|\b(\d+(?:\.\d+)?)s\b")


def tiempos_en(texto):
    out = []
    for m in TIEMPO_RX.finditer(texto):
        out.append(float(m[1] or m[2]))
    return out


def asignar_afirmaciones(items, wins, solo_criticas=True):
    """Reparte afirmaciones por ventana: {índice de ventana: [items]} y {sección: [items sin tiempo]}.
    - con ventana propia (Timeline): a esa ventana;
    - sin ventana pero con tiempo en el texto («at about 4.4s»): a la ventana que contiene el PRIMER tiempo;
    - sin tiempo: a su sección (clave en minúsculas: order/gaze/expression/camera…)."""
    por_ventana, por_seccion = {}, {}
    for it in items:
        if solo_criticas and not it.get("critica"):
            continue
        w = it.get("ventana")
        idx = None
        if w:
            idx = _ventana_de(wins, w[0], w[1], medio=True)
        else:
            ts = tiempos_en(it["texto"])
            if ts:
                idx = _ventana_de(wins, ts[0], ts[0])
        if idx is not None:
            por_ventana.setdefault(idx, []).append(it)
        else:
            por_seccion.setdefault(it.get("seccion", "Order"), []).append(it)
    return por_ventana, por_seccion


def _ventana_de(wins, a, b, medio=False):
    if not wins:
        return None
    t = (a + b) / 2 if medio else a
    for i, (wa, wb, _) in enumerate(wins):
        if wa - 1e-6 <= t < wb - 1e-6:
            return i
    return len(wins) - 1 if t >= wins[-1][1] - 1e-6 and t <= wins[-1][1] + 0.05 else None


# ----------------------------------------------------------------- resaltado de términos
_EN_PATRONES = [
    ("hand", r"\b(?:(?:left|right|both)\s+(?:hands?|arms?|wrist|foot|feet|leg|elbow)|hands?|arms?|fingers?|wrist)\b"),
    ("time", r"\b(?:at|by|until|from|about|around)\s+(?:about\s+)?\d+(?:\.\d+)?s\b|\b\d+(?:\.\d+)?s\b"),
    ("pct", r"\b\d+(?:\.\d+)?%(?:\s*(?:to|or|-)\s*\d+(?:\.\d+)?%)?|\b(?:one|two|three)\s+(?:third|thirds|quarter|quarters|half)s?\b"),
    ("cam", r"\b(?:pans?|panning|tilts?|tilting|zoom\w*|dolly\w*|push(?:es)? in|tracks?|tracking|handheld|rolls? slightly)\b"),
    ("lr", r"\b(?:left|right)\b"),
    ("obj", r"\b(?:balls?|phone|cellphone|cup|bottle|glass|bag|microphone|mic|paper|sheet|flag|stick|bat|racket|helmet|camera|"
            r"shoes?|keys?|cards?|towel|umbrella|book|plate|bowl|basket|box|hat|cap|mask|sign|screen)\b"),
]
_EN_RX = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _EN_PATRONES), re.I)
_ES_PATRONES = [
    ("hand", r"\b(?:mano|manos|brazo|brazos|dedos?|mu[ñn]eca)\b"),
    ("time", r"\b\d+(?:[.,]\d+)?\s?s\b"),
    ("pct", r"\b\d+(?:[.,]\d+)?\s?%|\b(?:un|dos|tres)\s+(?:tercio|tercios|cuarto|cuartos|mitad)\b"),
    ("cam", r"\b(?:panor[aá]mic\w*|inclin\w*|zoom\w*|dolly\w*|travelling|plano)\b"),
    ("lr", r"\b(?:izquierd[oa]s?|derech[oa]s?)\b"),
]
_ES_RX = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _ES_PATRONES), re.I)


def resaltar(texto, es=False):
    """HTML escapado del texto con <span class="h-<tipo>"> alrededor de los términos críticos (no cambia el texto)."""
    rx = _ES_RX if es else _EN_RX
    out, pos = [], 0
    for m in rx.finditer(texto):
        out.append(html.escape(texto[pos:m.start()]))
        out.append(f'<span class="h-{m.lastgroup}">{html.escape(m[0])}</span>')
        pos = m.end()
    out.append(html.escape(texto[pos:]))
    return "".join(out)


# ----------------------------------------------------------------- traducción (caché + subproceso en el venv aislado)
def trocear_comillas(frase):
    """[(texto, es_cita)]: lo que va entre comillas dobles (diálogo) no se traduce."""
    return [(p, p.startswith('"')) for p in re.split(r'("[^"]*")', frase) if p != ""]


def cargar_cache(ruta):
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return {}


def traducir(frases, ruta_cache, sin_traducir=False):
    """Devuelve ({frase_en: frase_es}, aviso|None). Nunca lanza: si falta el traductor, aviso y diccionario con lo que haya en caché."""
    cache = cargar_cache(ruta_cache)
    pend = [f for f in dict.fromkeys(frases) if f not in cache and any(not c for _, c in trocear_comillas(f))]
    aviso = None
    if sin_traducir:
        aviso = "Traducción desactivada (--sin-traducir): el inglés es el texto principal donde no hay caché."
    elif pend:
        if not os.path.exists(VENV_TR):
            aviso = ("No está el traductor (argostranslate): el inglés es el texto principal. Instálalo según "
                     "tools/requirements-translate.txt y vuelve a generar la hoja.")
        else:
            try:
                segs = sorted({t.strip() for f in pend for t, c in trocear_comillas(f) if not c and t.strip()})
                tmp = ruta_cache + ".tmp-in.json"
                json.dump(segs, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
                r = subprocess.run([VENV_TR, "-I", os.path.join(ROOT, "tools", "traducir_argos.py"), tmp],
                                   capture_output=True, text=True, encoding="utf-8", timeout=900)
                os.remove(tmp)
                if r.returncode != 0:
                    raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
                tr = json.loads(r.stdout)
                for f in pend:
                    partes = []
                    for t, c in trocear_comillas(f):
                        if c or not t.strip():
                            partes.append(t)
                        else:
                            lead = t[:len(t) - len(t.lstrip())]
                            trail = t[len(t.rstrip()):]
                            partes.append(lead + tr.get(t.strip(), t.strip()) + trail)
                    cache[f] = "".join(partes)
                json.dump(cache, open(ruta_cache, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            except Exception as e:  # nunca fallar por la traducción
                aviso = f"El traductor falló ({str(e)[:200]}): el inglés es el texto principal donde no hay caché."
    return {f: cache[f] for f in frases if f in cache}, aviso


# ----------------------------------------------------------------- fotogramas
def extraer_fotogramas(video, destino, duracion, paso, ancho=400):
    """Un fotograma cada `paso` s en destino/f_<ms>.jpg (ms = tiempo*1000, 5 cifras). Devuelve {tiempo: nombre} o {} si falla."""
    ff = shutil.which("ffmpeg")
    if not ff or not video or not os.path.exists(video):
        return {}
    os.makedirs(destino, exist_ok=True)
    fps = 1.0 / paso
    for f in os.listdir(destino):
        if f.startswith("f_") and f.endswith(".jpg"):
            os.remove(os.path.join(destino, f))
    r = subprocess.run([ff, "-v", "error", "-y", "-i", video, "-vf", f"fps={fps:g}:round=near,scale={ancho}:-2", "-q:v", "4",
                        os.path.join(destino, "tmp_%04d.jpg")], capture_output=True, text=True)
    if r.returncode != 0:
        return {}
    out = {}
    for f in sorted(os.listdir(destino)):
        m = re.match(r"tmp_(\d+)\.jpg$", f)
        if m:
            t = round((int(m[1]) - 1) * paso, 3)
            if t > duracion + 1e-6:
                os.remove(os.path.join(destino, f)); continue
            nuevo = f"f_{int(round(t * 1000)):05d}.jpg"
            os.replace(os.path.join(destino, f), os.path.join(destino, nuevo))
            out[t] = nuevo
    return out


def fotogramas_de(frames, a, b, paso):
    """Tiempos disponibles en [a, b] (múltiplos de `paso`)."""
    k0 = int(math.ceil(a / paso - 1e-6))
    k1 = int(math.floor(b / paso + 1e-6))
    return [round(k * paso, 3) for k in range(k0, k1 + 1) if round(k * paso, 3) in frames]


# ----------------------------------------------------------------- HTML
CSS = """
:root{--bg:#fafaf7;--fg:#1d1d1b;--mut:#6b6b66;--card:#fff;--bd:#d9d8d0;--ok:#2e7d32;--bad:#c62828;--q:#b26a00;--ac:#1f5fbf;
--lr:#d94f00;--hand:#8e24aa;--time:#0277bd;--pct:#00897b;--cam:#c2185b;--obj:#6d4c41}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#eceae2;--mut:#9a988f;--card:#1f1f1c;--bd:#3a3a35;--ac:#7aa7ff;
--lr:#ff8a50;--hand:#d28be0;--time:#5fb8ee;--pct:#4fd1bf;--cam:#f06fa0;--obj:#c4a08f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,Segoe UI,sans-serif}
header{padding:14px 16px;border-bottom:1px solid var(--bd);background:var(--card)}
h1{font-size:18px;margin:0 0 4px}h2{font-size:15px;margin:0}
.meta{color:var(--mut);font-size:13px}.meta code{font-size:12px}
.aviso{margin:10px 16px;padding:8px 12px;border:1px solid var(--q);border-left-width:4px;border-radius:6px;font-size:14px}
.barra{position:sticky;top:0;z-index:5;display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:8px 16px;background:var(--card);border-bottom:1px solid var(--bd)}
button{font:inherit;font-size:13px;padding:5px 10px;border:1px solid var(--bd);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer}
button:hover{border-color:var(--ac)}button.pri{background:var(--ac);color:#fff;border-color:var(--ac)}
main{padding:12px 16px;max-width:1280px;margin:0 auto}
.fila{display:grid;grid-template-columns:minmax(300px,460px) 1fr;gap:14px;background:var(--card);border:1px solid var(--bd);border-radius:8px;padding:12px;margin:0 0 12px}
@media (max-width:820px){.fila{grid-template-columns:1fr}}
.tira-t{font-size:12px;color:var(--mut);margin:6px 0 2px}.tira{display:flex;flex-wrap:wrap;gap:4px}
.fot{width:104px;text-align:center;font-size:11px;color:var(--mut);cursor:zoom-in}.fot img{width:104px;height:auto;display:block;border-radius:3px;background:#0002}
.vent{font-weight:600;font-size:16px;margin:0 0 6px}.vent small{font-weight:400;color:var(--mut)}
.item{padding:6px 8px;margin:4px 0;border-left:3px solid var(--bd);border-radius:0 6px 6px 0}
.item[data-estado=Incorrecto]{border-left-color:var(--bad);background:#c6282810}.item[data-estado=Duda]{border-left-color:var(--q);background:#b26a0012}
.item[data-estado=Correcto]{border-left-color:var(--ok)}
.es{display:inline}.sin-es .es{font-style:normal}.en{display:none;margin:3px 0 0;padding:4px 8px;font-size:13px;color:var(--mut);border-radius:4px;background:#8881}
.en.abierto,body.todo-en .en{display:block}
.btn-en{font-size:11px;padding:0 6px;margin-left:6px;vertical-align:1px;color:var(--ac)}
.marc{display:inline-flex;gap:3px;margin-left:8px;vertical-align:middle}.marc button{font-size:12px;padding:1px 8px}
.marc button.on[data-e=Correcto]{background:var(--ok);color:#fff;border-color:var(--ok)}.marc button.on[data-e=Incorrecto]{background:var(--bad);color:#fff;border-color:var(--bad)}
.marc button.on[data-e=Duda]{background:var(--q);color:#fff;border-color:var(--q)}
.nota{display:none;width:100%;margin-top:4px;font:inherit;font-size:14px;padding:4px 8px;border:1px solid var(--bd);border-radius:6px;background:var(--bg);color:var(--fg)}
.item[data-estado=Incorrecto] .nota,.item[data-estado=Duda] .nota,.falta.on .nota,.fallo.on .nota{display:block}
.crit-t{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);margin:10px 0 2px}
.falta,.fallo{margin-top:8px;font-size:13px;color:var(--mut)}.falta.on,.fallo.on{color:var(--fg)}
details.sec{background:var(--card);border:1px solid var(--bd);border-radius:8px;margin:0 0 12px}
details.sec>summary{padding:10px 12px;cursor:pointer;font-weight:600}details.sec>.cuerpo{padding:0 12px 12px}
.sec-grid{display:grid;grid-template-columns:1fr minmax(240px,320px);gap:14px}@media (max-width:820px){.sec-grid{grid-template-columns:1fr}}
.lado{position:sticky;top:52px;align-self:start;max-height:calc(100vh - 64px);overflow:auto}
.etq{font-weight:600;font-size:13px;margin:10px 0 2px}pre.tr{white-space:pre-wrap;font-size:12px;background:#8881;padding:8px;border-radius:6px;max-height:340px;overflow:auto}
.h-lr{color:var(--lr);font-weight:600}.h-hand{color:var(--hand);font-weight:600}.h-time{color:var(--time);font-weight:600}
.h-pct{color:var(--pct);font-weight:600}.h-cam{color:var(--cam);font-weight:600}.h-obj{color:var(--obj);font-weight:600}
.leyenda span{margin-right:10px;font-size:12px}
#lb{display:none;position:fixed;inset:0;background:#000c;z-index:20;align-items:center;justify-content:center;cursor:zoom-out}#lb.on{display:flex}#lb img{max-height:94vh;max-width:94vw}
#salida{width:100%;height:160px;margin-top:8px;font:12px/1.4 ui-monospace,Consolas,monospace;display:none}
"""

JS = r"""
const ID=__ID__, SHA=__SHA__, KEY='rev-'+ID+'-'+SHA.slice(0,12);
let estado={}; try{estado=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
function guardar(){try{localStorage.setItem(KEY,JSON.stringify(estado))}catch(e){} contar()}
function contar(){const n=document.querySelectorAll('.item[data-estado=Incorrecto],.item[data-estado=Duda],.falta.on,.fallo.on').length;document.getElementById('cnt').textContent=n+' marca'+(n==1?'':'s')}
document.querySelectorAll('.item').forEach(it=>{
  const k=it.dataset.k, nota=it.querySelector('.nota');
  const s=estado[k]; if(s){setE(it,s.e,false); if(nota) nota.value=s.n||''}
  it.querySelectorAll('.marc button').forEach(b=>b.onclick=()=>{setE(it,it.dataset.estado===b.dataset.e?'':b.dataset.e,true)});
  if(nota) nota.oninput=()=>{(estado[k]=estado[k]||{}).n=nota.value;guardar()};
  const be=it.querySelector('.btn-en'); if(be) be.onclick=()=>it.querySelector('.en').classList.toggle('abierto');
});
function setE(it,e,sav){it.dataset.estado=e;it.querySelectorAll('.marc button').forEach(b=>b.classList.toggle('on',b.dataset.e===e));
  if(sav){(estado[it.dataset.k]=estado[it.dataset.k]||{}).e=e;guardar()}}
document.querySelectorAll('.falta,.fallo').forEach(el=>{const k=el.dataset.k, c=el.querySelector('input[type=checkbox]'), t=el.querySelector('.nota');
  const s=estado[k]; if(s){c.checked=!!s.e; el.classList.toggle('on',c.checked); t.value=s.n||''}
  c.onchange=()=>{el.classList.toggle('on',c.checked);(estado[k]=estado[k]||{}).e=c.checked?'1':'';guardar()};
  t.oninput=()=>{(estado[k]=estado[k]||{}).n=t.value;guardar()}});
document.getElementById('todo').onclick=function(){document.body.classList.toggle('todo-en');this.textContent=document.body.classList.contains('todo-en')?'Ocultar el inglés':'Mostrar todo el inglés'};
document.getElementById('limpiar').onclick=()=>{if(confirm('¿Borrar todas las marcas de esta hoja?')){estado={};try{localStorage.removeItem(KEY)}catch(e){};location.reload()}};
function generar(){
  const L=['# Correcciones del usuario — '+ID,'','Versión del prompt: sha256 '+SHA,'',
   'Cada línea: ventana · estado · CITA LITERAL en inglés (buscar con Edit) · lo que dice el usuario (en español).',''];
  let n=0;
  document.querySelectorAll('.item').forEach(it=>{const e=it.dataset.estado; if(e!=='Incorrecto'&&e!=='Duda')return;
    const nota=(it.querySelector('.nota').value||'').trim().replace(/\s+/g,' ');
    L.push('- ['+it.dataset.donde+'] **'+e.toUpperCase()+'** — cita: `'+it.dataset.cita.replace(/`/g,"'")+'` — usuario: '+(nota||'(sin comentario)'));n++});
  document.querySelectorAll('.fallo.on').forEach(el=>{const nota=(el.querySelector('.nota').value||'').trim().replace(/\s+/g,' ');
    L.push('- ['+el.dataset.donde+'] **FALLO EN LA SECCIÓN** — cita: `'+el.dataset.cita.replace(/`/g,"'")+'` — usuario: '+(nota||'(sin comentario)'));n++});
  document.querySelectorAll('.falta.on').forEach(el=>{const nota=(el.querySelector('.nota').value||'').trim().replace(/\s+/g,' ');
    L.push('- ['+el.dataset.donde+'] **FALTA** — (algo que se ve en los fotogramas y no está en el prompt) — usuario: '+(nota||'(sin comentario)'));n++});
  if(!n)L.push('(sin marcas)');
  return L.join('\n')+'\n'}
document.getElementById('exp').onclick=()=>{const t=generar();
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/markdown;charset=utf-8'}));a.download='correcciones-usuario-'+ID+'.md';document.body.appendChild(a);a.click();a.remove();
  const o=document.getElementById('salida');o.style.display='block';o.value=t;
  try{navigator.clipboard.writeText(t)}catch(e){}};
document.querySelectorAll('.fot').forEach(f=>f.onclick=()=>{const lb=document.getElementById('lb');lb.querySelector('img').src=f.dataset.src;lb.classList.add('on')});
document.getElementById('lb').onclick=()=>document.getElementById('lb').classList.remove('on');
contar();
"""


class Hoja:
    def __init__(self, pid, sha, trad):
        self.pid, self.sha, self.trad = pid, sha, trad
        self.k = 0

    def _nk(self):
        self.k += 1
        return f"i{self.k}"

    def item(self, en, donde, marcas=True, etiqueta=""):
        """Un elemento marcable: español principal (o inglés si no hay traducción), inglés plegable, marcas."""
        k = self._nk()
        es = self.trad.get(en)
        if es:
            principal = f'<span class="es">{resaltar(es, es=True)}</span><button class="btn-en" title="ver esta frase en inglés">EN</button>'
            ingles = f'<div class="en">{resaltar(en)}</div>'
        else:
            principal = f'<span class="es">{resaltar(en)}</span>'
            ingles = ""
        m = ""
        if marcas:
            m = ('<span class="marc"><button data-e="Correcto" title="Correcto">✓</button>'
                 '<button data-e="Incorrecto" title="Incorrecto">✗</button><button data-e="Duda" title="Duda">?</button></span>')
        return (f'<div class="item" data-k="{k}" data-estado="" data-donde="{html.escape(donde, True)}" data-cita="{html.escape(en, True)}">'
                f'{etiqueta}{principal}{m}{ingles}<input class="nota" type="text" placeholder="¿Qué está mal o qué dudas? (en español)"></div>')

    def claim(self, it, donde):
        etq = f'<span class="meta">[{html.escape(it["id"])} · {html.escape(", ".join(it["categorias"]))}] </span>'
        return self.item(it["texto"], donde, True, etq)

    def falta(self, donde):
        k = self._nk()
        return (f'<div class="falta" data-k="{k}" data-donde="{html.escape(donde, True)}"><label><input type="checkbox"> '
                f'Falta algo que se ve en los fotogramas</label><input class="nota" type="text" placeholder="¿Qué se ve y no está en el prompt?"></div>')

    def fallo(self, donde, cita):
        k = self._nk()
        return (f'<div class="fallo" data-k="{k}" data-donde="{html.escape(donde, True)}" data-cita="{html.escape(cita, True)}"><label>'
                f'<input type="checkbox"> Hay un fallo aquí (en esta sección)</label><input class="nota" type="text" placeholder="¿Cuál?"></div>')


def tira_html(frames, ts, rel):
    celdas = []
    for t in ts:
        src = html.escape(f"{rel}/{frames[t]}", True)
        celdas.append(f'<div class="fot" data-src="{src}"><img loading="lazy" src="{src}" alt="">{t:g} s</div>')
    return '<div class="tira">' + "".join(celdas) + "</div>"


ETIQ_SEC = {"apertura": "Apertura, Setting y vestuario", "critical": "Critical blocking (Order, Gaze, Expression, Tone)",
            "camera": "Camera", "audio": "Audio", "avoid": "Avoid y cierre"}
SEC_A_CLAVE = {"Order": "critical", "Gaze": "critical", "Expression": "critical", "Tone": "critical", "Camera": "camera", "Audio": "audio"}


LABEL_RX = re.compile(r"^([A-Z][A-Za-z0-9 ]{1,30}):\s+(.*)$")


def etiqueta_linea(l):
    """«Order: texto» → ("Order", "texto"); una línea sin etiqueta → ("", línea)."""
    m = LABEL_RX.match(l)
    if m:
        return m[1], m[2]
    m = re.match(r"^([A-Z][A-Za-z0-9 ]{1,30}):$", l)  # «Critical blocking:» solo, con el contenido en las líneas siguientes
    return (m[1], "") if m else ("", l)


def seccion_html(h, key, lineas, frames, rel, dur, paso, extra_items, transcript, abierta):
    cuerpo = []
    for l in lineas:
        etq, resto = etiqueta_linea(l)
        if etq:
            cuerpo.append(f'<div class="etq">{html.escape(etq)}</div>')
        for fr in split_sentences(resto):
            cuerpo.append(h.item(fr, ETIQ_SEC[key].split(" (")[0] + (f" / {etq}" if etq else "")))
    if extra_items:
        cuerpo.append('<div class="crit-t">Afirmaciones críticas sin tiempo en esta sección</div>')
        cuerpo += [h.claim(it, ETIQ_SEC[key].split(" (")[0] + f" / {it['seccion']}") for it in extra_items]
    primera = next((fr for l in lineas for fr in split_sentences(etiqueta_linea(l)[1])), "")  # cita literal: la 1.ª frase de la sección
    cuerpo.append(h.fallo(ETIQ_SEC[key].split(" (")[0], primera))
    lado = ""
    if key in ("apertura", "critical") and frames:
        ts = sorted(frames)
        if key == "apertura":
            elegidos = [ts[0], ts[len(ts) // 2], ts[-1]]
            titulo = "Fotogramas: inicio, mitad y final"
        else:  # el bloque crítico describe todo el video: ~8 fotogramas repartidos
            n = min(8, len(ts))
            elegidos = sorted({ts[round(i * (len(ts) - 1) / max(n - 1, 1))] for i in range(n)})
            titulo = "Fotogramas repartidos por el video"
        lado = f'<div class="etq">{titulo}</div>' + tira_html(frames, elegidos, rel)
    if key == "audio" and transcript:
        lado = '<div class="etq">transcript.txt</div><pre class="tr">' + html.escape(transcript) + "</pre>"
    if lado:
        cuerpo_html = f'<div class="sec-grid"><div>{"".join(cuerpo)}</div><div class="lado">{lado}</div></div>'
    else:
        cuerpo_html = "".join(cuerpo)
    return (f'<details class="sec"{" open" if abierta else ""}><summary>{html.escape(ETIQ_SEC[key])}</summary>'
            f'<div class="cuerpo">{cuerpo_html}</div></details>')


def construir(pid, block, items, trad, frames, paso, meta, sha, aviso, n_desc, rel="revision-frames", transcript=""):
    wins = parse_windows(block)
    secs = parse_sections(block)
    dur = float(meta.get("duration_s") or (wins[-1][1] if wins else 0))
    por_v, por_s = asignar_afirmaciones(items, wins)
    h = Hoja(pid, sha, trad)
    # sin ventana ni sección conocida → a la sección crítica
    secs_cl = {}
    for sname, its in por_s.items():
        secs_cl.setdefault(SEC_A_CLAVE.get(sname, "critical"), []).extend(its)
    filas = []
    for i, (a, b, txt) in enumerate(wins):
        donde = f"Ventana {a:g}-{b:g}s"
        tiras = []
        for (sa, sb) in split_strips(a, b):
            ts = fotogramas_de(frames, sa, sb if sb < b else b, paso)
            if sb < b:  # no repetir el fotograma de borde entre tiras consecutivas
                ts = [t for t in ts if t < sb - 1e-6]
            if ts:
                tiras.append(f'<div class="tira-t">{sa:g}–{sb:g} s</div>' + tira_html(frames, ts, rel))
        if not tiras:
            tiras = ['<div class="meta">(sin fotogramas: no se encontró el video original)</div>']
        frases = split_sentences(txt)
        textos = "".join(h.item(f, donde) for f in frases)
        crit = por_v.get(i, [])
        crit_html = ""
        if crit:
            crit_html = '<div class="crit-t">Afirmaciones críticas de esta ventana</div>' + "".join(h.claim(it, donde) for it in crit)
        filas.append(f'<section class="fila"><div>{"".join(tiras)}</div><div><div class="vent">{a:g}–{b:g} s '
                     f'<small>(ventana {i + 1}/{len(wins)})</small></div>{textos}{crit_html}{h.falta(donde)}</div></section>')
    secciones = []
    for key, lineas in secs:
        if key == "timeline":
            continue
        secciones.append((key, lineas))
    # orden: critical primero (abierta), luego la ventana, luego el resto plegado
    def sec(key, lineas):
        return seccion_html(h, key, lineas, frames, rel, dur, paso, secs_cl.get(key, []), transcript, abierta=(key == "critical"))
    sec_html = {k: sec(k, ls) for k, ls in secciones}
    previas = "".join(sec_html[k] for k in ("apertura", "critical") if k in sec_html)
    resto = "".join(sec_html[k] for k in ("camera", "audio", "avoid") if k in sec_html)
    src = meta.get("source", "")
    enlace = (f'<a href="{html.escape("file:///" + src.replace(chr(92), "/"), True)}">{html.escape(os.path.basename(src))}</a>'
              if src else "(sin ruta de origen en meta.json)")
    leyenda = ('<span class="leyenda"><span class="h-lr">izquierda/derecha</span><span class="h-hand">manos</span>'
               '<span class="h-time">tiempos</span><span class="h-pct">% del encuadre</span><span class="h-cam">cámara</span>'
               '<span class="h-obj">objetos</span></span>')
    av = f'<div class="aviso">{html.escape(aviso)}</div>' if aviso else ""
    desc = f'<div class="aviso">{n_desc} afirmación(es) de afirmaciones-N.json ya no están literalmente en el bloque y se omitieron.</div>' if n_desc else ""
    js = JS.replace("__ID__", json.dumps(pid)).replace("__SHA__", json.dumps(sha))
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisión {html.escape(pid)}</title><style>{CSS}</style></head><body>
<header><h1>Revisión del prompt — {html.escape(pid)}</h1>
<div class="meta">Versión (sha256 del bloque): <code>{sha[:16]}</code> · duración {dur:g} s · {len(wins)} ventanas · video original: {enlace}</div>
<div class="meta" style="margin-top:4px">{leyenda}</div></header>
<div class="barra"><button class="pri" id="exp">Exportar correcciones</button><button id="todo">Mostrar todo el inglés</button>
<button id="limpiar">Borrar marcas</button><span class="meta" id="cnt"></span>
<span class="meta">✓ correcto · ✗ incorrecto · ? duda — se guardan en este navegador; «EN» despliega la frase en inglés</span></div>
{av}{desc}
<main>{previas}<h2 style="margin:16px 0 8px">Línea de tiempo</h2>{"".join(filas)}{resto}
<textarea id="salida" readonly></textarea></main>
<div id="lb"><img alt=""></div><script>{js}</script></body></html>"""


def cargar_afirmaciones(pid, block, n):
    import afirmaciones as AF
    if n:
        ruta = os.path.join(ROOT, "evidencia", pid, f"afirmaciones-{n}.json")
        items = json.load(open(ruta, encoding="utf-8"))
        ok = [it for it in items if it["texto"] in block]
        return ok, len(items) - len(ok)
    return AF.extraer(block), 0


def recoger_frases(block, items):
    """Todas las frases inglesas a traducir (texto de ventanas y secciones, y afirmaciones)."""
    fr = []
    for a, b, txt in parse_windows(block):
        fr += split_sentences(txt)
    for key, lineas in parse_sections(block):
        if key == "timeline":
            continue
        for l in lineas:
            fr += split_sentences(etiqueta_linea(l)[1])
    fr += [it["texto"] for it in items if it.get("critica")]
    return [f for f in dict.fromkeys(fr) if re.search(r"[A-Za-z]{3}", f)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--n", help="usar afirmaciones-N.json en vez de extraerlas del bloque actual")
    ap.add_argument("--paso", type=float, default=0.125)
    ap.add_argument("--sin-traducir", action="store_true")
    a = ap.parse_args()
    import lint_prompt as LP
    import ciclo as CI
    pid = a.id
    ev = os.path.join(ROOT, "evidencia", pid)
    ruta_p = os.path.join(ROOT, "prompts", pid + ".md")
    if not os.path.exists(ruta_p):
        sys.exit(f"No existe {ruta_p}")
    block = "\n".join(l.rstrip() for l in LP.extract_block(open(ruta_p, encoding="utf-8").read()).strip().splitlines())
    sha = CI.sha(block)
    meta = json.load(open(os.path.join(ev, "meta.json"), encoding="utf-8")) if os.path.exists(os.path.join(ev, "meta.json")) else {}
    items, n_desc = cargar_afirmaciones(pid, block, a.n)
    dur = float(meta.get("duration_s") or 0)
    frames = extraer_fotogramas(meta.get("source", ""), os.path.join(ev, "revision-frames"), dur, a.paso)
    aviso_f = None
    if not frames:
        aviso_f = "No se pudieron sacar fotogramas del video original (¿ffmpeg o la ruta de meta.json?): la hoja sale sin tiras."
    trad, aviso_t = traducir(recoger_frases(block, items), os.path.join(ev, "revision-cache.json"), a.sin_traducir)
    tr_path = os.path.join(ev, "transcript.txt")
    transcript = open(tr_path, encoding="utf-8").read() if os.path.exists(tr_path) else ""
    aviso = " ".join(x for x in (aviso_t, aviso_f) if x) or None
    doc = construir(pid, block, items, trad, frames, a.paso, meta, sha, aviso, n_desc, transcript=transcript)
    salida = os.path.join(ev, "revision.html")
    open(salida, "w", encoding="utf-8").write(doc)
    print(f"{salida}\n{len(frames)} fotogramas · {len(items)} afirmaciones · {len(trad)} frases traducidas" + (f"\nAVISO: {aviso}" if aviso else ""))


if __name__ == "__main__":
    main()
