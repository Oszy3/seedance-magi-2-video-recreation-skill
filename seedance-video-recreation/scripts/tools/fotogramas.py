#!/usr/bin/env python3
"""Tira de fotogramas del video ORIGINAL a resolución completa, con rejilla de coordenadas, recorte y cajas medidas.

Para qué: las fichas de contacto (360 px, 4 fps) bastan para orientarse, pero no para decidir una trayectoria, un lado o una
orientación. Esta herramienta saca instantes concretos (cada 0.1-0.25 s) del video, dibuja una rejilla con porcentajes del
encuadre (x 0-100 arriba, y 0-100 a la izquierda) para LEER posiciones sin estimar a ojo, y opcionalmente las cajas de
medir_personas.py con su pista, para comprobar que la medición sigue a la persona correcta.

Uso:
  python3 tools/fotogramas.py <id> --t 2.0:4.0 [--paso 0.25] [--recorte x1,y1,x2,y2] [--rejilla 10] [--cajas] [--cols 4]
                              [--salida evidencia/<id>/auditor/tira.jpg]
  --t  instantes: «2.0:4.0» (rango) o «2.0,2.5,3.1» (lista).   --recorte  en fracciones 0-1 del encuadre (zoom a una zona).
La rejilla y las cajas son ayudas de lectura; la imagen que cuenta es el fotograma.
"""
import argparse, json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def instantes(spec, paso):
    if ":" in spec:
        a, b = spec.split(":")
        a, b = float(a), float(b)
        out, t = [], a
        while t <= b + 1e-6:
            out.append(round(t, 3))
            t += paso
        return out
    return [float(x) for x in spec.split(",") if x.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--t", required=True)
    ap.add_argument("--paso", type=float, default=0.25)
    ap.add_argument("--recorte")
    ap.add_argument("--rejilla", type=int, default=10, help="paso de la rejilla en %% (0 = sin rejilla)")
    ap.add_argument("--cajas", action="store_true")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--ancho", type=int, default=300, help="ancho de cada celda en px")
    ap.add_argument("--salida")
    a = ap.parse_args()
    from PIL import Image, ImageDraw
    meta = json.load(open(ev(a.id, "meta.json")))
    ts = instantes(a.t, a.paso)
    cajas = {}
    if a.cajas:
        pj = ev(a.id, "medidas", "personas.json")
        if not os.path.exists(pj):
            sys.exit("No hay medidas/personas.json: ejecuta  python3 tools/medir_personas.py " + a.id)
        for fr in json.load(open(pj))["muestras"]:
            cajas[fr["t"]] = fr["dets"]
    rc = [float(v) for v in a.recorte.split(",")] if a.recorte else [0, 0, 1, 1]
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(ts):
            p = os.path.join(td, f"{i}.png")
            for tt in (t, t - 0.04, t - 0.08):  # el último instante puede no tener fotograma: se retrocede un poco
                subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(tt, 0):.3f}", "-i", meta["source"], "-frames:v", "1", p, "-y"], check=False)
                if os.path.exists(p):
                    break
            else:
                print(f"AVISO: no hay fotograma en t={t:g}s (fuera de la duración); se omite", file=sys.stderr)
                continue
            im = Image.open(p).convert("RGB")
            W, H = im.size
            crop = im.crop((int(rc[0] * W), int(rc[1] * H), int(rc[2] * W), int(rc[3] * H)))
            cw, ch = crop.size
            k = a.ancho / cw
            crop = crop.resize((a.ancho, max(1, int(ch * k))))
            d = ImageDraw.Draw(crop)
            if a.rejilla:
                for pct in range(0, 101, a.rejilla):
                    fx, fy = pct / 100.0, pct / 100.0
                    if rc[0] <= fx <= rc[2]:
                        x = (fx - rc[0]) / (rc[2] - rc[0]) * crop.width
                        d.line([(x, 0), (x, crop.height)], fill=(255, 255, 255), width=1)
                        d.text((x + 2, 2), str(pct), fill=(255, 255, 0))
                    if rc[1] <= fy <= rc[3]:
                        y = (fy - rc[1]) / (rc[3] - rc[1]) * crop.height
                        d.line([(0, y), (crop.width, y)], fill=(255, 255, 255), width=1)
                        d.text((2, y + 2), str(pct), fill=(0, 255, 255))
            if a.cajas:
                near = min(cajas, key=lambda x: abs(x - t)) if cajas else None
                for dd in cajas.get(near, []):
                    x1 = (dd["x1"] - rc[0]) / (rc[2] - rc[0]) * crop.width
                    x2 = (dd["x2"] - rc[0]) / (rc[2] - rc[0]) * crop.width
                    y1 = (dd["y1"] - rc[1]) / (rc[3] - rc[1]) * crop.height
                    y2 = (dd["y2"] - rc[1]) / (rc[3] - rc[1]) * crop.height
                    d.rectangle([x1, y1, x2, y2], outline=(255, 0, 0) if not dd["recortado"] else (255, 128, 0), width=2)
                    d.text((x1 + 3, y1 + 12), f"{dd.get('pista','?')}{'*' if dd['recortado'] else ''}", fill=(255, 80, 80))
            d.rectangle((0, crop.height - 16, 70, crop.height), fill=(0, 0, 0))
            d.text((4, crop.height - 14), f"t={t:g}s", fill=(255, 255, 0))
            tiles.append(crop)
    cols = max(1, min(a.cols, len(tiles)))
    rows = (len(tiles) + cols - 1) // cols
    cw, ch = tiles[0].size
    sheet = Image.new("RGB", (cols * cw, rows * ch), (0, 0, 0))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * cw, (i // cols) * ch))
    out = a.salida or ev(a.id, "auditor", "tira.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out, quality=90)
    print(f"OK {out}  ({len(tiles)} fotogramas, {cols}x{rows}; * = caja recortada por el borde)")


if __name__ == "__main__":
    main()
