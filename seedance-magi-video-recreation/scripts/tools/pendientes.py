#!/usr/bin/env python3
"""Pending user decisions per video (the optional panel shows them under "Pendientes para ti").

File: pendientes.json (list of {id, video, pregunta, opciones:[{k,texto}], recomendada, estado, respuesta, aplicado}).
  estado: abierto (open) | resuelto (resolved).  aplicado: true once the main agent has changed the prompt according to the answer.
Usage:
  py tools/pendientes.py listar [--sin-aplicar]       open ones (or resolved-but-not-applied ones with --sin-aplicar)
  py tools/pendientes.py agregar <video> "<question>" --opciones "A=text|B=text" | "text 1;text 2" (automatic letters) [--recomendada A]
  py tools/pendientes.py resolver <id> <letter|free text>   (the panel calls it when a button is pressed)
  py tools/pendientes.py aplicado <id> ["answer"]  marks it as already applied to the prompt and RESOLVES it (it leaves the panel list);
                                                    if it was open, stores the given answer (e.g. from the chat's question box)
"""
import argparse, json, os, re, sys

RUTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pendientes.json")


def cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def guardar(lista):
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    l = sp.add_parser("listar"); l.add_argument("--sin-aplicar", action="store_true")
    a = sp.add_parser("agregar"); a.add_argument("video"); a.add_argument("pregunta"); a.add_argument("--opciones", default=""); a.add_argument("--recomendada", default="")
    r = sp.add_parser("resolver"); r.add_argument("id"); r.add_argument("respuesta")
    p = sp.add_parser("aplicado"); p.add_argument("id"); p.add_argument("respuesta", nargs="?", default="")
    x = ap.parse_args()
    lista = cargar()
    if x.cmd == "listar":
        for e in lista:
            if (x.sin_aplicar and e["estado"] == "resuelto" and not e.get("aplicado")) or (not x.sin_aplicar and e["estado"] == "abierto"):
                print(f"{e['id']} · {e['video']} · {e['pregunta']} → {e.get('respuesta') or '(open)'}")
        return
    if x.cmd == "agregar":
        ops = [{"k": o.split("=", 1)[0].strip(), "texto": o.split("=", 1)[1].strip()} for o in x.opciones.split("|") if "=" in o]
        if not ops and x.opciones.strip():  # simple format "text 1;text 2" (or separated by |): letters A, B, C...
            partes = [t.strip() for t in re.split(r"[;|]", x.opciones) if t.strip()]
            ops = [{"k": chr(65 + i), "texto": t} for i, t in enumerate(partes)]
            rec = next((o["k"] for o in ops if o["texto"].lower().startswith(x.recomendada.strip().lower()[:12])), "") if x.recomendada.strip() else ""
            if rec:
                x.recomendada = rec
        n = 1 + max([int(e["id"][1:]) for e in lista if e["id"][1:].isdigit()] or [0])
        lista.append({"id": f"p{n}", "video": x.video, "pregunta": x.pregunta, "opciones": ops, "recomendada": x.recomendada,
                      "estado": "abierto", "respuesta": "", "aplicado": False})
        guardar(lista); print(f"p{n} added"); return
    e = next((e for e in lista if e["id"] == x.id), None)
    if not e:
        sys.exit(f"{x.id} does not exist")
    if x.cmd == "resolver":
        txt = next((o["texto"] for o in e["opciones"] if o["k"].lower() == x.respuesta.lower()), x.respuesta)
        e.update(estado="resuelto", respuesta=f"{x.respuesta}: {txt}" if txt != x.respuesta else txt, aplicado=False)
    else:
        e["aplicado"] = True
        if e["estado"] == "abierto":  # applied = decided: it leaves the panel's pending list
            e["estado"] = "resuelto"
            e["respuesta"] = x.respuesta or e.get("respuesta") or "(decided and applied)"
    guardar(lista); print("ok")


if __name__ == "__main__":
    main()
