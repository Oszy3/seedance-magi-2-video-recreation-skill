#!/usr/bin/env python3
"""Decisiones pendientes del usuario por video (las muestra el panel Seedance en «Pendientes para ti»).

Archivo: pendientes.json (lista de {id, video, pregunta, opciones:[{k,texto}], recomendada, estado, respuesta, aplicado}).
  estado: abierto | resuelto.  aplicado: true cuando el agente principal ya cambió el prompt según la respuesta.
Uso:
  py tools/pendientes.py listar [--sin-aplicar]       abiertos (o resueltos sin aplicar con --sin-aplicar)
  py tools/pendientes.py agregar <video> "<pregunta>" --opciones "A=texto|B=texto" | "texto 1;texto 2" (letras automáticas) [--recomendada A]
  py tools/pendientes.py resolver <id> <letra|texto libre>   (el panel lo llama al pulsar un botón)
  py tools/pendientes.py aplicado <id> ["respuesta"]  marca que ya se aplicó al prompt y lo da por RESUELTO (sale de la lista del panel);
                                                       si estaba abierto, guarda la respuesta dada (p. ej. por el cuadro de preguntas del chat)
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
                print(f"{e['id']} · {e['video']} · {e['pregunta']} → {e.get('respuesta') or '(abierto)'}")
        return
    if x.cmd == "agregar":
        ops = [{"k": o.split("=", 1)[0].strip(), "texto": o.split("=", 1)[1].strip()} for o in x.opciones.split("|") if "=" in o]
        if not ops and x.opciones.strip():  # formato simple «texto 1;texto 2» (o separado por |): letras A, B, C…
            partes = [t.strip() for t in re.split(r"[;|]", x.opciones) if t.strip()]
            ops = [{"k": chr(65 + i), "texto": t} for i, t in enumerate(partes)]
            rec = next((o["k"] for o in ops if o["texto"].lower().startswith(x.recomendada.strip().lower()[:12])), "") if x.recomendada.strip() else ""
            if rec:
                x.recomendada = rec
        n = 1 + max([int(e["id"][1:]) for e in lista if e["id"][1:].isdigit()] or [0])
        lista.append({"id": f"p{n}", "video": x.video, "pregunta": x.pregunta, "opciones": ops, "recomendada": x.recomendada,
                      "estado": "abierto", "respuesta": "", "aplicado": False})
        guardar(lista); print(f"p{n} agregado"); return
    e = next((e for e in lista if e["id"] == x.id), None)
    if not e:
        sys.exit(f"no existe {x.id}")
    if x.cmd == "resolver":
        txt = next((o["texto"] for o in e["opciones"] if o["k"].lower() == x.respuesta.lower()), x.respuesta)
        e.update(estado="resuelto", respuesta=f"{x.respuesta}: {txt}" if txt != x.respuesta else txt, aplicado=False)
    else:
        e["aplicado"] = True
        if e["estado"] == "abierto":  # aplicado = decidido: sale de «Pendientes para ti»
            e["estado"] = "resuelto"
            e["respuesta"] = x.respuesta or e.get("respuesta") or "(decidido y aplicado)"
    guardar(lista); print("ok")


if __name__ == "__main__":
    main()
