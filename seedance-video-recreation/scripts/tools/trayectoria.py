#!/usr/bin/env python3
"""Reglas de DECISIÓN de trayectoria (código determinista): del encuadre medido a la trayectoria respecto a la cámara.

Idea central: lo que se VE en el encuadre (hechos: desplazamiento, cambio de tamaño, posición de los pies) se separa de lo que
se INFIERE sobre el espacio (hacia/desde la cámara, lateral, diagonal). La inferencia solo se declara si hay >=2 indicios
independientes que coinciden y la cámara no los contamina; si no, el resultado es «indeterminada». Ni la orientación del
cuerpo ni la «impresión» de la perspectiva cuentan como indicio.

Uso como módulo:  clasificar(muestras, refs=None, camara=None, camara_estatica=False)
Uso por línea de comandos (muestras automáticas de medir_personas.py o manuales):
    python3 tools/trayectoria.py <id> --pista p1 --t0 2.0 --t1 4.0 [--ref referencias.json:marcador] [--camara-estatica]
Escribe/añade el resultado a evidencia/<id>/medidas/trayectorias.jsonl con un id (T1, T2…) que el registro visual cita.

Muestras: dicts con t (s), cx (centro x, 0-1 del ancho), pies (y de los pies/base de la caja, 0-1 del alto), h (alto 0-1),
recortado (bool: la caja toca el borde; su tamaño no es fiable y se descarta).
Referencias (refs): {"nombre": {"profundidad_similar": bool, "muestras": [mismo formato]}}; objetos fijos del escenario.
  «profundidad_similar»=True solo si el objeto está sobre el mismo suelo y a una distancia parecida a la del sujeto.
Cámara (camara): lista [(t, pan_x%, pan_y%, zoom)] de camera.txt (acumulados; pan_x>0: la escena se mueve a la derecha).
Límites reconocidos (se devuelven en «avisos» cuando aplican): la altura de la caja varía con la postura (brazos, palo); una
cámara que AVANZA (no zoom) hace crecer más lo cercano que lo lejano (paralaje); sin una referencia a profundidad similar eso no
se distingue de que el sujeto se acerque.
"""
import argparse, json, math, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

UMBRALES = {
    "lateral": 0.10,        # desplazamiento horizontal mínimo (fracción del ancho del encuadre)
    "escala_fuerte": 0.18,  # |ln(h1/h0)| ≈ 20 %
    "escala_debil": 0.095,  # ≈ 10 %
    "pies": 0.05,           # movimiento vertical mínimo de los pies (fracción del alto)
    "camara_escala": 0.08,  # cambio de zoom de camera.txt que cuenta como «la cámara cambia de escala»
    "camara_pan": 0.06,     # pan acumulado (fracción del ancho) que cuenta como «la cámara gira»
    "min_muestras": 3,
    "min_span": 0.4,        # s
}


def _slope(ts, vs):
    n = len(ts)
    mt, mv = sum(ts) / n, sum(vs) / n
    den = sum((t - mt) ** 2 for t in ts)
    return 0.0 if den == 0 else sum((t - mt) * (v - mv) for t, v in zip(ts, vs)) / den


def _validas(ms, t0, t1):
    return [m for m in ms if t0 - 1e-6 <= m["t"] <= t1 + 1e-6 and not m.get("recortado")]


def _interp(cam, t):
    if not cam:
        return None
    cam = sorted(cam)
    if t <= cam[0][0]:
        return cam[0][1:]
    for a, b in zip(cam, cam[1:]):
        if a[0] <= t <= b[0]:
            k = 0 if b[0] == a[0] else (t - a[0]) / (b[0] - a[0])
            return tuple(a[i] + k * (b[i] - a[i]) for i in (1, 2, 3))
    return cam[-1][1:]


def _total(ms, key, f=lambda v: v):
    ts = [m["t"] for m in ms]
    vs = [f(m[key]) for m in ms]
    return _slope(ts, vs) * (ts[-1] - ts[0])


def _mono(ms, key, f=lambda v: v, tol=0.35):
    """¿El cambio es monótono (ruido pequeño respecto al total)? Evita que un vaivén (postura) parezca un desplazamiento."""
    vs = [f(m[key]) for m in ms]
    tot = abs(vs[-1] - vs[0])
    if tot == 0:
        return True
    back = sum(max(0.0, -(b - a) * (1 if vs[-1] >= vs[0] else -1)) for a, b in zip(vs, vs[1:]))
    return back <= tol * tot + 1e-9


def clasificar(muestras, refs=None, camara=None, camara_estatica=False, t0=None, t1=None, umbrales=None, horizonte=None):
    U = dict(UMBRALES, **(umbrales or {}))
    ms_all = sorted(muestras, key=lambda m: m["t"])
    if not ms_all:
        return _res_vacio("insuficiente", ["No hay muestras del sujeto."])
    t0 = ms_all[0]["t"] if t0 is None else t0
    t1 = ms_all[-1]["t"] if t1 is None else t1
    ms = _validas(ms_all, t0, t1)
    avisos = []
    descartadas = sum(1 for m in ms_all if t0 <= m["t"] <= t1 and m.get("recortado"))
    if descartadas:
        avisos.append(f"{descartadas} muestra(s) descartada(s) por tocar el borde del encuadre (su tamaño no es fiable).")
    if len(ms) < U["min_muestras"] or (ms[-1]["t"] - ms[0]["t"] if ms else 0) < U["min_span"]:
        r = _res_vacio("insuficiente", avisos + [f"Evidencia insuficiente: {len(ms)} muestra(s) válida(s) en {t0:g}-{t1:g} s "
                                                  f"(mínimo {U['min_muestras']} y {U['min_span']:g} s de recorrido)."])
        if len(ms) >= 2:
            r["encuadre"] = _encuadre(ms)
        r["n_muestras"] = len(ms)
        return r

    # ---------- hechos observables en el encuadre (no son trayectoria)
    enc = _encuadre(ms)
    T = ms[-1]["t"] - ms[0]["t"]
    dx = _total(ms, "cx")
    ln_h = _total(ms, "h", math.log)
    dpies = _total(ms, "pies")

    # ---------- compensación de cámara
    comp, calidad = "ninguna", ""
    cam_cambia_escala = cam_gira = False
    d_zoom = 1.0
    if camara:
        c0, c1 = _interp(camara, ms[0]["t"]), _interp(camara, ms[-1]["t"])
        d_pan = (c1[0] - c0[0]) / 100.0
        d_zoom = c1[2] / c0[2] if c0[2] else 1.0
        cam_cambia_escala = abs(math.log(d_zoom)) >= U["camara_escala"]
        cam_gira = abs(d_pan) >= U["camara_pan"]
        comp = "camera.txt"
    ref_usable = None
    if refs:
        for nombre, r in refs.items():
            rms = _validas(sorted(r["muestras"], key=lambda m: m["t"]), ms[0]["t"], ms[-1]["t"])
            if len(rms) >= 2:
                ref_usable = (nombre, r, rms)
                if r.get("profundidad_similar"):
                    break
    lateral_val, prof_val = None, None
    indicios, ind_aviso = {}, []

    # ---------- eje lateral
    if ref_usable:
        nombre, r, rms = ref_usable
        # desplazamiento relativo al objeto fijo: la rotación de la cámara afecta a ambos por igual
        ts_all = sorted({m["t"] for m in ms} & {m["t"] for m in rms})
        if len(ts_all) >= 2:
            sd = {m["t"]: m for m in ms}
            rd = {m["t"]: m for m in rms}
            rel = [sd[t]["cx"] - rd[t]["cx"] for t in ts_all]
            dx_c = rel[-1] - rel[0]
        else:
            dx_c = dx - (_interp_ref(rms, ms[-1]["t"], "cx") - _interp_ref(rms, ms[0]["t"], "cx"))
        comp = f"referencia:{nombre}"
        dx_use = dx_c
    elif camara:
        dx_use = dx - (_interp(camara, ms[-1]["t"])[0] - _interp(camara, ms[0]["t"])[0]) / 100.0
    elif camara_estatica:
        dx_use = dx
        comp = "camara_estatica_declarada"
    else:
        dx_use = None
    if dx_use is None:
        lateral_val = "indeterminado"
        ind_aviso.append("No se sabe si la cámara se mueve (ni camera.txt, ni referencia, ni declarada estática): el desplazamiento "
                         "lateral no se atribuye al sujeto.")
    elif abs(dx_use) >= U["lateral"] and _mono(ms, "cx"):
        lateral_val = "der" if dx_use > 0 else "izq"
    elif abs(dx_use) >= U["lateral"]:
        lateral_val = "indeterminado"
        ind_aviso.append("El desplazamiento horizontal no es monótono (vaivén): no se declara lateral.")
    else:
        lateral_val = "ninguno"
    indicios["lateral_encuadre"] = round(dx, 3)
    if dx_use is not None:
        indicios["lateral_compensado"] = round(dx_use, 3)

    # ---------- eje de profundidad
    # tamaño y pies, ya compensados por la referencia si existe
    ln_use, pies_use = ln_h, dpies
    ref_prof_similar = False
    if ref_usable:
        nombre, r, rms = ref_usable
        ln_ref = _total(rms, "h", math.log) if all("h" in m for m in rms) else None
        if ln_ref is not None:
            ln_use = ln_h - ln_ref
            indicios["escala_referencia"] = round(math.exp(ln_ref), 3)
        if all("pies" in m for m in rms):
            pies_use = dpies - _total(rms, "pies")
        ref_prof_similar = bool(r.get("profundidad_similar"))
    indicios["escala_sujeto"] = round(math.exp(ln_h), 3)
    indicios["pies_encuadre"] = round(dpies, 3)
    if ref_usable and ln_ref is not None:
        indicios["escala_relativa"] = round(math.exp(ln_use), 3)

    cam_contamina = (cam_cambia_escala and not ref_prof_similar) or (
        ref_usable and ln_ref is not None and abs(ln_ref) >= U["camara_escala"] and not ref_prof_similar)
    if dx_use is None and not ref_usable and not camara_estatica and not camara:
        prof_val = "indeterminada"
        ind_aviso.append("Sin información de cámara: el cambio de tamaño puede ser zoom o avance de la cámara.")
    elif cam_contamina:
        # relación entre el cambio de tamaño del sujeto y el de la escena lejana (camera.txt) o de la referencia
        ln_cam = math.log(d_zoom) if camara and not (ref_usable and ln_ref is not None) else (ln_ref or 0.0)
        ln_rel = ln_h - ln_cam
        indicios["escala_relativa_a_escena"] = round(math.exp(ln_rel), 3)
        esperado = None
        if horizonte is not None and ref_usable and ln_ref is not None and not ref_prof_similar:
            esperado = escala_esperada_sujeto(math.exp(ln_ref), ms[0]["pies"], _interp_ref(rms, ms[0]["t"], "pies"), horizonte)
        if esperado:
            razon = math.exp(ln_h) / esperado
            indicios["escala_esperada_si_quieto"] = round(esperado, 3)
            indicios["razon_escala_observada_esperada"] = round(razon, 3)
            tol = 0.14
            if 1 / (1 + tol) <= razon <= 1 + tol:
                prof_val = "estable"
                ind_aviso.append("Coherencia de paralaje: la cámara avanza y el crecimiento del sujeto es el esperado si está quieto "
                                 f"(esperado x{esperado:.2f}, observado x{math.exp(ln_h):.2f}); no se acerca por sí mismo.")
            elif razon > 1 + tol:
                prof_val = "acerca"
                ind_aviso.append(f"Crece más de lo que explica el avance de la cámara (esperado x{esperado:.2f}, observado x{math.exp(ln_h):.2f}): "
                                 "además se acerca; confianza baja (modelo de suelo plano).")
            else:
                prof_val = "aleja"
                ind_aviso.append(f"Crece menos de lo que explica el avance de la cámara (esperado x{esperado:.2f}, observado x{math.exp(ln_h):.2f}): "
                                 "se aleja; confianza baja (modelo de suelo plano).")
        elif abs(ln_rel) < U["escala_debil"]:
            prof_val = "estable"
            ind_aviso.append("El tamaño del sujeto cambia como el de la escena (zoom o avance de cámara): sin movimiento propio en profundidad "
                             "demostrable; no es un indicio de que se acerque.")
        else:
            prof_val = "indeterminada"
            ind_aviso.append("La cámara cambia de escala (zoom o avance) y no hay una referencia a profundidad similar a la del sujeto: "
                             "su crecimiento aparente no se distingue del de un sujeto que se acerca (paralaje).")
    else:
        s = 0 if abs(ln_use) < U["escala_debil"] else (1 if ln_use > 0 else -1)
        s_fuerte = abs(ln_use) >= U["escala_fuerte"]
        f = 0 if abs(pies_use) < U["pies"] else (1 if pies_use > 0 else -1)
        mono_ok = _mono(ms, "h", math.log) and _mono(ms, "pies")
        if s == 0 and f == 0:
            prof_val = "estable"
        elif s != 0 and f == s and s_fuerte:
            prof_val = "acerca" if s > 0 else "aleja"
            if not mono_ok:
                prof_val = "indeterminada"
                ind_aviso.append("Tamaño o pies no son monótonos (la postura cambia la caja): no se declara profundidad.")
        elif s != 0 and f == s:
            prof_val = "acerca" if s > 0 else "aleja"
            ind_aviso.append("Cambio de tamaño débil (10-20 %): componente de profundidad posible pero leve.")
        elif s != 0 and f == 0:
            prof_val = "indeterminada"
            ind_aviso.append("Solo hay un indicio de profundidad (tamaño); los pies no se mueven en el encuadre.")
        elif s == 0 and f != 0:
            prof_val = "indeterminada"
            ind_aviso.append("Solo hay un indicio de profundidad (pies); el tamaño no cambia (puede ser inclinación de la cámara).")
        else:
            prof_val = "indeterminada"
            ind_aviso.append("Los indicios de profundidad se contradicen (tamaño y pies en sentidos opuestos).")
        if comp == "ninguna" and prof_val in ("acerca", "aleja"):
            pass
        indicios["indicio_escala"] = {1: "acerca", -1: "aleja", 0: "estable"}[s]
        indicios["indicio_pies"] = {1: "acerca", -1: "aleja", 0: "estable"}[f]

    clase = _clase(lateral_val, prof_val)
    conf = _confianza(len(ms), lateral_val, prof_val, comp, ind_aviso)
    if (comp == "ninguna" or "escala_esperada_si_quieto" in indicios) and conf == "alta":
        conf = "media"  # sin compensación, o decisión basada en un modelo geométrico (suelo plano), no se declara «alta»
    if "escala_esperada_si_quieto" in indicios and prof_val in ("acerca", "aleja"):
        conf = "baja"  # acercarse/alejarse «además» de la cámara depende del modelo de suelo plano: un solo tipo de indicio
    avisos += ind_aviso
    if prof_val == "indeterminada":
        avisos.append("No inventes una dirección respecto a la cámara: describe solo el desplazamiento en el encuadre.")
    nivel = "AMBIGUO" if (prof_val == "indeterminada" or lateral_val == "indeterminado") else "INFERENCIA_ESPACIAL"
    return {"t0": ms[0]["t"], "t1": ms[-1]["t"], "n_muestras": len(ms), "compensacion": comp,
            "encuadre": enc, "lateral": lateral_val, "profundidad": prof_val, "clase": clase,
            "confianza": conf, "nivel": nivel, "indicios": indicios, "avisos": avisos,
            "orientacion_usada": False}


def escala_esperada_sujeto(f_ref, y_sujeto, y_ref, y_horizonte):
    """Modelo de cámara que AVANZA (pinhole, suelo plano, horizonte conocido): profundidad de un punto del suelo ∝ 1/(y - y_horizonte).
    Si el sujeto está quieto, su crecimiento queda determinado por el de un objeto fijo sobre el mismo suelo aunque esté a otra
    distancia:  f_sujeto = 1 / (1 - (1 - 1/f_ref) · (y_sujeto - y_h)/(y_ref - y_h)).  None si la geometría no es válida."""
    ds, dr = y_sujeto - y_horizonte, y_ref - y_horizonte
    if ds <= 0.02 or dr <= 0.02 or f_ref <= 0:
        return None
    den = 1.0 - (1.0 - 1.0 / f_ref) * (ds / dr)
    return None if den <= 0.05 else 1.0 / den


def _interp_ref(rms, t, key):
    ts = [m["t"] for m in rms]
    vs = [m[key] for m in rms]
    s = _slope(ts, vs)
    mt, mv = sum(ts) / len(ts), sum(vs) / len(vs)
    return mv + s * (t - mt)


def _encuadre(ms):
    """Hechos del encuadre (no interpretan): inicial, final y cambios."""
    a, b = ms[0], ms[-1]
    return {"cx_ini": round(a["cx"], 3), "cx_fin": round(b["cx"], 3), "pies_ini": round(a["pies"], 3),
            "pies_fin": round(b["pies"], 3), "h_ini": round(a["h"], 3), "h_fin": round(b["h"], 3),
            "escala_h": round(b["h"] / a["h"], 3) if a["h"] else None}


def _res_vacio(conf, avisos):
    return {"n_muestras": 0, "compensacion": "ninguna", "lateral": "indeterminado", "profundidad": "indeterminada",
            "clase": "indeterminada", "confianza": conf, "nivel": "AMBIGUO", "indicios": {}, "avisos": avisos,
            "orientacion_usada": False}


def _clase(lat, prof):
    side = {"izq": "izquierda", "der": "derecha"}.get(lat)
    if lat == "indeterminado" or prof == "indeterminada":
        if side and prof == "estable":
            return f"lateral_{side}"
        return "indeterminada" if not side else f"lateral_{side}_profundidad_indeterminada"
    if not side:
        return {"acerca": "hacia_camara", "aleja": "alejandose", "estable": "estacionario"}[prof]
    if prof == "estable":
        return f"lateral_{side}"
    return f"diagonal_{'acercandose' if prof == 'acerca' else 'alejandose'}_{side}"


def _confianza(n, lat, prof, comp, avisos):
    if lat == "indeterminado" and prof == "indeterminada":
        return "baja"
    if any("débil" in a or "leve" in a for a in avisos):
        return "baja"
    if prof == "indeterminada" or lat == "indeterminado":
        return "baja"
    return "alta" if n >= 4 else "media"


# ---------------------------------------------------------------- CLI
def _ev(pid, *a):
    return os.path.join(ROOT, "evidencia", pid, *a)


def leer_camera(path):
    out = []
    if not os.path.exists(path):
        return out
    for l in open(path, encoding="utf-8"):
        parts = l.split()
        if len(parts) >= 4:
            try:
                out.append((float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                pass
    return out


def muestras_de_pista(pid, pista):
    d = json.load(open(_ev(pid, "medidas", "personas.json")))
    out = []
    for fr in d["muestras"]:
        for x in fr["dets"]:
            if x.get("pista") == pista:
                out.append({"t": fr["t"], "cx": (x["x1"] + x["x2"]) / 2, "pies": x["y2"], "h": x["y2"] - x["y1"],
                            "recortado": x["recortado"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--pista", help="pista de medidas/personas.json (p1, p2…)")
    ap.add_argument("--muestras", help="JSON con muestras manuales (lista) en lugar de --pista")
    ap.add_argument("--t0", type=float)
    ap.add_argument("--t1", type=float)
    ap.add_argument("--ref", action="append", default=[], help="archivo.json:nombre (referencias fijas medidas a mano)")
    ap.add_argument("--camara-estatica", action="store_true", help="declara que la cámara no se mueve en este tramo (verificado)")
    ap.add_argument("--sin-camera-txt", action="store_true")
    ap.add_argument("--horizonte", type=float, help="y del horizonte (0-1 del alto) para el modelo de paralaje con --ref a otra profundidad")
    ap.add_argument("--auditor", help="n de iteración: guarda la medición en auditor/trayectorias-<n>.jsonl (ids TA#), separada de la del generador")
    ap.add_argument("--nota", default="")
    a = ap.parse_args()
    if a.pista:
        ms = muestras_de_pista(a.id, a.pista)
    elif a.muestras:
        ms = json.load(open(a.muestras))
    else:
        sys.exit("Indica --pista o --muestras")
    refs = {}
    for r in a.ref:
        f, _, n = r.partition(":")
        refs[n] = json.load(open(f if os.path.isabs(f) or os.path.exists(f) else _ev(a.id, "medidas", f)))[n]
    cam = None if (a.sin_camera_txt or a.camara_estatica) else leer_camera(_ev(a.id, "camera.txt"))
    res = clasificar(ms, refs or None, cam or None, a.camara_estatica, a.t0, a.t1, horizonte=a.horizonte)
    os.makedirs(_ev(a.id, "medidas"), exist_ok=True)
    if a.auditor:
        os.makedirs(_ev(a.id, "auditor"), exist_ok=True)
        p, pref = _ev(a.id, "auditor", f"trayectorias-{a.auditor}.jsonl"), "TA"
    else:
        p, pref = _ev(a.id, "medidas", "trayectorias.jsonl"), "T"
    n = (sum(1 for _ in open(p)) if os.path.exists(p) else 0) + 1
    res = {"id": f"{pref}{n}", "sujeto": a.pista or "manual", "ventana": [a.t0, a.t1], "nota": a.nota, **res}
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
