#!/usr/bin/env python3
"""DECISION rules for trajectory (deterministic code): from the measured frame to the trajectory relative to the camera.

Core idea: what is SEEN in the frame (facts: displacement, change of size, position of the feet) is kept apart from what is
INFERRED about space (toward/away from the camera, lateral, diagonal). The inference is only declared if there are >=2
independent cues that agree and the camera does not contaminate them; otherwise the result is "indeterminada"
(undetermined). Neither the body's orientation nor the "impression" of perspective counts as a cue.

Use as a module:  clasificar(muestras, refs=None, camara=None, camara_estatica=False)
Use from the command line (automatic samples from medir_personas.py or manual ones):
    python3 tools/trayectoria.py <id> --pista p1 --t0 2.0 --t1 4.0 [--ref referencias.json:marcador] [--camara-estatica]
Writes/appends the result to evidencia/<id>/medidas/trayectorias.jsonl with an id (T1, T2…) that the visual log cites.

Samples: dicts with t (s), cx (center x, 0-1 of the width), pies (y of the feet/bottom of the box, 0-1 of the height), h (height 0-1),
recortado (bool: the box touches the edge; its size is unreliable and is discarded).
References (refs): {"name": {"profundidad_similar": bool, "muestras": [same format]}}; fixed objects of the set.
  "profundidad_similar"=True only if the object is on the same floor and at a similar distance to the subject's.
Camera (camara): list [(t, pan_x%, pan_y%, zoom)] from camera.txt (cumulative; pan_x>0: the scene moves to the right).
Acknowledged limits (returned in "avisos" when they apply): the box height varies with posture (arms, club); a camera that
ADVANCES (not a zoom) makes what is near grow more than what is far (parallax); without a reference at a similar depth
that cannot be told apart from the subject approaching.
"""
import argparse, json, math, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

UMBRALES = {
    "lateral": 0.10,        # minimum horizontal displacement (fraction of the frame width)
    "escala_fuerte": 0.18,  # |ln(h1/h0)| ≈ 20 %
    "escala_debil": 0.095,  # ≈ 10 %
    "pies": 0.05,           # minimum vertical movement of the feet (fraction of the height)
    "camara_escala": 0.08,  # zoom change in camera.txt that counts as "the camera changes scale"
    "camara_pan": 0.06,     # accumulated pan (fraction of the width) that counts as "the camera pans"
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
    """Is the change monotonic (small noise relative to the total)? Prevents a back-and-forth (posture) from looking like a displacement."""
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
        return _res_vacio("insuficiente", ["No samples of the subject."])
    t0 = ms_all[0]["t"] if t0 is None else t0
    t1 = ms_all[-1]["t"] if t1 is None else t1
    ms = _validas(ms_all, t0, t1)
    avisos = []
    descartadas = sum(1 for m in ms_all if t0 <= m["t"] <= t1 and m.get("recortado"))
    if descartadas:
        avisos.append(f"{descartadas} sample(s) discarded for touching the frame edge (their size is unreliable).")
    if len(ms) < U["min_muestras"] or (ms[-1]["t"] - ms[0]["t"] if ms else 0) < U["min_span"]:
        r = _res_vacio("insuficiente", avisos + [f"Insufficient evidence: {len(ms)} valid sample(s) in {t0:g}-{t1:g} s "
                                                  f"(minimum {U['min_muestras']} and {U['min_span']:g} s of travel)."])
        if len(ms) >= 2:
            r["encuadre"] = _encuadre(ms)
        r["n_muestras"] = len(ms)
        return r

    # ---------- observable facts in the frame (not trajectory)
    enc = _encuadre(ms)
    T = ms[-1]["t"] - ms[0]["t"]
    dx = _total(ms, "cx")
    ln_h = _total(ms, "h", math.log)
    dpies = _total(ms, "pies")

    # ---------- camera compensation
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

    # ---------- lateral axis
    if ref_usable:
        nombre, r, rms = ref_usable
        # displacement relative to the fixed object: camera rotation affects both equally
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
        ind_aviso.append("It is not known whether the camera moves (no camera.txt, no reference, not declared static): the lateral "
                         "displacement is not attributed to the subject.")
    elif abs(dx_use) >= U["lateral"] and _mono(ms, "cx"):
        lateral_val = "der" if dx_use > 0 else "izq"
    elif abs(dx_use) >= U["lateral"]:
        lateral_val = "indeterminado"
        ind_aviso.append("The horizontal displacement is not monotonic (back-and-forth): lateral is not declared.")
    else:
        lateral_val = "ninguno"
    indicios["lateral_encuadre"] = round(dx, 3)
    if dx_use is not None:
        indicios["lateral_compensado"] = round(dx_use, 3)

    # ---------- depth axis
    # size and feet, already compensated by the reference if there is one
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
        ind_aviso.append("No camera information: the change of size may be a zoom or the camera advancing.")
    elif cam_contamina:
        # relation between the subject's size change and that of the distant scene (camera.txt) or of the reference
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
                ind_aviso.append("Parallax coherence: the camera advances and the subject's growth is what is expected if it is still "
                                 f"(expected x{esperado:.2f}, observed x{math.exp(ln_h):.2f}); it does not approach by itself.")
            elif razon > 1 + tol:
                prof_val = "acerca"
                ind_aviso.append(f"Grows more than the camera advance explains (expected x{esperado:.2f}, observed x{math.exp(ln_h):.2f}): "
                                 "it also approaches; low confidence (flat-floor model).")
            else:
                prof_val = "aleja"
                ind_aviso.append(f"Grows less than the camera advance explains (expected x{esperado:.2f}, observed x{math.exp(ln_h):.2f}): "
                                 "it recedes; low confidence (flat-floor model).")
        elif abs(ln_rel) < U["escala_debil"]:
            prof_val = "estable"
            ind_aviso.append("The subject's size changes like the scene's (zoom or camera advance): no demonstrable own movement in depth; "
                             "it is not a cue that it approaches.")
        else:
            prof_val = "indeterminada"
            ind_aviso.append("The camera changes scale (zoom or advance) and there is no reference at a depth similar to the subject's: "
                             "its apparent growth cannot be told apart from that of a subject approaching (parallax).")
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
                ind_aviso.append("Size or feet are not monotonic (posture changes the box): depth is not declared.")
        elif s != 0 and f == s:
            prof_val = "acerca" if s > 0 else "aleja"
            ind_aviso.append("Weak size change (10-20 %): depth component possible but slight.")
        elif s != 0 and f == 0:
            prof_val = "indeterminada"
            ind_aviso.append("Only one depth cue (size); the feet do not move in the frame.")
        elif s == 0 and f != 0:
            prof_val = "indeterminada"
            ind_aviso.append("Only one depth cue (feet); the size does not change (it may be camera tilt).")
        else:
            prof_val = "indeterminada"
            ind_aviso.append("The depth cues contradict each other (size and feet in opposite directions).")
        if comp == "ninguna" and prof_val in ("acerca", "aleja"):
            pass
        indicios["indicio_escala"] = {1: "acerca", -1: "aleja", 0: "estable"}[s]
        indicios["indicio_pies"] = {1: "acerca", -1: "aleja", 0: "estable"}[f]

    clase = _clase(lateral_val, prof_val)
    conf = _confianza(len(ms), lateral_val, prof_val, comp, ind_aviso)
    if (comp == "ninguna" or "escala_esperada_si_quieto" in indicios) and conf == "alta":
        conf = "media"  # with no compensation, or a decision based on a geometric model (flat floor), "alta" is not declared
    if "escala_esperada_si_quieto" in indicios and prof_val in ("acerca", "aleja"):
        conf = "baja"  # approaching/receding "in addition" to the camera depends on the flat-floor model: a single type of cue
    avisos += ind_aviso
    if prof_val == "indeterminada":
        avisos.append("Do not invent a direction relative to the camera: describe only the displacement in the frame.")
    nivel = "AMBIGUO" if (prof_val == "indeterminada" or lateral_val == "indeterminado") else "INFERENCIA_ESPACIAL"
    return {"t0": ms[0]["t"], "t1": ms[-1]["t"], "n_muestras": len(ms), "compensacion": comp,
            "encuadre": enc, "lateral": lateral_val, "profundidad": prof_val, "clase": clase,
            "confianza": conf, "nivel": nivel, "indicios": indicios, "avisos": avisos,
            "orientacion_usada": False}


def escala_esperada_sujeto(f_ref, y_sujeto, y_ref, y_horizonte):
    """Model of a camera that ADVANCES (pinhole, flat floor, known horizon): depth of a floor point ∝ 1/(y - y_horizon).
    If the subject is still, its growth is determined by that of a fixed object on the same floor even at a different
    distance:  f_subject = 1 / (1 - (1 - 1/f_ref) · (y_subject - y_h)/(y_ref - y_h)).  None if the geometry is not valid."""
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
    """Facts of the frame (they do not interpret): initial, final and changes."""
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
    if any("Weak" in a or "slight" in a for a in avisos):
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
    ap.add_argument("--pista", help="track from medidas/personas.json (p1, p2…)")
    ap.add_argument("--muestras", help="JSON with manual samples (list) instead of --pista")
    ap.add_argument("--t0", type=float)
    ap.add_argument("--t1", type=float)
    ap.add_argument("--ref", action="append", default=[], help="file.json:name (fixed references measured by hand)")
    ap.add_argument("--camara-estatica", action="store_true", help="declares that the camera does not move in this stretch (verified)")
    ap.add_argument("--sin-camera-txt", action="store_true")
    ap.add_argument("--horizonte", type=float, help="y of the horizon (0-1 of the height) for the parallax model with --ref at another depth")
    ap.add_argument("--auditor", help="iteration n: saves the measurement in auditor/trayectorias-<n>.jsonl (ids TA#), separate from the generator's")
    ap.add_argument("--nota", default="")
    a = ap.parse_args()
    if a.pista:
        ms = muestras_de_pista(a.id, a.pista)
    elif a.muestras:
        ms = json.load(open(a.muestras))
    else:
        sys.exit("Give --pista or --muestras")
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
