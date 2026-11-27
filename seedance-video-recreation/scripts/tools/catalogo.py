#!/usr/bin/env python3
"""Catálogo único de videos (códigos DEP-### / ROL-###) + hoja de contactos con marcado bien/malo.

Uso:
  py tools/catalogo.py agregar <id> <DEP|ROL> [--oficio "Profesora"] [--original ruta.mp4] [--desc "una línea"]
  py tools/catalogo.py listar [--cat DEP|ROL]
  py tools/catalogo.py buscar <codigo|id>          # traduce código <-> id interno
  py tools/catalogo.py estado <codigo> <estado>    # pendiente|prompt listo|auditado|entregado|lanzado|generado|rehacer
  py tools/catalogo.py html                        # catalogo/catalogo.html (+ miniaturas)

El código (DEP-001, ROL-014…) es la etiqueta permanente que ve el usuario. El id interno (loteN-vK-r) NO cambia:
las herramientas (panel, lint, errores) dependen de él. Los videos nuevos siguen recibiendo id interno loteN-vK-r
(N = tanda de entrada) y un código nuevo; el usuario solo habla de códigos.
Numeración por categoría, en el orden en que el usuario pasa los videos.
"""
import argparse, html, json, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JSON = os.path.join(ROOT, "catalogo", "catalogo.json")
HTML = os.path.join(ROOT, "catalogo", "catalogo.html")
THUMBS = os.path.join(ROOT, "catalogo", "miniaturas")
ESTADOS = ["pendiente", "prompt listo", "auditado", "entregado", "lanzado", "generado", "rehacer"]  # los dos últimos los pone tools/resultados.py


def cargar():
    if os.path.exists(JSON):
        with open(JSON, encoding="utf-8") as f:
            return json.load(f)
    return []


def guardar(data):
    os.makedirs(os.path.dirname(JSON), exist_ok=True)
    with open(JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def leer(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def titulos(pid):
    t = leer(os.path.join(ROOT, "prompts", pid + ".md")).splitlines()[:1]
    t = t[0] if t else ""
    m = re.search(r"«([^»]+)»\s*/\s*[\"“]([^\"”]+)[\"”]", t)
    return (m[1], m[2]) if m else (t.lstrip("# ").strip(), "")


def descripcion(pid):
    f = leer(os.path.join(ROOT, "evidencia", pid, "ficha-escena.md"))
    m = re.search(r"La historia(?: en 3 l[ií]neas)?:\**\s*(.+)", f)
    return m[1].strip() if m else ""


def duracion(pid):
    d = leer(os.path.join(ROOT, "evidencia", pid, "duracion-autorizada.txt")).strip()
    try:
        return float(d)
    except ValueError:
        return None


def original(pid):
    m = leer(os.path.join(ROOT, "evidencia", pid, "meta.json"))
    try:
        return json.loads(m).get("source", "")
    except ValueError:
        return ""


def cmd_agregar(a):
    data = cargar()
    if any(e["id"] == a.id for e in data):
        sys.exit(f"{a.id} ya está en el catálogo")
    n = 1 + max([int(e["codigo"].split("-")[1]) for e in data if e["categoria"] == a.cat] or [0])
    es, en = titulos(a.id)
    e = {"codigo": f"{a.cat}-{n:03d}", "categoria": a.cat, "oficio": a.oficio or ("" if a.cat == "ROL" else "Deporte"),
         "id": a.id, "titulo": es, "titulo_en": en, "duracion_s": duracion(a.id),
         "original": a.original or original(a.id), "descripcion": a.desc or descripcion(a.id), "estado": "pendiente"}
    data.append(e)
    guardar(data)
    print(e["codigo"], "<-", a.id, "|", es)


def cmd_listar(a):
    for e in cargar():
        if a.cat and e["categoria"] != a.cat:
            continue
        print(f'{e["codigo"]}  {e["id"]:14} {e["estado"]:12} {str(e["duracion_s"]):>5}s  {e["oficio"]:14} {e["titulo"]}')


def cmd_buscar(a):
    for e in cargar():
        if a.x.upper() == e["codigo"] or a.x == e["id"]:
            print(json.dumps(e, ensure_ascii=False, indent=1))
            return
    sys.exit("no encontrado")


def cmd_estado(a):
    if a.estado not in ESTADOS:
        sys.exit("estado válido: " + ", ".join(ESTADOS))
    data = cargar()
    for e in data:
        if e["codigo"] == a.codigo.upper():
            e["estado"] = a.estado
            guardar(data)
            return print(e["codigo"], "->", a.estado)
    sys.exit("código no encontrado")


def miniatura(e):
    os.makedirs(THUMBS, exist_ok=True)
    out = os.path.join(THUMBS, e["codigo"] + ".jpg")
    if not os.path.exists(out) and os.path.exists(e["original"]):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.5", "-i", e["original"], "-frames:v", "1",
                        "-vf", "scale=-2:360", out], check=False)
    return "miniaturas/" + e["codigo"] + ".jpg" if os.path.exists(out) else ""


PLANTILLA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Catálogo de videos</title><style>
:root{--bg:#f6f6f4;--fg:#1b1b1b;--card:#fff;--bd:#d8d8d2;--ok:#1d7a3a;--mal:#b3261e;--mut:#666}
@media(prefers-color-scheme:dark){:root{--bg:#161616;--fg:#eee;--card:#222;--bd:#3a3a3a;--mut:#999}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.4 system-ui,sans-serif;padding:16px}
h1{font-size:20px;margin:0 0 8px}.bar{position:sticky;top:0;background:var(--bg);padding:8px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center;z-index:2}
button,select,input[type=search]{font:inherit;padding:6px 10px;border:1px solid var(--bd);background:var(--card);color:var(--fg);border-radius:6px;cursor:pointer}
button.on{background:var(--fg);color:var(--bg)}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.c{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:10px;display:flex;gap:10px;flex-wrap:wrap}
.c.bien{border-color:var(--ok)}.c.malo{border-color:var(--mal)}.c img{height:150px;border-radius:6px;background:#000}
.t{flex:1;min-width:140px}.cod{font-weight:700;font-size:17px}.mut{color:var(--mut);font-size:13px}.d{font-size:13px;margin:4px 0}
.m{width:100%}.m label{margin-right:12px}.m textarea{width:100%;box-sizing:border-box;margin-top:4px;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--bd);border-radius:6px}
</style></head><body><h1>Catálogo de videos</h1>
<div class="bar"><button data-f="">Todos</button><button data-f="DEP">Deportes</button><button data-f="ROL">Rol</button>
<select id="r"><option value="">Cualquier resultado</option><option>pendiente</option><option>bien</option><option>malo</option></select>
<input type="search" id="q" placeholder="Buscar código o título"><button id="x">Exportar malos</button><span class="mut" id="n"></span></div>
<div class="grid" id="g"></div>
<script>
const D=__DATA__;let fc="";
const K="catalogo-marcas";let S={};try{S=JSON.parse(localStorage.getItem(K)||"{}")}catch(e){}
const save=()=>{try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}};
function draw(){const g=document.getElementById("g");g.innerHTML="";const q=document.getElementById("q").value.toLowerCase(),r=document.getElementById("r").value;let n=0;
D.forEach(e=>{const s=S[e.codigo]||{r:"pendiente",nota:""};
if(fc&&e.categoria!==fc)return;if(r&&s.r!==r)return;if(q&&!(e.codigo+" "+e.titulo+" "+e.oficio).toLowerCase().includes(q))return;n++;
const c=document.createElement("div");c.className="c "+(s.r==="pendiente"?"":s.r);
c.innerHTML=(e.mini?`<img src="${e.mini}" alt="${e.codigo}">`:"")+`<div class="t"><div class="cod">${e.codigo}</div><div>${e.titulo}</div>
<div class="mut">${e.oficio} · ${e.duracion_s||"?"} s · ${e.estado} · ${e.id}</div><div class="d">${e.descripcion||""}</div></div>
<div class="m"><label><input type="radio" name="${e.codigo}" value="bien" ${s.r==="bien"?"checked":""}> Bien</label>
<label><input type="radio" name="${e.codigo}" value="malo" ${s.r==="malo"?"checked":""}> Malo</label>
<label><input type="radio" name="${e.codigo}" value="pendiente" ${s.r==="pendiente"?"checked":""}> Sin ver</label>
<textarea rows="2" placeholder="Qué salió mal (si es malo)">${s.nota||""}</textarea></div>`;
c.querySelectorAll("input").forEach(i=>i.onchange=()=>{S[e.codigo]=Object.assign(S[e.codigo]||{nota:""},{r:i.value});save();draw()});
c.querySelector("textarea").oninput=ev=>{S[e.codigo]=Object.assign(S[e.codigo]||{r:"pendiente"},{nota:ev.target.value});save()};
g.appendChild(c)});document.getElementById("n").textContent=n+" videos"}
document.querySelectorAll("[data-f]").forEach(b=>b.onclick=()=>{fc=b.dataset.f;document.querySelectorAll("[data-f]").forEach(x=>x.classList.toggle("on",x===b));draw()});
document.getElementById("q").oninput=draw;document.getElementById("r").onchange=draw;
document.getElementById("x").onclick=()=>{const L=D.filter(e=>(S[e.codigo]||{}).r==="malo").map(e=>`- ${e.codigo} (${e.id}) «${e.titulo}»: ${S[e.codigo].nota||"(sin nota)"}`);
const b=new Blob(["# Videos marcados como malos\\n\\n"+(L.join("\\n")||"(ninguno)")+"\\n"],{type:"text/markdown"});
const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="videos-malos.md";a.click()};
document.querySelector('[data-f=""]').classList.add("on");draw();
</script></body></html>"""


def cmd_html(_):
    data = cargar()
    for e in data:
        e["mini"] = miniatura(e)
    os.makedirs(os.path.dirname(HTML), exist_ok=True)
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(PLANTILLA.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    print("escrito", HTML, f"({len(data)} videos)")


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="c", required=True)
    x = s.add_parser("agregar"); x.add_argument("id"); x.add_argument("cat", choices=["DEP", "ROL"])
    x.add_argument("--oficio"); x.add_argument("--original"); x.add_argument("--desc"); x.set_defaults(f=cmd_agregar)
    x = s.add_parser("listar"); x.add_argument("--cat", choices=["DEP", "ROL"]); x.set_defaults(f=cmd_listar)
    x = s.add_parser("buscar"); x.add_argument("x"); x.set_defaults(f=cmd_buscar)
    x = s.add_parser("estado"); x.add_argument("codigo"); x.add_argument("estado"); x.set_defaults(f=cmd_estado)
    x = s.add_parser("html"); x.set_defaults(f=cmd_html)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
